"""rom/build_rom.py: the parts that don't need debugfs or the Android tools."""
import os
import tempfile
import unittest

import helpers  # noqa: F401  (import path)
import build_rom

LS = """\
 /12/040755/0/0/./
 /2/040755/0/0/../
 /1638/100644/0/0/MyLauncher.apk/61818470/
 /1700/040755/0/0/sub/
 /1701/100644/0/0/notes.txt/12/
"""


class ParseLs(unittest.TestCase):
    def test_entries_without_dot_dirs(self):
        self.assertEqual(build_rom.parse_ls(LS), [
            ("MyLauncher.apk", 0o100644, False),
            ("sub", 0o040755, True),
            ("notes.txt", 0o100644, False),
        ])

    def test_ignores_noise(self):
        self.assertEqual(build_rom.parse_ls("debugfs 1.46.5 (30-Dec-2021)\n\n"), [])


class ImageEditScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.edit = build_rom.ImageEdit(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_label_file_matches_stock(self):
        with open(self.edit.label, "rb") as f:
            self.assertEqual(f.read(), b"u:object_r:system_file:s0\0")

    def test_put_sets_owner_mode_and_label(self):
        self.edit.put("/lib/x.so", "/w/x.so")
        self.assertEqual(self.edit.script().splitlines(), [
            "write /w/x.so /lib/x.so",
            "sif /lib/x.so mode 0100644",
            "sif /lib/x.so uid 0",
            "sif /lib/x.so gid 0",
            f"ea_set -f {self.edit.label} /lib/x.so security.selinux",
        ])

    def test_replace_removes_first(self):
        self.edit.put("/app/A.apk", "/w/A.apk", replace=True)
        self.assertEqual(self.edit.cmds[:2], ["rm /app/A.apk", "write /w/A.apk /app/A.apk"])

    def test_mkdir_is_a_755_dir(self):
        self.edit.mkdir("/lib/rockbox")
        self.assertIn("sif /lib/rockbox mode 040755", self.edit.cmds)


if __name__ == "__main__":
    unittest.main()
