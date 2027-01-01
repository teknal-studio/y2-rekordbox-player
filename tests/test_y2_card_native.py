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
        playlist = (APPS / 'playlist.c').read_text()
        commands = (APPS / 'playlist.h').read_text()
        firmware = APPS.parent / 'firmware'
        path = (firmware / 'common/pathfuncs.c').read_text()
        path_header = (firmware / 'export/pathfuncs.h').read_text()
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
                section(path_header, '#define PATH_SEPCH', '#ifndef ROOT_VOLUME')
                + section(path_header, '#define GOBBLE_PATH_SEPCH', '/* return a pointer to the character following a path component')
                + function(path_header, 'static inline bool path_is_absolute(')
                + function(path, 'int path_strip_drive(')
                + function(path, 'void path_correct_separators(')
                + function(path, 'void path_remove_dot_segments (')
                + function(path, 'size_t path_append_ex(')
                + function(path, 'size_t path_append(')
                + function(cache, 'static bool y2_retire_db_file(')
                + function(cache, 'static bool y2_prepare_database(')
                + function(cache, 'bool tagcache_is_usable(')
                + function(root, 'static bool y2_database_unavailable(')
                + function(catalog, 'static bool y2_generated_catalog(')
                + function(catalog, 'bool y2_catalog_hidden(')
                + function(catalog, 'static bool y2_catalog_unavailable(')
                + section(commands, '#define PLAYLIST_FLAG_DIRPLAY', 'struct playlist_info')
                + function(playlist, 'static ssize_t format_track_path(')
                + function(playlist, 'static enum playlist_command pl_cmds_start(')
                + function(playlist, 'static enum playlist_command pl_cmds_run(')
                + section(playlist, 'static bool y2_internal_path(', '\n#endif')
                + function(root, 'static int y2_initial_screen(')
                + function(settings, 'static bool settings_write_config(')
                + function(settings, 'bool y2_save_card_status(')
                + 'static void boot_queue(void) {\n'
                + section(main, '    if (y2_reset_database()', '    y2_boot_event(Y2_BOOT_DATABASE,')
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
            (tmp / 'resume.inc').write_text(
                section(commands, 'struct playlist_info\n{', 'struct playlist_track_info')
                + section(playlist, '#define PLAYLIST_CONTROL_FILE_LTS_VERSION', 'static struct playlist_info on_disk_playlist')
                + function(playlist, 'static int pl_open_playlist(')
                + function(playlist, 'static void pl_close_fd(')
                + function(playlist, 'static void pl_close_playlist(')
                + function(playlist, 'static void pl_close_control(')
                + function(playlist, 'static bool is_m3u8_name(')
                + function(playlist, 'static int rotate_index(')
                + function(playlist, 'static void update_playlist_filename_unlocked(')
                + function(playlist, 'static void empty_playlist_unlocked(')
                + function(playlist, 'static int add_indices_to_playlist(')
                + function(playlist, 'static int add_track_to_playlist_unlocked(')
                + function(playlist, 'static int get_track_filename(')
                + function(playlist, 'int playlist_resume(void)\n{')
                + function(playlist, 'void playlist_resume_track('))
            exe = tmp / 'card'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                            'tests/c/y2_card_test.c', '-o', exe], cwd=ROOT, check=True)
            yield exe

    def test_loss_and_boot_guards(self):
        with self.boot_harness() as exe:
            subprocess.run([exe], cwd=exe.parent, check=True, timeout=5)

    def test_queue_resume_without_card(self):
        with self.boot_harness() as exe:
            for mode in ('stop', 'restart', 'playlist', 'paths', 'card'):
                with self.subTest(mode=mode):
                    subprocess.run([exe, mode], cwd=exe.parent, check=True, timeout=5)

    def test_saved_database_directory(self):
        cache = (APPS / 'tagcache.c').read_text()
        plugin = (APPS / 'plugins/tagcache/tagcache.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'dbpath.inc').write_text(
                section(cache, '#if defined(INNIOASIS_Y2) && !defined(PLUGIN)', '/* Allow a little drift')
                + section(cache, '#define TAGCACHE_FILE_TEMP ', '/* Flags */')
                + '#ifdef Y2_CARD_DATABASE\n'
                + function(cache, 'static bool y2_retire_db_file(')
                + function(cache, 'static bool y2_prepare_database(')
                + '#endif\n'
                + function(cache, 'void tagcache_init(void)\n{')
                + function(cache, 'bool tagcache_rebuild(void)\n{')
                + 'static void commit_plugin_path(void) {\n'
                + section(plugin, '    filenametag_fd = -1;', '    tc_stat.initialized = true;')
                + '}\n')
            files = ('database_idx.tcd', 'database_tmp.tcd', 'database_state.tcd',
                     'database_0.tcd', 'personal.m3u8')
            for target in ('Y2', 'Y1'):
                exe = tmp / target
                subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I', tmp,
                                '-DINNIOASIS_' + target, 'tests/c/y2_card_dbpath_test.c',
                                '-o', exe], cwd=ROOT, check=True)
                for mode in ('reset', 'reuse', 'absent', 'plugin'):
                    with self.subTest(target=target, mode=mode):
                        work = tmp / (target + '-' + mode)
                        for folder in ('internal', 'custom'):
                            (work / folder).mkdir(parents=True)
                            for name in files:
                                (work / folder / name).write_bytes((folder + name).encode())
                        subprocess.run([exe, mode], cwd=work, check=True, timeout=5)
                        for folder in ('internal', 'custom'):
                            clean = target == 'Y2' and folder == 'internal' and mode in ('reset', 'absent')
                            expected = ('personal.m3u8',) if clean else files
                            self.assertEqual({p.name: p.read_bytes() for p in (work / folder).iterdir()},
                                             {name: (folder + name).encode() for name in expected})

    def test_set_as_directory_menu(self):
        source = (APPS / 'onplay.c').read_text()
        menu = section(source, 'static bool set_catalogdir(void)', 'static int onplaymenu_callback(')
        for target in ('Y2', 'Y1'):
            with self.subTest(target=target):
                code = subprocess.run(['cc', '-E', '-P', '-x', 'c', '-DHAVE_TAGCACHE',
                                       '-DINNIOASIS_' + target, '-'], input=menu,
                                      text=True, capture_output=True, check=True).stdout
                self.assertEqual('set_databasedir_item' in code, target == 'Y1')
                self.assertIn('&set_catalogdir_item', code)
                self.assertIn('&set_startdir_item', code)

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
