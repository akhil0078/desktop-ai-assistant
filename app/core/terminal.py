"""Blocking, single-session text interface. No command history or input logging."""

import secrets
import sys

from app.core.commands import MAX_INPUT, Registry, parse_command, route
from app.security.permissions import Operation


def _bounded_line(stream) -> str:
    """Retain the terminator so confirmation can reject partial input at EOF."""
    line = stream.readline(MAX_INPUT + 1)
    if not line:
        raise EOFError
    if len(line) > MAX_INPUT and not line.endswith("\n"):
        # Drain the full oversized line so its suffix cannot become a command.
        while chunk := stream.readline(MAX_INPUT + 1):
            if chunk.endswith("\n"):
                break
    return line


def read_line(prompt: str = "You: ") -> str:
    print(prompt, end="", flush=True)
    return _bounded_line(sys.stdin).removesuffix("\n")


def confirm_action(operation: Operation) -> str:
    """Translate one fresh, operation-local challenge into the manager's consent signal."""
    source, output = sys.stdin, sys.stdout
    if source.isatty() is not True or output.isatty() is not True:
        return ""

    # Called only after confirmation_required persists. Input can already
    # be queued in Python or the terminal, so never rely on draining it.
    code = secrets.token_hex(6)
    if type(code) is not str or len(code) != 12 or any(c not in "0123456789abcdef" for c in code):
        return ""
    preview = f"Assistant: {operation.name} - {operation.description}\n"
    if operation.arguments:
        preview += "This applies only to the arguments you just entered.\n"
    prompt = preview + f"Type {code} to approve once, or press Enter to cancel: "
    if output.write(prompt) != len(prompt):
        return ""
    output.flush()
    answer = _bounded_line(source)
    if (source is not sys.stdin or output is not sys.stdout
            or source.isatty() is not True or output.isatty() is not True):
        return ""
    return "yes" if type(answer) is str and answer == code + "\n" else ""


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
