"""Trusted metadata and sanitized responses for the open command."""
from app.core.commands import Command, Result
from .models import Outcome
from .registry import LOW


def _deny_direct(_: str) -> Result:
    return Result("Command not authorized.", success=False)


OPEN = Command("open", "Request an app (notepad, calculator, paint, explorer, chrome). "
               "Availability checked on request. Settings unavailable.",
               _deny_direct, permission=LOW, accepts_arguments=True)


def response(outcome: Outcome, display: str) -> Result:
    if outcome is Outcome.ACCEPTED:
        return Result(f"Launch request accepted for {display}.")
    if outcome is Outcome.FAILED:
        return Result("Unable to launch the application.", success=False)
    return Result("Launch outcome uncertain. Check the application before retrying.", success=False)
