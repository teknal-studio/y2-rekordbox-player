from pathlib import Path
import subprocess
import tempfile
import unittest

import java_host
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

    def compile_sound(self):
        # Compile the production functions without the target-only header tree.
        sound = (Path(ROOT) / 'rockbox/firmware/sound.c').read_text()
        settings = (Path(ROOT) / 'rockbox/apps/settings.c').read_text()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        tmp = Path(directory.name)
        (tmp / 'setters.inc').write_text(sound[
            sound.index('static int sound_value_to_cb'):
            sound.index('#if defined(AUDIOHW_HAVE_BASS_CUTOFF)', sound.index('void sound_set_treble('))])
        start = settings.index('void sound_settings_apply(void)')
        (tmp / 'settings_apply.inc').write_text(settings[start:settings.index('\n}', start) + 2])
        exe = tmp / 'sound'
        subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror',
                        '-I', tmp, 'tests/c/y2_sound_test.c', '-o', exe],
                       cwd=ROOT, check=True)
        return exe

    def test_tone_controls_preserve_controller_volume(self):
        exe = self.compile_sound()
        for position in range(21):
            subprocess.run([exe, str(-99 + (99 * position + 10) // 20)],
                           cwd=exe.parent, check=True, capture_output=True)

    @unittest.skipUnless(java_host.available(), "needs Docker and the Y2 build image")
    def test_settings_after_controller_changes(self):
        from test_y2_volume import replay

        exe = self.compile_sound()
        for events, position in [((), 5), (('+',), 6), (('wheel:2',), 7),
                                 (('external:6',), 15)]:
            with self.subTest(events=events):
                level = -99 + (99 * position + 10) // 20
                # Feed any native mixer writes back into the real controller.
                commands = subprocess.check_output(
                    [exe, str(level), 'trace'], text=True).splitlines()
                before = ['8:2', *events, 'drain', 'gain']
                after = ['drain', 'gain', 'restart', 'drain', 'gain']
                baseline = replay(*before, *after)
                self.assertIn(f'initial {position}', baseline)
                self.assertEqual(replay(*before, *commands, *after), baseline)
