"""The Y2 hold's native side, in the fork's button-innioasis-y1.c: the block
between the "Y2 hold" markers, built with tests/c/y2_hold_native_test.c."""
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT

SRC = os.path.join(ROOT, 'rockbox', 'firmware', 'target', 'hosted', 'android',
                   'button-innioasis-y1.c')
HARNESS = os.path.join(ROOT, 'tests', 'c', 'y2_hold_native_test.c')
BEGIN, END = '/* Y2 hold: begin */', '/* Y2 hold: end */'


def hold_block():
    with open(SRC) as f:
        text = f.read()
    a, b = text.find(BEGIN), text.find(END)
    if a < 0 or b < a:
        raise AssertionError(f'no "Y2 hold" markers in {SRC}')
    return text[a:b]


@unittest.skipIf(shutil.which('cc') is None, 'needs a C compiler')
class HoldNativeTest(unittest.TestCase):
    def test_back_press_and_hold_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'hold.inc'), 'w') as f:
                f.write(hold_block())
            exe = os.path.join(tmp, 'hold_test')
            r = subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                                '-o', exe, HARNESS], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([exe], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == '__main__':
    unittest.main()
