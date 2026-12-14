"""Local, single-writer audit journal. No logging callbacks or automatic retries."""

import json
import os
import re
import stat
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class AuditEvent:
    action: str
    command: str
    reason: str
    event_id: str = field(default_factory=lambda: uuid4().hex, init=False)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), init=False)

    def encode(self) -> bytes:
        for value in (self.action, self.command, self.reason):
            if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,63}", value):
                raise ValueError("Invalid audit field.")
        return (json.dumps(asdict(self), sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def verify_append(path: Path, before: os.stat_result, expected: bytes) -> bool:
    """Verify the exact new interval through a separate binary reader."""
    with path.open("rb") as reader:
        current = os.fstat(reader.fileno())
        if (not os.path.samestat(before, current)
                or current.st_size != before.st_size + len(expected)):
            return False
        reader.seek(before.st_size)
        return (reader.read(len(expected) + 1) == expected
                and os.path.samestat(current, path.stat()))


class AuditWriter:
    """One application session, serialized dispatch, three rotating backups."""

    def __init__(self, directory: Path):
        self.path = directory / "security-audit.log"
        self.max_bytes = 1_048_576

    def _rotate(self) -> None:
        for index in range(3, 0, -1):
            source = self.path if index == 1 else self.path.with_suffix(f".log.{index - 1}")
            if source.exists():
                source.replace(self.path.with_suffix(f".log.{index}"))

    def append(self, event: AuditEvent) -> bool:
        try:
            expected = event.encode()
            if self.path.is_symlink():
                return False
            if self.path.exists():
                if not stat.S_ISREG(self.path.stat().st_mode):
                    return False
                if self.path.stat().st_size + len(expected) > self.max_bytes:
                    self._rotate()
            with self.path.open("a+b", buffering=0) as stream:
                before = os.fstat(stream.fileno())
                if (not stat.S_ISREG(before.st_mode)
                        or not os.path.samestat(before, self.path.stat())):
                    return False
                if before.st_size:
                    stream.seek(-1, os.SEEK_END)
                    if stream.read(1) != b"\n":
                        return False
                if stream.write(expected) != len(expected):
                    return False
                stream.flush()
                os.fsync(stream.fileno())
            return verify_append(self.path, before, expected)
        except Exception:
            # An uncertain append is never retried or reported through this writer.
            return False
