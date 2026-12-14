import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.core.builtins import build_registry
from app.core.commands import Command, Result, parse_command, route
from app.core.config import load_settings
from app.core.terminal import confirm_action
from app.security.permissions import (
    BASIC, Confirmation, Decision, Operation, Permission, PermissionManager, Requirements, Risk,
)
from app.utils.logging_setup import application_logger


def policy(permission=Permission.BASIC, risk=Risk.LOW, confirmation=Confirmation.NONE):
    return Requirements(frozenset({permission}), risk, confirmation)


HIGH = policy(risk=Risk.HIGH)


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.settings = load_settings()
        self.events = io.StringIO()
        folder = self.enterContext(TemporaryDirectory())
        with redirect_stderr(self.events):
            logger = self.enterContext(application_logger(Path(folder), "INFO"))
        self.manager = PermissionManager(self.settings, logger)
        self.registry = build_registry("Test", "1.2.3", self.manager)
        self.handler = Mock(return_value=Result("Done"))
        self.confirm = Mock(return_value="yes")

    def register(self, requirements, name="demo"):
        self.registry.register(Command(name, "Simulate action", self.handler,
                                       permission=requirements, accepts_arguments=True))

    def send(self, text="demo"):
        return route(parse_command(text), self.registry, self.confirm)

    def test_safe_builtins_and_aliases(self):
        for name in "hello hi help time date version status exit quit".split():
            self.assertTrue(self.send(name).success)
        self.confirm.assert_not_called()

    def test_unknown_command(self):
        self.assertFalse(self.send("private-marker").success)
        self.assertNotIn("private-marker", self.events.getvalue())
        self.assertIn("unknown_command", self.events.getvalue())

    def test_discovery_exposes_no_handler(self):
        self.register(HIGH)
        self.assertFalse(hasattr(self.registry.resolve("demo"), "handler"))
        self.assertFalse(any(hasattr(info, "handler") for info in self.registry.commands()))
        self.confirm.assert_not_called()
        self.handler.assert_not_called()

    def test_missing_and_malformed_metadata(self):
        for i, invalid in enumerate((
            None, "local", policy("unknown"), Requirements(frozenset(), Risk.LOW),
            policy(risk="LOW"), policy(confirmation=False), Requirements([], Risk.LOW),
        )):
            with self.subTest(i=i):
                name = f"probe{i}"
                self.register(invalid, name)
                self.assertFalse(self.send(name).success)
        self.assertIn("invalid_metadata", self.events.getvalue())
        self.handler.assert_not_called()
        self.confirm.assert_not_called()

    def test_disabled_capabilities_precede_confirmation(self):
        for permission in Permission:
            if permission is Permission.BASIC:
                continue
            with self.subTest(permission=permission):
                name = permission.name.lower()
                self.register(policy(permission, Risk.HIGH), name)
                self.assertFalse(self.send(name).success)
        self.handler.assert_not_called()
        self.confirm.assert_not_called()

    def test_prohibited_even_with_flags(self):
        self.settings["security"]["require_administrator_privileges"] = True
        for p in (Permission.SHELL, Permission.PRIVILEGED):
            self.assertIs(self.manager.evaluate(policy(p)).decision, Decision.DENY)
        self.settings["security"]["allow_arbitrary_shell_commands"] = True
        self.assertIs(self.manager.evaluate(policy(Permission.SHELL)).decision, Decision.DENY)

    def test_cloud_requires_sharing_and_mode(self):
        ai = self.settings["ai"]
        ai["cloud_ai_enabled"] = True
        req = policy(Permission.CLOUD_AI)
        self.assertIs(self.manager.evaluate(req).decision, Decision.DENY)
        self.settings["security"]["allow_external_data_sharing"] = True
        self.assertIs(self.manager.evaluate(req).decision, Decision.ALLOW)
        ai["mode"] = "local"
        self.assertIs(self.manager.evaluate(req).decision, Decision.DENY)

    def test_all_permissions_required(self):
        req = Requirements(frozenset({Permission.FILE, Permission.WINDOWS}), Risk.LOW)
        self.settings["automation"]["file_enabled"] = True
        self.assertIs(self.manager.evaluate(req).decision, Decision.DENY)
        self.settings["automation"]["windows_enabled"] = True
        self.assertIs(self.manager.evaluate(req).decision, Decision.ALLOW)

    def test_direct_route_cannot_bypass_switches(self):
        for section, key in (("ai", "direct_command_routing_enabled"),
                             ("commands", "text_commands_enabled")):
            with patch.dict(self.settings[section], {key: False}):
                self.assertFalse(self.send("hi").success)

    def test_medium_policy(self):
        self.assertIs(self.manager.evaluate(policy(risk=Risk.MEDIUM)).decision, Decision.ALLOW)
        for flag in (Confirmation.SENSITIVE, Confirmation.DESTRUCTIVE, Confirmation.ALWAYS):
            req = policy(risk=Risk.MEDIUM, confirmation=flag)
            self.assertIs(self.manager.evaluate(req).decision, Decision.REQUIRE_CONFIRMATION)
        self.register(policy(risk=Risk.MEDIUM, confirmation=Confirmation.SENSITIVE))
        self.confirm.return_value = "no"
        self.assertFalse(self.send().success)
        self.handler.assert_not_called()

    def test_sensitive_low_cannot_skip_confirmation(self):
        self.register(policy(confirmation=Confirmation.SENSITIVE))
        self.assertFalse(route(parse_command("demo"), self.registry).success)
        self.handler.assert_not_called()

    def test_critical_denied_and_hidden(self):
        self.register(policy(risk=Risk.CRITICAL))
        self.assertNotIn("demo", self.send("help").message)
        self.assertFalse(self.send().success)
        self.confirm.assert_not_called()
        self.handler.assert_not_called()

    def test_one_shot_and_binding(self):
        self.register(HIGH)
        self.register(HIGH, "second")
        self.confirm.side_effect = [" YES ", "no", "", "no"]
        self.assertTrue(self.send("demo Exact  Text").success)
        self.assertEqual(self.confirm.call_args.args[0],
                         Operation("demo", "Simulate action", "Exact  Text"))
        for text in ("demo Exact  Text", "demo changed", "second Exact  Text"):
            self.assertFalse(self.send(text).success)
        self.assertEqual(self.confirm.call_count, 4)
        self.handler.assert_called_once_with("Exact  Text")

    def test_revocation_during_confirmation(self):
        self.register(HIGH)

        def revoke(operation):
            self.settings["ai"]["direct_command_routing_enabled"] = False
            return "yes"

        self.confirm.side_effect = revoke
        self.assertFalse(self.send().success)
        self.handler.assert_not_called()

    def test_no_implicit_consent(self):
        self.register(HIGH)
        for answer in ("", "n", "maybe", "yes\nno", "yes" + " " * 512, True, None,
                       EOFError(), KeyboardInterrupt(), RuntimeError("private-marker")):
            self.confirm.side_effect = [answer]
            self.assertFalse(self.send().success)
        self.handler.assert_not_called()
        self.assertNotIn("private-marker", self.events.getvalue())

    def test_evaluation_failure(self):
        self.register(BASIC)
        with patch.object(self.manager, "evaluate", side_effect=ValueError("private-marker")):
            result = self.send()
        self.assertFalse(result.success)
        self.handler.assert_not_called()
        self.assertIn("evaluation_failure", self.events.getvalue())
        self.assertNotIn("private-marker", result.message + self.events.getvalue())

    def test_failed_audit_cannot_authorize(self):
        self.register(HIGH)
        with patch.object(self.manager, "_event", side_effect=OSError):
            self.assertFalse(self.send().success)
        self.handler.assert_not_called()

    def test_invalid_result(self):
        self.register(BASIC)
        self.handler.return_value = None
        self.assertFalse(self.send().success)
        self.assertTrue(self.send("hi").success)

    def test_terminal_prompt(self):
        operation = Operation("demo", "Simulate action", "private-marker")
        output = io.StringIO()
        with patch("sys.stdin") as stream, redirect_stdout(output):
            stream.isatty.return_value = True
            stream.readline.side_effect = lambda *_: (
                output.getvalue().split("Type ")[-1].split(" ")[0] + "\n"
            )
            with patch.object(output, "isatty", return_value=True):
                self.assertEqual(confirm_action(operation), "yes")
            self.assertEqual(confirm_action(operation), "")
        self.assertIn(operation.description, output.getvalue())
        self.assertNotIn("private-marker", output.getvalue())

    def test_security_events_in_both_outputs(self):
        console = io.StringIO()
        with TemporaryDirectory() as folder, redirect_stderr(console):
            with application_logger(Path(folder), "INFO") as logger:
                self.registry.manager = PermissionManager(self.settings, logger)
                self.register(HIGH)
                self.confirm.side_effect = ["answer-marker", "y"]
                self.assertFalse(self.send("demo argument-marker").success)
                self.assertTrue(self.send("demo argument-marker").success)
                self.send("unknown-marker")
            log = (Path(folder) / "assistant.log").read_text(encoding="utf-8")
        for output in (console.getvalue(), log):
            self.assertNotIn("marker", output)
            for event in ("confirmation_required", "confirmation_accepted",
                          "confirmation_rejected", "denied"):
                self.assertIn("event=" + event, output)
