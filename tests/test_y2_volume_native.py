from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT


class NativeVolume(unittest.TestCase):
    def check_volume(self, scenario):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'volume'
            subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror',
                            '-Irockbox/apps', 'tests/c/y2_volume_test.c', '-o', exe],
                           cwd=ROOT, check=True)
            subprocess.run([exe, scenario], check=True)

    def test_startup_and_timer(self):
        self.check_volume('timer')

    def test_all_positions(self):
        self.check_volume('positions')
