"""tests/pdb_fixture.py: the large and edge-case databases other tests rely on."""
import os
import tempfile
import time
import unittest

import helpers  # noqa: F401  (import path)
import pdb_fixture
import pdb_playlists as pp


def load(data):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'export.pdb')
        with open(path, 'wb') as f:
            f.write(data)
        return pp.load(path)


class LargeTest(unittest.TestCase):
    def test_large_counts(self):
        _db, tracks, tree, entries = load(pdb_fixture.large(10000, 500, 40, 30))
        self.assertEqual(len(tracks), 10000)
        playlists = [n for n in tree.values() if not n['folder']]
        folders = [n for n in tree.values() if n['folder']]
        self.assertEqual(len(playlists), 500)
        self.assertEqual(len(folders), 30)
        self.assertEqual(sum(1 for n in playlists if entries.get(n['id'])), 500)
        self.assertTrue(all(len(entries[n['id']]) == 40 for n in playlists))

    def test_large_is_deterministic(self):
        self.assertEqual(pdb_fixture.large(500, 20, 10, 4),
                         pdb_fixture.large(500, 20, 10, 4))

    def test_large_folders_nest_up_to_three_deep(self):
        _db, _tracks, tree, _entries = load(pdb_fixture.large(1000, 50, 5, 12))
        def depth(n):
            d = 0
            while n['parent']:
                n, d = tree[n['parent']], d + 1
            return d
        self.assertEqual(max(depth(n) for n in tree.values() if n['folder']), 2)

    def test_large_50k_builds_quickly(self):
        start = time.time()
        pdb_fixture.large(50000, 1000, 100, 60)
        self.assertLess(time.time() - start, 30)


class EdgeTest(unittest.TestCase):
    def test_edge_names(self):
        _db, tracks, tree, entries = load(pdb_fixture.edge())
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'Playlists')
            pp.write_playlists(out, tree, tracks, entries, False, '/storage/sdcard1')
            found = sorted(os.path.relpath(os.path.join(d, x), out)
                           for d, ds, fs in os.walk(out) for x in ds + fs)
        self.assertEqual(found, EDGE_NAMES)


# What tools/pdb_playlists.py writes for pdb_fixture.edge(), checked by eye:
# slashes become "-", FAT-illegal characters "_", names that then clash (or
# differ only by case, or by "ß"/"ss" under str.casefold) get " (2)".
EDGE_NAMES = [
    'Edge', 'Edge/A-B (2).m3u8', 'Edge/A-B.m3u8', 'Edge/Big.m3u8', 'Edge/Empty.m3u8',
    'Edge/Lead space.m3u8', 'Edge/Q_ (2).m3u8', 'Edge/Q_.m3u8',
    'Edge/STRASSE (2).m3u8', 'Edge/Stra\u00dfe.m3u8', 'Edge/Trail dot.m3u8',
    'Edge/_', 'Edge/_/Inside.m3u8',
]


if __name__ == '__main__':
    unittest.main()
