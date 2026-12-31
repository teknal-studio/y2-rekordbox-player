"""Exercise the firmware reader on exact installer records and damaged files."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT


def compile_loader(folder):
    exe = Path(folder, 'menu_title')
    subprocess.run(['cc', '-std=c99', '-Wall', '-Werror', '-Irockbox/apps',
                    '-Irockbox/lib/utf8proc', 'tests/c/y2_menu_title_test.c',
                    'rockbox/lib/utf8proc/utf8proc.c', '-o', exe], cwd=ROOT, check=True)
    return exe


class MenuTitleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = compile_loader(tmp.name)

    def read_title(self, record):
        path = self.exe.parent / 'title'
        path.write_bytes(record)
        return subprocess.check_output([self.exe, path])

    def test_missing_and_read_error(self):
        folder = self.exe.parent
        self.assertEqual(subprocess.check_output([self.exe, folder / 'missing', folder]),
                         b'Y2-DJ\nY2-DJ\n')

    def test_blank_after_custom(self):
        custom, blank = self.exe.parent / 'custom', self.exe.parent / 'blank'
        custom.write_bytes(b'DJ Sol' + b' ' * 73 + b'\n')
        blank.write_bytes(b' ' * 79 + b'\n')
        self.assertEqual(subprocess.check_output([self.exe, custom, blank]),
                         b'DJ Sol\nY2-DJ\n')

    def test_empty_and_wrong_size(self):
        for record in (b'', b'DJ\n', b'a' * 78 + b'\n', b'a' * 80,
                       b'a' * 80 + b'\n', b'a' * 79 + b'\nextra'):
            with self.subTest(record=record):
                self.assertEqual(self.read_title(record), b'Y2-DJ\n')

    def test_blank_or_malformed_text(self):
        for text in (' \u00a0\u2003'.encode(), b'\xef\xbb\xbfDJ', b'a\0b',
                     b'a\nb', b'a\rb', b'a\tb', b'\x7f', b'a\xc2\x85b',
                     'a\u2028b'.encode(), 'a\u2029b'.encode(), b'a\xff',
                     b'\xc0\x80', b'\xed\xa0\x80', b'a' * 78 + b'\xc3'):
            with self.subTest(text=text):
                self.assertEqual(self.read_title(text.ljust(79) + b'\n'), b'Y2-DJ\n')

    def test_literal_text_and_trim(self):
        text = ' \u2003DJ $ol  100% \u00a0'.encode()
        self.assertEqual(self.read_title(text.ljust(79) + b'\n'), b'DJ $ol  100%\n')

    def test_maximum_utf8_bytes(self):
        for name in ('x' * 79, 'a' * 77 + 'é'):
            record = name.encode() + b'\n'
            self.assertEqual(self.read_title(record), record)
