import io
import logging
import unittest
from contextlib import redirect_stderr, redirect_stdout
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.core.application import run
from app.core.config import ROOT, ConfigurationError, load_environment, load_settings
from app.utils.logging_setup import application_logger


class FoundationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "config/settings.toml"
        self.path.parent.mkdir()
        self.template = (ROOT / "config/settings.toml").read_text(encoding="utf-8")
        self.path.write_text(self.template, encoding="utf-8")
        self.env = self.root / ".env"
        self.logs = self.root / "logs"

    def start(self, code=0):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(run(self.root, {}), code)
        return output.getvalue()

    def test_valid_config(self):
        settings = load_settings(self.root)
        self.assertEqual(len(settings), 8)
        self.assertEqual(settings["ai"]["mode"], "hybrid")
        self.assertIs(settings["ai"]["cloud_ai_enabled"], False)

    def test_missing_file(self):
        self.path.unlink()
        with self.assertRaises(ConfigurationError):
            load_settings(self.root)

    def test_invalid_toml(self):
        self.path.write_text("[invalid", encoding="utf-8")
        with self.assertRaises(ConfigurationError):
            load_settings(self.root)

    def test_missing_setting(self):
        self.path.write_text(self.template.replace("debug = false", ""), encoding="utf-8")
        with self.assertRaisesRegex(ConfigurationError, "application.debug"):
            load_settings(self.root)

    def test_wrong_types(self):
        for old, new in [('debug = false', 'debug = 0'), ('tasks = 1', 'tasks = true')]:
            with self.subTest(new=new):
                self.path.write_text(self.template.replace(old, new), encoding="utf-8")
                with self.assertRaises(ConfigurationError):
                    load_settings(self.root)

    def test_invalid_values(self):
        for old, new in [("INFO", "TRACE"), ("hybrid", "invalid"), ("tasks = 1", "tasks = 0"),
                         ("log_sensitive_data = false", "log_sensitive_data = true")]:
            with self.subTest(new=new):
                self.path.write_text(self.template.replace(old, new), encoding="utf-8")
                with self.assertRaises(ConfigurationError):
                    load_settings(self.root)

    def test_environment(self):
        self.env.write_text("\n # note\nAPP_ENV=test\nOPENAI_API_KEY=sample=123\n", encoding="utf-8")
        env = load_environment(self.root, {})
        self.assertEqual(env.name, "test")
        self.assertEqual(env.api_key, "sample=123")
        self.assertNotIn("sample", repr(env))

    def test_precedence(self):
        self.env.write_text("APP_ENV=test\nOPENAI_API_KEY=sample", encoding="utf-8")
        source = {"APP_ENV": "production", "OPENAI_API_KEY": ""}
        env = load_environment(self.root, source)
        self.assertEqual(env.name, "production")
        self.assertEqual(env.api_key, "")

    def test_empty_key(self):
        self.env.write_text("OPENAI_API_KEY=\n", encoding="utf-8")
        self.start()

    def test_logging(self):
        with application_logger(self.logs, "WARNING") as logger:
            self.assertEqual(logger.level, logging.WARNING)
            self.assertTrue(any(isinstance(h, RotatingFileHandler) for h in logger.handlers))
            logger.info("filtered")
        self.assertEqual((self.logs / "assistant.log").read_text(), "")

    def test_no_duplicate_handlers(self):
        for _ in range(2):
            with application_logger(self.logs, "INFO") as logger:
                self.assertEqual(len(logger.handlers), 2)
            self.assertFalse(logger.handlers)
        self.start()
        self.start()
        self.assertEqual((self.logs / "assistant.log").read_text().count("initialized"), 2)

    def test_start_and_stop(self):
        self.env.write_text("APP_ENV=test\nOPENAI_API_KEY=private-marker", encoding="utf-8")
        output = self.start()
        self.assertIn("Desktop AI Assistant 0.1.0 (test)", output)
        log = (self.logs / "assistant.log").read_text()
        self.assertIn("initialized", log)
        self.assertIn("shut down", log)
        self.assertNotIn("private-marker", output + log)

    def test_failure_is_sanitized(self):
        self.env.write_text("private-marker", encoding="utf-8")
        output = self.start(2)
        self.assertIn("Startup failed", output)
        self.assertNotIn("private-marker", output)

    def test_cloud_requires_key(self):
        self.path.write_text(self.template.replace("cloud_ai_enabled = false",
                                                   "cloud_ai_enabled = true"), encoding="utf-8")
        self.assertIn("requires an API key", self.start(2))

    def test_log_directory_unavailable(self):
        self.logs.touch()
        self.start(1)

    def test_interrupt(self):
        with patch("app.core.application.load_settings", side_effect=KeyboardInterrupt):
            self.start(130)
