"""rom/boot_image.py on a small boot.img made here (no firmware needed)."""
import gzip
import struct
import unittest

import helpers  # noqa: F401  (import path)
import boot_image as b

PROP = "#\n# ADDITIONAL_DEFAULT_PROPERTIES\n#\nro.secure=1\nro.adb.secure=1\n"


def entry(name, body, mode=0o100644, ino=1):
    return ([ino, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name) + 1, 0],
            name, body)


def make_boot(page=2048):
    cpio = b.cpio_build([entry("init", b"\x7fELF", 0o100750, 1),
                         entry("default.prop", PROP.encode(), ino=2),
                         entry("TRAILER!!!", b"", 0, 0)])
    gz = gzip.compress(cpio, mtime=0)
    ramdisk = struct.pack("<II", b.MTK_MAGIC, len(gz)) + b"ROOTFS" + b"\0" * 498 + gz
    kernel = b"K" * 3000
    head = bytearray(page)
    b.HEADER.pack_into(head, 0, b.BOOT_MAGIC, len(kernel), 0x10008000,
                       len(ramdisk), 0x11000000, 0, 0, 0x10000100, page, 0, 0)

    def pad(x):
        return x + b"\0" * (-len(x) % page)
    return bytes(head) + pad(kernel) + pad(ramdisk)


class SetProps(unittest.TestCase):
    def test_replaces_and_appends(self):
        out = b.set_props(PROP, {"ro.secure": "0", "ro.debuggable": "1"})
        self.assertIn("ro.secure=0\n", out)
        self.assertNotIn("ro.secure=1", out)
        self.assertTrue(out.endswith("ro.debuggable=1\n"))
        self.assertTrue(out.startswith("#\n# ADDITIONAL"))


class EditDefaultProp(unittest.TestCase):
    def test_changes_only_default_prop(self):
        boot = make_boot()
        new = b.edit_default_prop(boot, {"ro.adb.secure": "0"})
        self.assertIn("ro.adb.secure=0", b.default_prop(new))
        self.assertIn("ro.secure=1", b.default_prop(new))
        page = 2048
        self.assertEqual(new[page:page + 3000], boot[page:page + 3000])  # kernel
        h = b.HEADER.unpack_from(new)
        r = new[page * 3:page * 3 + h[3]]
        self.assertEqual(struct.unpack_from("<I", r, 4)[0], h[3] - b.MTK_HEADER)
        names = [n for _f, n, _b in b.cpio_entries(gzip.decompress(r[b.MTK_HEADER:]))]
        self.assertEqual(names, ["init", "default.prop", "TRAILER!!!"])

    def test_edit_ramdisk_changes_several_files(self):
        new = b.edit_ramdisk(make_boot(), {"init": lambda x: x + b"!",
                                           "default.prop": lambda x: b"a=1\n"})
        self.assertEqual(b.ramdisk_file(new, "init"), b"\x7fELF!")
        self.assertEqual(b.default_prop(new), "a=1\n")

    def test_edit_ramdisk_missing_file(self):
        with self.assertRaises(ValueError):
            b.edit_ramdisk(make_boot(), {"init.rc": lambda x: x})

    def test_edit_ramdisk_adds_files_before_trailer(self):
        new = b.edit_ramdisk(make_boot(), {}, add={"sbin/adbd": (0o100750, b"AD")})
        self.assertEqual(b.ramdisk_file(new, "sbin/adbd"), b"AD")
        h = b.HEADER.unpack_from(new)
        r = new[2048 * 3:2048 * 3 + h[3]]
        ents = b.cpio_entries(gzip.decompress(r[b.MTK_HEADER:]))
        self.assertEqual([n for _f, n, _b in ents][-2:], ["sbin/adbd", "TRAILER!!!"])
        f = ents[-2][0]
        self.assertEqual((f[1], f[2], f[3]), (0o100750, 0, 0))
        with self.assertRaises(ValueError):
            b.edit_ramdisk(make_boot(), {}, add={"init": (0o100644, b"")})

    def test_cpio_round_trip(self):
        cpio = b.cpio_build([entry("a", b"xyz"), entry("TRAILER!!!", b"", 0, 0)])
        self.assertEqual(b.cpio_build(b.cpio_entries(cpio)), cpio)
        self.assertEqual(len(cpio) % 512, 0)

    def test_rejects_other_images(self):
        with self.assertRaises(ValueError):
            b.edit_default_prop(b"\0" * 4096, {})


if __name__ == "__main__":
    unittest.main()
