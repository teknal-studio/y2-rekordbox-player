#!/usr/bin/env python3
"""Make the release kit: what turns Innioasis's stock firmware into our ROM.

usage: make_kit.py --rom ZIP --stock-zip ZIP --version V --tag T --out DIR

The kit is what a release publishes, and what the desktop installer
(teknal-studio/y2-installer) downloads. It holds no firmware:

  NAME.patch     one for each ROM file that differs from the stock file. A
                 patch is a zstd stream that uses the stock file as its
                 dictionary (zstd --patch-from), so data the stock file
                 already has is copied from it, wherever it moved to, and
                 the patch carries only what the build added or changed.
  manifest.json  the files to flash with their SHA-256s, which stock
                 firmware the patches apply to, and where the boot animation
                 and optional menu title sit in system.img (from ZIP.info.json).

A patch bigger than its ceiling stops the release: it would mean vendor data
got into it. Needs the zstd command-line tool, 1.5 or newer.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile

import package_rom
from build_rom import BLANK_MENU_TITLE, read_ranges

SCHEMA = 1
REPO = "teknal-studio/y2-rekordbox-player"
STOCK_URL = ("https://github.com/y1-community/y1-stock-rom/releases/download/"
             "3.2.1/rom_y2.zip")
# measured 2026-11-30: system.img's patch is 32 MB (Rockbox is 16 MB of it),
# logo.bin's 7 kB
STOCK_SHA256 = "7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a"
# logo.bin is 100 kB, most of it Innioasis's charging screens, so the default
# ceiling would let a patch carry it whole
CEILINGS = {"system.img": 48 * 2**20, "logo.bin": 32 * 1024}
DEFAULT_CEILING = 2**20
LONG = "--long=31"  # a window big enough to reach anywhere in system.img


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def zstd(*args):
    try:
        subprocess.run(["zstd", "-q", "-f", *args], check=True)
    except FileNotFoundError:
        sys.exit("make_kit.py needs the zstd command-line tool")
    except subprocess.CalledProcessError as e:
        sys.exit(f"zstd failed: {e}")


def make_patch(stock, new, out):
    """Write the patch that turns stock into new, and prove it does."""
    zstd(f"--patch-from={stock}", LONG, "-19", new, "-o", out)
    with tempfile.TemporaryDirectory() as tmp:
        back = os.path.join(tmp, "back")
        zstd("-d", f"--patch-from={stock}", LONG, out, "-o", back)
        if sha256_of(back) != sha256_of(new):
            sys.exit(f"the patch for {new} doesn't rebuild it")


def unpack_stock(stock_zip, dest):
    """Unzip the stock firmware into dest and return the folder that holds its
    scatter. Only the pinned release is accepted: the manifest tells the
    installer which stock firmware the patches apply to, so the patches must
    be made from exactly that."""
    got = sha256_of(stock_zip)
    if got != STOCK_SHA256:
        sys.exit(f"{stock_zip} has SHA-256 {got}; the kit is made from stock "
                 f"3.2.1, {STOCK_SHA256}")
    with zipfile.ZipFile(stock_zip) as z:
        z.extractall(dest)
    for folder, _dirs, names in os.walk(dest):
        if package_rom.SCATTER in names:
            return folder
    sys.exit(f"{stock_zip} has no {package_rom.SCATTER}")


def check_menu_title(img, info):
    """Check both write locations against the packaged image before making patches."""
    title = info["menu_title"]
    if (not isinstance(title, dict) or set(title) != {"file", "size", "ranges"}
            or title["size"] != len(BLANK_MENU_TITLE)):
        sys.exit("invalid menu_title metadata")

    limit = os.path.getsize(img)
    spans = []
    for name in ("menu_title", "bootanimation"):
        slot = info.get(name)
        if (not isinstance(slot, dict) or slot.get("file") != "system.img"
                or type(slot.get("size")) is not int
                or not isinstance(slot.get("ranges"), list) or not slot["ranges"]):
            sys.exit(f"invalid {name} slot in system.img")
        total = 0
        for pair in slot["ranges"]:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(n) is not int for n in pair)):
                sys.exit(f"invalid {name} range")
            offset, length = pair
            if offset < 0 or length <= 0 or offset + length > limit:
                sys.exit(f"{name} range outside system.img")
            spans.append((offset, offset + length))
            total += length
        if total != slot["size"]:
            sys.exit(f"{name} ranges cover {total} bytes, expected {slot['size']}")

    # Sort only for overlap detection. Files can occupy blocks in any order.
    spans.sort()
    for (_, end), (start, _) in zip(spans, spans[1:]):
        if start < end:
            sys.exit("overlap in menu_title or bootanimation ranges")
    if read_ranges(img, title["ranges"]) != BLANK_MENU_TITLE:
        sys.exit("menu_title ranges in system.img must contain the blank title")


def build(stock_dir, rom_dir, info, version, tag, out_dir,
          stock_zip_sha256, stock_zip_size):
    """Write the patches and manifest.json into out_dir; return the manifest."""
    with open(os.path.join(rom_dir, package_rom.SCATTER)) as f:
        names = [package_rom.SCATTER] + package_rom.download_files(f.read())
    for folder in (stock_dir, rom_dir):
        missing = [n for n in names if not os.path.isfile(os.path.join(folder, n))]
        if missing:
            sys.exit(f"{folder} is missing {missing}")
    if "menu_title" in info:
        if "system.img" not in names:
            sys.exit("menu_title needs system.img in the scatter")
        check_menu_title(os.path.join(rom_dir, "system.img"), info)
    os.makedirs(out_dir, exist_ok=True)
    if os.listdir(out_dir):
        sys.exit(f"{out_dir} isn't empty: a kit goes in a folder of its own")
    files = []
    for name in names:
        stock, new = os.path.join(stock_dir, name), os.path.join(rom_dir, name)
        entry = {"name": name, "size": os.path.getsize(new), "sha256": sha256_of(new)}
        stock_sha = sha256_of(stock)
        if stock_sha != entry["sha256"]:
            patch = name + ".patch"
            path = os.path.join(out_dir, patch)
            make_patch(stock, new, path)
            size = os.path.getsize(path)
            ceiling = CEILINGS.get(name, DEFAULT_CEILING)
            if size > ceiling:
                os.remove(path)
                sys.exit(f"the patch for {name} is {size} bytes, over its "
                         f"{ceiling} ceiling: it may be carrying vendor data")
            entry["stock_sha256"] = stock_sha
            entry["patch"] = {"name": patch, "size": size, "sha256": sha256_of(path)}
        files.append(entry)
    manifest = {
        "schema": SCHEMA,
        "kit_version": version,
        "source": {"repo": REPO, "tag": tag},
        "stock": {"url": STOCK_URL, "sha256": stock_zip_sha256,
                  "size": stock_zip_size},
        "scatter": package_rom.SCATTER,
        "files": files,
        "bootanimation": info["bootanimation"],
    }
    if "menu_title" in info:
        manifest["menu_title"] = info["menu_title"]
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
        f.write("\n")
    return manifest


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--rom", required=True,
                    help="the built rom_y2.zip (its .info.json sits beside it)")
    ap.add_argument("--stock-zip", required=True,
                    help="the stock 3.2.1 rom_y2.zip, exactly as downloaded")
    ap.add_argument("--version", required=True, help="kit version, like 1.0.0")
    ap.add_argument("--tag", required=True, help="the git tag it was built from")
    ap.add_argument("--out", required=True, help="folder for the kit")
    a = ap.parse_args()
    try:
        with open(a.rom + ".info.json") as f:
            info = json.load(f)
    except FileNotFoundError:
        sys.exit(f"no {a.rom}.info.json: build the ROM with a boot splash")
    with tempfile.TemporaryDirectory() as tmp:
        stock_dir = unpack_stock(a.stock_zip, os.path.join(tmp, "stock"))
        rom_dir = os.path.join(tmp, "rom")
        with zipfile.ZipFile(a.rom) as z:
            z.extractall(rom_dir)
        manifest = build(stock_dir, rom_dir, info, a.version, a.tag, a.out,
                         STOCK_SHA256, os.path.getsize(a.stock_zip))
    for f in manifest["files"]:
        if "patch" in f:
            print(f"{f['patch']['size']:>10} bytes  {f['patch']['name']}")
    print(f"kit {a.version} in {a.out}")


if __name__ == "__main__":
    main()
