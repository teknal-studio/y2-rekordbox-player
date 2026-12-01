#!/usr/bin/env python3
"""List the files a release may upload, or stop.

usage: check_release_files.py <kit dir>

A release carries the kit rom/make_kit.py wrote: manifest.json and the
*.patch files. Anything else in the folder (a ROM zip, an image, a folder)
stops the release, so firmware can't be published by accident. Prints the
file names, one a line.
"""
import os
import sys

MANIFEST = "manifest.json"


def check(folder):
    names = sorted(os.listdir(folder))
    bad = [n for n in names
           if not os.path.isfile(os.path.join(folder, n))
           or not (n == MANIFEST or n.endswith(".patch"))]
    if bad:
        sys.exit(f"{folder} holds {bad}: a release uploads only {MANIFEST} "
                 "and *.patch files")
    if MANIFEST not in names:
        sys.exit(f"{folder} has no {MANIFEST}")
    return names


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("\n".join(check(sys.argv[1])))
