"""rom/check_release_files.py: a release uploads patches and the manifest,
never a ROM or an image."""
import hashlib
import json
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
        """Files holding "x", and a manifest that lists the patches among them."""
        for n in names:
            with open(os.path.join(self.dir, n), "w") as f:
                f.write("x")
        if "manifest.json" in names:
            self.manifest([n for n in names if n.endswith(".patch")])

    def manifest(self, patches, size=1, sha=hashlib.sha256(b"x").hexdigest()):
        files = [{"name": p[:-len(".patch")],
                  "patch": {"name": p, "size": size, "sha256": sha}}
                 for p in patches] + [{"name": "boot.img"}]
        with open(os.path.join(self.dir, "manifest.json"), "w") as f:
            json.dump({"files": files}, f)

    def test_accepts_manifest_and_patches(self):
        self.touch("manifest.json", "system.img.patch", "logo.bin.patch")
        self.assertEqual(check_release_files.check(self.dir),
                         ["logo.bin.patch", "manifest.json", "system.img.patch"])

    def test_refuses_a_patch_the_manifest_does_not_list(self):
        self.touch("manifest.json", "system.img.patch")
        self.touch("boot.img.patch")  # left over from an earlier kit
        with self.assertRaises(SystemExit) as e:
            check_release_files.check(self.dir)
        self.assertIn("boot.img.patch", str(e.exception))

    def test_refuses_when_a_listed_patch_is_missing(self):
        self.touch("manifest.json")
        self.manifest(["system.img.patch"])
        with self.assertRaises(SystemExit) as e:
            check_release_files.check(self.dir)
        self.assertIn("system.img.patch", str(e.exception))

    def test_refuses_a_patch_whose_contents_are_not_the_manifests(self):
        self.touch("manifest.json", "system.img.patch")
        self.manifest(["system.img.patch"], sha="0" * 64)
        with self.assertRaises(SystemExit) as e:
            check_release_files.check(self.dir)
        self.assertIn("system.img.patch", str(e.exception))

    def test_refuses_a_patch_of_the_wrong_size(self):
        self.touch("manifest.json", "system.img.patch")
        self.manifest(["system.img.patch"], size=2)
        with self.assertRaises(SystemExit):
            check_release_files.check(self.dir)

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
