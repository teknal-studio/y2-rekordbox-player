"""Run the real Y2 worker with temporary card, mount and sysfs fixtures."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT


class DatabaseWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.exe = Path(cls.tmp.name) / 'test'
        src = Path(ROOT) / 'rockbox/apps/hosted/android'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-std=gnu99', '-pthread',
                        '-DY2_MOUNTS="mountinfo"', '-DY2_SYS="sys"', '-DY2_CARD_ROOT="card"',
                        '-I', src, src / 'y2_card.c', 'tests/c/y2_database_test.c',
                        '-o', cls.exe], cwd=ROOT, check=True)

    def run_case(self, *cases, exe=None):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'card').mkdir()
            (path / 'sys/disk/device').mkdir(parents=True)
            (path / 'sys/disk/part').mkdir()
            (path / 'sys/179:9').symlink_to('disk/part')
            (path / 'sys/disk/part/partition').write_text('1')
            (path / 'sys/disk/device/type').write_text('SD\n')
            (path / 'mountinfo').write_text(
                '18 1 179:1 / /mnt/media_rw/sdcard0 rw - vfat /dev/internal rw\n'
                '19 1 179:9 / /mnt/media_rw/sdcard1 rw - exfat /dev/card rw\n')
            for case in cases:
                # Preserve only the card and index files across process restarts.
                subprocess.run([exe or self.exe, case], cwd=tmp, check=True)

    def test_card_identity(self):
        self.run_case('identity')

    def test_first_insert_while_running_starts_scan_and_progress(self):
        self.run_case('insert')

    def test_first_use(self):
        self.run_case('init')

    def test_restart_during_first_use(self):
        self.run_case('stop-first', 'enroll', 'restart')

    def test_restart_during_rescan(self):
        self.run_case('enroll', 'stop-rescan', 'restart')

    def test_publication_failure(self):
        self.run_case('enroll', 'marker-write-failure', 'restart')

    def test_mount_with_nested_database_screen(self):
        apps = Path(ROOT) / 'rockbox/apps'
        root = (apps / 'root_menu.c').read_text()
        tree = (apps / 'tree.c').read_text()
        tags = (apps / 'tagtree.c').read_text()

        def function(source, signature):
            start = source.index(signature + '\n{')
            return source[start:source.index('\n}', start) + 2]

        tmp = Path(self.tmp.name)
        token = root.index('static unsigned browser_database;')
        (tmp / 'browser.inc').write_text('\n'.join([
            root[token:root.index('#endif', token)],
            function(root, 'static int browser(void* param)'),
            function(tags, 'static bool browser_search(struct tagcache_search *tcs, int tag)'),
            function(tags, 'static struct tagentry* tagtree_get_entry(struct tree_context *c, int id)'),
            function(tags, 'int tagtree_get_filename(struct tree_context* c, char *buf, int buflen)'),
            function(tags, 'int tagtree_get_custom_action(struct tree_context* c)'),
            function(tree, 'static int dirbrowse(void)'),
        ]))
        src = apps / 'hosted/android'
        exe = tmp / 'browser'
        subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-std=gnu99', '-pthread',
                        '-DY2_MOUNTS="mountinfo"', '-DY2_SYS="sys"', '-DY2_CARD_ROOT="card"',
                        '-I', tmp, '-I', src, src / 'y2_card.c', 'tests/c/y2_browser_test.c',
                        '-o', exe],
                       cwd=ROOT, check=True)
        for screen in ('context', 'quick', 'shortcuts', 'unchanged', 'shutdown'):
            with self.subTest(screen=screen):
                self.run_case(screen, exe=exe)

    def test_superseded_mount(self):
        self.run_case('superseded')

    def test_identity_changes_during_initial_scan(self):
        self.run_case('changed')

    def test_bad_marker_preserves_last_index(self):
        self.run_case('marker')

    def test_commit_failure(self):
        self.run_case('failure')


class Tagcache(unittest.TestCase):
    """Use production database structures and index routines, substituting
    host file APIs, directory attributes and a tiny text metadata fixture."""
    def test_full_rescan(self):
        self.build_and_run("rescan")

    def test_eject_after_indexing_and_repeated_swaps(self):
        self.build_and_run("eject")

    def test_cancel_during_scan_and_commit(self):
        self.build_and_run("cancel")

    def test_nested_ignore_rules(self):
        self.build_and_run("ignore")

    def test_unidentified_cards_auto_scan_without_sharing_history(self):
        self.build_and_run("anonymous")

    def test_ambiguous_card_stays_temporary_across_restarts(self):
        # Keep the indexes on disk. Each launch must start with fresh history
        # until the mount is unambiguous and the first identified scan succeeds.
        self.build_and_run("ambiguous", "ambiguous", "history")

    def test_history_by_card_and_path(self):
        self.build_and_run("history")

    def test_buffered_playback_and_outgoing_queue(self):
        self.build_and_run("playback")

    def test_root_entry_stat_errors(self):
        self.build_and_run("stat")

    def test_child_directory_open_errors(self):
        self.build_and_run("open")

    def test_track_metadata_errors(self):
        self.build_and_run("metadata")

    def test_overlong_path(self):
        self.build_and_run("long")

    def test_read_failure(self):
        self.build_and_run("io")

    def test_open_browser_swap(self):
        self.build_and_run("browser")

    def build_and_run(self, *cases):
        apps = Path(ROOT) / 'rockbox/apps'
        code = (apps / 'tagcache.c').read_text()
        header = (apps / 'tagcache.h').read_text()

        def section(first, after, source=code):
            start = source.index(first)
            return source[start:source.index(after, start)]

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'core.inc').write_text('\n'.join([
                section('enum tag_type', 'enum source_type', header),
                section('#define IDX_BUF_DEPTH ', '#ifdef __PCTOOL__'),
                section('static char curpath', '/* String presentation'),
                section('static struct tagcache_stat tc_stat;', '/* Tag database structures. */'),
                section('#define COMMAND_QUEUE_IS_EMPTY', 'static long tc_find_tag'),
                section('struct tagfile_entry {', 'static bool delete_entry(long'),
                section('static inline void str_setlen', 'const char* tagcache_tag_to_str'),
                section('#ifdef TAGCACHE_SUPPORT_FOREIGN_ENDIAN\nstatic void swap',
                        '#if !defined(PLUGIN)\n#ifndef __PCTOOL__\nstatic bool do_timed_yield'),
                section('static void allocate_tempbuf(void)', '#if defined(HAVE_TC_RAMCACHE) && defined(HAVE_DIRCACHE)'),
                section('static bool get_index(int masterfd', 'static bool open_files('),
                section('static inline void write_item', '#endif /*!defined(PLUGIN)*/\n\n\nstatic bool tempbuf_insert'),
                section('static bool tempbuf_insert', '#if !defined(PLUGIN)\n#ifndef __PCTOOL__\n\nstatic bool modify_numeric_entry'),
                section('static bool modify_numeric_entry(int masterfd', '#endif /* !__PCTOOL__ */'),
                section('static void NO_INLINE check_ignore', '#ifndef __PCTOOL__\nvoid tagcache_build(void)'),
                section('#include "hosted/android/y2_history.h"', '\n#endif\n\nstatic void tagcache_thread(void)'),
                section('static void tagcache_thread(void)\n{', 'bool tagcache_prepare_shutdown(void)'),
            ]))
            (root / 'callbacks.inc').write_text(
                section('static void tagtree_buffer_event(', 'int tagtree_export(',
                        (apps / 'tagtree.c').read_text()) +
                section('static int set_rating_inline(', 'static int ratingitem_callback(',
                        (apps / 'onplay.c').read_text()))
            src = apps / 'hosted/android'
            subprocess.run(['cc', '-std=gnu99', '-pthread', '-I', root, '-I', apps,
                            '-I', src, '-DY2_MOUNTS="mountinfo"', '-DY2_SYS="sys"',
                            '-DY2_CARD_ROOT="card"', src / 'y2_card.c',
                            'tests/c/y2_tagcache_test.c', '-o', root / 'test'],
                           cwd=ROOT, check=True)
            (root / 'card').mkdir()
            (root / 'sys/179:9/device').mkdir(parents=True)
            (root / 'sys/179:9/device/type').write_text('SD\n')
            for case in cases:
                mounts = '19 1 179:9 / /mnt/media_rw/sdcard1 rw\n'
                if case == 'ambiguous':
                    mounts += '20 1 179:9 / /mnt/media_rw/sdcard1 rw\n'
                (root / 'mountinfo').write_text(mounts)
                subprocess.run([root / 'test', case], cwd=tmp, check=True, timeout=45)
