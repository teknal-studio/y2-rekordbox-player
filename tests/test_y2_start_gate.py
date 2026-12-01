"""Y2StartGate: Rockbox's start and the handovers (disk mode, the playlist
sync) decide under one lock, so the storage is never shared while Rockbox
is getting ready to start (unpacking its files) and then starts anyway."""
import unittest

import java_host


def gate(*steps):
    r = java_host.run_java('Y2StartGate', *steps)
    if r.returncode != 0:
        raise AssertionError(r.stderr.decode())
    return r.stdout.decode().split()


@java_host.skip_unless_available
class StartGateTest(unittest.TestCase):
    def test_nothing_running_hands_over_now(self):
        self.assertEqual(gate('handover', 'used'), ['now', 'false'])

    def test_running_rockbox_exits_first(self):
        self.assertEqual(gate('prepare', 'claim', 'handover', 'used'),
                         ['true', 'after-exit', 'true'])

    def test_handover_during_preparation_waits_and_cancels_the_start(self):
        # Rockbox must not start on storage that is being shared; the
        # process is ended afterwards so Rockbox starts fresh.
        self.assertEqual(gate('prepare', 'handover', 'claim', 'used'),
                         ['after-prep', 'false', 'true'])

    def test_handing_over_is_kept(self):
        self.assertEqual(gate('prepare', 'handover', 'handing'), ['after-prep', 'true'])
        self.assertEqual(gate('prepare', 'claim', 'handing'), ['true', 'false'])

    def test_after_rockbox_exited_by_itself_hands_over_now(self):
        self.assertEqual(gate('prepare', 'claim', 'exited', 'handover', 'used'),
                         ['true', 'now', 'true'])


if __name__ == '__main__':
    unittest.main()
