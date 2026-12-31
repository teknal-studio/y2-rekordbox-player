"""The Y2's Java playlist sync (rockbox/android/y1/src/org/rockbox/Y2*.java)
must match tools/pdb_playlists.py, run on this machine's JDK."""
import os
import tempfile
import unittest

from helpers import ROOT
import java_host
import pdb_fixture
import pdb_playlists as pp


def python_listing(path):
    _db, tracks, tree, entries = pp.load(path)
    lines = ['tracks=%d playlists=%d folders=%d' % (
        len(tracks), sum(1 for n in tree.values() if not n['folder']),
        sum(1 for n in tree.values() if n['folder']))]
    for n, names in pp.walk(tree):
        if not n['folder']:
            lines.append('%s\t%d' % ('/'.join(names), len(entries.get(n['id'], []))))
    return lines


@java_host.skip_unless_available
class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def pdb(self, data):
        path = os.path.join(self.work, 'export.pdb')
        with open(path, 'wb') as f:
            f.write(data)
        return path

    def java_listing(self, path):
        r = java_host.run_java('Y2Pdb', path, work=self.work)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        return r.stdout.decode('utf-8').splitlines()

    def test_reader_matches_python_on_sample(self):
        path = self.pdb(pdb_fixture.sample())
        self.assertEqual(self.java_listing(path), python_listing(path))

    def test_reader_matches_python_on_large(self):
        path = self.pdb(pdb_fixture.large(10000, 500, 40, 30))
        self.assertEqual(self.java_listing(path), python_listing(path))

    def test_truncated_database_fails_cleanly(self):
        path = self.pdb(pdb_fixture.sample()[:6000])
        r = java_host.run_java('Y2Pdb', path, work=self.work)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.decode().startswith('bad export.pdb:'), r.stderr.decode())


def tree_of(root):
    """Relative path -> (bytes or None for a folder, mtime)."""
    out = {}
    for d, ds, fs in os.walk(root):
        for x in ds + fs:
            full = os.path.join(d, x)
            rel = os.path.relpath(full, root)
            data = None
            if os.path.isfile(full):
                with open(full, 'rb') as f:
                    data = f.read()
            out[rel] = (data, int(os.stat(full).st_mtime))
    return out


@java_host.skip_unless_available
class WriterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def both(self, data, times=False):
        """Write data with both tools; returns (python tree, java tree)."""
        pdb = os.path.join(self.work, 'export.pdb')
        with open(pdb, 'wb') as f:
            f.write(data)
        py = os.path.join(self.work, 'py')
        _db, tracks, tree, entries = pp.load(pdb)
        pp.write_playlists(py, tree, tracks, entries, False, '/storage/sdcard1')
        jv = os.path.join(self.work, 'java')
        args = [pdb, jv] + (['--times'] if times else [])
        r = java_host.run_java('Y2PlaylistWriter', *args, work=self.work)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        return tree_of(py), tree_of(jv)

    def assert_same_files(self, py, jv):
        jv = {k: v for k, v in jv.items() if os.path.basename(k) != '.order'}
        self.assertEqual(sorted(jv), sorted(py))
        for rel in py:
            self.assertEqual(jv[rel][0], py[rel][0], rel)

    def test_writer_equals_python_on_sample(self):
        self.assert_same_files(*self.both(pdb_fixture.sample()))

    def test_writer_equals_python_on_edge(self):
        self.assert_same_files(*self.both(pdb_fixture.edge()))

    def test_writer_equals_python_on_dangling(self):
        self.assert_same_files(*self.both(pdb_fixture.sample_dangling()))

    def test_writer_times_equal_python(self):
        py, jv = self.both(pdb_fixture.sample(), times=True)
        self.assertEqual({k: v[1] for k, v in jv.items() if os.path.basename(k) != '.order'},
                         {k: v[1] for k, v in py.items()})

    def test_order_file_lists_rekordbox_order(self):
        # the Y2's storage doesn't keep file times, so Rockbox's catalog
        # reads each folder's order from .order (apps/filetree.c)
        py, jv = self.both(pdb_fixture.sample())
        self.assertEqual(jv['.order'][0].decode('utf-8').splitlines(),
                         ['Top Hits.m3u8', 'System 2023', 'Bad_ Name_.m3u8', 'Bad- Name_.m3u8'])
        self.assertEqual(jv['System 2023/.order'][0].decode('utf-8').splitlines(),
                         ['Emotion', 'Mix.m3u8'])
        self.assertEqual(jv['System 2023/Emotion/.order'][0].decode('utf-8').splitlines(),
                         ['HAPPY.m3u8', 'SAD.m3u8'])

    def test_order_file_uses_written_names_on_edge(self):
        py, jv = self.both(pdb_fixture.edge())
        listed = jv['Edge/.order'][0].decode('utf-8').splitlines()
        on_disk = sorted(os.path.basename(k) for k in jv
                         if os.path.dirname(k) == 'Edge' and os.path.basename(k) != '.order')
        self.assertEqual(sorted(listed), on_disk)

    def test_writer_equals_python_on_large(self):
        self.assert_same_files(*self.both(pdb_fixture.large(10000, 500, 40, 30)))

    def test_large_library_under_small_heap(self):
        pdb = os.path.join(self.work, 'export.pdb')
        with open(pdb, 'wb') as f:
            f.write(pdb_fixture.large(50000, 1000, 100, 60))
        r = java_host.run_java('Y2PlaylistWriter', pdb, os.path.join(self.work, 'out'),
                               heap_mb=48, work=self.work)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertIn('and 1000 playlists', r.stdout.decode())

    def test_refuses_existing_outdir(self):
        pdb = os.path.join(self.work, 'export.pdb')
        with open(pdb, 'wb') as f:
            f.write(pdb_fixture.sample())
        os.mkdir(os.path.join(self.work, 'out'))
        r = java_host.run_java('Y2PlaylistWriter', pdb, os.path.join(self.work, 'out'),
                               work=self.work)
        self.assertEqual(r.returncode, 2)


