#!/usr/bin/env python3
"""Package a Y2 ROM folder as a clean rom_y2.zip.

usage: package_rom.py <image dir> <out.zip>

The zip holds the scatter plus exactly the files the scatter marks for
download, and nothing else, so stray files from a vendor dump (Windows flash
tools, Y1 images, a second system image) can't end up in a package.
"""
import hashlib
import os
import re
import sys
import zipfile

SCATTER = "MT6582_Android_scatter.txt"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def download_files(scatter_text):
    """File names of the partitions the scatter marks is_download: true."""
    files = []
    for block in re.split(r"\n- partition_index:", scatter_text):
        name = re.search(r"^\s*file_name:\s*(\S+)", block, re.M)
        dl = re.search(r"^\s*is_download:\s*(\S+)", block, re.M)
        if name and dl and dl.group(1) == "true" and name.group(1) != "NONE":
            files.append(name.group(1))
    return files


def main(src, out):
    with open(os.path.join(src, SCATTER)) as f:
        files = download_files(f.read())
    missing = [n for n in files if not os.path.isfile(os.path.join(src, n))]
    if missing:
        sys.exit(f"missing files named by the scatter: {missing}")
    tmp = out + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in [SCATTER] + files:
            info = zipfile.ZipInfo(n, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(src, n), "rb") as f, z.open(info, "w") as dst:
                while chunk := f.read(1 << 20):
                    dst.write(chunk)
    os.replace(tmp, out)
    h = hashlib.sha256()
    with open(out, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    for n in [SCATTER] + files:
        print(n)
    print(f"{os.path.getsize(out)} bytes  sha256 {h.hexdigest()}  {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
