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


class GenericPortTest(unittest.TestCase):
    """The rename to nativeButtonHandler is the Y2's (its Java wraps the
    natives); the generic Android port's Java still binds buttonHandler,
    which button-android.c must keep defining."""

    def test_generic_port_keeps_its_jni_name(self):
        java = os.path.join(ROOT, 'rockbox', 'android', 'generic', 'src', 'org', 'rockbox',
                            'RockboxFramebuffer.java')
        c = os.path.join(ROOT, 'rockbox', 'firmware', 'target', 'hosted', 'android',
                         'button-android.c')
        with open(java) as f:
            self.assertIn('native static boolean buttonHandler(', f.read())
        with open(c) as f:
            self.assertIn('Java_org_rockbox_RockboxFramebuffer_buttonHandler(', f.read())

    def test_generic_port_keeps_its_surface_jni_name(self):
        # The Y1/Y2 Java wraps nativeSurfaceCreated; the generic port's
        # Java still binds surfaceCreated, so lcd-android.c needs both.
        java = os.path.join(ROOT, 'rockbox', 'android', 'generic', 'src', 'org', 'rockbox',
                            'RockboxFramebuffer.java')
        c = os.path.join(ROOT, 'rockbox', 'firmware', 'target', 'hosted', 'android',
                         'lcd-android.c')
        with open(java) as f:
            self.assertIn('public native void surfaceCreated(', f.read())
        with open(c) as f:
            text = f.read()
        self.assertIn('Java_org_rockbox_RockboxFramebuffer_surfaceCreated', text)
        self.assertIn('Java_org_rockbox_RockboxFramebuffer_nativeSurfaceCreated', text)



class KeysBeforeRockboxRunsTest(unittest.TestCase):
    """The native handlers wait for Rockbox on Android's main thread. While
    its start is postponed (disk mode, a playlist sync) or after it exited
    for one, that wait never ends and blocks the broadcasts that would
    start it: the Java wrappers drop key events then."""

    def test_wrappers_drop_keys_while_rockbox_is_not_running(self):
        java = os.path.join(ROOT, 'rockbox', 'android', 'y1', 'src', 'org', 'rockbox',
                            'RockboxFramebuffer.java')
        with open(java) as f:
            text = f.read()
        for name in ('public static boolean buttonHandler(',
                     'public static boolean buttonHandlerRepeat('):
            body = text[text.index(name):]
            body = body[:body.index('\n    }\n')]
            self.assertIn('RockboxService.nativeRunning', body, name)


if __name__ == '__main__':
    unittest.main()
