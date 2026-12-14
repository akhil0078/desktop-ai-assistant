"""Blocking, single-session text interface. No command history or logging."""

import sys

from app.core.commands import MAX_INPUT, Registry, parse_command, route


def read_line() -> str:
    print("You: ", end="", flush=True)
    line = sys.stdin.readline(MAX_INPUT + 1)
    if not line:
        raise EOFError
    if len(line) > MAX_INPUT and not line.endswith("\n"):
        # Drain the full oversized line so its suffix cannot become a command.
        while chunk := sys.stdin.readline(MAX_INPUT + 1):
            if chunk.endswith("\n"):
                break
    return line.removesuffix("\n")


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
        result = route(parsed, registry)
        print(f"Assistant: {result.message}")
        if result.exit_requested:
            return
