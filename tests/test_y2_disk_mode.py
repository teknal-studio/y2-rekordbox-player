"""Y2 disk mode shows its own screen (Y2DiskModeActivity) while the storage
is shared over USB. With ADB off, as in a release ROM, Android's system UI
also opens its own full-screen "USB storage in use" screen
(com.android.systemui.usb.UsbStorageActivity) and covers ours, so disk mode
switches that screen off before it listens for a USB host. The class needs
Android, so the wiring is checked in the source."""
import os
import unittest

from helpers import ROOT

SRC = os.path.join(ROOT, 'rockbox', 'android', 'y1', 'src', 'org', 'rockbox')


def method(cls, name):
    with open(os.path.join(SRC, cls + '.java')) as f:
        text = f.read()
    start = text.index(name)
    body = text[text.index('{', start):]
    depth = 0
    for i, ch in enumerate(body):
        depth += {'{': 1, '}': -1}.get(ch, 0)
        if depth == 0:
            return body[:i + 1]
    raise AssertionError(f'no end for {name}')


class AndroidUsbScreenTest(unittest.TestCase):
    def test_androids_usb_storage_screen_is_switched_off(self):
        off = method('Y2DiskMode', 'private void disableAndroidUsbScreen()')
        self.assertIn('"com.android.systemui"', off)
        self.assertIn('"com.android.systemui.usb.UsbStorageActivity"', off)
        self.assertIn('setComponentEnabledSetting', off)
        self.assertIn('COMPONENT_ENABLED_STATE_DISABLED', off)
        # the system UI keeps running: only this screen goes
        self.assertIn('DONT_KILL_APP', off)

    def test_it_is_switched_off_before_a_host_can_be_seen(self):
        start = method('Y2DiskMode', 'void start()')
        self.assertIn('disableAndroidUsbScreen()', start)
        self.assertLess(start.index('disableAndroidUsbScreen()'),
                        start.index('registerReceiver'))

    def test_a_failure_does_not_stop_disk_mode(self):
        off = method('Y2DiskMode', 'private void disableAndroidUsbScreen()')
        self.assertIn('catch (Exception', off)


if __name__ == '__main__':
    unittest.main()
