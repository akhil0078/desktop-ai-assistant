"""Immutable launch metadata. Paths are private."""
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from app.security.permissions import Requirements


class Location(Enum):
    SYSTEM = auto()
    WINDOWS = auto()
    MACHINE_CHROME = auto()
    SETTINGS_ACTIVATION = auto()


@dataclass(frozen=True, slots=True)
class Application:
    key: str
    display: str
    location: Location
    target: str
    policy: Requirements
    notice: str = ""
    aliases: tuple[str, ...] = ()

    @property
    def preview(self) -> str:
        return f"Open {self.display}? {self.notice}".rstrip()


@dataclass(frozen=True, slots=True, repr=False)
class LaunchPlan:
    key: str
    executable: Path
    identity: tuple[int, ...]
    windows: Path
    system: Path


class Outcome(Enum):
    ACCEPTED = auto()
    FAILED = auto()
    UNCERTAIN = auto()
