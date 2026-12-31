"""Exercise the state machine outside Android with the same Java 7 compiler."""
import unittest

import java_host


@java_host.skip_unless_available
class CardEvents(unittest.TestCase):
    def replay(self, *events):
        result = java_host.run_java('Y2CardTest', *events)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode().split()

    def test_startup_and_duplicate_mount(self):
        self.assertEqual(self.replay('absent', 'mount', 'mount', 'start', 'mount'), ['1+'])
        self.assertEqual(self.replay('start', 'absent', 'mount', 'mount'), ['1+'])

    def test_handover_and_reinsert(self):
        self.assertEqual(self.replay('start', 'busy', 'mount', 'free', 'busy', 'free',
                                     'absent', 'absent', 'mount', 'absent', 'mount'),
                         ['1+', '2-', '3+', '4-', '5+', '6-', '7+'])

    def test_remove_after_ready_and_insert_again(self):
        # Boot with A, eject after success, then repeat for B and reinsert A.
        # Android may send both eject and unmounted for the same removal.
        self.assertEqual(self.replay('mount', 'start', 'scan', 'index', 'ready',
                                     'absent', 'absent', 'mount', 'scan', 'index', 'ready',
                                     'absent', 'absent', 'mount', 'scan', 'late', 'ready'),
                         ['1+', 'show', '3/10', 'hide', '2-',
                          '3+', 'show', '3/10', 'hide', '4-', '5+', 'show', 'hide'])

    def test_pending_start(self):
        self.assertEqual(self.replay('mount', 'absent', 'start', 'busy', 'free'), [])

    def test_progress(self):
        self.assertEqual(self.replay('start', 'mount', 'scan', 'back', 'scan', 'reopen',
                                     'index', 'ready'), ['1+', 'show', 'hide', 'show', '3/10', 'hide'])

    def test_old_results_ignored(self):
        self.assertEqual(self.replay('start', 'mount', 'scan', 'absent', 'mount', 'scan',
                                     'late', 'ready'),
                         ['1+', 'show', '2-', 'hide', '3+', 'show', 'hide'])

    def test_live_counts_steps_and_failure(self):
        self.assertEqual(self.replay('start', 'mount', 'scan', 'tracks', 'index',
                                     'failed', 'back', 'failed', 'absent', 'mount',
                                     'scan', 'late', 'ready'),
                         ['1+', 'show', '1247', '3/10', 'hide', '2-', '3+', 'show', 'hide'])

    def test_handover_during_indexing(self):
        """Run the real handover against a deterministic Android handler."""
        import subprocess
        import tempfile
        from pathlib import Path

        android = {
            'os/Looper': 'public static Looper getMainLooper() { return null; }',
            'os/Handler': '''
                public Handler(Looper l) {}
                public static Runnable next;
                public void post(Runnable r) { r.run(); }
                public void postDelayed(Runnable r, long ms) {
                    if (next != null) throw new AssertionError("multiple timers");
                    next = r;
                }
                public void removeCallbacks(Runnable r) { if (next == r) next = null; }
                public static void tick() {
                    Runnable r = next;
                    next = null;
                    r.run();
                }''',
            'os/Process': 'public static int myPid(){return 1;} public static void killProcess(int p){}',
            'util/Log': 'public static void d(String t,String s){} public static void w(String t,String s){}',
            'view/KeyEvent': 'public static final int KEYCODE_MEDIA_STOP = 86;',
        }
        with tempfile.TemporaryDirectory() as tmp:
            stubs = []
            for name, body in android.items():
                package, cls = name.split('/')
                dest = Path(tmp) / (cls + '.java')
                dest.write_text('package android.' + package + '; public class ' + cls +
                                ' { ' + body + ' }')
                stubs.append('/work/' + dest.name)
            src = '/repo/' + java_host.SRC + '/'
            compile_cmd = ['javac', '-source', '1.7', '-target', '1.7', '-nowarn',
                           '-d', '/work', src + 'Y2StartGate.java',
                           src + 'Y2RockboxHandover.java',
                           '/repo/tests/Y2HandoverTest.java'] + stubs
            run_cmd = ['java', '-ea', '-cp', '/work', 'org.rockbox.Y2HandoverTest']
            for cmd in (compile_cmd, run_cmd):
                subprocess.run(java_host._docker(cmd, [(java_host.ROOT, '/repo:ro'),
                                                       (tmp, '/work')]), check=True)
