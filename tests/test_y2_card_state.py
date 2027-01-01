"""Replay mount changes with disposable app-private records and fake sysfs."""
from pathlib import Path
import tempfile
import unittest

import java_host


@java_host.skip_unless_available
class CardState(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def replay(self, *events):
        result = java_host.run_java('Y2CardReplay', str(self.root), *events, work=str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode().splitlines()

    def test_loss_invalidates_once_even_if_b_mounts_before_completion(self):
        self.assertEqual(self.replay('mount', 'capture', 'internal', 'usb', 'publish',
                                     'eject', 'unmount', 'removed', 'mount', 'publish'),
                         ['false', 'false', 'true', 'true', 'false', 'false', 'false'])

    def test_restart_and_swap(self):
        self.assertEqual(self.replay('mount', 'prepare:A', 'clean', 'restart', 'checking',
                                     'mount', 'prepare:A', 'restart', 'mount', 'prepare:B'),
                         ['true/false', 'false', 'false/false', 'true/true'])

    def test_unmounted_before_checking_preserves_owner_until_identity_is_known(self):
        self.assertEqual(self.replay('mount', 'prepare:A', 'clean', 'restart',
                                     'pending', 'capture', 'checking', 'publish',
                                     'mount', 'prepare:A', 'restart', 'pending',
                                     'mount', 'prepare:B'),
                         ['true/false', 'false', 'false', 'false', 'false/false',
                          'false', 'true/true'])
        self.assertEqual((self.root / 'database.owner').read_text(), 'A')

    def test_removal_overrides_same_id_and_previous_screen_once(self):
        self.assertEqual(self.replay('mount', 'prepare:A', 'clean', 'removed', 'restart',
                                     'mount', 'prepare:A', 'clean', 'root', 'restart',
                                     'mount', 'prepare:A'),
                         ['true/false', 'true', 'true/true', 'false/false'])

    def test_unknown_ids_are_not_equal(self):
        self.assertEqual(self.replay('mount', 'prepare:?', 'clean', 'restart',
                                     'mount', 'prepare:?'), ['true/false', 'true/false'])

    def test_card_id_ignores_emmc_and_ambiguous_devices(self):
        for index, kind in enumerate(('MMC', 'SD', 'SD')):
            card = self.root / f'mmc{index}' / f'mmc{index}:0001'
            card.mkdir(parents=True)
            (card / 'type').write_text(kind + '\n')
            (card / 'cid').write_text(str(index) * 32 + '\n')
            self.assertEqual(self.replay('cid'), ['1' * 32 if index == 1 else 'null'])
