"""Exercise the Y2 mixer across the two Android disconnect notifications."""
import unittest

import java_host
from test_y2_volume import replay


@java_host.skip_unless_available
class WiredRemoval(unittest.TestCase):
    def test_bluetooth_handoff_does_not_release_wired_pause(self):
        trace = replay('20:8', 'jack:1', 'jack:0', 'mute', 'a2dp:16:0',
                       'echo', 'gain', 'play:1', 'gain')
        self.assertEqual([s for s in trace if s.startswith(('pause ', 'gain '))],
                         ['pause 1', 'gain 0.0 0.0', 'gain 0.5 0.5'])

    def test_first_signal_silences_before_pause_and_only_once(self):
        for first, second in [('noisy', 'jack:0'), ('jack:0', 'noisy'),
                              ('jack:0', 'jack:0'), ('noisy', 'noisy')]:
            with self.subTest(first=first, second=second):
                self.assertEqual(replay('20:10', 'jack:1', first, 'gain', second, 'gain'),
                                 ['initial 10', 'pause 1', 'gain 0.0 0.0', 'gain 0.0 0.0'])

    def test_sticky_startup_invalid_state_and_bluetooth(self):
        self.assertEqual(replay('20:10', 'sticky:0', 'jack:0', 'noisy', 'bluetooth',
                                'noisy', 'gain'), ['initial 10', 'gain 1.0 1.0'])
        self.assertEqual(replay('20:10', 'sticky:1', 'jack:1', 'jack:-1', 'jack:2',
                                'gain', 'noisy', 'gain'),
                         ['initial 10', 'gain 1.0 1.0', 'pause 1', 'gain 0.0 0.0'])

    def test_earlier_route_read_does_not_lose_wired_removal(self):
        self.assertEqual(replay('20:10', 'jack:1', 'speaker:16', 'noisy', 'gain',
                                'jack:0', 'play:1', 'gain'),
                         ['initial 10', 'pause 1', 'gain 0.0 0.0', 'gain 0.625 0.625'])

    def test_speaker_route_covers_a_missing_jack_broadcast(self):
        self.assertEqual(replay('20:10', 'jack:1', 'noisy', 'speaker:10', 'play:1',
                                'jack:1', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'pause 2', 'gain 0.0 0.0'])

    def test_stop_while_guarded_cannot_release_buffered_sound(self):
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'inactive',
                                'jack:1', 'jack:0', 'gain', 'play:1', 'gain'),
                         ['initial 10', 'pause 1', 'gain 0.0 0.0', 'gain 1.0 1.0'])

    def test_bluetooth_warning_does_not_consume_a_wired_removal(self):
        self.assertEqual(replay('20:10', 'jack:1', 'bluetooth', 'noisy', 'gain',
                                'route:10', 'jack:0', 'gain'),
                         ['initial 10', 'gain 1.0 1.0', 'pause 1', 'gain 0.0 0.0'])

    def test_replug_and_mixer_changes_cannot_lift_mute(self):
        self.assertEqual(replay('20:10', 'jack:1', 'noisy', 'jack:0', 'balance',
                                'stop', 'resume', 'gain', 'jack:1', 'limit:11',
                                '+', 'wheel:1', 'drain', 'mute', 'unmute', 'gain',
                                'play:1', 'gain'),
                         ['initial 10', 'pause 1', 'gain 0.0 0.0', 'write 11', 'level 11',
                          'bar 11 audio 11', 'level 0', 'level 11',
                          'gain 0.0 0.0', 'gain 0.25 1.0'])

    def test_play_does_not_override_system_mute_or_pcm_stop(self):
        for mute, restore in [('mute', 'unmute'), ('stop', 'resume')]:
            with self.subTest(mute=mute):
                trace = replay('20:10', 'jack:1', 'jack:0', mute, 'play:1', 'gain',
                               restore, 'gain')
                self.assertEqual([entry for entry in trace if entry.startswith('gain ')],
                                 ['gain 0.0 0.0', 'gain 1.0 1.0'])

    def test_late_events_cannot_pause_after_play(self):
        self.assertEqual(replay('20:10', 'jack:1', 'noisy', 'play:1', 'noisy',
                                'jack:0', 'jack:0', 'noisy', 'gain'),
                         ['initial 10', 'pause 1', 'gain 1.0 1.0'])

    def test_delayed_warning_after_replug_and_play_is_not_another_pull(self):
        for first in [('jack:0',), ('noisy', 'jack:0')]:
            with self.subTest(first=first):
                self.assertEqual(replay('20:10', 'jack:1', *first, 'jack:1',
                                        'play:1', 'noisy', 'noisy', 'gain', 'jack:0', 'gain'),
                                 ['initial 10', 'pause 1', 'gain 1.0 1.0',
                                  'pause 2', 'gain 0.0 0.0'])

    def test_delayed_warning_while_paused_does_not_consume_next_pull(self):
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1', 'noisy',
                                'play:1', 'gain', 'noisy', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'gain 1.0 1.0',
                          'pause 2', 'gain 0.0 0.0'])

    def test_replug_after_warning_without_jack_or_mixer_edge_rearms(self):
        self.assertEqual(replay('20:10', 'jack:1', 'noisy', 'jack:1', 'play:1',
                                'gain', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'gain 1.0 1.0',
                          'pause 2', 'gain 0.0 0.0'])

    def test_stale_release_does_not_unmute_next_unplug(self):
        # Playback resumed, but the streamer hasn't applied the first release yet.
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1',
                                'pressed', 'physical:0', 'noisy',
                                'play:1', 'gain', 'play:2', 'gain'),
                         ['initial 10', 'pause 1', 'pause 2',
                          'gain 0.0 0.0', 'gain 1.0 1.0'])

    def test_switch_can_confirm_a_second_pull_before_the_route_changes(self):
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1', 'play:1',
                                'physical:0', 'noisy', 'gain', 'noisy', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'pause 2', 'gain 0.0 0.0', 'gain 0.0 0.0'])

    def test_unreadable_switch_keeps_output_silent_until_jack_or_route_change(self):
        for confirmation in ('jack:0', 'speaker:10'):
            with self.subTest(confirmation=confirmation):
                self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1', 'play:1',
                                        'physical:-1', 'noisy', 'balance', 'resume', 'gain',
                                        confirmation, 'recheck', 'gain', 'play:2', 'gain'),
                                 ['initial 10', 'pause 1', 'gain 0.0 0.0', 'pause 2',
                                  'gain 0.0 0.0', 'gain 0.25 1.0'])

    def test_unconfirmed_warning_expires_without_consuming_the_jack(self):
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1', 'play:1',
                                'physical:-1', 'noisy', 'noisy', 'recheck', 'gain',
                                'recheck', 'gain', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'gain 0.0 0.0', 'gain 1.0 1.0',
                          'pause 2', 'gain 0.0 0.0'])

    def test_route_recheck_can_confirm_pull_before_mixer_catches_up(self):
        self.assertEqual(replay('20:10', 'jack:1', 'jack:0', 'jack:1', 'play:1',
                                'physical:-1', 'noisy', 'gain', 'physical:0',
                                'recheck', 'jack:0', 'gain'),
                         ['initial 10', 'pause 1', 'gain 0.0 0.0', 'pause 2', 'gain 0.0 0.0'])

    def test_inactive_playback_restores_only_provisional_mute(self):
        self.assertEqual(replay('20:10', 'inactive', 'jack:1', 'noisy', 'jack:0',
                                'gain', 'stop', 'jack:1', 'jack:0', 'gain', 'resume', 'gain'),
                         ['initial 10', 'gain 1.0 1.0', 'gain 0.0 0.0', 'gain 1.0 1.0'])
