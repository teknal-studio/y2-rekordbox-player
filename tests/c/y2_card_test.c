#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#define INNIOASIS_Y2
#define DB_DISABLED (!tagcache_available())
#define ROCKBOX_DIR "."
#define TAGCACHE_FILE_TEMP "database_tmp.tcd"
#define TAGCACHE_FILE_MASTER "database_idx.tcd"
#define TAGCACHE_STATEFILE "database_state.tcd"
#define PLAYLIST_CONTROL_FILE ".playlist_control"
#define TAGCACHE_FILE_INDEX "database_%d.tcd"
#define MAX_PATH 256
#define TAG_COUNT 2
#define TAGCACHE_IS_NUMERIC(n) ((n) == 1)
#define HZ 100
#define LANG_CATALOG_NO_PLAYLISTS "No playlists"
#define ID2P(x) (x)
enum {GO_TO_ROOT = -1, GO_TO_DBBROWSER = 1, GO_TO_PLAYLISTS_SCREEN, GO_TO_WPS};
static bool present, catalog, lost, reset, interrupted, bound;
static struct { bool initialized, ready; const char *db_path; } tc_stat = {true, true, "."};
static bool y2_card_present(void) { return present && !lost; }
static bool y2_card_lost(void) { return lost; }
static bool y2_catalog_ready(void) { return catalog && y2_card_present(); }
static bool y2_reset_database(void) { return reset; }
static bool y2_card_return_to_root(void) { return interrupted; }
static bool y2_card_database_clean(void) { bound = true; return true; }
static bool db_file_exists(const char *name) { FILE *f = fopen(name, "r"); if (f) fclose(f); return f != NULL; }
static const char *bad_remove, *bad_open;
static int try_remove(const char *name)
{
    if (bad_remove && !strcmp(name + 2, bad_remove)) { errno = EIO; return -1; }
    return remove(name);
}
static int try_open(const char *name, int flags, ...)
{
    if (bad_open && !strcmp(name + 2, bad_open)) { errno = EIO; return -1; }
    return open(name, flags, 0666);
}
#define remove try_remove
#define open try_open
static bool tagcache_available(void) { return y2_card_present(); }
static const char *message;
static void splash(int duration, const char *text) { assert(duration); message = text; }
enum { SHOW_ID3DB, SHOW_M3U, SHOW_ALL };
#define IS_SYSEVENT(key) ((key) < 0)
#define default_event_handler(key) assert(IS_SYSEVENT(key))
#define exit_to_new_screen(screen) (screen)
static int last_db_dirlevel, last_db_selection, last_ft_dirlevel = 5;
static struct browser {
    int *dirfilter;
    int dirlevel, selected_item, currtable, currextra;
} tc;
struct tree_context { const char *currdir; };
struct item { const char *d_name; };
#define path_append(buf, dir, file, n) snprintf(buf, n, "%s/%s", dir, file)

/* Use the production config writer with only the three relevant settings. */
#define RESUMEFILE ".resume.cfg"
#define RESUMEFILE_TEMP RESUMEFILE ".new"
static struct { int last_screen, last_browser, resume_index, browse_last_folder; } global_status;
static struct { bool keep_directory; } global_settings;
enum { SETTINGS_SAVE_CHANGED, SETTINGS_SAVE_SOUND, SETTINGS_SAVE_THEME,
       SETTINGS_SAVE_EQPRESET, SETTINGS_SAVE_RESUMEINFO, SETTINGS_SAVE_ALL };
enum { F_RESUMESETTING = 1, F_SOUNDSETTING = 2, F_THEMESETTING = 4,
       F_EQSETTING = 8, F_DEPRECATED = 16 };
static const struct settings_list { const char *cfg_name; int *setting; int flags; } settings[] = {
    {"PVS", &global_status.last_screen, F_RESUMESETTING},
    {"BRS", &global_status.last_browser, F_RESUMESETTING},
    {"IDX", &global_status.resume_index, F_RESUMESETTING},
};
#define nb_settings 3
#define rbversion "test"
#define logf(...) ((void)0)
#define is_changed(setting) true
#define cfg_to_string(s, buf, n) snprintf(buf, n, "%d", *(s)->setting)
#define open_plugin_export(fd) ((void)0)
static bool short_write, sync_error;
#define fdprintf(fd, ...) (short_write ? 1 : dprintf(fd, __VA_ARGS__))
#define fsync(fd) (sync_error ? -1 : fsync(fd))
static void y2_card_root_reached(void) { interrupted = false; }
#include "card.inc"

static void test_previous_screen(void)
{
    interrupted = true;
    global_status.last_screen = global_status.last_browser = GO_TO_DBBROWSER;
    global_status.resume_index = 42;
    assert(y2_save_card_status());
    short_write = true;
    assert(arrived_at_root() == GO_TO_ROOT && interrupted);
    short_write = false;
    sync_error = true;
    assert(arrived_at_root() == GO_TO_ROOT && interrupted);
    sync_error = false;
    assert(arrived_at_root() == GO_TO_ROOT && !interrupted);
    // A second launch immediately reloads the persisted Previous Screen.
    reset = false;
    memset(&global_status, 0, sizeof(global_status));
    FILE *saved = fopen(RESUMEFILE, "r");
    assert(saved && fscanf(saved, "PVS: %d BRS: %d IDX: %d", &global_status.last_screen,
                           &global_status.last_browser, &global_status.resume_index) == 3);
    fclose(saved);
    assert(y2_initial_screen(global_status.last_screen) == GO_TO_ROOT);
    assert(global_status.last_browser == GO_TO_ROOT && global_status.resume_index == -1);
}

