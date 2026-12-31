"""Compile production card checks with a disposable database and menu."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT
from test_y2_unplug_native import function, section

APPS = Path(ROOT, 'rockbox/apps')


class NativeCard(unittest.TestCase):
    @staticmethod
    @contextmanager
    def boot_harness():
        main = (APPS / 'main.c').read_text()
        cache = (APPS / 'tagcache.c').read_text()
        root = (APPS / 'root_menu.c').read_text()
        catalog = (APPS / 'playlist_catalog.c').read_text()
        files = (APPS / 'filetree.c').read_text()
        settings = (APPS / 'settings.c').read_text()
        tree = (APPS / 'tree.c').read_text()
        after_input = section(tree, '        if (y2_browser_lost(*tc.dirfilter))',
                              '        oldbutton = button;')
        after_browse = section(root, '            if (y2_card_lost())\n            {\n                last_db_dirlevel',
                               '            last_db_dirlevel = tc->dirlevel;')
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'card.inc').write_text(
                function(cache, 'static bool y2_retire_db_file(')
                + function(cache, 'static bool y2_prepare_database(')
                + function(cache, 'bool tagcache_is_usable(')
                + function(root, 'static int y2_initial_screen(')
                + function(root, 'static bool y2_database_unavailable(')
                + function(catalog, 'static bool y2_generated_catalog(')
                + function(catalog, 'bool y2_catalog_hidden(')
                + function(catalog, 'static bool y2_catalog_unavailable(')
                + function(settings, 'static bool settings_write_config(')
                + function(settings, 'bool y2_save_card_status(')
                + 'static void boot_queue(void) {\n'
                + section(main, '    if (y2_reset_database())', '    y2_boot_event(Y2_BOOT_DATABASE,')
                + '}\n'
                + 'static int arrived_at_root(void) { int previous_browser = 0;\n'
                + section(root, '                global_status.last_screen = GO_TO_ROOT; /* We',
                          '                /* When we are in the main menu')
                + 'return previous_browser; }\n'
                + section(files, 'int ft_load(struct tree_context*', '    if (c->out_of_tree')
                + 'return 0; }\n'
                + 'static bool listed(const char *directory, struct item *entry) {\n'
                + 'bool dir_attr = true; do {\n#ifdef INNIOASIS_Y2\n'
                + section(files, '        if (dir_attr && !y2_catalog_ready())', '        /* filter out dotfiles')
                + 'return true; } while (0); return false; }\n'
                + 'static bool entered(const char *buf) { bool rc = false;\n#ifdef INNIOASIS_Y2\n'
                + section(files, '    if (y2_catalog_hidden(buf))', '    if (file_attr & ATTR_DIRECTORY)')
                + 'return true; }\n'
                + function(tree, 'static bool y2_browser_lost(')
                + 'static int after_input(int button) {\n#ifdef INNIOASIS_Y2\n'
                + after_input + 'return button; }\n'
                + 'static int after_browse(struct browser *tc) {\n#ifdef INNIOASIS_Y2\n'
                + after_browse + 'return -99; }\n')
            exe = tmp / 'card'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                            'tests/c/y2_card_test.c', '-o', exe], cwd=ROOT, check=True)
            yield exe

    def test_loss_and_boot_guards(self):
        with self.boot_harness() as exe:
            subprocess.run([exe], cwd=exe.parent, check=True, timeout=5)

    def test_loss_during_database_search_and_commit(self):
        cache = (APPS / 'tagcache.c').read_text()
        header = (APPS / 'tagcache.h').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'search.inc').write_text(
                section(header, 'struct tagcache_seeklist_entry {', '#ifdef __PCTOOL__')
                + function(cache, 'bool tagcache_available(')
                + function(cache, 'bool tagcache_is_usable(')
                + function(cache, 'static bool check_event_queue(')
                + function(cache, 'void tagcache_commit_finalize(')
                + function(cache, 'void tagcache_search_finish(')
                + function(cache, 'bool tagcache_search(')
                + function(cache, 'static bool build_lookup_list(')
                + function(cache, 'static bool get_next(')
                + function(cache, 'bool tagcache_get_next('))
            exe = tmp / 'search'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                            'tests/c/y2_card_search_test.c', '-o', exe], cwd=ROOT, check=True)
            for signal in ('master', 'index', 'filter', 'row', 'commit'):
                with self.subTest(signal=signal):
                    subprocess.run([exe, signal], cwd=tmp, check=True, timeout=5)

    def test_invalidation_order(self):
        cache = (APPS / 'tagcache.c').read_text()
        thread = function(cache, 'static void tagcache_thread(void)\n{')
        init = function(cache, 'void tagcache_init(void)\n{')
        self.assertLess(init.index('y2_prepare_database()'), init.index('create_thread('))
        self.assertLess(thread.index('y2_card_present()'), thread.index('commit();'))
        root = (APPS / 'root_menu.c').read_text()
        db = section(root, 'case GO_TO_DBBROWSER:', 'filter = SHOW_ID3DB')
        self.assertLess(db.index('y2_database_unavailable()'), db.index('tagcache_is_usable()'))
        tree = (APPS / 'tree.c').read_text()
        loop = section(tree, 'while(tc.browse && tc.is_browsing)', 'gui_synclist_do_button(&tree_lists')
        self.assertLess(loop.index('get_action('), loop.index('y2_browser_lost('))
