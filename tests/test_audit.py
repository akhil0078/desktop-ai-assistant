"""Exercise the real application handlers with harmless in-memory commands."""

import io
import logging
import unittest
from contextlib import redirect_stderr
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.core.builtins import build_registry
from app.core.commands import Command, Result, parse_command, route
from app.core.config import load_settings
from app.security.permissions import (
    Authorization, Decision, Permission, PermissionManager, Requirements, Risk,
)
from app.utils.logging_setup import application_logger


class BrokenStream(io.StringIO):
    def write(self, text):
        raise OSError("private-marker")


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.console = io.StringIO()
        self.enterContext(redirect_stderr(self.console))
        self.logger = self.enterContext(application_logger(self.folder, "INFO"))
        self.file = next(h for h in self.logger.handlers if isinstance(h, RotatingFileHandler))
        self.path = self.folder / "assistant.log"
        self.manager = PermissionManager(load_settings(), self.logger)
        self.registry = build_registry("Test", "1.0.0", self.manager)
        self.handler = Mock(return_value=Result("Completed."))
        self.confirm = Mock(return_value="yes")
        for name, risk in (("demo", Risk.HIGH), ("ordinary", Risk.MEDIUM)):
            policy = Requirements(frozenset({Permission.BASIC}), risk)
            self.registry.register(Command(name, "Simulation", self.handler, (name + "alias",),
                                           policy, accepts_arguments=True))

    def send(self, name="demo"):
        return route(parse_command(name + " argument-marker"), self.registry, self.confirm)

    def assert_denied(self, name="demo"):
        result = self.send(name)
        self.assertFalse(result.success)
        self.handler.assert_not_called()
        output = result.message + self.console.getvalue()
        self.assertNotIn("private-marker", output)
        self.assertNotIn("argument-marker", output)
        self.assertNotIn("Traceback", output)

    def test_original_suppressed_write_failure(self):
        # Exercise Python's actual swallowed exception before checking dispatch.
        logger = logging.Logger("broken")
        handler = logging.StreamHandler(BrokenStream())
        logger.addHandler(handler)
        with patch.object(logging, "raiseExceptions", False):
            with patch.object(handler, "handleError", wraps=handler.handleError) as errors:
                logger.warning("test")
                errors.assert_called_once()
            self.registry.manager = PermissionManager(load_settings(), logger)
            self.assert_denied("demoalias")

    def test_missing_logger(self):
        self.registry.manager = PermissionManager(load_settings())
        self.assert_denied()
        self.assert_denied("ordinaryalias")

    def test_disabled_or_filtered_logger(self):
        self.logger.disabled = True
        self.assert_denied()
        self.logger.disabled = False
        self.logger.setLevel(logging.ERROR)
        self.assert_denied()
        self.logger.setLevel(logging.INFO)
        self.logger.addFilter(lambda record: False)
        self.assert_denied()

    def test_missing_file_handler(self):
        self.logger.removeHandler(self.file)
        try:
            self.assert_denied()
        finally:
            self.logger.addHandler(self.file)

    def test_closed_handler(self):
        self.file.close()
        self.assert_denied()

    def test_file_handler_suppression(self):
        self.file.setLevel(logging.ERROR)
        self.assert_denied()
        self.file.setLevel(logging.NOTSET)
        self.file.addFilter(lambda record: False)
        self.assert_denied("ordinary")

    def test_handler_drops_record_without_error(self):
        with patch.object(self.file, "emit", return_value=None) as emit:
            self.assert_denied()
            emit.assert_called_once()

    def test_actual_write_exception_no_recursion(self):
        with patch.object(self.file.stream, "write", side_effect=OSError("private-marker")) as write:
            self.assert_denied()
            write.assert_called_once()
        self.confirm.assert_not_called()

    def test_short_write(self):
        with patch.object(self.file.stream, "write", return_value=1):
            self.assert_denied("ordinaryalias")

    def test_write_reports_length_without_writing(self):
        with patch.object(self.file.stream, "write", side_effect=len):
            self.assert_denied()

    def test_flush_failure(self):
        with patch.object(self.file.stream, "flush", side_effect=OSError("private-marker")):
            self.assert_denied()

    def test_sync_failure(self):
        with patch("app.utils.logging_setup.os.fsync", side_effect=OSError("private-marker")):
            self.assert_denied()

    def test_rollover_failure(self):
        with (patch.object(self.file, "shouldRollover", return_value=True),
              patch.object(self.file, "doRollover", side_effect=OSError("private-marker"))):
            self.assert_denied()

    def test_successful_rollover(self):
        self.logger.info("prior record")
        self.file.maxBytes = 1
        self.assertTrue(self.send("ordinary").success)
        previous = self.folder / "assistant.log.1"
        self.assertIn("event=pre_execution", previous.read_text(encoding="utf-8"))
        self.assertIn("event=post_execution", self.path.read_text(encoding="utf-8"))

    def test_failure_after_yes(self):
        def approve(operation):
            self.file.setLevel(logging.ERROR)
            return "yes"

        self.confirm.side_effect = approve
        self.assert_denied("demoalias")
        self.confirm.assert_called_once()

    def test_final_gate_after_confirmation(self):
        self.file.addFilter(lambda record: "event=pre_execution" not in record.getMessage())
        self.assert_denied()
        self.confirm.assert_called_once()
        self.assertIn("confirmation_accepted", self.path.read_text(encoding="utf-8"))

    def test_allow_alone_cannot_dispatch(self):
        with patch.object(self.manager, "authorize", return_value=Authorization(Decision.ALLOW, "test")):
            self.file.close()
            for name in ("demo", "demoalias", "ordinary", "ordinaryalias"):
                self.assert_denied(name)

    def test_pre_execution_order_and_canonical_name(self):
        observed = []

        def simulate(arguments):
            observed.append(self.path.read_text(encoding="utf-8"))
            return Result("Completed.")

        self.handler.side_effect = simulate
        self.assertTrue(self.send("demoalias").success)
        self.handler.assert_called_once_with("argument-marker")
        self.assertIn("event=pre_execution command=demo reason=authorized", observed[0])
        self.assertNotIn("post_execution", observed[0])
        log = self.path.read_text(encoding="utf-8")
        self.assertIn("event=post_execution", log)
        self.assertNotIn("argument-marker", log)

    def test_post_failure_keeps_completed_result(self):
        self.file.addFilter(lambda record: "event=post_execution" not in record.getMessage())
        result = self.send()
        self.assertTrue(result.success)
        self.assertIn("Completed.", result.message)
        self.assertIn("outcome audit failed", result.message)
        self.handler.assert_called_once()

    def test_post_failure_keeps_uncertain_outcome(self):
        self.handler.side_effect = RuntimeError("private-marker")
        self.file.addFilter(lambda record: "event=post_execution" not in record.getMessage())
        result = self.send()
        self.assertFalse(result.success)
        self.assertIn("outcome audit failed", result.message)
        self.assertNotIn("private-marker", result.message)
        self.handler.assert_called_once()

    def test_basic_commands_usable_without_audit(self):
        self.logger.disabled = True
        for name in ("hi", "help", "status", "quit"):
            self.assertTrue(route(parse_command(name), self.registry).success)
