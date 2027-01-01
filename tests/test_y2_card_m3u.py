"""Exercise the playlist owner's M3U operations across a simulated eject."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT
from test_y2_unplug_native import function, section


class CardM3U(unittest.TestCase):
    def test_eject_during_playlist_io(self):
        source = (Path(ROOT) / 'rockbox/apps/playlist.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'playlist.inc').write_text(
                section(source, 'static int pl_open_playlist(', '/*\n * Close any open playlist control')
                + function(source, 'static int add_indices_to_playlist(')
                + function(source, 'static int get_track_filename('))
            exe = tmp / 'm3u'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', tmp, 'tests/c/y2_card_m3u_test.c', '-o', exe],
                           cwd=ROOT, check=True)
            for operation in ('index', 'lookup'):
                for signal in ('none', 'lock', 'open', 'bom', 'seek', 'chunk', 'error'):
                    with self.subTest(operation=operation, signal=signal):
                        subprocess.run([exe, operation, signal], timeout=5, check=True)
