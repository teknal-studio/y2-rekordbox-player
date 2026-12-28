"""Replay the actual Y2 startup model against cold, skipped and failed steps."""
import unittest

import java_host


def replay(*events):
    result = java_host.run_java('Y2BootReplay', *events)
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    return result.stdout.decode().splitlines()


@java_host.skip_unless_available
class BootProgress(unittest.TestCase):
    def test_history(self):
        self.assertEqual(replay('show', 'CHECK', 'done', 'LOAD', 'done', 'UNPACK',
                                'count:0:312', 'show', 'count:84:312', 'UNPACK',
                                'count:84:312', 'show', 'done', 'done', 'SETTINGS', 'show'), [
            '||Starting player||',
            'Checked player files|Loaded player|Unpacking player files|0 of 312|',
            'Checked player files|Loaded player|Unpacking player files|84 of 312|',
            'Loaded player|Unpacked player files|Loading settings||'])

    def test_skip_and_failure(self):
        self.assertEqual(replay('CHECK', 'done', 'UNPACK', 'count:2:3', 'fail',
                                'SETTINGS', 'show', 'done', 'AUDIO', 'show'), [
            '|Checked player files|Loading settings||Could not unpack player files.',
            'Checked player files|Loaded settings|Starting audio||Could not unpack player files.'])
        self.assertEqual(replay('DEFAULTS', 'fail', 'OPEN', 'show'),
                         ['||Opening player||Could not save defaults.'])

    def test_counts(self):
        self.assertEqual(replay('UNPACK', 'count:0:0', 'show', 'count:3:2', 'show',
                                'DATABASE', 'count:2:5', 'show', 'count:0:5', 'show',
                                'THEME', 'count:1:2', 'show'), [
            '||Unpacking player files||', '||Unpacking player files||',
            '||Checking music database|Step 2 of 5|', '||Checking music database||',
            '||Loading theme||'])

    def test_cancel(self):
        self.assertEqual(replay('WAIT', 'cancel', 'done', 'UNPACK', 'count:1:2',
                                'fail', 'show'), ['hidden'])

    def test_first_screen(self):
        self.assertEqual(replay('LOAD', 'done', 'surface', 'post', 'show',
                                'event:1', 'post', 'show', 'event:9', 'post', 'show',
                                'event:10', 'show', 'post', 'show'), [
            '|Loaded player|Starting player||', '|Loaded player|Starting player||',
            '|Loaded player|Opening player||', '|Loaded player|Opening player||', 'hidden'])

    def test_native_steps(self):
        self.assertEqual(replay('event:2', 'event:8', 'event:3', 'event:4:2:5', 'show',
                                'event:4:0:0', 'show', 'event:8', 'event:5', 'show',
                                'event:8', 'event:6', 'event:8', 'event:7', 'show'), [
            '|Loaded settings|Checking music database|Step 2 of 5|',
            '|Loaded settings|Checking music database||',
            'Loaded settings|Checked music database|Preparing playlists||',
            'Prepared playlists|Started audio|Loading theme||'])

    def test_bridge_failure(self):
        self.assertEqual(replay('unavailable', 'input', 'show', 'event:3', 'show'),
                         ['true', 'hidden', 'hidden'])

    def test_recreate_and_wake(self):
        self.assertEqual(replay('bind', 'CHECK', 'done', 'UNPACK', 'count:12:30',
                                'show', 'unbind', 'count:13:30', 'bind', 'show',
                                'event:1', 'event:9', 'event:10', 'surface', 'post',
                                'unbind', 'bind', 'event:3', 'show'), [
            '|Checked player files|Unpacking player files|12 of 30|',
            '|Checked player files|Unpacking player files|13 of 30|', 'hidden'])

    def test_slow_counts(self):
        self.assertEqual(replay('UNPACK', 'count:12:30', 'bind',
                                *(['count:12:30', 'tick'] * 10), 'notifications', 'show'),
                         ['.  ', '.. ', '...', '.  ', '.. ', '...', '.  ', '.. ', '...', '.  ',
                          '0', '||Unpacking player files|12 of 30|'])

    def test_surface_handoff(self):
        self.assertEqual(replay('event:1', 'surface', 'event:9', 'capture', 'event:10',
                                'finish', 'show', 'capture', 'detach', 'surface', 'finish',
                                'show', 'capture', 'show', 'post', 'show', 'post', 'show'),
                         ['||Opening player||'] * 3 + ['hidden', 'hidden'])

    def test_prompt(self):
        self.assertEqual(replay('event:1', 'prompt', 'show', 'event:9', 'prompt', 'show'),
                         ['||Starting player||', 'hidden'])
