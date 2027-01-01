#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/stat.h>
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
#define DEBUGF(...) ((void)0)
#define MIN(a,b) ((a) < (b) ? (a) : (b))
#define open_utf8(path, flags) open_playlist(path, flags)
static int open_playlist(const char *path, int flags)
{
    assert(!lost && !strcmp(path, "/sdcard/personal.m3u8"));
    return open("personal.m3u8", flags);
}
static size_t test_strlcpy(char *dst, const char *src, size_t size)
{
    if (size) snprintf(dst, size, "%s", src);
    return strlen(src);
}
#define strlcpy test_strlcpy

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
#include "y2_card_resume.h"

static void reload_resume_status(void)
{
    memset(&global_status, 0, sizeof(global_status));
    FILE *saved = fopen(RESUMEFILE, "r");
    assert(saved && fscanf(saved, "PVS: %d BRS: %d IDX: %d", &global_status.last_screen,
                           &global_status.last_browser, &global_status.resume_index) == 3);
    fclose(saved);
}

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
    reload_resume_status();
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
    const char saved[] = "P:6:/storage/sdcard1/Music:\nA:0:-1:A.mp3\n";
    FILE *queue = fopen(PLAYLIST_CONTROL_FILE, "w");
    assert(queue && fputs(saved, queue) >= 0 && !fclose(queue));
    global_status.resume_index = 42;
    boot_queue();
    assert(!y2_prepare_database() && !bound && !tagcache_is_usable());
    assert(y2_initial_screen(GO_TO_WPS) == GO_TO_ROOT);
    assert(playlist_resume() == -1);
    assert(y2_initial_screen(GO_TO_DBBROWSER) == GO_TO_ROOT);
    arrived_at_root();

    // The same owner is verified on the next start.
    present = true;
    boot_queue();
    assert(y2_prepare_database() && !bound && db_file_exists(TAGCACHE_FILE_MASTER));
    assert(global_status.resume_index == 42 && y2_initial_screen(GO_TO_WPS) == GO_TO_WPS);
    char track[sizeof(saved)];
    queue = fopen(PLAYLIST_CONTROL_FILE, "r");
    assert(queue && fread(track, 1, strlen(saved), queue) == strlen(saved));
    assert(!memcmp(track, saved, strlen(saved)));
    fclose(queue);
    present = false;
}

static void save_file(const char *name, const char *text)
{
    FILE *f = fopen(name, "w");
    assert(f && fputs(text, f) >= 0 && !fclose(f));
}

static void test_resume(const char *mode)
{
    const char *internal = "P:6:/sdcard/Music:\nA:0:-1:a.mp3\n"
                           "Q:1:0:/storage/sdcard0/Music/b.mp3\n";
    const char *card = "P:6::\nA:0:-1:/storage/sdcard1/Music/a.mp3\n";
    reset = true; /* An ordinary boot with confirmed absence, no removal. */
    init_resume();
    global_status.resume_index = 1;
    save_file(PLAYLIST_CONTROL_FILE, internal);
    if (!strcmp(mode, "stop")) {
        check_resume("/sdcard/Music/a.mp3", "/storage/sdcard0/Music/b.mp3");
        lost = true;
        assert(playlist_resume() == -1);
        return;
    }
    if (!strcmp(mode, "restart")) {
        global_status.last_screen = GO_TO_WPS;
        assert(y2_save_card_status());
        reload_resume_status();
        boot_queue();
        assert(db_file_exists(PLAYLIST_CONTROL_FILE) && global_status.resume_index == 1);
        assert(y2_initial_screen(global_status.last_screen) == GO_TO_WPS);
        assert(y2_initial_screen(GO_TO_DBBROWSER) == GO_TO_ROOT && !tagcache_is_usable());
        check_resume("/sdcard/Music/a.mp3", "/storage/sdcard0/Music/b.mp3");
        return;
    }
    if (!strcmp(mode, "playlist")) {
        save_file("personal.m3u8", "#EXTM3U\r\na.mp3\r\n/sdcard/b.mp3");
        save_file(PLAYLIST_CONTROL_FILE, "P:6:/sdcard:personal.m3u8\n");
        boot_queue();
        check_resume("/sdcard/a.mp3", "/sdcard/b.mp3");
        save_file("personal.m3u8", "a.mp3\n/storage/sdcard1/b.mp3\n");
        assert(playlist_resume() == -1);
        boot_queue();
        assert(global_status.resume_index == -1 && db_file_exists("personal.m3u8"));
        return;
    }
    if (!strcmp(mode, "paths")) {
        const char *blocked[] = {
            "P:6:/mnt/media_rw/sdcard1:card.m3u8\n",
            "P:6:/sdcard/Rekordbox Playlists:export.m3u8\n",
            "P:6:/sdcard:\nA:0:-1:a.mp3\nQ:1:0:/storage/sdcard1/b.mp3\n",
            "P:6::\nA:0:-1:/sdcard/../storage/sdcard1/b.mp3\n",
            "P:6::\nA:0:-1:/storage/sdcard01/b.mp3\n",
            "P:6::\nA:0:-1:/sdcard/b.mp3",
        };
        for (unsigned i = 0; i < sizeof(blocked)/sizeof(blocked[0]); ++i) {
            save_file(PLAYLIST_CONTROL_FILE, blocked[i]);
            assert(playlist_resume() == -1);
        }
        /* A late card entry in a long dynamic playlist must still block it. */
        FILE *queue = fopen(PLAYLIST_CONTROL_FILE, "w");
        assert(queue && fputs("P:6::\n", queue) >= 0);
        for (int i = 0; i < 120; ++i)
            assert(fprintf(queue, "A:%d:-1:/mnt/media_rw/sdcard0/%d.mp3\n", i, i) > 0);
        assert(!fclose(queue) && playlist_y2_internal_queue());
        queue = fopen(PLAYLIST_CONTROL_FILE, "a");
        assert(queue && fputs("Q:120:-1:/storage/sdcard1/b.mp3\n", queue) >= 0);
        assert(!fclose(queue) && playlist_resume() == -1);
        return;
    }
    assert(!strcmp(mode, "card"));
    save_file(PLAYLIST_CONTROL_FILE, card);
    assert(playlist_resume() == -1);
    boot_queue();
    assert(global_status.resume_index == -1 && !db_file_exists(PLAYLIST_CONTROL_FILE));
    present = interrupted = true;
    global_status.resume_index = 0;
    save_file(PLAYLIST_CONTROL_FILE, card);
    boot_queue();
    assert(global_status.resume_index == -1 && !db_file_exists(PLAYLIST_CONTROL_FILE));
    assert(y2_initial_screen(GO_TO_WPS) == GO_TO_ROOT && playlist_resume() == -1);
    arrived_at_root();
    save_file(PLAYLIST_CONTROL_FILE, card); /* fresh selection on B */
    global_status.resume_index = 0;
    assert(playlist_resume() == 0);
}

int main(int argc, char **argv)
{
    if (argc == 2) {
        test_resume(argv[1]);
        return 0;
    }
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
