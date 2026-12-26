"""Emit a C string for the Y2 firmware bundled with Rockbox."""
import os


def render_header(version: str) -> str:
    # Fixed-width octal escapes keep UTF-8 bytes and C punctuation literal.
    value = ''.join(chr(b) if 32 <= b < 127 and b not in b'"?\\'
                    else f'\\{b:03o}' for b in version.encode())
    return f'#define Y2_FIRMWARE_VERSION "{value}"\n'


if __name__ == '__main__':
    print(render_header(os.environ.get('Y2_FIRMWARE_VERSION', '')), end='')