@java_host.skip_unless_available
class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = self.tmp.name
        self.pdb = os.path.join(self.work, 'export.pdb')
        with open(self.pdb, 'wb') as f:
            f.write(pdb_fixture.sample())
        self.live = os.path.join(self.work, 'Rekordbox Playlists')
        self.stamp = os.path.join(self.work, 'playlists.stamp')
        os.makedirs(self.live)
        with open(os.path.join(self.live, 'Gone.m3u8'), 'w') as f:
            f.write('#EXTM3U\n')

    def tearDown(self):
        self.tmp.cleanup()

    def store(self, *extra):
        return java_host.run_java('Y2PlaylistStore', self.pdb, self.live, self.stamp,
                                  *extra, work=self.work)

    def stamp_text(self):
        with open(self.stamp) as f:
            return f.read().strip()

    def test_sync_replaces_live_tree(self):
        r = self.store()
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        found = tree_of(self.live)
        self.assertNotIn('Gone.m3u8', found)
        self.assertIn('System 2023/Emotion/HAPPY.m3u8', found)
        self.assertTrue(self.stamp_text().endswith(' ok'))

    def test_matching_time_and_size_do_not_authorize_a_different_export(self):
        self.assertEqual(self.store().returncode, 0)
        st = os.stat(self.pdb)
        with open(self.pdb, 'r+b') as f:
            data = f.read()
            f.seek(0)
            f.write(data.replace(b'Top Hits', b'New List'))
        os.utime(self.pdb, (st.st_atime, st.st_mtime))
        self.assertEqual(self.store('--check').stdout.strip(), b'needed')
        self.assertEqual(self.store().returncode, 0)
        self.assertIn('New List.m3u8', tree_of(self.live))
        self.assertNotIn('Top Hits.m3u8', tree_of(self.live))

    def test_owner_change_mid_swap_and_missing_or_failed_export(self):
        result = java_host.run_java('Y2StoreReplay', self.work, work=self.work)
        self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_interrupted_generation_cannot_publish(self):
        before = tree_of(self.live)
        self.assertEqual(self.store('--eject').returncode, 1)
        self.assertEqual(tree_of(self.live), before)
        self.assertFalse(os.path.exists(self.stamp))

    def test_unknown_and_modified_files_survive_replacement(self):
        self.assertEqual(self.store().returncode, 0)
        with open(os.path.join(self.live, 'Top Hits.m3u8'), 'wb') as f:
            f.write(b'user edit')
        for suffix in ('.new', '.old'):
            os.mkdir(self.live + suffix)
            with open(os.path.join(self.live + suffix, 'mine.m3u8'), 'wb') as f:
                f.write(suffix.encode())
        self.assertEqual(self.store().returncode, 0)
        files = [data for path, (data, _) in tree_of(self.work).items()
                 if path.startswith('Rekordbox Playlists.saved-')]
        for original in [b'#EXTM3U\n', b'user edit', b'.old', b'.new']:
            self.assertIn(original, files)

    def test_failure_mid_write_keeps_live_tree(self):
        before = tree_of(self.live)
        r = self.store('--fail-after', '1')
        self.assertEqual(r.returncode, 1, r.stderr.decode())
        self.assertEqual(tree_of(self.live), before)
        self.assertFalse(os.path.exists(self.live + '.new'))
        self.assertTrue(self.stamp_text().endswith(' failed'))

    def test_failed_export_is_not_retried(self):
        self.store('--fail-after', '1')
        self.assertEqual(self.store('--check').stdout.decode().strip(), 'current')
        st = os.stat(self.pdb)
        os.utime(self.pdb, (st.st_atime, st.st_mtime + 60))
        self.assertEqual(self.store('--check').stdout.decode().strip(), 'needed')

    def test_new_export_is_needed_first(self):
        self.assertEqual(self.store('--check').stdout.decode().strip(), 'needed')
        self.store()
        self.assertEqual(self.store('--check').stdout.decode().strip(), 'current')

    def test_leftovers_are_cleaned(self):
        for leftover in (self.live + '.new', self.live + '.old'):
            os.makedirs(os.path.join(leftover, 'junk'))
        r = self.store()
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertFalse(os.path.exists(self.live + '.new'))
        self.assertFalse(os.path.exists(self.live + '.old'))

    def test_interrupted_swap_keeps_the_old_tree(self):
        # A run stopped between moving live aside and moving .new in leaves
        # only .old: a failed rebuild must not delete it.
        os.rename(self.live, self.live + '.old')
        before = tree_of(self.live + '.old')
        r = self.store('--fail-after', '1')
        self.assertEqual(r.returncode, 1, r.stderr.decode())
        self.assertEqual(tree_of(self.live), before)

    def test_failure_reports_the_reason(self):
        with open(self.pdb, 'wb') as f:
            f.write(pdb_fixture.sample()[:6000])
        r = self.store()
        self.assertIn('past the end of the file', r.stdout.decode())

    def test_bad_database_fails_and_keeps_live_tree(self):
        with open(self.pdb, 'wb') as f:
            f.write(pdb_fixture.sample()[:6000])
        before = tree_of(self.live)
        r = self.store()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(tree_of(self.live), before)
        self.assertTrue(self.stamp_text().endswith(' failed'))



