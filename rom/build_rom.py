#!/usr/bin/env python3
"""Build the TEKNAL Y2 ROM from Innioasis's stock Y2 firmware.

usage: build_rom.py --base DIR --rockbox APK --key PK8 --cert PEM --out ZIP
                    [--overlay DIR] [--work DIR]

Runs inside the y2-rockbox-build container, which has debugfs, e2fsck,
zipalign, apksigner and openssl. ./build.sh calls it.

What it changes in the stock system image:

1. Sets the airplane mode default to off in SettingsProvider, then
   re-signs every app signed with the firmware's platform key with ours.
   Rockbox runs as Android's system user, and Android only allows that for an
   app signed with the same key as the firmware. Innioasis's key is private,
   so the firmware's platform apps move to our key instead. Apps signed with
   Innioasis's other keys are left as they are.
2. Adds Rockbox as a built-in app: the APK in /system/priv-app, librockbox.so
   in /system/lib, and its codecs and libmisc.so in /system/lib/rockbox (the
   fork looks there when it has no app library folder; see apps/codecs.c).
3. Removes the stock launcher, so Rockbox is the only home screen.
4. Copies the overlay (rom/overlay/system) over /system: key layouts so far.
   Patches vold so a USB host sees the microSD as its first drive (LUN 0)
   and internal storage second (rom/patch_vold.py), for players that read
   only the first drive.
5. With --adb, a test build with root ADB on, which stock has off. Not for
   release. boot.img's default.prop turns ADB on at boot, and init.rc turns
   on the USB debugging setting once Android is up, since the stock framework
   otherwise switches ADB back off. Stock's ramdisk has no adbd at all, so it
   is copied from another Y2 boot.img (--adb-from: Innioasis's Dev base).

The scatter flashes userdata too, so a flashed device starts with no record
of the old signatures. Flashing only system.img over an existing install
would leave Android refusing the re-signed apps.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import boot_image
import package_rom
import patch_airplane
import patch_vold

BUILD_TOOLS = "/opt/sdk/build-tools/28.0.3"
LABEL = b"u:object_r:system_file:s0\0"   # every file in the stock image has it
APP_DIRS = ("/app", "/priv-app", "/framework")
STOCK_LAUNCHER = "/priv-app/MyLauncher.apk"
SETTINGS_PROVIDER = "/priv-app/SettingsProvider.apk"
ROCKBOX_APK = "/priv-app/org.rockbox.apk"
ROCKBOX_LIB = "/lib/librockbox.so"
ROCKBOX_LIBDIR = "/lib/rockbox"
BOOTANIMATION = "/media/bootanimation.zip"
# The desktop app swaps in a user's boot animation by writing over this file
# in place, so every build's file is the same size: the stock one's.
BOOTANIMATION_SIZE = 658280
# stock 3.2.1's init.rc runs /system/xbin/vold; /system/bin/vold is the same
# binary (the SPYCE base ran that one). Both get the patch, each keeping its
# stock mode, group and label.
VOLDS = {
    "/xbin/vold": {"mode": 0o100755, "gid": 2000,
                   "label": b"u:object_r:system_file:s0\0"},
    "/bin/vold": {"mode": 0o100755, "gid": 2000,
                  "label": b"u:object_r:vold_exec:s0\0"},
}
VOLD_PATCHED_SHA256 = "9fc8aa2fbc25e2ea71306fbdaee619c720cfa432ba881b330b9960687d351fee"
RESOURCE_PREFIX = "sdcard/"   # where libmisc.so keeps the .rockbox tree
HERE = os.path.dirname(os.path.abspath(__file__))
THEME_TREE = os.path.join(HERE, "..", "themes", "rockbox")
THEME_WPS = {".rockbox/wps/MacClassic-Dark.wps":
             os.path.join(HERE, "..", "themes", "MacClassic-Dark-Y2DJ.wps")}
ADB_PROPS = {"ro.secure": "0", "ro.debuggable": "1", "ro.adb.secure": "0",
             "persist.sys.usb.config": "mass_storage,adb"}
ADB_INIT_RC = """
# test build: keep ADB on (rom/build_rom.py --adb)
on property:sys.boot_completed=1
    start adb_setting

