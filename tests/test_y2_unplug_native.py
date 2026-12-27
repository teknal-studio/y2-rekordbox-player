"""Run the Rockbox playback decisions with a controlled audio queue and mixer."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT


def section(source, first, following):
    start = source.index(first)
    return source[start:source.index(following, start)]


def function(source, signature):
    return section(source, signature, '\n}') + '\n}\n'


class NativeUnplug(unittest.TestCase):
    def test_jack_presence_does_not_schedule_bluetooth_events(self):
        firmware = Path(ROOT) / 'rockbox/firmware'
        target = (firmware / 'target/hosted/android/button-innioasis-y1.c').read_text()
        buttons = (firmware / 'drivers/button.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'target.inc').write_text(
                section(target, 'static int hp_state;', 'bool headphones_inserted(')
                + function(target, 'bool headphones_inserted('))
            (tmp / 'poll.inc').write_text(function(buttons, 'static void check_audio_peripheral_state('))
            exe = tmp / 'presence'
            subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                            'tests/c/y2_headphone_test.c', '-o', exe], cwd=ROOT, check=True)
            subprocess.run([exe], check=True)

    def test_playback_transitions(self):
        apps = Path(ROOT) / 'rockbox/apps'
        firmware = apps.parent / 'firmware'
        playback = (apps / 'playback.c').read_text()
        misc = (apps / 'misc.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'state.inc').write_text(section(playback, 'static enum play_status', '/* Sizeable things'))
            (tmp / 'pause.inc').write_text(function(playback, 'static void audio_on_pause('))
            (tmp / 'dispatch.inc').write_text(section(playback, 'case Q_AUDIO_PAUSE:', 'case Q_AUDIO_SKIP:'))
            (tmp / 'headphones.inc').write_text(function(misc, 'static void hp_unplug_change('))
            (tmp / 'play_key.inc').write_text(section(
                misc, 'case BUTTON_MULTIMEDIA_PLAYPAUSE:', 'case BUTTON_MULTIMEDIA_NEXT:'))
            target = (firmware / 'target/hosted/android/pcm-android.c').read_text()
            (tmp / 'mixer.inc').write_text(
                function(target, 'bool pcm_y2_prepare_channel(')
                + function((firmware / 'pcm_mixer.c').read_text(), 'void mixer_channel_play_data('))
            exe = tmp / 'unplug'
            result = subprocess.run(['cc', '-std=c99', '-Wall', '-Wextra', '-Werror',
                                     '-pthread', '-I', tmp, '-I', apps,
                                     'tests/c/y2_unplug_test.c', '-o', exe],
                                    cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            for mode in range(3):
                with self.subTest(unplug_mode=mode):
                    subprocess.run([exe, str(mode)], check=True)
