"""Only reviewed definitions can become launch targets."""
from types import MappingProxyType

from app.security.permissions import Confirmation, Permission, Requirements, Risk
from .models import Application, Location

WINDOWS = frozenset({Permission.WINDOWS})
LOW = Requirements(WINDOWS, Risk.LOW, Confirmation.ALWAYS)
SENSITIVE = Requirements(WINDOWS, Risk.MEDIUM, Confirmation.SENSITIVE)

APPLICATIONS = (
    Application("notepad", "Notepad", Location.SYSTEM, "notepad.exe", LOW,
                "Previous tabs may be restored."),
    Application("calculator", "Calculator", Location.SYSTEM, "calc.exe", LOW),
    Application("paint", "Paint", Location.SYSTEM, "mspaint.exe", LOW),
    Application("explorer", "File Explorer", Location.WINDOWS, "explorer.exe", SENSITIVE,
                "Recent files may be visible."),
    Application("chrome", "Google Chrome", Location.MACHINE_CHROME, "chrome.exe", SENSITIVE,
                "Chrome may restore tabs, use your profile and connect to the network."),
    Application("settings", "Windows Settings", Location.SETTINGS_ACTIVATION, "ms-settings:", SENSITIVE),
)


def _index(applications):
    index = {}
    for app in applications:
        for key in (app.key, *app.aliases):
            if not key.isascii() or not key.isalpha() or key != key.lower() or key in index:
                raise ValueError("Invalid or duplicate application identifier.")
            index[key] = app
    return MappingProxyType(index)


_INDEX = _index(APPLICATIONS)


def lookup(argument: str) -> Application | None:
    if type(argument) is str and argument.isascii():
        return _INDEX.get(argument.lower())
    return None
