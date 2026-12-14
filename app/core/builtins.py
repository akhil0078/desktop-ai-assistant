"""The entire set of commands available to the text session."""

from datetime import datetime

from app.core.commands import Command, Registry, Result
from app.core.config import load_settings
from app.security.permissions import BASIC, PermissionManager


def build_registry(name: str, version: str, manager: PermissionManager | None = None) -> Registry:
    registry = Registry(manager if manager is not None else PermissionManager(load_settings()))

    def show_help(_: str) -> Result:
        lines = [
            f"{', '.join((cmd.name, *cmd.aliases))} - {cmd.description}"
            for cmd in registry.commands()
        ]
        return Result("\n".join(lines))

    registry.register(Command("hello", "Greet the user.",
                              lambda _: Result("Hello! How can I assist you?"), ("hi",), BASIC))
    registry.register(Command("help", "List available commands.", show_help, permission=BASIC))
    registry.register(Command("time", "Show local time.",
                              lambda _: Result(datetime.now().strftime("%H:%M:%S")), permission=BASIC))
    registry.register(Command("date", "Show the local date.",
                              lambda _: Result(datetime.now().date().isoformat()), permission=BASIC))
    registry.register(Command("version", "Show application version.",
                              lambda _: Result(f"{name} {version}"), permission=BASIC))
    registry.register(Command("status", "Show active capabilities.", lambda _: Result(
        "Ready. Text commands and direct routing active. "
        "AI, voice and automation inactive."
    ), permission=BASIC))
    registry.register(Command("exit", "End this session.",
                              lambda _: Result("Goodbye!", exit_requested=True), ("quit",), BASIC))
    return registry
