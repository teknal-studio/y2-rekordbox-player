/* Fake only the filesystem, codec and support functions. No physical card. */
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define INNIOASIS_Y2
#define USE_JPEG_COVER
#define MAX_PATH 260
#define MIN(a,b) ((a) < (b) ? (a) : (b))
#define ROCKBOX_DIR "/.rockbox"
#define DEBUGF(...)
#define logf(...)
#define METADATA_CLOSE_FD_ON_EXIT 1
#define METADATA_EXCLUDE_ID3_PATH 2
#define fix_path_part(path, start, len) ((void)0)
#define strmemccpy(buf, src, size) snprintf(buf, size, "%s", src)
#undef strlcpy
#define strlcpy strmemccpy
#define wipe_mp3entry(id3) memset(id3, 0, sizeof(*id3))
struct dim { int width, height; };
struct mp3entry {
    char path[MAX_PATH];
    const char *album, *artist, *albumartist;
    int codectype, tracknum;
    bool has_embedded_cuesheet;
    struct { int pos; } embedded_cuesheet;
};
static const char *mode;
static bool lost, write_metadata_log = true;
#define y2_card_lost() lost
static int probes, opens, parses, seeks, closes, logs, writes, log_closes;
static bool at(const char *name) { return !strcmp(mode, name); }

static void strip_extension(char *dst, size_t n, const char *path)
{
    strmemccpy(dst, path, n);
    *strrchr(dst, '.') = 0;
}
static bool file_exists(const char *path)
{
    ++probes;
    if (at("probe") || at("match")) lost = true;
    return at("match") || strstr(path, "/folder.jpg");
}
static int fake_open(const char *path, int flags, ...)
{
    if (flags != O_RDONLY) {
        assert(!strcmp(path, "/metadata.log"));
        ++logs;
        if (at("log-open")) lost = true;
        return 8;
    }
    ++opens;
    if (at("open") || at("error")) lost = true;
    return at("error") ? -1 : 7;
}
static void fake_close(int fd)
{
    if (fd == 7) ++closes;
    else { assert(fd == 8); ++log_closes; }
}
static void fake_write(int fd, const char *buf, size_t n)
{
    assert(fd == 8 && n == strlen(buf));
    ++writes;
    if (at("log-write")) lost = true;
}
#define open fake_open
#define close fake_close
#define lseek(fd, offset, whence) (++seeks)
#define write fake_write
static bool parse(int fd, struct mp3entry *id3)
{
    assert(fd == 7);
    ++parses;
    id3->tracknum = 42;
    if (at("parse") || at("borrow")) lost = true;
    return true;
}
static const struct afmt_entry {
    bool (*parse_func)(int, struct mp3entry *);
} codec = { parse };
#define get_afmt_entry(fmt) (&codec)
#include "media.inc"

int main(int argc, char **argv)
{
    assert(argc == 2);
    mode = argv[1];
    const char *path = "/storage/sdcard1/album/track.mp3";
    struct mp3entry id3 = { .album = "album", .artist = "artist" };
    strmemccpy(id3.path, path, sizeof(id3.path));
    if (at("probe") || at("match") || at("normal")) {
        char buf[MAX_PATH];
        struct dim size = { 80, 80 };
        assert(find_albumart(&id3, buf, sizeof(buf), &size) == at("normal"));
        if (at("normal")) assert(strstr(buf, "/folder.jpg"));
        else assert(probes == 1);
        if (!at("normal")) return 0;
    }
    lost = at("before") || at("owned");
    bool logging = at("normal") || at("log-open") || at("log-write");
    int fd = (at("borrow") || at("owned") || logging) ? 7 : -1;
    int flags = at("owned") ? METADATA_CLOSE_FD_ON_EXIT : 0;
    assert(get_metadata_afmt(&id3, fd, path, 1, flags) == at("normal"));
    assert(opens == (fd < 0 && !at("before")));
    assert(parses == (logging || at("parse") || at("borrow")));
    assert(closes == (at("parse") || at("open") || at("owned")));
    assert(seeks == logging && logs == logging && log_closes == logs);
    assert(writes == (at("normal") ? 2 : at("log-write") ? 1 : 0));
    assert(id3.tracknum == (at("normal") ? 42 : 0));
    return 0;
}
