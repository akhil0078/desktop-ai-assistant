"""Exercise the real router and both audit outputs without starting applications."""
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.automation.windows import launcher, resolver
from app.automation.windows.commands import OPEN
from app.automation.windows.models import Outcome
from app.automation.windows.registry import lookup
from app.core.builtins import build_registry
from app.core.commands import parse_command, route
from app.core.config import load_settings
from app.core.terminal import confirm_action, interact
from app.security.permissions import PermissionManager
from app.utils.logging_setup import application_logger


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.spawn = self.enterContext(patch("subprocess.Popen"))
        self.spawn.return_value.pid = 123
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.output.isatty = lambda: True
        self.enterContext(redirect_stderr(self.output))
        self.input = self.enterContext(patch("sys.stdin"))
        self.input.isatty.return_value = True
        self.input.readline.side_effect = self.fresh_answer
        self.logger = self.enterContext(application_logger(self.root, "INFO"))
        self.settings = load_settings()
        self.settings["automation"]["windows_enabled"] = True
        self.manager = PermissionManager(self.settings, self.logger)
        self.registry = build_registry("Test", "1.0", self.manager)
        self.platform = self.enterContext(patch.object(resolver, "supported", return_value=True))
        self.token = self.enterContext(patch.object(resolver, "_unelevated", return_value=True))
        self.windows = self.root / "Windows"
        self.system = self.windows / "System32"
        self.programs = self.root / "Program Files"
        self.dirs = self.enterContext(patch.object(
            resolver, "_directories", return_value=(self.windows, self.system, {self.programs})))
        self.identity = self.enterContext(patch.object(resolver, "_identity", return_value=(1, 2)))

    def fresh_answer(self, *_):
        return self.output.getvalue().rsplit("Type ", 1)[1].split(" ", 1)[0] + "\n"

    def send(self, text="open calculator", confirm=confirm_action):
        return route(parse_command(text), self.registry, confirm)

    def blocked(self, *args):
        result = self.send(*args)
        self.assertFalse(result.success)
        self.spawn.assert_not_called()
        return result.message

    def test_prequeued_chrome_session(self):
        stream = io.StringIO("open chrome\nyes\nexit\n")
        stream.isatty = lambda: True
        with patch("sys.stdin", stream):
            interact(self.registry)
        self.spawn.assert_not_called()
        self.assertIn(lookup("chrome").preview, self.output.getvalue())
        log = self.logger.audit_writer.path.read_text(encoding="utf8")
        self.assertIn("confirmation_rejected", log)
        self.assertNotIn("confirmation_accepted", log)
        self.assertNotIn("pre_execution", log)

    def test_python_buffered_paste(self):
        raw = io.BytesIO(b"open chrome\r\ny\r\nopen paint\r\nyes\r\nexit\r\n")

        class InteractiveText(io.TextIOWrapper):
            def isatty(self):
                return True

        with InteractiveText(io.BufferedReader(raw), encoding="utf8") as stream:
            with patch("sys.stdin", stream):
                first = stream.readline()
                self.assertEqual(raw.tell(), len(raw.getvalue()))
                self.blocked(first.rstrip())
                interact(self.registry)
        self.spawn.assert_not_called()
        self.assertIn("Goodbye!", self.output.getvalue())

    def test_console_queue_simulation(self):
        # Model the lines a Windows terminal has already queued before the preview.
        self.input.readline.side_effect = ["open calculator\n", "YES\n", "hi\n", "exit\n"]
        interact(self.registry)
        self.spawn.assert_not_called()
        self.assertIn("Hello!", self.output.getvalue())

    def test_legacy_yes_and_invalid(self):
        for answer in ("YES\n", " y \n", "yes\n", "no\n", "wrong\n", "\n", ""):
            self.input.readline.side_effect = [answer]
            self.blocked()

    def test_exact_response_only(self):
        for suffix in ("", " \n", "\tyes\n", "\nyes\n", "\x00\n"):
            self.input.readline.side_effect = lambda *_: self.fresh_answer().rstrip() + suffix
            self.blocked()

    def test_oversized_confirmation_drained(self):
        self.input.readline.side_effect = ["a" * 513, "open chrome\n", "exit\n"]
        self.blocked()
        self.assertEqual(self.input.readline.call_count, 2)

    def test_fresh_consent_twice(self):
        with patch("app.core.terminal.secrets.token_hex",
                   side_effect=["123456abcdef", "abcdef012345"]) as generate:
            self.assertTrue(self.send().success)
            self.assertTrue(self.send().success)
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(self.spawn.call_count, 2)

    def test_stale_code_same_operation(self):
        with patch("app.core.terminal.secrets.token_hex",
                   side_effect=["123456abcdef", "abcdef012345"]):
            self.assertTrue(self.send().success)
            self.input.readline.side_effect = [self.fresh_answer()]
            self.assertFalse(self.send().success)
        self.spawn.assert_called_once()

    def test_stale_code_other_application(self):
        with patch("app.core.terminal.secrets.token_hex",
                   side_effect=["123456abcdef", "abcdef012345"]):
            self.input.readline.side_effect = ["no\n"]
            self.blocked("open paint")
            self.input.readline.side_effect = [self.fresh_answer()]
            self.blocked("open chrome")

    def test_no_challenge_without_request_audit(self):
        with (patch.object(self.logger.audit_writer, "append", return_value=False),
              patch("app.core.terminal.secrets.token_hex") as generate):
            self.blocked()
        generate.assert_not_called()
        self.input.readline.assert_not_called()

    def test_acceptance_audit_failure_after_fresh_answer(self):
        with patch.object(self.logger.audit_writer, "append",
                          side_effect=lambda event: event.action != "confirmation_accepted"):
            self.blocked()
        self.input.readline.assert_called_once()

    def test_generator_failure(self):
        with patch("app.core.terminal.secrets.token_hex", side_effect=OSError):
            self.blocked()
        with patch("app.core.terminal.secrets.token_hex", return_value=""):
            self.blocked()
        self.input.readline.assert_not_called()

    def test_confirmation_provider_failure(self):
        for error in (EOFError, KeyboardInterrupt, OSError, RuntimeError):
            self.input.readline.side_effect = error
            self.blocked()

    def test_noninteractive_output(self):
        self.output.isatty = lambda: False
        self.blocked()
        self.input.readline.assert_not_called()

    def test_interactivity_lost(self):
        self.input.isatty.side_effect = [True, False]
        self.blocked()

    def test_preview_failure(self):
        with patch.object(self.output, "write", return_value=0):
            self.blocked()
        self.input.readline.assert_not_called()

    def test_configuration_change_during_challenge(self):
        def respond(*_):
            self.settings["application"]["debug"] = True
            return self.fresh_answer()
        self.input.readline.side_effect = respond
        self.blocked()

    def test_challenge_never_audited(self):
        code = "0123abcdefff"
        with patch("app.core.terminal.secrets.token_hex", return_value=code):
            self.assertTrue(self.send().success)
        self.spawn.assert_called_once()
        for name in ("assistant.log", "security-audit.log"):
            self.assertNotIn(code, (self.root / name).read_text(encoding="utf8"))

    def test_exact_paths_and_no_arguments(self):
        for name, target in (
            ("notepad", self.system / "notepad.exe"),
            ("calculator", self.system / "calc.exe"),
            ("paint", self.system / "mspaint.exe"),
            ("explorer", self.windows / "explorer.exe"),
            ("chrome", self.programs / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ):
            with self.subTest(name=name), patch.dict("os.environ", {"PATH": "private-marker"}):
                self.spawn.reset_mock()
                result = self.send(" OpEN\t " + name.upper() + " ")
                self.assertTrue(result.success)
                self.assertIn("accepted", result.message)
                self.spawn.assert_called_once()
                args, kwargs = self.spawn.call_args
                self.assertEqual(args, ([str(target)],))
                self.assertEqual(kwargs["executable"], str(target))
                self.assertIs(kwargs["shell"], False)
                self.assertTrue(kwargs["close_fds"])
                self.assertEqual(kwargs["cwd"], str(self.system))
                self.assertEqual(set(kwargs["env"]), {"SystemRoot", "WINDIR", "SystemDrive", "PATH"})
                self.assertNotIn("private-marker", str(kwargs))
                self.assertIn(lookup(name).preview, self.output.getvalue())
        self.assertEqual(self.input.readline.call_count, 5)

    def test_settings_no_protocol_fallback(self):
        with patch("webbrowser.open") as browser:
            self.assertIn("unavailable", self.blocked("open settings"))
            browser.assert_not_called()
        self.dirs.assert_not_called()
        self.input.readline.assert_not_called()

    def test_exact_grammar(self):
        for arg in ("", "other", "cmd", "powershell", "notepad.exe", "paint file",
                    "chrome https://example.invalid", "ms-settings:", r"C:\calc.exe",
                    "explorer & calc", "paint|calc", '"paint"', "pаint", "%PATH%"):
            self.blocked("open " + arg)
        self.dirs.assert_not_called()
        self.input.readline.assert_not_called()

    def test_disabled_hidden_and_no_discovery(self):
        self.settings["automation"]["windows_enabled"] = False
        self.assertIsNone(self.registry.resolve("open"))
        self.assertIn("disabled", self.blocked())
        self.dirs.assert_not_called()

    def test_disabled_direct_routing(self):
        self.settings["ai"]["direct_command_routing_enabled"] = False
        self.blocked()
        self.dirs.assert_not_called()

    def test_no_custom_consent(self):
        callback = Mock(return_value="yes")
        self.blocked("open paint", callback)
        callback.assert_not_called()
        self.blocked("open paint", None)

    def test_redirected_input(self):
        self.input.isatty.return_value = False
        self.blocked()

    def test_decline_and_eof(self):
        self.input.readline.side_effect = None
        for value in ("n\n", "", "yes please\n", "\n"):
            self.input.readline.return_value = value
            self.blocked()

    def test_new_consent_each_time(self):
        self.input.readline.side_effect = lambda *_: (
            self.fresh_answer() if self.input.readline.call_count == 1 else "n\n"
        )
        self.assertTrue(self.send().success)
        self.assertFalse(self.send().success)
        self.spawn.assert_called_once()

    def test_replayed_authorization(self):
        original = self.manager.authorize
        grants = []

        def capture(*args):
            grants.append(original(*args))
            return grants[-1]

        with patch.object(self.manager, "authorize", capture):
            self.assertTrue(self.send().success)
        with patch.object(self.manager, "authorize", return_value=grants[0]):
            for command in ("open calculator", "open chrome"):
                self.assertFalse(self.send(command).success)
        self.spawn.assert_called_once()

    def test_direct_invocation(self):
        self.assertFalse(OPEN.handler("chrome").success)
        self.assertIs(launcher._launch(resolver.resolve(lookup("paint"))), Outcome.FAILED)
        self.spawn.assert_not_called()

    def test_launch_grant_consumed_once(self):
        launch = launcher._launch

        def replay(grant):
            outcome = launch(grant)
            self.replay = launch(grant)
            return outcome

        with patch.object(launcher, "_launch", replay):
            self.assertTrue(self.send().success)
        self.assertIs(self.replay, Outcome.FAILED)
        self.spawn.assert_called_once()

    def test_boundary_target_disappears(self):
        self.identity.side_effect = [(1, 2), FileNotFoundError()]
        self.blocked()

    def test_boundary_privilege_change(self):
        self.token.side_effect = [True, False]
        self.blocked()

    def test_bound_target_mutation(self):
        authorize = self.manager.authorize

        def change(operation, *args):
            result = authorize(operation, *args)
            object.__setattr__(operation.plan, "executable", self.root / "private-marker")
            return result

        with patch.object(self.manager, "authorize", change):
            self.blocked()

    def test_definition_change(self):
        original = lookup("calculator")
        altered = replace(original, policy=lookup("chrome").policy)
        with patch("app.automation.windows.service.lookup", return_value=altered):
            self.blocked()

    def test_no_supported_platform(self):
        self.platform.return_value = False
        self.blocked()
        self.token.assert_not_called()

    def test_elevation_and_unknown_token(self):
        self.token.return_value = False
        self.blocked()
        self.token.side_effect = OSError("private-marker")
        self.assertNotIn("private-marker", self.blocked())
        self.dirs.assert_not_called()

    def test_missing(self):
        self.identity.side_effect = FileNotFoundError
        self.assertIn("unavailable", self.blocked())
        self.input.readline.assert_not_called()

    def test_ambiguous_chrome(self):
        self.dirs.return_value[2].add(self.root / "Other")
        self.blocked("open chrome")

    def test_substitution_after_consent(self):
        self.identity.side_effect = [(1, 2), (1, 3)]
        self.assertIn("changed", self.blocked())
        self.input.readline.assert_called_once()

    def test_changed_location(self):
        other = self.root / "Different"
        self.dirs.side_effect = [self.dirs.return_value, (other, other / "System32", set())]
        self.blocked()

    def test_revoke_during_consent(self):
        def revoke(*args):
            self.settings["automation"]["windows_enabled"] = False
            return self.fresh_answer()
        self.input.readline.side_effect = revoke
        self.blocked()

    def test_revoke_during_final_resolution(self):
        def verify(path):
            if self.identity.call_count == 2:
                self.settings["automation"]["windows_enabled"] = False
            return (1, 2)
        self.identity.side_effect = verify
        self.blocked()

    def test_configuration_changed_at_final_audit(self):
        writer = self.logger.audit_writer
        append = writer.append

        def change(event):
            ok = append(event)
            if event.action == "pre_execution":
                self.settings["automation"]["file_enabled"] = True
            return ok
        with patch.object(writer, "append", change):
            self.blocked()

    def test_mandatory_audits(self):
        for stage in ("confirmation_required", "confirmation_accepted", "pre_execution"):
            with patch.object(self.logger.audit_writer, "append",
                              side_effect=lambda event: event.action != stage):
                self.blocked()

    def test_mirror_failure(self):
        self.logger.disabled = True
        self.blocked()
        self.input.readline.assert_not_called()

    def test_post_failure_does_not_retry(self):
        with patch.object(self.logger.audit_writer, "append",
                          side_effect=lambda event: event.action != "post_execution"):
            result = self.send()
        self.assertTrue(result.success)
        self.assertIn("Warning", result.message)
        self.spawn.assert_called_once()

    def test_launch_failure(self):
        self.spawn.side_effect = PermissionError("private-marker")
        result = self.send()
        self.assertFalse(result.success)
        self.assertIn("Unable", result.message)
        self.assertNotIn("private-marker", result.message + self.output.getvalue())
        self.spawn.assert_called_once()

    def test_uncertain(self):
        self.spawn.return_value.pid = None
        result = self.send()
        self.assertFalse(result.success)
        self.assertIn("uncertain", result.message)
        self.spawn.assert_called_once()

    def test_private_data_absent(self):
        self.send("open private-marker")
        self.send("open chrome")
        for name in ("assistant.log", "security-audit.log"):
            log = (self.root / name).read_text(encoding="utf8")
            self.assertIn("open_chrome", log)
            self.assertNotIn("private-marker", log)
            self.assertNotIn("chrome.exe", log)
            self.assertNotIn("Program Files", log)
            self.assertNotIn("YES", log)
            self.assertNotIn(self.fresh_answer().strip(), log)
