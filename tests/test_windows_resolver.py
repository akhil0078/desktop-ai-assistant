"""Simulated filesystem and Windows directory discovery. No application launches."""
import stat
import unittest
from dataclasses import FrozenInstanceError
from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest.mock import patch

from app.automation.windows import resolver
from app.automation.windows.registry import APPLICATIONS, _index, lookup
from app.security.permissions import Confirmation, Permission


class RegistryTests(unittest.TestCase):
    def test_allowlist(self):
        self.assertEqual({app.key for app in APPLICATIONS},
                         {"notepad", "calculator", "chrome", "explorer", "paint", "settings"})
        for app in APPLICATIONS:
            self.assertIs(lookup(app.key.upper()), app)
            self.assertEqual(app.aliases, ())
            self.assertEqual(app.policy.permissions, frozenset({Permission.WINDOWS}))
            self.assertIn(app.policy.confirmation, (Confirmation.ALWAYS, Confirmation.SENSITIVE))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            _index(APPLICATIONS * 2)

    def test_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            lookup("paint").target = "different.exe"
        with self.assertRaises(TypeError):
            _index(APPLICATIONS)["extra"] = lookup("paint")


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.drive = self.enterContext(patch.object(resolver.ctypes, "WinDLL", create=True))
        self.drive.return_value.GetDriveTypeW.return_value = 3
        self.path = PureWindowsPath(r"C:\Windows\System32\calc.exe")
        self.resolved = self.enterContext(patch.object(
            PureWindowsPath, "resolve", create=True, return_value=self.path))
        self.item = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0, st_size=50,
                                    st_dev=1, st_ino=2, st_mtime_ns=3, st_ctime_ns=4)
        self.parent = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0)
        self.enterContext(patch.object(PureWindowsPath, "lstat", create=True,
                                       new=lambda part: self.item if part == self.path else self.parent))

    def test_identity(self):
        self.assertEqual(resolver._identity(self.path), (1, 2, 50, 3, 4))

    def test_relative_and_network(self):
        for path in ("calc.exe", r"\\server\share\calc.exe", r"C:calc.exe"):
            with self.assertRaises(OSError):
                resolver._identity(PureWindowsPath(path))

    def test_remote_drive(self):
        self.drive.return_value.GetDriveTypeW.return_value = 4
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_parent_reparse_point(self):
        self.parent.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_target_reparse_point(self):
        self.item.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_unverifiable_identity(self):
        self.item.st_ino = 0
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_bad_type(self):
        self.item.st_mode = stat.S_IFDIR
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_canonical_mismatch(self):
        self.resolved.return_value = self.path.with_name("other.exe")
        with self.assertRaises(OSError):
            resolver._identity(self.path)

    def test_redirected_system_directory(self):
        root = self.path.parents[1]
        with (patch.object(resolver, "supported", return_value=True),
              patch.object(resolver, "_unelevated", return_value=True),
              patch.object(resolver, "_directories", return_value=(root, root / "Other", set()))):
            self.assertIsNone(resolver.resolve(lookup("calculator")))

    def test_unavailable_token(self):
        self.drive.return_value.OpenProcessToken.return_value = 0
        self.assertFalse(resolver._unelevated())

    def test_unsupported_host(self):
        with patch.object(resolver.sys, "platform", "linux"):
            self.assertFalse(resolver.supported())
