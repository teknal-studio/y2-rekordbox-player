#!/usr/bin/env python3
"""List the files a release may upload, or stop.

usage: check_release_files.py <kit dir>

A release carries the kit rom/make_kit.py wrote: manifest.json and the
*.patch files it lists, each with the size and SHA-256 it gives. Anything
else in the folder (a ROM zip, an image, a folder, a patch from another
build) stops the release, so firmware can't be published by accident. Prints
the file names, one a line.
"""
import hashlib
import json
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
    # and the patches are exactly the ones this manifest describes, so one
    # left from another build, or swapped since, can't go out under its name
    with open(os.path.join(folder, MANIFEST)) as f:
        listed = {e["patch"]["name"]: e["patch"]
                  for e in json.load(f)["files"] if "patch" in e}
    patches = [n for n in names if n != MANIFEST]
    if sorted(listed) != patches:
        sys.exit(f"{folder} holds {patches}, the manifest lists {sorted(listed)}")
    for name, want in listed.items():
        path = os.path.join(folder, name)
        if os.path.getsize(path) != want["size"] or sha256_of(path) != want["sha256"]:
            sys.exit(f"{name} isn't the file the manifest describes")
    return names


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("\n".join(check(sys.argv[1])))
