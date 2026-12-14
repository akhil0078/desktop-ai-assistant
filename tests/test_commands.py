import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.core.application import run
from app.core.builtins import build_registry
from app.core.commands import MAX_INPUT, Command, ParsedCommand, Result, parse_command, route
from app.core.config import load_settings
from app.security.permissions import BASIC


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.registry = build_registry("Example", "1.2.3")

    def send(self, text):
        return route(parse_command(text), self.registry)

    def test_parse(self):
        self.assertEqual(parse_command("  HeLLo\t  My  Text  "), ParsedCommand("hello", "My  Text"))

    def test_blank(self):
        for text in ("", " \t "):
            self.assertIsNone(parse_command(text))

    def test_invalid(self):
        for text in ("a" * (MAX_INPUT + 1), "exit\x00", "hi\nexit", "\x1b[31m", "hi\u202e"):
            with self.assertRaises(ValueError):
                parse_command(text)
        self.assertEqual(parse_command("a" * MAX_INPUT).name, "a" * MAX_INPUT)

    def test_greeting(self):
        self.assertEqual(self.send(" HI "), self.send("hello"))
        self.assertIn("Hello!", self.send("hELLo").message)

    def test_conflicts(self):
        for name, aliases in [("HELLO", ()), ("hi", ()), ("new", ("a", "QUIT")),
                              ("new", ("NEW",)), ("new", ("a", "A"))]:
            with self.assertRaises(ValueError):
                self.registry.register(Command(name, "Test", Mock(), aliases))
        self.assertIsNone(self.registry.resolve("new"))
        self.assertIsNone(self.registry.resolve("a"))

    def test_dynamic_help(self):
        self.registry.register(Command("example", "Example description", Mock(), ("ex",), BASIC))
        help_text = self.send("help").message
        self.assertIn("example, ex - Example description", help_text)
        self.assertIn("exit, quit", help_text)

    def test_arguments(self):
        self.registry.register(Command("sample", "Test", Result, permission=BASIC, accepts_arguments=True))
        self.assertEqual(self.send("sample Mixed  Case").message, "Mixed  Case")

    def test_version_and_status(self):
        self.assertEqual(self.send("version").message, "Example 1.2.3")
        self.assertIn("direct routing active", self.send("status").message)

    def test_clock(self):
        self.assertRegex(self.send("time").message, r"^\d\d:\d\d:\d\d$")
        self.assertRegex(self.send("date").message, r"^\d{4}-\d\d-\d\d$")

    def test_exact_match_and_no_execution(self):
        with patch("os.system") as shell, patch("subprocess.Popen") as process:
            for text in ("open chrome", "shello", "exitnow", "exit ; whoami", "hello&&dir",
                         "os.system('marker')", "quit extra"):
                result = self.send(text)
                self.assertFalse(result.success)
                self.assertFalse(result.exit_requested)
            shell.assert_not_called()
            process.assert_not_called()

    def test_permission_denied(self):
        handler = Mock()
        self.registry.register(Command("locked", "Test", handler, permission="admin"))
        self.assertFalse(self.send("locked").success)
        handler.assert_not_called()

    def test_failure(self):
        handler = Mock(side_effect=RuntimeError("private-marker"))
        self.registry.register(Command("fail", "Test", handler, permission=BASIC))
        result = self.send("fail")
        self.assertFalse(result.success)
        self.assertNotIn("private-marker", result.message)
        self.assertTrue(self.send("hello").success)

    def test_exit(self):
        for command in ("exit", "QUIT"):
            self.assertTrue(self.send(command).exit_requested)


class SessionTests(unittest.TestCase):
    def session(self, text="", code=0, disabled=None, interrupt=False):
        settings = load_settings()
        if disabled:
            section, key = disabled
            settings[section][key] = False
        stream = io.StringIO(text)
        if interrupt or disabled:
            stream = Mock()
            stream.readline.side_effect = KeyboardInterrupt
        output = io.StringIO()
        with (
            TemporaryDirectory() as folder,
            patch("app.core.application.load_settings", return_value=settings),
            patch("sys.stdin", stream),
            redirect_stdout(output), redirect_stderr(output),
        ):
            self.assertEqual(run(Path(folder), {"OPENAI_API_KEY": "key-marker"},
                                 interactive=True), code)
            log = (Path(folder) / "logs/assistant.log").read_text(encoding="utf-8")
            self.assertEqual(log.count("Application shut down."), 1)
            if disabled:
                stream.readline.assert_not_called()
        for marker in ("private-marker", "key-marker"):
            self.assertNotIn(marker, log + output.getvalue())
        self.assertNotIn("Hello!", log)
        return output.getvalue()

    def test_session(self):
        output = self.session("\nprivate-marker\nhi\nstatus\nquit\nversion\n")
        self.assertIn("not supported", output)
        self.assertIn("Assistant: Hello!", output)
        self.assertIn("Ready.", output)
        self.assertEqual(output.count("Goodbye!"), 1)
        self.assertEqual(output.count("Desktop AI Assistant"), 1)

    def test_eof(self):
        self.assertIn("Goodbye!", self.session())

    def test_ctrl_c(self):
        self.assertIn("interrupted", self.session(code=130, interrupt=True))

    def test_disabled_text(self):
        self.assertIn("disabled", self.session(disabled=("commands", "text_commands_enabled")))

    def test_disabled_routing(self):
        self.assertIn("disabled", self.session(disabled=("ai", "direct_command_routing_enabled")))

    def test_oversize_suffix_discarded(self):
        output = self.session("x" * (MAX_INPUT + 1) + "exit\nhi\nexit\n")
        self.assertIn("printable text", output)
        self.assertIn("Hello!", output)
