#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include "y2_card.h"

#define A "0123456789abcdef0123456789abcdef"
#define B "abcdef0123456789abcdef0123456789"
#define CID "sys/disk/device/cid"

static void put(const char *path, const char *data)
{
    FILE *f = fopen(path, "w");
    assert(f && fputs(data, f) >= 0 && !fclose(f));
}

static int scans;
static bool success, interrupt, stop_process;
static void mount_card(int generation, const char *cid);

static bool build(const char *path, const char *previous, bool update)
{
    assert(!update);
    (void)previous;
    scans++;
    char file[256];
    snprintf(file, sizeof(file), "%s/mock.index", path);
    if (stop_process) {
        snprintf(file, sizeof(file), "%s/database_tmp.tcd", path);
        put(file, "unfinished");
        _exit(0); /* No worker cleanup, as on power loss. */
    }
    put(file, "complete");
    y2_card_progress(3, 2, 10);
    if (interrupt) {
        interrupt = false;
        mount_card(3, B);
        assert(y2_card_cancelled());
        y2_card_progress(7, 8, 10);
    }
    return success;
}

static void mount_card(int generation, const char *cid)
{
    put(CID, cid);
    char cwd[512];
    y2_card_mount(generation, true, getcwd(cwd, sizeof(cwd)));
    y2_card_work(build);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "identity")) {
        char id[33];
        assert(!y2_card_id(id));
        put(CID, "0123456789ABCDEF0123456789ABCDEF\n");
        assert(y2_card_id(id) && !strcmp(id, A));
        put(CID, A "x");
        assert(!y2_card_id(id));
        put(CID, "00000000000000000000000000000000");
        assert(!y2_card_id(id));
        put(CID, B);
        put("sys/disk/device/type", "MMC");
        assert(!y2_card_id(id));
        put("sys/disk/device/type", "SD");
        put("mountinfo", "3 1 179:9 / /mnt/media_rw/sdcard1 rw\n"
                         "4 1 179:9 / /mnt/media_rw/sdcard1 rw\n");
        assert(!y2_card_id(id));
    } else if (!strcmp(argv[1], "stop-first") || !strcmp(argv[1], "enroll")) {
        put("database_tmp.tcd", "legacy");
        mount_card(1, A);
        assert(y2_card_prompt() && scans == 0);
        assert(!access("database_tmp.tcd", F_OK));
        stop_process = !strcmp(argv[1], "stop-first");
        success = true;
        assert(y2_card_request(1, false));
        y2_card_work(build);
        assert(!stop_process && y2_card_ready() && scans == 1);
        assert(access("y2-db/" A "/0/database_tmp.tcd", F_OK) != 0);
    } else if (!strcmp(argv[1], "stop-rescan")) {
        stop_process = true;
        mount_card(1, A);
        assert(0 && "expected automatic rescan after restart");
    } else if (!strcmp(argv[1], "marker-write-failure")) {
        /* Force recording the next slot to fail after a successful build. */
        assert(!mkdir("y2-db/" A "/pending", 0700));
        success = true;
        mount_card(1, A);
        assert(scans == 1 && y2_card_state(NULL) == Y2_FAILED);
        assert(!y2_card_ready() && !y2_card_prompt());
        assert(!access("y2-db/" A "/0/mock.index", R_OK));
        assert(!rmdir("y2-db/" A "/pending"));
    } else if (!strcmp(argv[1], "restart")) {
        success = true;
        mount_card(1, A);
        assert(scans == 1 && y2_card_ready());
        assert(!access("y2-db/" A "/1/mock.index", R_OK));
        assert(access("y2-db/" A "/1/database_tmp.tcd", F_OK) != 0);
        assert(!access("database_tmp.tcd", F_OK));
    } else if (!strcmp(argv[1], "superseded")) {
        mount_card(1, A);
        success = true;
        assert(y2_card_request(1, false));
        y2_card_work(build);
        interrupt = true;
        mount_card(2, A);
        assert(!y2_card_ready());
        y2_card_work(build);
        assert(y2_card_prompt());
        mount_card(4, A);
        assert(y2_card_ready() && scans == 3);
        mount_card(4, A);
        assert(scans == 3);
    } else if (!strcmp(argv[1], "changed")) {
        mount_card(1, A);
        success = true;
        put(CID, B); /* replaced before Android delivered the eject */
        assert(y2_card_request(1, false));
        y2_card_work(build);
        assert(!y2_card_ready() && scans == 0);
        mount_card(2, B);
        assert(y2_card_prompt());
        mount_card(3, "bad");
        put(CID, A); /* an anonymous session stays anonymous */
        assert(y2_card_request(3, false));
        y2_card_work(build);
        assert(y2_card_ready() && access("y2-db/" A "/current", F_OK) != 0);
    } else if (!strcmp(argv[1], "marker")) {
        mount_card(1, A);
        success = true;
        assert(y2_card_request(1, false));
        y2_card_work(build);
        put("y2-db/" A "/current", "invalid");
        mount_card(2, A);
        assert(y2_card_state(NULL) == Y2_FAILED);
        success = false;
        assert(y2_card_request(2, false));
        y2_card_work(build);
        assert(!access("y2-db/" A "/0/mock.index", R_OK) && scans == 1);
        put("y2-db/" A "/current", "v1:0\n");
        success = true;
        mount_card(3, A);
        assert(y2_card_ready() && scans == 2);
    } else if (!strcmp(argv[1], "failure")) {
        mount_card(1, A);
        success = true;
        assert(y2_card_request(1, false));
        y2_card_work(build);
        success = false;
        mount_card(2, A);
        assert(!y2_card_ready() && !y2_card_prompt());
        assert(!access("y2-db/" A "/0/mock.index", R_OK));
        success = true;
        mount_card(3, A);
        assert(y2_card_ready() && scans == 3);
    } else {
        assert(!strcmp(argv[1], "init"));
        mount_card(1, A);
        assert(!scans && y2_card_state(NULL) == Y2_NEW);
        mount_card(2, B);
        assert(!y2_card_request(1, false));
        assert(y2_card_request(2, false));
        y2_card_work(build);
        assert(scans == 1 && y2_card_prompt());
        mount_card(3, B);
        assert(scans == 1);
        success = true;
        assert(y2_card_request(3, false));
        y2_card_work(build);
        assert(y2_card_ready() && scans == 2);
        mount_card(4, A);
        assert(!y2_card_ready() && scans == 2);
        assert(y2_card_request(4, false));
        y2_card_work(build);
        mount_card(5, B);
        mount_card(6, A);
        assert(scans == 5 && y2_card_ready());
        mount_card(7, "bad");
        assert(scans == 5 && y2_card_request(7, false));
        y2_card_work(build);
        assert(y2_card_ready());
        mount_card(8, "bad");
        assert(scans == 6 && !y2_card_ready());
    }
}
