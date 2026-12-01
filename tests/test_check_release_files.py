"""rom/check_release_files.py: a release uploads patches and the manifest,
never a ROM or an image."""
import os
import tempfile
import unittest

import helpers  # noqa: F401  (import path)
import check_release_files


class CheckReleaseFilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def touch(self, *names):
        for n in names:
            with open(os.path.join(self.dir, n), "w") as f:
                f.write("x")

    def test_accepts_manifest_and_patches(self):
        self.touch("manifest.json", "system.img.patch", "logo.bin.patch")
        self.assertEqual(check_release_files.check(self.dir),
                         ["logo.bin.patch", "manifest.json", "system.img.patch"])

    def test_refuses_a_rom_zip(self):
        self.touch("manifest.json", "rom_y2.zip")
        with self.assertRaises(SystemExit) as e:
            check_release_files.check(self.dir)
        self.assertIn("rom_y2.zip", str(e.exception))

    def test_refuses_an_image(self):
        self.touch("manifest.json", "system.img")
        with self.assertRaises(SystemExit):
            check_release_files.check(self.dir)

    def test_refuses_a_folder(self):
        self.touch("manifest.json")
        os.mkdir(os.path.join(self.dir, "rom.patch"))
        with self.assertRaises(SystemExit):
            check_release_files.check(self.dir)

    def test_refuses_a_folder_without_a_manifest(self):
        self.touch("system.img.patch")
        with self.assertRaises(SystemExit) as e:
            check_release_files.check(self.dir)
        self.assertIn("manifest.json", str(e.exception))


if __name__ == "__main__":
    unittest.main()
