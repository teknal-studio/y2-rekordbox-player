"""rom/build_rom.py: the parts that don't need debugfs or the Android tools."""
import json
import os
import tempfile
import unittest
from unittest import mock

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

    def test_put_with_other_mode_group_and_label(self):
        self.edit.put("/bin/vold", "/w/vold", replace=True, mode=0o100755, gid=2000,
                      label=b"u:object_r:vold_exec:s0\0")
        cmds = self.edit.script().splitlines()
        self.assertEqual(cmds[:5], [
            "rm /bin/vold",
            "write /w/vold /bin/vold",
            "sif /bin/vold mode 0100755",
            "sif /bin/vold uid 0",
            "sif /bin/vold gid 2000",
        ])
        label = cmds[5].split()[2]
        self.assertNotEqual(label, self.edit.label)
        with open(label, "rb") as f:
            self.assertEqual(f.read(), b"u:object_r:vold_exec:s0\0")

    def test_mkdir_is_a_755_dir(self):
        self.edit.mkdir("/lib/rockbox")
        self.assertIn("sif /lib/rockbox mode 040755", self.edit.cmds)


if __name__ == "__main__":
    unittest.main()


class VoldPatch(unittest.TestCase):
    """The ROM swaps vold's LUNs so the card is the first USB drive."""

    def test_patches_both_volds_with_their_stock_attributes(self):
        # stock 3.2.1's init.rc runs /system/xbin/vold; /system/bin/vold is
        # the same binary, which the SPYCE base ran
        self.assertEqual(build_rom.VOLDS, {
            "/xbin/vold": {"mode": 0o100755, "gid": 2000,
                           "label": b"u:object_r:system_file:s0\0"},
            "/bin/vold": {"mode": 0o100755, "gid": 2000,
                          "label": b"u:object_r:vold_exec:s0\0"},
        })

    def test_patched_hash_is_not_the_stock_one(self):
        import patch_vold
        self.assertEqual(len(build_rom.VOLD_PATCHED_SHA256), 64)
        self.assertNotEqual(build_rom.VOLD_PATCHED_SHA256, patch_vold.ORIG_SHA256)


class AddResources(unittest.TestCase):
    """Our theme files go into Rockbox's resource archive, libmisc.so."""

    def setUp(self):
        import zipfile
        self.zipfile = zipfile
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "libmisc.so")
        with zipfile.ZipFile(self.src, "w") as z:
            z.writestr("sdcard/.rockbox/wps/cabbiev2.wps", b"stock")
            z.writestr("sdcard/.rockbox/themes/", b"")
            z.writestr("sdcard/.rockbox/themes/old.cfg", b"old")
        self.tree = os.path.join(self.tmp, "tree")
        os.makedirs(os.path.join(self.tree, ".rockbox", "themes"))
        with open(os.path.join(self.tree, ".rockbox", "themes", "old.cfg"), "wb") as f:
            f.write(b"new")
        with open(os.path.join(self.tree, ".rockbox", "themes", "mine.cfg"), "wb") as f:
            f.write(b"mine")
        self.wps = os.path.join(self.tmp, "my.wps")
        with open(self.wps, "wb") as f:
            f.write(b"theme")

    def test_adds_and_replaces_under_sdcard(self):
        dst = os.path.join(self.tmp, "out.so")
        build_rom.add_resources(self.src, dst, self.tree,
                                {".rockbox/wps/Mine.wps": self.wps})
        with self.zipfile.ZipFile(dst) as z:
            names = z.namelist()
            self.assertEqual(z.read("sdcard/.rockbox/wps/cabbiev2.wps"), b"stock")
            self.assertEqual(z.read("sdcard/.rockbox/themes/old.cfg"), b"new")
            self.assertEqual(z.read("sdcard/.rockbox/themes/mine.cfg"), b"mine")
            self.assertEqual(z.read("sdcard/.rockbox/wps/Mine.wps"), b"theme")
        self.assertEqual(len(names), len(set(names)))

    def test_skips_appledouble_and_ds_store(self):
        for junk in ("._mine.cfg", ".DS_Store"):
            with open(os.path.join(self.tree, ".rockbox", "themes", junk), "wb") as f:
                f.write(b"x")
        dst = os.path.join(self.tmp, "out.so")
        build_rom.add_resources(self.src, dst, self.tree, {})
        with self.zipfile.ZipFile(dst) as z:
            self.assertFalse([n for n in z.namelist()
                              if "/._" in n or n.endswith(".DS_Store")])


class FirstBootDefaults(unittest.TestCase):
    """themes/rockbox/.rockbox/defaults.cfg, the firmware's first-boot settings."""

    def setUp(self):
        path = os.path.join(os.path.dirname(build_rom.__file__), "..", "themes",
                            "rockbox", ".rockbox", "defaults.cfg")
        with open(path) as f:
            self.cfg = dict(l.split(": ", 1) for l in f.read().splitlines()
                            if l and not l.startswith("#"))

    def test_defaults_point_at_generated_playlists(self):
        # the Y2's own sync writes here (Y2PlaylistSync.LIVE); the card is left alone
        self.assertEqual(self.cfg["playlist catalog directory"],
                         "/sdcard/Rekordbox Playlists")
        self.assertEqual(self.cfg["sort playlists"], "oldest")

    def test_database_scans_only_the_card(self):
        # stock Rockbox on Android scans /sdcard, the Y2's internal storage
        self.assertEqual(self.cfg["database scan paths"], "/storage/sdcard1")
        self.assertNotIn("database path", self.cfg)  # stays internal, card untouched


