"""The Y2's hold (rockbox/android/y1/src/org/rockbox/Y2Hold.java): what each
button event becomes, replayed through Y2Hold.main on this machine's JDK.

Events are down:K:T, up:K:T and rep:K:T (Android keycode K at T ms); the
output is one line per call Y2Hold makes (pass, back, ring, hold, blocked).
"""
import unittest

import java_host

LOCK = ['down:4:0', 'up:4:4500']  # a full Back hold, from off
LOCKED = ['ring lock', 'hold on', 'ring gone']


@java_host.skip_unless_available
class HoldTest(unittest.TestCase):
    def run_script(self, *events):
        r = java_host.run_java('Y2Hold', *events)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        return r.stdout.decode().splitlines()

    def test_back_tap_is_a_short_back(self):
        self.assertEqual(self.run_script('down:4:0', 'up:4:200'), ['back short'])

    def test_back_held_past_long_press_is_a_long_back(self):
        self.assertEqual(self.run_script('down:4:0', 'up:4:600'), ['back long'])

    def test_letting_go_while_the_ring_shows_cancels(self):
        self.assertEqual(self.run_script('down:4:0', 'up:4:2000'),
                         ['ring lock', 'ring gone'])

    def test_four_seconds_turns_hold_on(self):
        self.assertEqual(self.run_script(*LOCK), LOCKED)

    def test_four_seconds_again_turns_hold_off(self):
        self.assertEqual(self.run_script(*LOCK, 'down:4:6000', 'up:4:10500'),
                         LOCKED + ['ring unlock', 'hold off', 'ring gone'])

    def test_wheel_under_hold_is_blocked(self):
        self.assertEqual(self.run_script(*LOCK, 'down:127:5000', 'up:127:5050',
                                         'rep:126:5100'),
                         LOCKED + ['blocked', 'blocked'])

    def test_back_tap_under_hold_is_blocked(self):
        self.assertEqual(self.run_script(*LOCK, 'down:4:5000', 'up:4:5200'),
                         LOCKED + ['blocked'])

    def test_buttons_pass_when_hold_is_off(self):
        self.assertEqual(self.run_script('down:127:0', 'up:127:50', 'rep:88:60',
                                         'down:66:100', 'up:66:150'),
                         ['pass 127 down', 'pass 127 up', 'repeat 88',
                          'pass 66 down', 'pass 66 up'])

    def test_volume_and_stop_pass_under_hold(self):
        self.assertEqual(self.run_script(*LOCK, 'down:24:5000', 'up:24:5050',
                                         'down:86:5100', 'up:86:5150'),
                         LOCKED + ['pass 24 down', 'pass 24 up',
                                   'pass 86 down', 'pass 86 up'])

    def test_release_of_a_passed_press_passes_under_hold(self):
        self.assertEqual(self.run_script('down:88:0', 'down:4:100', 'up:4:4600',
                                         'up:88:4700'),
                         ['pass 88 down'] + LOCKED + ['pass 88 up'])

    def test_release_of_a_blocked_press_stays_blocked(self):
        self.assertEqual(self.run_script(*LOCK, 'down:87:5000', 'down:4:5100',
                                         'up:4:9600', 'up:87:9700'),
                         LOCKED + ['blocked', 'ring unlock', 'hold off', 'ring gone'])

    def test_hold_starts_off(self):
        self.assertEqual(self.run_script('down:66:0'), ['pass 66 down'])


if __name__ == '__main__':
    unittest.main()
