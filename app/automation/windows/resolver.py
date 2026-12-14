"""Resolve fixed targets on 64-bit Windows 11."""
import ctypes
import stat
import sys
from ctypes import wintypes
from pathlib import Path

from .models import Application, LaunchPlan, Location
from .registry import lookup


def supported() -> bool:
    return (sys.platform == "win32" and sys.maxsize > 2**32
            and sys.getwindowsversion().build >= 22000
            and sys.getwindowsversion().product_type == 1)


def _unelevated() -> bool:
    kernel = ctypes.WinDLL("kernel32.dll")
    security = ctypes.WinDLL("advapi32.dll")
    token = wintypes.HANDLE()
    if not security.OpenProcessToken(wintypes.HANDLE(-1), 0x0008, ctypes.byref(token)):
        return False
    try:
        elevated = wintypes.DWORD()
        size = wintypes.DWORD()
        # TokenElevation (20), queried with TOKEN_QUERY only.
        ok = security.GetTokenInformation(token, 20, ctypes.byref(elevated),
                                          ctypes.sizeof(elevated), ctypes.byref(size))
        return bool(ok and size.value == ctypes.sizeof(elevated) and elevated.value == 0)
    finally:
        kernel.CloseHandle(token)


def _directories(chrome: bool):
    kernel = ctypes.WinDLL("kernel32.dll")
    buffer = ctypes.create_unicode_buffer(260)

    def directory(getter):
        if not 0 < getter(buffer, len(buffer)) < len(buffer):
            raise OSError
        return Path(buffer.value)

    windows = directory(kernel.GetSystemWindowsDirectoryW)
    system = directory(kernel.GetSystemDirectoryW)
    roots = set()
    if chrome:
        shell = ctypes.WinDLL("shell32.dll")
        for folder in (0x26, 0x2A):  # Program Files and Program Files (x86)
            if shell.SHGetFolderPathW(None, folder, None, 1, buffer) != 0:
                raise OSError
            roots.add(Path(buffer.value))
    return windows, system, roots


def _identity(path: Path) -> tuple[int, ...]:
    if (not path.is_absolute() or len(path.drive) != 2
            or ctypes.WinDLL("kernel32.dll").GetDriveTypeW(path.anchor) != 3):
        raise OSError
    for part in (*reversed(path.parents), path):
        item = part.lstat()
        if item.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError
        if part != path and not stat.S_ISDIR(item.st_mode):
            raise OSError
    if (not stat.S_ISREG(item.st_mode) or not item.st_ino or not item.st_size
            or path.suffix.lower() != ".exe" or path.resolve(strict=True) != path):
        raise OSError
    return item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns


def resolve(app: Application) -> LaunchPlan | None:
    if (lookup(app.key) is not app or app.location is Location.SETTINGS_ACTIVATION
            or not supported() or not _unelevated()):
        return None
    windows, system, roots = _directories(app.location is Location.MACHINE_CHROME)
    if system != windows / "System32":
        return None
    if app.location is Location.MACHINE_CHROME:
        paths = [root / "Google" / "Chrome" / "Application" / app.target for root in roots]
    elif app.location in (Location.WINDOWS, Location.SYSTEM):
        paths = [(windows if app.location is Location.WINDOWS else system) / app.target]
    else:
        return None
    matches = []
    for path in paths:
        try:
            identity = _identity(path)
        except FileNotFoundError:
            continue
        matches.append(LaunchPlan(app.key, path, identity, windows, system))
    return matches[0] if len(matches) == 1 else None
