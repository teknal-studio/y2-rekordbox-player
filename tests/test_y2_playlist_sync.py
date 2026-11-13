"""The Y2's Java playlist sync (rockbox/android/y1/src/org/rockbox/Y2*.java)
must match tools/pdb_playlists.py, run on this machine's JDK."""
import os
import tempfile
import unittest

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


if __name__ == '__main__':
    unittest.main()
