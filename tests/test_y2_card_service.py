"""Replay Android media broadcasts with a disposable, read-only card."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from helpers import ROOT
import card_manifest
import java_host
import pdb_fixture


@java_host.skip_unless_available
class CardService(unittest.TestCase):
    def test_receiver_usb_and_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            card = work / 'card'
            export = card / 'PIONEER/rekordbox/export.pdb'
            export.parent.mkdir(parents=True)
            export.write_bytes(pdb_fixture.sample())
            (card / 'Contents').mkdir()
            (card / 'Contents/track.mp3').write_bytes(b'synthetic audio')
            (card / 'Personal.m3u8').write_bytes(b'#EXTM3U\nContents/track.mp3\n')
            before = card_manifest.snap(card)
            # Link production code to the replay's Android substitutes.
            for name in ('Y2PlaylistSync', 'Y2RockboxHandover'):
                src = Path(ROOT, java_host.SRC, name + '.java').read_text()
                src = re.sub(r'import android\..*?;', '', src)
                src = src.replace('android.view.KeyEvent.KEYCODE_MEDIA_STOP', '86')
                src = src.replace('"/sys/class/mmc_host"', '"mmc"')
                (work / (name + '.java')).write_text(src)
            command = '''
                set -e
                mkdir -p /storage/sdcard0 /tmp/classes
                javac -source 1.7 -target 1.7 -nowarn -encoding US-ASCII -d /tmp/classes \\
                    /work/*.java /repo/tests/java/Y2CardServiceReplay.java \\
                    /repo/%s/{Y2CardState,Y2PlaylistWriter,Y2Pdb,Y2PlaylistStore,Y2StartGate}.java
                for mode in pending-boot pending-usb pending-active pending-swap pending-idle pending-recorded \\
                    pending-eject pending-unmount pending-poll check check-removed check-bad \\
                    running worker-first worker-last prep-first prep-last input usb-prep usb-input
                do
                    mkdir "/tmp/$mode"
                    (cd "/tmp/$mode" && java -ea -cp /tmp/classes org.rockbox.Y2CardServiceReplay "$mode")
                done
            ''' % java_host.SRC
            result = subprocess.run(java_host._docker(
                ['bash', '-c', 'cd /work; ' + command],
                [(ROOT, '/repo:ro'), (work, '/work'), (card, '/storage/sdcard1:ro')]),
                text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(before, card_manifest.snap(card))
