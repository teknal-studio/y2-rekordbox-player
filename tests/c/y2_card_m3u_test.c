#include <alloca.h>
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

struct playlist_info {
    int fd, control_fd, amount, max_playlist_size, dirlen;
    unsigned long indices[2];
    bool utf8;
    const char *filename;
};
static const char *eject_at;
static bool lost, locked;
static int opens, seeks, reads, closes;
static bool y2_card_lost(void) { return lost; }
static void inject(const char *phase) {
    assert(locked && !y2_card_lost());
    lost = !strcmp(eject_at, phase);
}
static void playlist_write_lock(struct playlist_info *pl) {
    assert(!locked && pl);
    locked = true;
    inject("lock");
}
static void playlist_write_unlock(struct playlist_info *pl) {
    assert(locked && pl);
    locked = false;
}
static int open_utf8(const char *name, int flags) {
    assert(name && !flags);
    inject("open");
    opens++;
    return 7;
}
static off_t lseek(int fd, off_t pos, int whence) {
    assert(fd == 7 && (whence == SEEK_CUR || whence == SEEK_SET));
    inject(seeks++ == 0 ? "bom" : "seek");
    return pos;
}
static ssize_t read(int fd, char *dst, size_t len) {
    assert(fd == 7 && len >= 6);
    if (!strcmp(eject_at, "error")) {
        inject("error");
        return -1;
    }
    inject("chunk"); /* return a successful first chunk even after loss */
    if (reads++) return 0;
    memcpy(dst, "A.mp3\n", 6);
    return 6;
}
static void close(int fd) { assert(locked && fd == 7); closes++; }
#define O_RDONLY 0
#define MAX_PATH 128
#define PLAYLIST_INSERT_TYPE_MASK 0x80000000
#define PLAYLIST_SEEK_MASK 0x7fffffff
#define HZ 100
#define current_tick 0UL
#define TIME_AFTER(a,b) ((long)(b) - (long)(a) < 0)
#define dc_init_filerefs(...) ((void)0)
#define splash(...) abort()
#define notify_buffer_full() abort()
#define notify_control_access_error() abort()
#define notify_access_error() abort()
#define NOTEF(...) ((void)0)
#define MIN(a,b) ((a)<(b)?(a):(b))
#define USB_INSERTED 1
#define usb_detect() 0
#define convert_m3u_name(src,n,len,tmp) ((void)(tmp), (n))
#define format_track_path(dst,src,...) (strcpy(dst,src), 0)
#include "playlist.inc"

int main(int argc, char **argv) {
    assert(argc == 3);
    eject_at = argv[2];
    bool index = !strcmp(argv[1], "index");
    struct playlist_info pl = { .fd = -1, .filename = "A.m3u",
                                .amount = index ? 0 : 1, .max_playlist_size = 2 };
    if (!strcmp(eject_at, "lock")) {
        pl.fd = 7; /* already open when this thread acquires the lock */
        opens = 1;
    }
    char buf[32];
    int result = index ? add_indices_to_playlist(&pl, buf, sizeof(buf))
                       : get_track_filename(&pl, 0, buf, sizeof(buf));
    assert(!locked);
    if (!strcmp(eject_at, "none")) {
        assert(result == 0 && pl.amount == 1 && pl.fd == 7 && !closes);
        assert(index || !strcmp(buf, "A.mp3\n"));
    } else {
        assert(lost && result < 0 && pl.fd == -1 && closes == opens);
        assert(index ? !pl.amount : !buf[0]);
        assert(reads == !strcmp(eject_at, "chunk"));
    }
}
