"""The entire set of commands available to the text session."""

from datetime import datetime

from app.core.commands import Command, Registry, Result


def build_registry(name: str, version: str) -> Registry:
    registry = Registry()

    def show_help(_: str) -> Result:
        lines = [
            f"{', '.join((cmd.name, *cmd.aliases))} - {cmd.description}"
            for cmd in registry.commands()
        ]
        return Result("\n".join(lines))

    registry.register(Command("hello", "Greet the user.",
                              lambda _: Result("Hello! How can I assist you?"), ("hi",)))
    registry.register(Command("help", "List available commands.", show_help))
    registry.register(Command("time", "Show local time.",
                              lambda _: Result(datetime.now().strftime("%H:%M:%S"))))
    registry.register(Command("date", "Show the local date.",
                              lambda _: Result(datetime.now().date().isoformat())))
    registry.register(Command("version", "Show application version.",
                              lambda _: Result(f"{name} {version}")))
    registry.register(Command("status", "Show active capabilities.", lambda _: Result(
        "Ready. Text commands and direct routing active. "
        "AI, voice and automation inactive."
    )))
    registry.register(Command("exit", "End this session.",
                              lambda _: Result("Goodbye!", exit_requested=True), ("quit",)))
    return registry
