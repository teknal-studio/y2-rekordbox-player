"""Exercise the stock resource layout without distributing firmware."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile

import helpers  # noqa: F401  (import path)
import patch_airplane as pa


def digest(data):
    return hashlib.sha256(data).hexdigest()


class AirplaneDefault(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "original.apk"
        self.dst = Path(tmp.name) / "patched.apk"
        table = bytearray(b"x" * 9984)
        table[0x1830:0x1838] = bytes.fromhex("08000012 ffffffff")
        self.original = bytes(table)
        self.expected = self.original[:0x1834] + bytes(4) + self.original[0x1838:]
        hashes = mock.patch.multiple(pa, ORIG_SHA256=digest(self.original),
                                     PATCHED_SHA256=digest(self.expected))
        hashes.start()
        self.addCleanup(hashes.stop)

    def test_changes_only_airplane_default(self):
        self.assertEqual(pa.patch_checked(self.original), self.expected)

    def test_rejects_unknown_table(self):
        changed = b"!" + self.original[1:]
        for table in (changed, self.expected, self.original[:-1]):
            with self.subTest(size=len(table)), self.assertRaises(ValueError):
                pa.patch_checked(table)

    def test_requires_typed_true_even_with_recognized_hash(self):
        wrong_type = self.original[:0x1833] + b"\x10" + self.original[0x1834:]
        for table in (wrong_type, self.expected):
            with mock.patch.object(pa, "ORIG_SHA256", digest(table)):
                with self.assertRaises(ValueError):
                    pa.patch_checked(table)

    def test_rejects_wrong_output_digest(self):
        with mock.patch.object(pa, "PATCHED_SHA256", digest(self.original)):
            with self.assertRaises(ValueError):
                pa.patch_checked(self.original)

    def test_apk_round_trip(self):
        with zipfile.ZipFile(self.src, "w") as z:
            z.writestr("classes.dex", b"code", zipfile.ZIP_DEFLATED)
            z.writestr("resources.arsc", self.original)
            z.writestr("res/xml/bookmarks.xml", b"bookmarks")
        before = self.src.read_bytes()
        pa.patch_apk(self.src, self.dst)
        self.assertEqual(self.src.read_bytes(), before)
        pa.verify_apk(self.dst)
        with zipfile.ZipFile(self.dst) as z:
            self.assertEqual(z.namelist(), ["classes.dex", "resources.arsc",
                                            "res/xml/bookmarks.xml"])
            self.assertEqual(z.read("resources.arsc"), self.expected)
            self.assertEqual(z.getinfo("resources.arsc").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.getinfo("classes.dex").compress_type, zipfile.ZIP_DEFLATED)
            self.assertEqual(z.read("classes.dex"), b"code")
            self.assertEqual(z.read("res/xml/bookmarks.xml"), b"bookmarks")

    def test_rejects_invalid_apks(self):
        for operation, table in [(lambda: pa.patch_apk(self.src, self.dst), self.original),
                                 (lambda: pa.verify_apk(self.src), self.expected)]:
            for problem in ("missing", "duplicate", "compressed", "corrupt", "changed"):
                with self.subTest(problem=problem):
                    with zipfile.ZipFile(self.src, "w") as z:
                        if problem == "duplicate":
                            z.writestr("resources.arsc", table)
                            with self.assertWarns(UserWarning):
                                z.writestr("resources.arsc", table)
                        elif problem == "compressed":
                            z.writestr("resources.arsc", table, zipfile.ZIP_DEFLATED)
                        elif problem == "changed":
                            z.writestr("resources.arsc", table[:-1] + b"!")
                    if problem == "corrupt":
                        self.src.write_bytes(b"broken")
                    with self.assertRaises((ValueError, zipfile.BadZipFile)):
                        operation()
