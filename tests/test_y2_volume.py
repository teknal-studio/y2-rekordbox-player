from pathlib import Path
import unittest

import java_host
from helpers import ROOT


def replay(*args, main='Y2VolumeReplay'):
    result = java_host.run_java(main, *args)
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    return result.stdout.decode().splitlines()


@java_host.skip_unless_available
class VolumeMath(unittest.TestCase):
    def test_sequence(self):
        walk = list(map(int, replay('walk', main='Y2Volume')))
        self.assertEqual(walk, [0, 0] + list(range(1, 21)) + [20] + list(range(19, -1, -1)))

    def test_mapping(self):
        for m in (0, 8, 15, 20, 30):
            rows = replay(str(m), main='Y2Volume')
            self.assertEqual(len(rows), 21)
            for n, row in enumerate(rows):
                index, restored, external, gain = map(float, row.split())
                self.assertEqual(index, (n*m+19)//20)
                self.assertEqual(restored, n)
                self.assertEqual(external, 20*index//m if m else 0)
                self.assertAlmostEqual(index*gain, n*m/20, places=5)
                if not index:
                    self.assertEqual(gain, 0)


@java_host.skip_unless_available
class VolumeState(unittest.TestCase):
    def test_bluetooth_handoff_preserves_level_across_temporary_mute(self):
        for events in [('mute', 'a2dp:16:0'),
                       ('mute', 'a2dp:0:1', 'echo', 'a2dp:16:0'),
                       ('a2dp:0:1', 'a2dp:16:0')]:
            with self.subTest(events=events):
                trace = replay('20:8', *events, 'echo', 'drain', 'gain')
                self.assertEqual(trace[-2:], ['bar 8 audio 8', 'gain 0.5 0.5'])
                self.assertFalse(any(line.startswith('write ') for line in trace))

    def test_bluetooth_handoff_obeys_mute_zero_and_both_ceilings(self):
        for start, events, expected in [
                ('20:8', ('a2dp:16:1', 'echo'), 'gain 0.0 0.0'),
                ('20:0', ('a2dp:0:1', 'a2dp:16:0'), 'gain 0.0 0.0'),
                ('20:8', ('mute', 'a2dp:0:0'), 'gain 0.0 0.0'),
                ('20:8', ('mute', 'a2dp:4:0'), 'gain 1.0 1.0'),
                ('20:8', ('limit:6', 'balance', 'mute', 'a2dp:16:0'),
                 'gain 0.09375 0.375')]:
            with self.subTest(start=start, events=events):
                self.assertEqual(replay(start, *events, 'gain')[-1], expected)

    def test_bluetooth_reconnect_preserves_key_changes_and_balance(self):
        trace = replay('20:8', 'balance', 'mute', 'a2dp:16:0', '+', 'echo',
                       'speaker:12', 'mute', 'a2dp:18:0', 'echo', 'drain', 'gain')
        self.assertEqual([s for s in trace if s.startswith('write ')], ['write 9'])
        self.assertEqual(trace[-2:], ['bar 9 audio 9', 'gain 0.125 0.5'])

    def test_bluetooth_reconnect_before_unmute_keeps_last_audible_level(self):
        for events in [('a2dp:16:0', 'mute'), ('a2dp:0:1',)]:
            with self.subTest(events=events):
                trace = replay('20:8', *events, 'speaker:12', 'gain',
                               'a2dp:16:0', 'drain', 'gain')
                self.assertIn('gain 0.0 0.0', trace)
                self.assertEqual(trace[-2:], ['bar 8 audio 8', 'gain 0.5 0.5'])

    def test_bluetooth_disconnect_and_unmute_together_do_not_silence_reconnect(self):
        trace = replay('20:8', 'a2dp:16:0', 'mute', 'speaker:12:0',
                       'a2dp:16:0', 'drain', 'gain')
        self.assertEqual(trace[-2:], ['bar 8 audio 8', 'gain 0.5 0.5'])

    def test_late_bluetooth_index_respects_zero_and_limit(self):
        for start, level, gain in [('20:0', 0, '0.0'), ('20:8', 6, '0.375')]:
            with self.subTest(start=start):
                trace = replay(start, 'limit:6', 'mute', 'bluetooth', 'unmute',
                               'a2dp:16:0', 'a2dp:16:0', 'drain', 'gain')
                self.assertEqual(trace[-2:], [f'bar {level} audio {level}', f'gain {gain} {gain}'])

    def test_bluetooth_unmute_can_precede_the_live_music_index(self):
        trace = replay('20:8', 'mute', 'a2dp:0:0', 'gain', 'a2dp:16:0', 'drain', 'gain')
        self.assertIn('gain 0.0 0.0', trace)
        self.assertEqual(trace[-2:], ['bar 8 audio 8', 'gain 0.5 0.5'])

    def test_zero_bluetooth_index_cannot_restore_a_stale_level(self):
        for events in [('speaker:12',), ('+', '-', 'a2dp:16:0')]:
            with self.subTest(events=events):
                trace = replay('20:8', 'mute', 'a2dp:0:0', *events, 'drain', 'gain')
                self.assertEqual(trace[-2:], ['bar 0 audio 0', 'gain 0.0 0.0'])

    def test_bluetooth_route_observation_does_not_block_external_volume(self):
        trace = replay('20:8', 'a2dp:16:0', 'external:12', 'a2dp:12:0', 'drain', 'gain')
        self.assertEqual(trace[-2:], ['bar 12 audio 12', 'gain 1.0 1.0'])

    def test_echo(self):
        self.assertEqual(replay('20:10', '+', '-', 'echo', 'external:11', 'echo'),
                         ['initial 10', 'write 11', 'level 11', 'write 10', 'level 10', 'level 11'])
        self.assertEqual(replay('8:0', '+', '+', 'echo', 'echo', '-'),
                         ['initial 0', 'write 1', 'level 1', 'level 2', 'level 1'])

    def test_limits(self):
        self.assertEqual(replay('20:10', 'reject', '+', 'echo'), ['initial 10', 'write 11'])
        self.assertEqual(replay('20:10', 'mute', '+', 'unmute', 'external:0', '+'),
                         ['initial 10', 'level 0', 'level 10', 'level 0', 'write 1', 'level 1'])
        self.assertEqual(replay('0:0', '+', 'max:20', '+'), ['initial 0', 'write 1', 'level 1'])

    def test_mute_restores_attenuation(self):
        self.assertEqual(replay('20:5', 'route:16', 'mute', 'unmute'),
                         ['initial 5', 'level 0', 'level 5'])
        self.assertEqual(replay('8:0', '+', 'mute', 'external:0', 'external:1', 'unmute'),
                         ['initial 0', 'write 1', 'level 1', 'level 0', 'level 1'])

    def test_native_rejection(self):
        self.assertEqual(replay('20:10', 'reject', 'native:0'),
                         ['initial 10', 'write 20', 'level 10'])

    def test_restart_during_system_mute(self):
        self.assertEqual(replay('8:0', '+', 'mute', 'external:0', 'restart', '+',
                                'gain', 'external:1', 'unmute', 'gain'),
                         ['initial 0', 'write 1', 'level 1', 'level 0', 'initial 0',
                          'gain 0.0 0.0', 'level 1', 'gain 0.4 0.4'])
        self.assertEqual(replay('8:0', '+', 'mute', 'restart', 'external:2', 'unmute'),
                         ['initial 0', 'write 1', 'level 1', 'level 0', 'initial 0', 'level 5'])

    def test_restore(self):
        self.assertEqual(replay('8:0', '+', '+', 'restart', 'max:15', 'restart'),
                         ['initial 0', 'write 1', 'level 1', 'level 2', 'initial 2',
                          'level 1', 'initial 1'])
        self.assertEqual(replay('15:8'), ['initial 10'])
        self.assertEqual(replay('20:5', 'route:16', 'echo', 'gain', 'external:17'),
                         ['initial 5', 'gain 0.3125 0.3125', 'level 17'])
        self.assertEqual(replay('20:16', 'route:5'), ['initial 16', 'level 5'])
        self.assertEqual(replay('20:4', 'switch', '+', 'echo'),
                         ['initial 4', 'write 5'])


@java_host.skip_unless_available
class VolumePlayback(unittest.TestCase):
    def test_repeat(self):
        self.assertEqual(replay('20:10', '+', 'repeat', 'repeat', 'release'),
                         ['initial 10', 'write 11', 'level 11', 'write 12', 'level 12',
                          'write 13', 'level 13'])

    def test_channels(self):
        self.assertEqual(replay('10:0', 'native:-940', 'balance', 'gain', 'stop',
                                'gain', 'resume', 'gain'),
                         ['initial 0', 'write 1', 'level 1', 'gain 0.125 0.5',
                          'gain 0.0 0.0', 'gain 0.125 0.5'])

    def test_wiring(self):
        src = Path(ROOT) / java_host.SRC
        fb = (src / 'RockboxFramebuffer.java').read_text()
        self.assertIn('RockboxPCM.volumeKey(', fb)
        self.assertNotIn('adjustStreamVolume', fb)
        self.assertIn('unregisterReceiver(', (src / 'Y2VolumePort.java').read_text())

    def test_wheel_queue(self):
        # Dispatch W1 while W2 is pending, then enqueue W3 behind any echo.
        def check(events, expected):
            trace = replay('8:0', 'tick', *events, 'drain')
            self.assertEqual(trace[-1], 'bar %d audio %d' % (expected, expected))
            return trace

        trace = check(['wheel:1', 'wheel:1', 'tick', 'wheel:1'], 3)
        self.assertFalse(any(line.startswith('level ') for line in trace))
        check(['wheel:1'] * 22 + ['wheel:-1'] * 18, 2)
        check(['wheel:1', 'wheel:-1'] * 8, 0)
        check(['wheel:1', '+', 'tick', 'wheel:1', '-', 'echo'], 2)
        check(['wheel:1', '+', 'tick'], 2)
        check(['limit:3'] + ['wheel:1'] * 5, 3)

    def test_player_limits(self):
        for events, expected in [
                (['limit:9', '+', 'repeat', 'repeat'], 9),
                (['limit:9', 'wheel:1', 'tick', '+', 'wheel:1'], 9),
                (['limit:9', 'native:-510'], 9),
                (['limit:9', 'external:14', '+', 'wheel:1'], 14),
                (['limit:9', 'external:14', '-', 'wheel:-1'], 12),
                (['limit:9', 'limit:11', '+', '+', '+', '+'], 11)]:
            with self.subTest(events=events):
                trace = replay('20:8', 'tick', *events, 'drain')
                self.assertEqual(trace[-1], f'bar {expected} audio {expected}')

    def test_startup_limit(self):
        trace = replay('20:8:pending', '+', 'repeat', '-', 'limit:9', 'drain')
        self.assertEqual(trace, ['initial 8', 'write 9', 'level 9',
                                 'write 8', 'level 8', 'bar 8 audio 8'])

    def test_wheel_wiring(self):
        misc = (Path(ROOT) / 'rockbox/apps/misc.c').read_text()
        adjust = misc.split('void adjust_volume_ex(', 1)[1].split('\n}', 1)[0]
        self.assertIn('pcm_y2_volume(steps)', adjust)
        self.assertNotIn('setvol();', adjust.split('#else', 1)[0])
        wps = (Path(ROOT) / 'rockbox/apps/gui/wps.c').read_text()
        action = wps.split('case ACTION_WPS_VOLDOWN:', 1)[1].split('FOR_NB_SCREENS', 1)[0]
        self.assertIn('#ifndef INNIOASIS_Y2\n                setvol();', action)

    def test_muted_wheel_queue(self):
        trace = replay('8:0', 'tick', '+', 'mute', 'wheel:1', 'drain', 'gain',
                       'unmute', 'drain', 'gain')
        self.assertEqual(trace[-5:], ['bar 0 audio 0', 'gain 0.0 0.0', 'level 1',
                                      'bar 1 audio 1', 'gain 0.4 0.4'])