service adb_setting /system/bin/sh -c "settings put global adb_enabled 1"
    disabled
    oneshot
"""
SIGNATURE_FILES = ("META-INF/*.SF", "META-INF/*.RSA", "META-INF/*.DSA",
                   "META-INF/*.EC", "META-INF/MANIFEST.MF")


def run(*cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw).stdout


def parse_ls(text):
    """Entries of `debugfs -R "ls -p DIR"`: (name, mode, is_dir)."""
    entries = []
    for line in text.splitlines():
        parts = line.strip().split("/")
        if len(parts) < 7 or parts[0] != "":
            continue
        name, mode = parts[5], int(parts[2], 8)
        if name in (".", ".."):
            continue
        entries.append((name, mode, mode & 0o170000 == 0o040000))
    return entries


def list_apks(img, top):
    """Image paths of the .apk files under top, recursively."""
    out = []
    for name, _mode, is_dir in parse_ls(run("debugfs", "-R", f"ls -p {top}", img)):
        path = f"{top}/{name}"
        if is_dir:
            out += list_apks(img, path)
        elif name.endswith(".apk"):
            out.append(path)
    return out


def _fingerprint(x509_text_cmd, data=None):
    out = subprocess.run(x509_text_cmd, input=data, capture_output=True, check=True).stdout
    line = out.decode().strip()            # "sha256 Fingerprint=AA:BB:..."
    return line.split("=", 1)[1].upper()


def cert_sha256(apk):
    """SHA-256 of the APK's (first) v1 signing certificate, or None.

    Read with openssl: Java's keytool refuses the older signature
    algorithms the stock firmware's apps use."""
    try:
        with zipfile.ZipFile(apk) as z:
            blocks = sorted(n for n in z.namelist() if n.startswith("META-INF/")
                            and n.rsplit(".", 1)[-1] in ("RSA", "DSA", "EC"))
            if not blocks:
                return None
            pkcs7 = z.read(blocks[0])
        certs = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-print_certs"],
                               input=pkcs7, capture_output=True, check=True).stdout
        return _fingerprint(["openssl", "x509", "-noout", "-fingerprint", "-sha256"], certs)
    except (zipfile.BadZipFile, subprocess.CalledProcessError, IndexError):
        return None


def pem_sha256(pem):
    return _fingerprint(["openssl", "x509", "-noout", "-fingerprint", "-sha256", "-in", pem])


