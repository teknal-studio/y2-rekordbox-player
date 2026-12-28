"""rom/make_kit.py: the release kit is patches against the stock files plus a
manifest, and nothing else. Synthetic inputs, never firmware."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

import helpers  # noqa: F401  (import path)
import make_kit
import package_rom
from test_y2_menu_title import compile_loader

SCATTER = """############
- partition_index: SYS0
  partition_name: PRELOADER
  file_name: preloader.bin
  is_download: true

- partition_index: SYS1
  partition_name: ANDROID
  file_name: system.img
  is_download: true
"""
STOCK_ZIP_SHA = "7c01" + "0" * 60
INFO = {"bootanimation": {"file": "system.img", "size": 256,
                          "ranges": [[4096, 256]]}}
TITLE = {"file": "system.img", "size": 80, "ranges": [[6144, 3], [1024, 77]]}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(shutil.which("zstd"), "needs zstd")
class MakeKitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stock_dir, self.rom_dir, self.out_dir = (
            os.path.join(self.tmp.name, n) for n in ("stock", "rom", "kit"))
        os.mkdir(self.stock_dir)
        os.mkdir(self.rom_dir)
        # a "vendor" image: random, so only a patch that copies from stock is small
        vendor = os.urandom(256 * 1024)
        ours = b"rockbox" * 1000
        for d in (self.stock_dir, self.rom_dir):
            self.write(d, package_rom.SCATTER, SCATTER.encode())
            self.write(d, "preloader.bin", b"preloader")
        self.write(self.stock_dir, "system.img", vendor)
        # the ROM moves the vendor data and adds a little of our own
        self.write(self.rom_dir, "system.img", ours + vendor[4096:] + vendor[:4096])

    def write(self, folder, name, data):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)

    def read(self, path):
        with open(path, "rb") as f:
            return f.read()

    def stock(self, name):
        return os.path.join(self.stock_dir, name)

    def rom(self, name):
        return os.path.join(self.rom_dir, name)

    def out(self, name):
        return os.path.join(self.out_dir, name)

    def build(self, info=INFO):
        return make_kit.build(self.stock_dir, self.rom_dir, info, "1.0.0", "v1.0.0",
                              self.out_dir, STOCK_ZIP_SHA, 1234)

    def decode(self, stock, patch):
        back = os.path.join(self.tmp.name, "back")
        subprocess.run(["zstd", "-q", "-f", "-d", f"--patch-from={stock}",
                        "--long=31", patch, "-o", back], check=True)
        return self.read(back)

    def test_patch_round_trips(self):
        p = os.path.join(self.tmp.name, "p")
        make_kit.make_patch(self.stock("system.img"), self.rom("system.img"), p)
        self.assertEqual(self.decode(self.stock("system.img"), p),
                         self.read(self.rom("system.img")))

    def test_patch_copies_from_stock_instead_of_carrying_it(self):
        p = os.path.join(self.tmp.name, "p")
        make_kit.make_patch(self.stock("system.img"), self.rom("system.img"), p)
        # 256 KiB of incompressible vendor data, moved: the patch stays tiny
        self.assertLess(os.path.getsize(p), 16 * 1024)

    def test_unchanged_file_has_no_patch(self):
        m = self.build()
        pre = next(f for f in m["files"] if f["name"] == "preloader.bin")
        self.assertNotIn("patch", pre)
        self.assertNotIn("stock_sha256", pre)
        self.assertEqual(pre["sha256"], sha256(b"preloader"))
        self.assertFalse(os.path.exists(self.out("preloader.bin.patch")))

    def test_changed_file_records_both_hashes_and_the_patch(self):
        m = self.build()
        f = next(f for f in m["files"] if f["name"] == "system.img")
        self.assertEqual(f["sha256"], sha256(self.read(self.rom("system.img"))))
        self.assertEqual(f["size"], os.path.getsize(self.rom("system.img")))
        self.assertEqual(f["stock_sha256"], sha256(self.read(self.stock("system.img"))))
        patch = self.read(self.out("system.img.patch"))
        self.assertEqual(f["patch"], {"name": "system.img.patch", "size": len(patch),
                                      "sha256": sha256(patch)})

    def test_manifest_header(self):
        m = self.build()
        self.assertEqual(m["schema"], 1)
        self.assertEqual(m["kit_version"], "1.0.0")
        self.assertEqual(m["source"], {"repo": "teknal-studio/y2-rekordbox-player",
                                       "tag": "v1.0.0"})
        self.assertEqual(m["stock"], {"url": make_kit.STOCK_URL,
                                      "sha256": STOCK_ZIP_SHA, "size": 1234})
        self.assertEqual(m["scatter"], package_rom.SCATTER)
        self.assertEqual([f["name"] for f in m["files"]],
                         [package_rom.SCATTER, "preloader.bin", "system.img"])
        self.assertEqual(m["bootanimation"], INFO["bootanimation"])
        self.assertNotIn("menu_title", m)  # older ROM

    def add_blank_title(self):
        # Physical offsets can run backwards. Preserve logical file order.
        with open(self.rom("system.img"), "r+b") as img:
            img.seek(6144)
            img.write(b" " * 3)
            img.seek(1024)
            img.write(b" " * 76 + b"\n")

    def test_title_handoff_and_blank_reinstall(self):
        self.add_blank_title()
        manifest = self.build(dict(INFO, menu_title=TITLE))
        self.assertEqual(manifest["schema"], 1)
        self.assertEqual(manifest["bootanimation"], INFO["bootanimation"])
        slot = manifest["menu_title"]
        self.assertEqual(slot, TITLE)
        cached = Path(self.rom(slot["file"]))
        original = cached.read_bytes()

        def write_slot(image, entry, data):
            self.assertEqual(len(data), entry["size"])
            for offset, length in entry["ranges"]:
                image[offset:offset + length] = data[:length]
                data = data[length:]
            self.assertFalse(data)

        def extract(name, image):
            path = Path(self.tmp.name, name)
            path.write_bytes(image[6144:6147] + image[1024:1101])
            return path

        loader = compile_loader(self.tmp.name)
        # The first é straddles the two extents. The last ends at byte 79.
        longest = ("DJé" + "x" * 73 + "é").encode()
        for logo in (None, b"L" * 256):
            for title in (b"DJ Sol", longest):
                with self.subTest(custom_logo=logo is not None, title=title):
                    flash = bytearray(cached.read_bytes())
                    reset = bytearray(cached.read_bytes())  # fresh install, no title write
                    expected = bytearray(original)
                    if logo is not None:
                        write_slot(flash, manifest["bootanimation"], logo)
                        write_slot(reset, manifest["bootanimation"], logo)
                        expected[4096:4352] = logo
                    self.assertEqual(reset, expected)
                    record = title.ljust(79) + b"\n"
                    write_slot(flash, slot, record)
                    expected[6144:6147] = record[:3]
                    expected[1024:1101] = record[3:]
                    self.assertEqual(flash, expected)  # includes logo and all neighbours
                    self.assertEqual(cached.read_bytes(), original)
                    result = subprocess.check_output([loader, extract("custom", flash),
                                                      extract("reset", reset)])
                    self.assertEqual(result, title + b"\nY2-DJ\n")

    def test_refuses_nonblank_title(self):
        with self.assertRaisesRegex(SystemExit, "menu_title"):
            self.build(dict(INFO, menu_title=TITLE))

    def test_refuses_bad_title_ranges(self):
        self.add_blank_title()
        for change in ({"file": "logo.bin"}, {"size": 79}, {"ranges": []},
                       {"ranges": [[-1, 80]]}, {"ranges": [[10**9, 80]]},
                       {"ranges": [[6144, 2], [1024, 77]]},
                       {"ranges": [[6144, 3], [1024, 77], [512, 0]]},
                       {"ranges": [[1024, 3], [1024, 77]]},
                       {"ranges": [[6144.0, 3], [1024, 77]]}):
            with self.subTest(change=change), self.assertRaisesRegex(SystemExit, "menu_title"):
                self.build(dict(INFO, menu_title=dict(TITLE, **change)))

    def test_title_must_not_share_bytes_with_logo(self):
        self.add_blank_title()
        logo = dict(INFO["bootanimation"], ranges=[[5890, 256]])
        with self.assertRaisesRegex(SystemExit, "overlap"):
            self.build({"bootanimation": logo, "menu_title": TITLE})

    def test_title_requires_known_animation_ranges(self):
        self.add_blank_title()
        for logo in (None, {"file": "system.img", "size": 256}):
            with self.subTest(logo=logo), self.assertRaisesRegex(SystemExit, "bootanimation"):
                self.build({"bootanimation": logo, "menu_title": TITLE})

    def test_manifest_on_disk_is_what_build_returns(self):
        m = self.build()
        with open(self.out("manifest.json")) as f:
            self.assertEqual(json.load(f), m)

    def test_patch_over_the_ceiling_fails(self):
        # nothing in common with stock, and incompressible: the patch is ~2 MiB
        self.write(self.rom_dir, "system.img", os.urandom(2 * 2**20))
        with mock.patch.dict(make_kit.CEILINGS, {"system.img": 2**20}):
            with self.assertRaises(SystemExit) as e:
                self.build()
        self.assertIn("system.img", str(e.exception))

    def test_ceilings(self):
        self.assertEqual(make_kit.DEFAULT_CEILING, 2**20)
        # logo.bin is 100 kB of mostly Innioasis's charging screens: the
        # default ceiling would let a patch carry it whole
        self.assertEqual(make_kit.CEILINGS, {"system.img": 48 * 2**20,
                                             "logo.bin": 32 * 1024})

    def zip_of(self, folder, prefix=""):
        path = os.path.join(self.tmp.name, "stock.zip")
        with zipfile.ZipFile(path, "w") as z:
            for n in os.listdir(folder):
                z.write(os.path.join(folder, n), prefix + n)
        return path

    def test_stock_comes_from_the_pinned_zip(self):
        z = self.zip_of(self.stock_dir, "rom/")
        with mock.patch.object(make_kit, "STOCK_SHA256", sha256(self.read(z))):
            folder = make_kit.unpack_stock(z, os.path.join(self.tmp.name, "u"))
        self.assertEqual(self.read(os.path.join(folder, "system.img")),
                         self.read(self.stock("system.img")))

    def test_refuses_a_stock_zip_that_is_not_the_pinned_one(self):
        z = self.zip_of(self.stock_dir)
        with self.assertRaises(SystemExit) as e:
            make_kit.unpack_stock(z, os.path.join(self.tmp.name, "u"))
        self.assertIn(make_kit.STOCK_SHA256, str(e.exception))

    def test_pinned_stock_is_3_2_1(self):
        self.assertEqual(
            make_kit.STOCK_SHA256,
            "7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a")

    def test_missing_stock_file_fails(self):
        os.remove(self.stock("system.img"))
        with self.assertRaises(SystemExit) as e:
            self.build()
        self.assertIn("system.img", str(e.exception))

    def test_missing_rom_file_fails(self):
        os.remove(self.rom("preloader.bin"))
        with self.assertRaises(SystemExit):
            self.build()

    def test_refuses_an_out_folder_that_already_holds_files(self):
        os.mkdir(self.out_dir)
        self.write(self.out_dir, "boot.img.patch", b"from an earlier kit")
        with self.assertRaises(SystemExit) as e:
            self.build()
        self.assertIn("empty", str(e.exception))

    def test_only_patches_and_manifest_are_written(self):
        self.build()
        self.assertEqual(sorted(os.listdir(self.out_dir)),
                         ["manifest.json", "system.img.patch"])


if __name__ == "__main__":
    unittest.main()
