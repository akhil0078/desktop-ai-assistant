"""Terminal-independent parsing, registration and local dispatch."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_INPUT = 512


@dataclass(frozen=True)
class ParsedCommand:
    name: str
    arguments: str = field(default="", repr=False)


def parse_command(text: str) -> ParsedCommand | None:
    if len(text) > MAX_INPUT or not text.replace("\t", " ").isprintable():
        raise ValueError("Invalid command input.")
    parts = text.split(maxsplit=1)
    if not parts:
        return None
    return ParsedCommand(parts[0].lower(), parts[1].rstrip() if len(parts) > 1 else "")


@dataclass(frozen=True)
class Result:
    message: str
    exit_requested: bool = False
    success: bool = True


@dataclass(frozen=True)
class Command:
    name: str
    description: str
    handler: Callable[[str], Result]
    aliases: tuple[str, ...] = ()
    permission: str = "local"
    accepts_arguments: bool = False


class Registry:
    def __init__(self):
        self._lookup: dict[str, Command] = {}

    def register(self, command: Command) -> None:
        keys = [key.lower() for key in (command.name, *command.aliases)]
        if not all(re.fullmatch("[a-z][a-z0-9_-]*", key) for key in keys):
            raise ValueError("Invalid command name or alias.")
        if len(set(keys)) != len(keys) or self._lookup.keys() & set(keys):
            raise ValueError("Duplicate command name or alias.")
        self._lookup.update(dict.fromkeys(keys, command))

    def resolve(self, name: str) -> Command | None:
        return self._lookup.get(name.lower())

    def commands(self) -> tuple[Command, ...]:
        return tuple(cmd for key, cmd in self._lookup.items() if key == cmd.name.lower())


def route(parsed: ParsedCommand, registry: Registry) -> Result:
    command = registry.resolve(parsed.name)
    if command is None or command.permission != "local":
        return Result("This command is not supported yet.", success=False)
    if parsed.arguments and not command.accepts_arguments:
        return Result("This command takes no arguments.", success=False)
    try:
        return command.handler(parsed.arguments)
    except Exception:
        # Handler errors can contain private arguments. Keep them out of diagnostics.
        return Result("Unable to complete this command.", success=False)