EXTENTS = """\
debugfs 1.46.5 (30-Dec-2021)
Level Entries       Logical        Physical Length Flags
 0/ 1   1/  1     0 -   160   9000              161
 1/ 1   1/  2     0 -    99  12000 -  12099    100
 1/ 1   2/  2   100 -   160  20000 -  20060     61
"""
# as debugfs printed it for a 63-block file in a built system.img
EXTENTS_FLAT = """\
debugfs 1.46.5 (30-Dec-2021)
Level Entries       Logical        Physical Length Flags
 0/ 0   1/  2     0 -     0  32767 -  32767      1
 0/ 0   2/  2     1 -    62  63650 -  63711     62
"""
EXTENTS_HOLE = """\
Level Entries       Logical        Physical Length Flags
 0/ 0   1/  2     0 -     9  32767 -  32776     10
 0/ 0   2/  2    20 -    29  63650 -  63659     10
"""


class Extents(unittest.TestCase):
    def test_leaf_rows_in_file_order_as_bytes(self):
        self.assertEqual(build_rom.parse_extents(EXTENTS, 4096),
                         [(12000 * 4096, 100 * 4096), (20000 * 4096, 61 * 4096)])

    def test_single_block_extent(self):
        self.assertEqual(build_rom.parse_extents(EXTENTS_FLAT, 4096),
                         [(32767 * 4096, 4096), (63650 * 4096, 62 * 4096)])

    def test_rejects_a_file_with_a_hole(self):
        with self.assertRaises(SystemExit) as e:
            build_rom.parse_extents(EXTENTS_HOLE, 4096)
        self.assertIn("hole", str(e.exception))

    def test_a_row_whose_length_disagrees_is_not_called_a_hole(self):
        bad = " 0/ 0   1/  1     0 -     9  32767 -  32776     12 \n"
        with self.assertRaises(SystemExit) as e:
            build_rom.parse_extents(bad, 4096)
        self.assertNotIn("hole", str(e.exception))
        self.assertIn("12", str(e.exception))

    def test_rejects_output_with_no_extents(self):
        with self.assertRaises(SystemExit):
            build_rom.parse_extents("debugfs 1.46.5 (30-Dec-2021)\n", 4096)

    def test_clips_the_last_range_to_the_file_size(self):
        r = build_rom.clip_ranges([(4096, 8192), (40960, 4096)], 8192 + 10)
        self.assertEqual(r, [(4096, 8192), (40960, 10)])

    def test_rejects_ranges_shorter_than_the_file(self):
        with self.assertRaises(SystemExit):
            build_rom.clip_ranges([(4096, 4096)], 5000)

    def test_reads_ranges_in_order(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"aaaaBBBBccccDDDD")
            f.flush()
            self.assertEqual(build_rom.read_ranges(f.name, [(12, 4), (4, 2)]), b"DDDDBB")

    def test_block_size_from_the_superblock(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"\0" * (1024 + 24) + (2).to_bytes(4, "little") + b"\0" * 100)
            f.flush()
            self.assertEqual(build_rom.block_size(f.name), 4096)


class MenuTitleSlot(unittest.TestCase):
    def info(self, data, inode_size=80):
        # A single 4096-byte extent starting at block 2.
        stat = f"User: 0   Group: 0   Size: {inode_size}\n"
        extent = " 0/ 0   1/  1     0 -     0  2 -  2   1\n"
        with tempfile.NamedTemporaryFile() as img:
            img.seek(1024 + 24)
            img.write((2).to_bytes(4, "little"))
            img.seek(8192)
            img.write(data.ljust(4096, b"x"))
            img.flush()
            with mock.patch.object(build_rom, "run", side_effect=[stat, extent]):
                return build_rom.slot_info(img.name, "/etc/y2-menu-title.txt",
                                           build_rom.BLANK_MENU_TITLE)

    def test_only_the_blank_record_is_writable(self):
        self.assertEqual(self.info(b" " * 79 + b"\n"),
                         {"file": "system.img", "size": 80, "ranges": [[8192, 80]]})

    def test_refuses_mislocated_or_wrong_size_file(self):
        with self.assertRaises(SystemExit):
            self.info(b"X" * 79 + b"\n")
        with self.assertRaises(SystemExit):
            self.info(b" " * 79 + b"\n", inode_size=81)


class InfoFile(unittest.TestCase):
    """The .info.json beside a ROM zip describes that zip, or isn't there."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = os.path.join(tmp.name, "rom_y2.zip")

    def test_writes_the_info(self):
        build_rom.write_info(self.out, {"bootanimation": {"size": 1}})
        with open(self.out + ".info.json") as f:
            self.assertEqual(json.load(f), {"bootanimation": {"size": 1}})

    def test_no_info_removes_a_stale_file(self):
        build_rom.write_info(self.out, {"bootanimation": {"size": 1}})
        build_rom.write_info(self.out, None)
        self.assertFalse(os.path.exists(self.out + ".info.json"))

    def test_no_info_and_no_file_is_fine(self):
        build_rom.write_info(self.out, None)


class CheckSplash(unittest.TestCase):
    """The app replaces the boot animation in place, so its size is fixed."""

    def _folder(self, size):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(tmp.name, "bootanimation.zip"), "wb") as f:
            f.write(b"\0" * size)
        return tmp.name

    def test_slot_size_is_the_stock_files(self):
        self.assertEqual(build_rom.BOOTANIMATION_SIZE, 658280)

    def test_accepts_the_exact_size(self):
        build_rom.check_splash(self._folder(658280))

    def test_rejects_a_smaller_animation(self):
        with self.assertRaises(SystemExit) as e:
            build_rom.check_splash(self._folder(658279))
        self.assertIn("658280", str(e.exception))

    def test_rejects_a_bigger_animation(self):
        with self.assertRaises(SystemExit):
            build_rom.check_splash(self._folder(658281))
