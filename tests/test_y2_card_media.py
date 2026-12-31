"""Interrupt real artwork and metadata lookups at their file boundaries."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT
from test_y2_unplug_native import section


class CardMedia(unittest.TestCase):
    def test_eject_during_media_lookup(self):
        rockbox = Path(ROOT) / 'rockbox'
        art = (rockbox / 'apps/recorder/albumart.c').read_text()
        tags = (rockbox / 'lib/rbcodec/metadata/metadata.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'media.inc').write_text(
                art[art.index('static const char* strip_filename('):]
                + section(tags, 'static inline bool metadata_cancelled(', 'bool get_metadata_ex('))
            exe = tmp / 'media'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', tmp, 'tests/c/y2_card_media_test.c', '-o', exe],
                           cwd=ROOT, check=True)
            for signal in ('normal', 'probe', 'match', 'before', 'open', 'error',
                           'parse', 'borrow', 'owned', 'log-open', 'log-write'):
                with self.subTest(signal=signal):
                    subprocess.run([exe, signal], cwd=tmp, timeout=5, check=True)
