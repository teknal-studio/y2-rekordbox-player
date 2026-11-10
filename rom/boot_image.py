"""Edit files inside a MediaTek Android boot.img's ramdisk.

The boot.img is a standard Android image (header v0, page-aligned kernel,
ramdisk, second stage). On MediaTek the ramdisk carries an extra 512-byte
header ("ROOTFS") in front of the gzipped newc cpio archive. Only the
files asked for change; every other entry of the archive is copied byte for
byte, so owners, modes and the rest of the ramdisk stay as Innioasis built
them.
"""
import gzip
import hashlib
import struct

BOOT_MAGIC = b"ANDROID!"
MTK_MAGIC = 0x58881688
MTK_HEADER = 512
# magic, kernel size/addr, ramdisk size/addr, second size/addr, tags, page size
HEADER = struct.Struct("<8s10I")
ID_OFFSET = HEADER.size + 16 + 512        # after the name and cmdline


def _pages(n, page):
    return (n + page - 1) // page * page


# --- newc cpio ---------------------------------------------------------------

def cpio_entries(data):
    """(header fields, name, file data) for each entry, trailer included."""
    out, pos = [], 0
    while True:
        if data[pos:pos + 6] != b"070701":
            raise ValueError(f"not a newc cpio entry at {pos}")
        fields = [int(data[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        namesize, filesize = fields[11], fields[6]
        name_start = pos + 110
        name = data[name_start:name_start + namesize - 1].decode()
        data_start = _pages(name_start + namesize, 4)
        body = data[data_start:data_start + filesize]
        out.append((fields, name, body))
        pos = _pages(data_start + filesize, 4)
        if name == "TRAILER!!!":
            return out


def cpio_build(entries):
    out = bytearray()
    for fields, name, body in entries:
        fields = list(fields)
        fields[6], fields[11] = len(body), len(name) + 1
        out += b"070701" + b"".join(b"%08x" % f for f in fields)
        out += name.encode() + b"\0"
        out += b"\0" * (_pages(len(out), 4) - len(out))
        out += body
        out += b"\0" * (_pages(len(out), 4) - len(out))
    out += b"\0" * (_pages(len(out), 512) - len(out))   # like cpio's blocks
    return bytes(out)


# --- default.prop ------------------------------------------------------------

def set_props(text, props):
    """default.prop text with each key in props set (replaced or appended)."""
    lines, seen = text.splitlines(), set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if not line.lstrip().startswith("#") and "=" in line and key in props:
            lines[i] = f"{key}={props[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in props.items() if k not in seen]
    return "\n".join(lines) + "\n"


# --- boot.img ----------------------------------------------------------------

def edit_default_prop(boot, props):
    """A copy of the boot.img bytes with default.prop changed by props."""
    return edit_ramdisk(boot, {
        "default.prop": lambda b: set_props(b.decode(), props).encode()})


def edit_ramdisk(boot, edits, add=None):
    """A copy of the boot.img bytes with ramdisk files changed: edits maps a
    file's path in the ramdisk to a function from its old bytes to its new.
    add maps new files' paths to (mode, bytes); they're owned by root."""
    h = list(HEADER.unpack_from(boot))
    if h[0] != BOOT_MAGIC:
        raise ValueError("not an Android boot image")
    ksize, rsize, ssize, page = h[1], h[3], h[5], h[8]
    k_off = page
    r_off = k_off + _pages(ksize, page)
    s_off = r_off + _pages(rsize, page)
    kernel = boot[k_off:k_off + ksize]
    ramdisk = boot[r_off:r_off + rsize]
    second = boot[s_off:s_off + ssize]

    mtk = bytearray(ramdisk[:MTK_HEADER])
    if struct.unpack_from("<I", mtk)[0] != MTK_MAGIC:
        raise ValueError("ramdisk has no MediaTek header")
    entries = cpio_entries(gzip.decompress(ramdisk[MTK_HEADER:]))
    todo = dict(edits)
    for i, (fields, name, body) in enumerate(entries):
        if name in todo:
            entries[i] = (fields, name, todo.pop(name)(body))
    if todo:
        raise ValueError(f"ramdisk has no {', '.join(sorted(todo))}")
    names = {name for _f, name, _b in entries}
    ino = max(f[0] for f, _n, _b in entries)
    for path, (mode, body) in sorted((add or {}).items()):
        if path in names:
            raise ValueError(f"ramdisk already has {path}")
        ino += 1
        entries.insert(-1, ([ino, mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0,
                             len(path) + 1, 0], path, body))
    gz = gzip.compress(cpio_build(entries), compresslevel=9, mtime=0)
    struct.pack_into("<I", mtk, 4, len(gz))
    ramdisk = bytes(mtk) + gz

    h[3] = len(ramdisk)
    head = bytearray(boot[:page])
    HEADER.pack_into(head, 0, *h)
    sha = hashlib.sha1()
    for part in (kernel, ramdisk, second):
        sha.update(part)
        sha.update(struct.pack("<I", len(part)))
    head[ID_OFFSET:ID_OFFSET + 32] = sha.digest().ljust(32, b"\0")

    out = bytearray(head)
    for part in (kernel, ramdisk, second):
        out += part
        out += b"\0" * (_pages(len(out), page) - len(out))
    return bytes(out)


def default_prop(boot):
    """The default.prop text inside a boot.img."""
    return ramdisk_file(boot, "default.prop").decode()


def ramdisk_file(boot, path):
    """The bytes of a file in a boot.img's ramdisk."""
    h = HEADER.unpack_from(boot)
    page = h[8]
    r_off = page + _pages(h[1], page)
    ramdisk = boot[r_off:r_off + h[3]]
    for _f, name, body in cpio_entries(gzip.decompress(ramdisk[MTK_HEADER:])):
        if name == path:
            return body
    raise ValueError(f"ramdisk has no {path}")