static void test_files(void)
{
    const char *aliases[] = {"/sdcard", "/storage/sdcard0", "/mnt/media_rw/sdcard0", "<HOME>"};
    for (int i = 0; i < 4; ++i) {
        char child[MAX_PATH];
        struct item mirror = {"Rekordbox Playlists"}, personal = {"Rekordbox Playlists Other"};
        path_append(child, aliases[i], "Rekordbox Playlists/nested", sizeof(child));
        struct tree_context browser = {child};
        catalog = false;
        assert(!listed(aliases[i], &mirror) && listed(aliases[i], &personal));
        assert(!entered(child) && ft_load(&browser, NULL) < 0);
        assert(ft_load(&browser, "/sdcard/Personal") == 0 && entered("/sdcard/Personal"));
        catalog = true;
        assert(listed(aliases[i], &mirror) && entered(child) && ft_load(&browser, NULL) == 0);
    }
}

static void test_pending_boot(void)
{
    // The receiver supplies present=false, reset=false before the first mount.
    FILE *queue = fopen(PLAYLIST_CONTROL_FILE, "w");
    assert(queue && fputs("A.mp3", queue) >= 0 && !fclose(queue));
    global_status.resume_index = 42;
    boot_queue();
    assert(!y2_prepare_database() && !bound && !tagcache_is_usable());
    assert(y2_initial_screen(GO_TO_WPS) == GO_TO_ROOT);
    assert(y2_initial_screen(GO_TO_DBBROWSER) == GO_TO_ROOT);
    arrived_at_root();

    // The same owner is verified on the next start.
    present = true;
    boot_queue();
    assert(y2_prepare_database() && !bound && db_file_exists(TAGCACHE_FILE_MASTER));
    assert(global_status.resume_index == 42 && y2_initial_screen(GO_TO_WPS) == GO_TO_WPS);
    char track[16];
    queue = fopen(PLAYLIST_CONTROL_FILE, "r");
    assert(queue && fgets(track, sizeof(track), queue) && !strcmp(track, "A.mp3"));
    fclose(queue);
    present = false;
}

int main(int argc, char **argv)
{
    if (argc > 1) {
        // Start with the flags passed to initCard by the USB receiver replay.
        assert(argc == 4);
        present = !strcmp(argv[1], "true");
        reset = !strcmp(argv[2], "true");
        interrupted = !strcmp(argv[3], "true");
        global_status.resume_index = 42;
        boot_queue();
        assert(y2_prepare_database() == present);
        if (interrupted) arrived_at_root();
        printf("%d\n", global_status.resume_index);
        return 0;
    }

    const char *files[] = {TAGCACHE_FILE_MASTER, TAGCACHE_FILE_TEMP, TAGCACHE_STATEFILE,
                           "database_0.tcd", "personal.m3u8", "database_changelog.txt"};
    for (int i = 0; i < 6; ++i) fclose(fopen(files[i], "w"));
    test_pending_boot();
    assert(!y2_prepare_database() && db_file_exists(TAGCACHE_FILE_TEMP));
    assert(y2_database_unavailable() && !strcmp(message, "No SD card inserted"));
    assert(y2_catalog_unavailable("/sdcard/Rekordbox Playlists/"));
    assert(!strcmp(message, "No SD card inserted"));
    assert(!y2_catalog_unavailable("/sdcard/Rekordbox Playlists Other"));
    assert(!y2_catalog_unavailable("/sdcard/My playlists"));
    present = reset = true;
    boot_queue();
    assert(!db_file_exists(PLAYLIST_CONTROL_FILE) && global_status.resume_index == -1);
    for (int i = 0; i < 4; ++i) {
        bad_remove = files[i];
        assert(!y2_prepare_database() && !bound && db_file_exists(files[i]));
        bad_remove = NULL;
        bad_open = files[i];
        assert(!y2_prepare_database() && !bound);
        bad_open = NULL;
    }
    assert(y2_prepare_database() && bound);
    for (int i = 0; i < 6; ++i) assert(db_file_exists(files[i]) == (i >= 4));
    assert(y2_catalog_unavailable("/storage/sdcard0/Rekordbox Playlists"));
    assert(!strcmp(message, "No playlists"));
    test_files();
    assert(!y2_catalog_unavailable("/mnt/media_rw/sdcard0/Rekordbox Playlists"));
    assert(tagcache_is_usable());
    lost = true;
    assert(!tagcache_is_usable());
    // The same loop handles the database root, artist, album, tracks,
    // filtered results and nested playlist folders. No key is required.
    for (int depth = 0; depth <= 4; ++depth) {
        int filter = SHOW_ID3DB;
        tc = (struct browser){ &filter, depth, 7, 4, 2 };
        last_db_dirlevel = depth;
        last_db_selection = 7;
        assert(after_input(0) == GO_TO_ROOT);
        assert(after_input(42) == GO_TO_ROOT);
        assert(after_browse(&tc) == GO_TO_ROOT);
        assert(!last_db_dirlevel && !last_db_selection);
        assert(tc.dirlevel == last_ft_dirlevel && !tc.selected_item);
        assert(!tc.currtable && !tc.currextra);
        filter = SHOW_M3U;
        assert(after_input(0) == GO_TO_ROOT);
        filter = SHOW_ALL;
        assert(after_input(42) == 42);
    }
    assert(y2_initial_screen(GO_TO_DBBROWSER) == GO_TO_ROOT);
    assert(y2_catalog_unavailable("/sdcard/Rekordbox Playlists"));
    lost = false;
    interrupted = true;
    assert(y2_initial_screen(GO_TO_WPS) == GO_TO_ROOT);
    assert(y2_initial_screen(GO_TO_PLAYLISTS_SCREEN) == GO_TO_ROOT);
    interrupted = false;
    assert(y2_initial_screen(GO_TO_DBBROWSER) == GO_TO_DBBROWSER);
    test_previous_screen();
}
