"""Application-owned handlers with one lifetime per run."""

import logging
import os
import stat
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.security.audit import AuditEvent, AuditWriter, verify_append


class _AuditRecord(logging.LogRecord):
    """Diagnostic mirror only. Never grant execution from this record alone."""

    recorded = False


class _Console(logging.StreamHandler):
    def handleError(self, record):
        # Avoid logging's stderr traceback for a failed diagnostic mirror.
        if not isinstance(record, _AuditRecord):
            super().handleError(record)


class _AuditFile(RotatingFileHandler):
    def emit(self, record):
        if not isinstance(record, _AuditRecord):
            return super().emit(record)

        # Handler.handle holds the rotation lock. Standard emit can swallow
        # errors, so acknowledge only our own complete, synchronized write.
        if self.stream is None or self.stream.closed:
            return
        if self.shouldRollover(record):
            self.doRollover()
        stream = self.stream
        descriptor = stream.fileno()
        target = os.fstat(descriptor)
        if not stat.S_ISREG(target.st_mode) or not os.path.samestat(target, os.stat(self.baseFilename)):
            return
        line = self.format(record) + self.terminator
        if record.getMessage() not in line or stream.write(line) != len(line):
            return
        stream.flush()
        os.fsync(descriptor)
        expected = line.replace("\n", os.linesep).encode("utf-8")
        record.recorded = verify_append(Path(self.baseFilename), target, expected)


def record_audit(logger: logging.Logger | None, event: AuditEvent) -> bool:
    """Preserve the Step 12.1 mirror restriction and require a separate journal."""
    try:
        if (logger is None or logger.getEffectiveLevel() > logging.WARNING
                or not logger.isEnabledFor(logging.WARNING)):
            return False
        if sum(type(h) is _AuditFile for h in logger.handlers) != 1:
            return False
        writer = getattr(logger, "audit_writer", None)
        if type(writer) is not AuditWriter:
            return False
        message = f"security event={event.action} command={event.command} reason={event.reason}"
        record = _AuditRecord(logger.name, logging.WARNING, "", 0, message, (), None)
        logger.handle(record)
        if record.recorded is not True or record.getMessage() != message:
            return False
        return writer.append(event) is True
    except Exception:
        # Never report an audit error through the same failed destination.
        return False


@contextmanager
def application_logger(directory: Path, level: str):
    directory.mkdir(parents=True, exist_ok=True)
    logger = logging.Logger("desktop_assistant", level)
    logger.audit_writer = AuditWriter(directory)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    try:
        logger.addHandler(_Console())
        logger.addHandler(_AuditFile(
            directory / "assistant.log", maxBytes=1_048_576, backupCount=3, encoding="utf-8"
        ))
        for handler in logger.handlers:
            handler.setFormatter(formatter)
        yield logger
    finally:
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()
