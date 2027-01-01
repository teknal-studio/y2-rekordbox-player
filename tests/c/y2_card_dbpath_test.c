/* Run tagcache startup and the commit plugin's path selection on host files. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define ROCKBOX_DIR "internal"
#define MAX_PATH 256
#define TAG_COUNT 2
#define TAGCACHE_IS_NUMERIC(i) ((i) == 1)
static struct tagcache_stat {
    char db_path[64];
    bool initialized, readyvalid;
} tc_stat;
static struct master_header { int dummy; } current_tcmh;
static int filenametag_fd, write_lock, read_lock;
static struct preferences { char tagcache_db_path[64]; } global_settings = { "custom/" };
static bool queued, started, rebuild;
#define mutex_init(...) ((void)0)
#define queue_init(...) (queued = true)
#define create_thread(...) (started = queued)
#define queue_post(queue, event, data) (rebuild = started)
#define strmemccpy(dst,src,n) snprintf(dst, n, "%s", src)
#undef strlcpy
#define strlcpy strmemccpy

#ifdef INNIOASIS_Y2
static bool present, reset, cleaned;
static bool y2_card_present(void) { return present; }
static bool y2_card_lost(void) { return false; }
static bool y2_reset_database(void) { return reset; }
static bool y2_card_database_clean(void) { cleaned = true; return true; }
#endif

static bool exists(const char *path) { return !access(path, F_OK); }
static struct {
    struct preferences *global_settings;
    bool (*dir_exists)(const char *);
} api = { &global_settings, exists };
#define rb (&api)
#include "dbpath.inc"

int main(int argc, char **argv)
{
    assert(argc == 2);
#ifdef INNIOASIS_Y2
    const char *expected = ROCKBOX_DIR;
    present = strcmp(argv[1], "absent") != 0;
    reset = strcmp(argv[1], "reuse") != 0;
#else
    const char *expected = "custom/";
#endif
    if (!strcmp(argv[1], "plugin")) {
        commit_plugin_path();
    } else {
        tagcache_init();
        tagcache_rebuild();
#ifdef INNIOASIS_Y2
        assert(tagcache_available() == present);
        assert(cleaned == reset);
        assert(queued == present && started == present && rebuild == present);
#else
        assert(queued && started && rebuild);
#endif
    }
    assert(!strcmp(tc_stat.db_path, expected));
    assert(!strcmp(rb->global_settings->tagcache_db_path, "custom/"));
    return 0;
}