class SyncWiringTest(unittest.TestCase):
    """How the sync fits with disk mode and its screen. These classes need
    Android, so the wiring is checked in the source. Sharing the storage
    over USB ends the process, so it must not start while a playlist sync
    reads the card or swaps the tree."""
    SRC = os.path.join(ROOT, 'rockbox', 'android', 'y1', 'src', 'org', 'rockbox')

    def method(self, cls, name):
        with open(os.path.join(self.SRC, cls + '.java')) as f:
            text = f.read()
        start = text.index(name)
        body = text[text.index('{', start):]
        depth = 0
        for i, ch in enumerate(body):
            depth += {'{': 1, '}': -1}.get(ch, 0)
            if depth == 0:
                return body[:i + 1]
        raise AssertionError(f'no end for {name}')

    def test_share_waits_while_a_sync_runs(self):
        share = self.method('Y2DiskMode', 'private void share()')
        self.assertIn('Y2PlaylistSync.holdsStart()', share)
        self.assertLess(share.index('Y2PlaylistSync.holdsStart()'),
                        share.index('enableUsbMassStorage' if 'enableUsbMassStorage' in share
                                    else 'exitThen'))

    def test_sync_end_retries_the_share(self):
        self.assertIn('Y2DiskMode.retryShare()',
                      self.method('Y2PlaylistSync', 'private void restartRockbox()'))


    def test_failure_screen_goes_before_rockbox_comes_back(self):
        # It swallows every key: left up, Rockbox runs behind it unusable.
        finish = self.method('Y2PlaylistSync', 'private void finish(boolean ok)')
        failed = finish[finish.index('Y2PlaylistSyncActivity.failed()'):]
        self.assertIn('Y2PlaylistSyncActivity.hide()', failed)
        self.assertLess(failed.index('Y2PlaylistSyncActivity.hide()'),
                        failed.index('restartRockbox()'))

    def test_a_hidden_screen_that_comes_up_late_closes(self):
        create = self.method('Y2PlaylistSyncActivity', 'protected void onCreate(')
        self.assertIn('hidden', create)
        self.assertIn('finish()', create)


    def test_service_stays_up_while_a_handover_runs(self):
        # stopSelf ends in System.exit (onDestroy), which would kill the
        # sync or the share that Rockbox stepped aside for; the handover
        # ends the process itself (endProcess).
        with open(os.path.join(self.SRC, 'RockboxService.java')) as f:
            text = f.read()
        tail = text[text.index('Y2RockboxHandover.rockboxExited();'):]
        tail = tail[:tail.index('stopSelf();') + len('stopSelf();')]
        self.assertIn('Y2RockboxHandover.handingOver()', tail)
        start = self.method('Y2RockboxHandover', 'static void exitThen(')
        self.assertIn('Y2StartGate.SHARED.handOver()', start)

    def test_start_thread_claims_its_start_from_the_gate(self):
        # Y2StartGate's own tests cover the decisions; here, that the
        # service and the handover use it.
        with open(os.path.join(self.SRC, 'RockboxService.java')) as f:
            text = f.read()
        self.assertLess(text.index('Y2StartGate.SHARED.prepare();'),
                        text.index('Thread rb = new Thread('))
        claim = text.index('Y2StartGate.SHARED.claimStart()')
        self.assertLess(claim, text.index('main();\n'))
        self.assertIn('Y2RockboxHandover.startCancelled()', text[claim:claim + 400])
        self.assertIn('Y2StartGate.SHARED.processUsed()',
                      self.method('Y2RockboxHandover', 'static boolean endProcess()'))


if __name__ == '__main__':
    unittest.main()