def sign_apk(src, dst, key, cert):
    """Replace an APK's signature with ours (v1 + v2, aligned)."""
    with tempfile.TemporaryDirectory() as tmp:
        bare = os.path.join(tmp, "bare.apk")
        aligned = os.path.join(tmp, "aligned.apk")
        shutil.copyfile(src, bare)
        # zip exits 12 when there was nothing to delete (an unsigned APK)
        subprocess.run(["zip", "-q", "-d", bare, *SIGNATURE_FILES], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        run(f"{BUILD_TOOLS}/zipalign", "-f", "4", bare, aligned)
        run(f"{BUILD_TOOLS}/apksigner", "sign", "--min-sdk-version", "19",
            "--key", key, "--cert", cert, "--out", dst, aligned)
    if cert_sha256(dst) != pem_sha256(cert):
        sys.exit(f"re-signing {src} didn't take")


def verify_provider_signature(apk):
    # Reading a certificate from META-INF alone doesn't check the APK contents.
    try:
        run(f"{BUILD_TOOLS}/apksigner", "verify", "--min-sdk-version", "19", apk)
    except subprocess.CalledProcessError as e:
        raise ValueError(f"invalid APK signature: {e.stderr or e.stdout}") from e


def verify_settings_provider(img, work, cert):
    """Check the signed provider actually installed in the finished image."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        apk = os.path.join(tmp, "SettingsProvider.apk")
        try:
            run("debugfs", "-R", f"dump {SETTINGS_PROVIDER} {apk}", img)
            patch_airplane.verify_apk(apk)
            run(f"{BUILD_TOOLS}/zipalign", "-c", "4", apk)
            verify_provider_signature(apk)
            if cert_sha256(apk) != pem_sha256(cert):
                raise ValueError("wrong platform certificate")
        except subprocess.CalledProcessError as e:
            sys.exit(f"{SETTINGS_PROVIDER}: {os.path.basename(e.cmd[0])} failed: {e.stderr}")
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            sys.exit(f"{SETTINGS_PROVIDER}: {e}")


class ImageEdit:
    """A batch of debugfs commands that write files into an ext4 image, each
    owned by root with the stock image's mode and SELinux label."""

    def __init__(self, workdir):
        self.cmds = []
        self.workdir = workdir
        self.labels = {}
        self.label = self._label_file(LABEL)

    def _label_file(self, label):
        if label not in self.labels:
            name = "selinux-label" + (f"-{len(self.labels)}" if self.labels else "")
            path = os.path.join(self.workdir, name)
            with open(path, "wb") as f:
                f.write(label)
            self.labels[label] = path
        return self.labels[label]

    def _attrs(self, path, mode, gid=0, label=LABEL):
        self.cmds += [f"sif {path} mode 0{mode:o}", f"sif {path} uid 0",
                      f"sif {path} gid {gid}",
                      f"ea_set -f {self._label_file(label)} {path} security.selinux"]

    def mkdir(self, path):
        self.cmds.append(f"mkdir {path}")
        self._attrs(path, 0o040755)

    def put(self, path, local, replace=False, mode=0o100644, gid=0, label=LABEL):
        if replace:
            self.cmds.append(f"rm {path}")
        self.cmds.append(f"write {local} {path}")
        self._attrs(path, mode, gid, label)

    def remove(self, path):
        self.cmds.append(f"rm {path}")

    def script(self):
        return "\n".join(self.cmds) + "\n"


def add_resources(src, dst, tree, extra):
    """Copy Rockbox's resource archive (libmisc.so, a zip of the .rockbox
    tree under sdcard/) from src to dst, adding or replacing the files in
    tree (a folder holding a .rockbox tree) and extra (archive path ->
    local file)."""
    files = {}
    for dirpath, _dirs, names in os.walk(tree):
        for n in names:
            if n.startswith("._") or n == ".DS_Store":
                continue
            local = os.path.join(dirpath, n)
            files[os.path.relpath(local, tree).replace(os.sep, "/")] = local
    files.update(extra)
    added = {RESOURCE_PREFIX + name: local for name, local in files.items()}
    with zipfile.ZipFile(src) as zin, \
            zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        have = set()
        for info in zin.infolist():
            have.add(info.filename)
            if info.filename in added:
                with open(added[info.filename], "rb") as f:
                    zout.writestr(info, f.read(), zipfile.ZIP_DEFLATED)
            else:
                zout.writestr(info, zin.read(info))
        for name, local in sorted(added.items()):
            if name in have:
                continue
            parts = name.split("/")
            for i in range(1, len(parts)):
                d = "/".join(parts[:i]) + "/"
                if d not in have:
                    zout.writestr(d, b"")
                    have.add(d)
            zout.write(local, name)


def check_splash(folder):
    """Stop unless the splash folder's boot animation is exactly the slot size
    (tools/make_splash.py --pad-to)."""
    path = os.path.join(folder, "bootanimation.zip")
    size = os.path.getsize(path)
    if size != BOOTANIMATION_SIZE:
        sys.exit(f"{path} is {size} bytes; the boot animation must be exactly "
                 f"{BOOTANIMATION_SIZE} (make_splash.py --pad-to "
                 f"{BOOTANIMATION_SIZE}; a smaller or simpler logo if it's too big)")


EXTENT_ROW = re.compile(
    r"^\s*\d+/\s*\d+\s+\d+/\s*\d+\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*-\s*(\d+)\s+(\d+)\s*")


def parse_extents(text, block_size):
    """debugfs dump_extents output -> the file's (offset, length) byte ranges
    in the image, in file order. Only leaf rows count: an index row has one
    physical block, not a range. A file with a hole is refused, since a hole
    has nowhere to write to."""
    rows = sorted(tuple(map(int, m.groups()))
                  for m in map(EXTENT_ROW.match, text.splitlines()) if m)
    if not rows:
        sys.exit("debugfs listed no extents")
    ranges, expect = [], 0
    for first, last, phys, _phys_last, length in rows:
        if last - first + 1 != length:
            sys.exit(f"can't read debugfs's extent row for blocks {first}-{last}: "
                     f"it gives a length of {length}")
        if first != expect:
            sys.exit(f"the file has a hole at block {expect}")
        ranges.append((phys * block_size, length * block_size))
        expect = last + 1
    return ranges


def clip_ranges(ranges, size):
    """Cut ranges so they add up to exactly size bytes (a file's last block
    is rarely full)."""
    out, left = [], size
    for offset, length in ranges:
        if left <= 0:
            break
        out.append((offset, min(length, left)))
        left -= length
    if left > 0:
        sys.exit(f"the extents hold {size - left} bytes, the file is {size}")
    return out


def read_ranges(img, ranges):
    with open(img, "rb") as f:
        parts = []
        for offset, length in ranges:
            f.seek(offset)
            parts.append(f.read(length))
    return b"".join(parts)


def block_size(img):
    """An ext4 image's block size, from its superblock."""
    with open(img, "rb") as f:
        f.seek(1024 + 24)
        return 1024 << int.from_bytes(f.read(4), "little")


def bootanimation_info(img, local):
    """Where the boot animation sits in the built image, for the desktop app,
    checked against the file that went in."""
    out = subprocess.run(["debugfs", "-R", f"dump_extents {BOOTANIMATION}", img],
                         text=True, capture_output=True, check=True).stdout
    ranges = clip_ranges(parse_extents(out, block_size(img)), BOOTANIMATION_SIZE)
    with open(local, "rb") as f:
        if read_ranges(img, ranges) != f.read():
            sys.exit(f"{BOOTANIMATION} isn't where debugfs says it is")
    return {"bootanimation": {"file": "system.img", "size": BOOTANIMATION_SIZE,
                              "ranges": [list(r) for r in ranges]}}


def write_info(out, info):
    """Write the ROM zip's .info.json, or with no info, remove it: one left
    from an earlier build would point at the wrong blocks."""
    path = out + ".info.json"
    if info is None:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w") as f:
        json.dump(info, f, indent=1)
        f.write("\n")


def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def exists(img, path):
    out = subprocess.run(["debugfs", "-R", f"stat {path}", img],
                         text=True, capture_output=True)
    return "Inode:" in out.stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True, help="extracted stock firmware")
    ap.add_argument("--rockbox", required=True, help="Rockbox APK (signed here)")
    ap.add_argument("--key", required=True, help="our platform key (.pk8)")
    ap.add_argument("--cert", required=True, help="our platform certificate (.pem)")
    ap.add_argument("--overlay", default=os.path.join(os.path.dirname(__file__), "overlay"))
    ap.add_argument("--work", default=None, help="work folder (default: a temp folder)")
    ap.add_argument("--out", required=True, help="the ROM zip to write")
    ap.add_argument("--splash", help="folder with logo.bin and bootanimation.zip "
                    "(tools/make_splash.py); without it the stock splash stays")
    ap.add_argument("--adb", action="store_true", help="test build with root ADB on")
    ap.add_argument("--adb-from", help="a Y2 boot.img with sbin/adbd (for --adb)")
    a = ap.parse_args()
    if a.adb and not a.adb_from:
        ap.error("--adb needs --adb-from")

    work = a.work or tempfile.mkdtemp(prefix="y2rom-")
    rom = os.path.join(work, "rom")
    os.makedirs(rom, exist_ok=True)
    # A failed debugfs dump must never pick up a file from an earlier build.
    apks = tempfile.mkdtemp(prefix="apks-", dir=work)
    rockbox = os.path.join(work, "org.rockbox.apk")
    sign_apk(a.rockbox, rockbox, a.key, a.cert)

    # 1. the ROM folder: the stock scatter and its download files
    with open(os.path.join(a.base, package_rom.SCATTER)) as f:
        files = package_rom.download_files(f.read())
    for n in [package_rom.SCATTER] + files:
        shutil.copyfile(os.path.join(a.base, n), os.path.join(rom, n))
    img = os.path.join(rom, "system.img")
    edit = ImageEdit(work)
    if a.splash:
        check_splash(a.splash)
        shutil.copyfile(os.path.join(a.splash, "logo.bin"), os.path.join(rom, "logo.bin"))
        edit.put(BOOTANIMATION, os.path.join(a.splash, "bootanimation.zip"),
                 replace=exists(img, BOOTANIMATION))

    # 2. re-sign the platform apps
    run("debugfs", "-R", "dump /framework/framework-res.apk "
        f"{apks}/framework-res.apk", img)
    platform = cert_sha256(f"{apks}/framework-res.apk")
    if not platform:
        sys.exit("can't read the firmware's platform certificate")
    resigned = []
    paths = sorted(p for top in APP_DIRS for p in list_apks(img, top))
    if paths.count(SETTINGS_PROVIDER) != 1:
        sys.exit(f"expected exactly one {SETTINGS_PROVIDER} in stock system.img")
    for path in paths:
        if path == STOCK_LAUNCHER:
            continue
        local = os.path.join(apks, path.strip("/").replace("/", "__"))
        run("debugfs", "-R", f"dump {path} {local}", img)
        if not os.path.isfile(local):
            sys.exit(f"cannot read {path} from stock system.img")
        if cert_sha256(local) != platform:
            continue
        if path == SETTINGS_PROVIDER:
            # Seed fresh settings once. Later boots keep the user's choice.
            try:
                verify_provider_signature(local)
                patch_airplane.patch_apk(local, local + ".patched")
            except (OSError, ValueError, zipfile.BadZipFile) as e:
                sys.exit(f"{path}: {e}")
            local += ".patched"
        sign_apk(local, local + ".signed", a.key, a.cert)
        edit.put(path, local + ".signed", replace=True)
        resigned.append(path)
    if SETTINGS_PROVIDER not in resigned:
        sys.exit(f"{SETTINGS_PROVIDER}: expected the stock platform certificate")
    print(f"re-signed {len(resigned)} platform apps")

    # 3. Rockbox
    if exists(img, STOCK_LAUNCHER):
        edit.remove(STOCK_LAUNCHER)
    libs = os.path.join(work, "rockbox-libs")
    with zipfile.ZipFile(rockbox) as z:
        names = [n for n in z.namelist()
                 if n.startswith("lib/armeabi/") and n.endswith(".so")]
        z.extractall(libs, names)
    if "lib/armeabi/librockbox.so" not in names:
        sys.exit(f"{a.rockbox} has no lib/armeabi/librockbox.so")
    edit.put(ROCKBOX_APK, rockbox, replace=exists(img, ROCKBOX_APK))
    edit.put(ROCKBOX_LIB, os.path.join(libs, "lib/armeabi/librockbox.so"),
             replace=exists(img, ROCKBOX_LIB))
    if not exists(img, ROCKBOX_LIBDIR):
        edit.mkdir(ROCKBOX_LIBDIR)
    misc = os.path.join(libs, "lib/armeabi/libmisc.so")
    if not os.path.exists(misc):
        sys.exit(f"{a.rockbox} has no lib/armeabi/libmisc.so")
    add_resources(misc, misc + ".themed", THEME_TREE, THEME_WPS)
    os.replace(misc + ".themed", misc)
    for n in sorted(names):
        if n != "lib/armeabi/librockbox.so":
            edit.put(f"{ROCKBOX_LIBDIR}/{os.path.basename(n)}",
                     os.path.join(libs, n))

    # 4. overlay
    root = os.path.join(a.overlay, "system")
    for dirpath, dirnames, filenames in os.walk(root):
        rel = "/" + os.path.relpath(dirpath, root).replace(os.sep, "/")
        rel = "" if rel == "/." else rel
        for d in sorted(dirnames):
            if not exists(img, f"{rel}/{d}"):
                edit.mkdir(f"{rel}/{d}")
        for fn in sorted(filenames):
            edit.put(f"{rel}/{fn}", os.path.join(dirpath, fn),
                     replace=exists(img, f"{rel}/{fn}"))

    # vold: the card as the first USB drive
    for path, attrs in VOLDS.items():
        vold = os.path.join(work, path.strip("/").replace("/", "__"))
        run("debugfs", "-R", f"dump {path} {vold}", img)
        with open(vold, "rb") as f:
            try:
                data = patch_vold.patch_checked(f.read())
            except ValueError as e:
                sys.exit(f"{path}: {e}")
        with open(vold + ".patched", "wb") as f:
            f.write(data)
        edit.put(path, vold + ".patched", replace=True, **attrs)

    script = os.path.join(work, "debugfs.cmds")
    with open(script, "w") as f:
        f.write(edit.script())
    out = subprocess.run(["debugfs", "-w", "-f", script, img],
                         text=True, capture_output=True)
    errors = [l for l in out.stderr.splitlines()
              if l.strip() and not l.startswith("debugfs ")]
    if errors:
        sys.exit("debugfs reported errors:\n" + "\n".join(errors))
    fsck = subprocess.run(["e2fsck", "-fn", img], text=True, capture_output=True)
    if fsck.returncode != 0:
        sys.exit("system.img fails e2fsck:\n" + fsck.stdout + fsck.stderr)

    # 5. check what landed, then package
    for path in [ROCKBOX_APK, ROCKBOX_LIB] + resigned:
        if not exists(img, path):
            sys.exit(f"{path} missing from the built image")
    if exists(img, STOCK_LAUNCHER):
        sys.exit(f"{STOCK_LAUNCHER} still in the built image")
    verify_settings_provider(img, work, a.cert)
    for path in VOLDS:
        check = os.path.join(work, path.strip("/").replace("/", "__") + ".check")
        run("debugfs", "-R", f"dump {path} {check}", img)
        if sha256_of(check) != VOLD_PATCHED_SHA256:
            sys.exit(f"{path} in the built image isn't the patched one")
    if a.adb:
        boot = os.path.join(rom, "boot.img")
        with open(a.adb_from, "rb") as f:
            adbd = boot_image.ramdisk_file(f.read(), "sbin/adbd")
        with open(boot, "rb") as f:
            data = boot_image.edit_ramdisk(f.read(), {
                "default.prop": lambda b: boot_image.set_props(
                    b.decode(), ADB_PROPS).encode(),
                "init.rc": lambda b: b + ADB_INIT_RC.encode()},
                add={"sbin/adbd": (0o100750, adbd)})
        with open(boot, "wb") as f:
            f.write(data)
        print("test build: root ADB on")
    write_info(a.out, None)  # an old one would describe another build
    package_rom.main(rom, a.out)
    if a.splash:
        # for rom/make_kit.py: where the desktop app writes a user's animation
        write_info(a.out, bootanimation_info(
            img, os.path.join(a.splash, "bootanimation.zip")))


if __name__ == "__main__":
    main()
