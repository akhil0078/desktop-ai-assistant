"""Step 12.2 reproductions using temporary logs and harmless callbacks."""

import io
import json
import unittest
from contextlib import redirect_stderr
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.core.builtins import build_registry
from app.core.commands import Command, Result, parse_command, route
from app.core.config import load_settings
from app.security.audit import AuditEvent
from app.security.permissions import Confirmation, Permission, PermissionManager, Requirements, Risk
from app.utils.logging_setup import application_logger


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.logger = self.enterContext(application_logger(self.folder, "INFO"))
        self.file = self.logger.handlers[-1]
        self.writer = self.logger.audit_writer
        self.settings = load_settings()
        self.manager = PermissionManager(self.settings, self.logger)
        self.registry = build_registry("Test", "1.0.0", self.manager)
        self.handler = Mock(return_value=Result("Completed"))
        self.approve = Mock(return_value="yes")
        self.policy = Requirements(frozenset({Permission.BASIC}), Risk.HIGH)
        self.command = Command("demo", "Simulation", self.handler, ("alt",), self.policy, True)
        self.registry.register(self.command)

    def send(self, text="alt private-marker"):
        return route(parse_command(text), self.registry, self.approve)

    def denied(self):
        result = self.send()
        self.handler.assert_not_called()
        self.assertFalse(result.success)
        self.assertNotIn("private-marker", result.message)

    def test_changed_event(self):
        def transform(record):
            if "event=pre_execution" in record.getMessage():
                record.msg = "different event"
            return True

        self.file.addFilter(transform)
        self.denied()

    def test_substituted_content(self):
        write = self.file.stream.write

        def substitute(text):
            return write("x" * len(text) if "event=pre_execution" in text else text)

        with patch.object(self.file.stream, "write", side_effect=substitute):
            self.denied()

    def test_partial_windows_record(self):
        write = self.file.stream.write

        def shorten(text):
            if "event=pre_execution" in text:
                write(text[:-2] + text[-1:])
                return len(text)
            return write(text)

        with patch.object(self.file.stream, "write", side_effect=shorten):
            self.denied()

    def revoke_at(self, event):
        def revoke(record):
            if event in record.getMessage():
                self.settings["ai"]["direct_command_routing_enabled"] = False
            return True

        self.file.addFilter(revoke)
        self.denied()
        self.approve.assert_called_once()

    def test_revoke_at_acceptance(self):
        self.revoke_at("event=confirmation_accepted")

    def test_revoke_at_final_record(self):
        self.revoke_at("event=pre_execution")

    def test_immutable_canonical_record(self):
        event = AuditEvent("pre_execution", "demo", "authorized")
        expected = event.encode()
        with self.assertRaises(FrozenInstanceError):
            event.action = "different"
        self.assertTrue(self.writer.append(event))
        data = self.writer.path.read_bytes()
        self.assertEqual(data, expected)
        self.assertEqual(data.count(b"\n"), 1)
        self.assertNotIn(b"\r", data)
        self.assertEqual(json.loads(data)["event_id"], event.event_id)

    def test_journal_corruption(self):
        # Faults occur only in the dedicated writer, after a healthy mirror.
        original = io.FileIO.write
        for fault in ("replace", "truncate", "discard", "extra", "short"):
            with self.subTest(fault=fault):
                self.writer.path = self.folder / (fault + ".log")

                def faulty(stream, data):
                    if b"pre_execution" not in data:
                        return original(stream, data)
                    if fault == "short":
                        return original(stream, data[:5])
                    payload = {"replace": b"x" * len(data), "truncate": data[:-1],
                               "discard": b"", "extra": data + b"x"}[fault]
                    original(stream, payload)
                    return len(data)

                open_path = Path.open

                def open_stream(path, *args, **kwargs):
                    stream = open_path(path, *args, **kwargs)
                    if path == self.writer.path and args[:1] == ("a+b",):
                        stream.write = lambda data: faulty(stream, data)
                    return stream

                with patch.object(Path, "open", open_stream):
                    self.denied()

    def test_unavailable_journal_preserves_basic(self):
        self.writer.path = self.folder
        self.denied()
        self.approve.assert_not_called()
        self.assertTrue(self.send("hi").success)

    def test_incomplete_previous_line(self):
        self.writer.path.write_bytes(b"partial")
        self.denied()
        self.assertEqual(self.writer.path.read_bytes(), b"partial")

    def test_unverifiable_readback(self):
        with patch("app.security.audit.verify_append", side_effect=OSError("private-marker")) as read:
            self.denied()
            read.assert_called_once()

    def test_journal_sync_failure(self):
        with patch("os.fsync", side_effect=[None, OSError("private-marker")]) as sync:
            self.denied()
            self.assertEqual(sync.call_count, 2)

    def test_journal_rotation(self):
        self.writer.max_bytes = 1
        self.assertTrue(self.send().success)
        files = [self.writer.path, *(self.folder.glob("security-audit.log.*"))]
        self.assertEqual(len(files), 4)
        self.assertEqual({json.loads(p.read_bytes())["action"] for p in files},
                         {"confirmation_required", "confirmation_accepted",
                          "pre_execution", "post_execution"})
        self.handler.assert_called_once_with("private-marker")

    def test_rotation_failure(self):
        self.writer.max_bytes = 1
        with patch.object(self.writer, "_rotate", side_effect=OSError("private-marker")):
            self.denied()
        self.approve.assert_called_once()

    def test_failed_outcome_preserves_success(self):
        append = self.writer.append
        with patch.object(self.writer, "append", side_effect=lambda event:
                          event.action != "post_execution" and append(event)):
            result = self.send()
        self.assertTrue(result.success)
        self.assertIn("outcome audit failed", result.message)
        self.handler.assert_called_once()

    def test_exact_order_and_no_private_data(self):
        self.assertTrue(self.send().success)
        data = self.writer.path.read_bytes()
        self.assertNotIn(b"private-marker", data)
        records = [json.loads(line) for line in data.splitlines()]
        self.assertEqual([r["action"] for r in records], [
            "confirmation_required", "confirmation_accepted", "pre_execution", "post_execution"])
        self.assertEqual(len({r["event_id"] for r in records}), 4)
        self.assertTrue(all(r["command"] == "demo" for r in records))
        self.approve.assert_called_once()
        self.handler.assert_called_once_with("private-marker")

    def during_final_write(self, change):
        append = self.writer.append

        def record(event):
            success = append(event)
            if event.action == "pre_execution" and success:
                change()
            return success

        with patch.object(self.writer, "append", side_effect=record):
            self.denied()
        self.approve.assert_called_once()

    def test_revoke_after_journal_sync(self):
        self.during_final_write(lambda: self.settings["commands"].update(text_commands_enabled=False))

    def test_revoke_one_of_multiple_permissions(self):
        self.settings["security"]["allow_external_data_sharing"] = True
        policy = Requirements(frozenset({Permission.BASIC, Permission.EXTERNAL_SHARING}), Risk.HIGH)
        self.registry.register(Command("mock", "Simulation", self.handler, permission=policy))
        append = self.writer.append

        def revoke(event):
            recorded = append(event)
            if event.action == "pre_execution":
                self.settings["security"]["allow_external_data_sharing"] = False
            return recorded

        with patch.object(self.writer, "append", side_effect=revoke):
            self.assertFalse(self.send("mock").success)
        self.approve.assert_called_once()
        self.handler.assert_not_called()

    def test_final_evaluation_error(self):
        self.during_final_write(lambda: setattr(
            self.manager, "evaluate", Mock(side_effect=RuntimeError("private-marker"))))

    def test_changed_arguments(self):
        def change(operation):
            object.__setattr__(operation, "arguments", "changed")
            return "yes"

        self.approve.side_effect = change
        self.denied()

    def test_threshold_changed_after_prompt(self):
        def change(operation):
            self.logger.setLevel("ERROR")
            return "yes"

        self.approve.side_effect = change
        self.denied()

    def test_alias_replaced(self):
        other = Mock()
        self.during_final_write(lambda: self.registry._lookup.update(
            alt=replace(self.command, handler=other)))
        other.assert_not_called()

    def test_risk_changed(self):
        self.during_final_write(lambda: object.__setattr__(self.policy, "risk", Risk.LOW))

    def test_confirmation_requirement_changed(self):
        self.during_final_write(lambda: object.__setattr__(
            self.policy, "confirmation", Confirmation.DESTRUCTIVE))

    def test_approval_cannot_be_replayed(self):
        real = self.manager.authorize
        captured = []

        def save(*args):
            captured.append(real(*args))
            return captured[0]

        with patch.object(self.manager, "authorize", side_effect=save):
            self.assertTrue(self.send().success)
        with patch.object(self.manager, "authorize", return_value=captured[0]):
            self.assertFalse(self.send().success)
            self.assertFalse(self.send("demo different").success)
        self.handler.assert_called_once()
        self.approve.assert_called_once()
