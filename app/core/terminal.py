"""Blocking, single-session text interface. No command history or input logging."""

import sys

from app.core.commands import MAX_INPUT, Registry, parse_command, route
from app.security.permissions import Operation


def read_line(prompt: str = "You: ") -> str:
    print(prompt, end="", flush=True)
    line = sys.stdin.readline(MAX_INPUT + 1)
    if not line:
        raise EOFError
    if len(line) > MAX_INPUT and not line.endswith("\n"):
        # Drain the full oversized line so its suffix cannot become a command.
        while chunk := sys.stdin.readline(MAX_INPUT + 1):
            if chunk.endswith("\n"):
                break
    return line.removesuffix("\n")


def confirm_action(operation: Operation) -> str:
    """Never take consent from a pipe or echo potentially private arguments."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return ""
    print(f"Assistant: {operation.name} - {operation.description}")
    if operation.arguments:
        print("This applies only to the arguments you just entered.")
    return read_line("Confirm this action once [yes/no]: ")


def interact(registry: Registry) -> None:
    print("Assistant is ready.\nType 'help' to view available commands.")
    while True:
        try:
            line = read_line()
        except EOFError:
            print("\nAssistant: Goodbye!")
            return
        except ValueError as error:
            raise OSError("Input unavailable.") from error
        try:
            parsed = parse_command(line)
        except ValueError:
            print(f"Assistant: Use printable text up to {MAX_INPUT} characters.")
            continue
        if parsed is None:
            continue
        result = route(parsed, registry, confirm_action)
        print(f"Assistant: {result.message}")
        if result.exit_requested:
            return
