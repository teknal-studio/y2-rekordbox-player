"""Set the initial airplane mode in the stock Y2 3.2.1 SettingsProvider."""
import hashlib
import zipfile

ORIG_SHA256 = "138905964983700692326dabb008edb6bcb28e4504631606912656bf4e444da6"
PATCHED_SHA256 = "2601ca6d9a9ef51ee0ac127612c661fe04799076a7f27ec1885518a4ad81f3ed"
TABLE = "resources.arsc"
# Res_value for bool/def_airplane_mode_on (0x7f040001) inside this table.
VALUE = 0x1830
TRUE = bytes.fromhex("08000012 ffffffff")


def patch_checked(table: bytes) -> bytes:
    """Change just the four data bytes of the known boolean from true to false."""
    if hashlib.sha256(table).hexdigest() != ORIG_SHA256:
        raise ValueError("unexpected resources.arsc, expected stock Y2 3.2.1")
    if table[VALUE:VALUE + 8] != TRUE:
        raise ValueError("expected def_airplane_mode_on to be boolean true")
    patched = table[:VALUE + 4] + bytes(4) + table[VALUE + 8:]
    if hashlib.sha256(patched).hexdigest() != PATCHED_SHA256:
        raise ValueError("unexpected patched resources.arsc")
    return patched


def _read_table(apk):
    if apk.namelist().count(TABLE) != 1:
        raise ValueError("expected exactly one resources.arsc")
    if apk.getinfo(TABLE).compress_type != zipfile.ZIP_STORED:
        raise ValueError("expected uncompressed resources.arsc")
    return apk.read(TABLE)


def patch_apk(src: str, dst: str) -> None:
    """Write a working copy for the ROM builder to align and re-sign."""
    with zipfile.ZipFile(src) as original:
        table = patch_checked(_read_table(original))
        with zipfile.ZipFile(dst, "w") as patched:
            for entry in original.infolist():
                data = table if entry.filename == TABLE else original.read(entry)
                patched.writestr(entry, data)


def verify_apk(path: str) -> None:
    """Check the provider read back from the system image."""
    with zipfile.ZipFile(path) as apk:
        if hashlib.sha256(_read_table(apk)).hexdigest() != PATCHED_SHA256:
            raise ValueError("expected resources.arsc with airplane mode off")
