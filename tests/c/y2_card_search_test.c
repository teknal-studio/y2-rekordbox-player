/* Replay a successful I/O completion just after loss. Exercise Rockbox's
 * search, filtering, commit and close paths with a one-row local index. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define Y2_CARD_DATABASE
#define DB_DISABLED (!tagcache_available())
#define TAG_COUNT 2
#define TAGCACHE_IS_NUMERIC(t) ((t) == 1)
#define TAGCACHE_MAX_FILTERS 1
#define TAGCACHE_MAX_CLAUSES 1
#define SEEK_LIST_SIZE 2
#define FLAG_DELETED 1
#define logf(...) ((void)0)
#define yield() ((void)0)
#define add_uniqbuf(...) true
#define check_clauses(...) true
#define itoa_buf(...) assert(false)
#define str_setlen(buf, n) ((buf)[n] = '\0')
#define open_files(tcs, tag) ((tcs)->idxfd[tag] >= 0)

struct queue_event { int id; };
enum { Q_STOP_SCAN, SYS_POWEROFF, SYS_REBOOT, SYS_USB_CONNECTED };
#define queue_peek(q, event) false
struct tagcache_header { int entry_count; };
struct master_header { struct tagcache_header tch; };
struct index_entry { int flag, tag_seek[TAG_COUNT]; };
struct tagfile_entry { int tag_length, idx_id; };
enum { e_SUCCESS, e_SUCCESS_LEN_ZERO, e_ENTRY_SIZEMISMATCH, e_TAG_TOOLONG, e_TAG_SIZEMISMATCH };
static struct { bool initialized, ready, readyvalid; int commit_step; } tc_stat;
static int read_lock, write_lock, master, index_fd, late_reads;
static bool card_db_enabled = true, lost;
static const char *signal;

static bool y2_card_present(void) { return !lost; }
static bool y2_card_lost(void) { return lost; }
static void complete(const char *operation)
{
    if (lost) late_reads++;
    if (!strcmp(signal, operation)) lost = true;
}

static int open_master_fd(struct master_header *hdr, bool writable)
{
    assert(writable);
    master = open("master", O_RDWR);
    assert(read(master, hdr, sizeof(*hdr)) == sizeof(*hdr));
    complete("master");
    return master;
}

static int open_tag_fd(struct tagcache_header *hdr, int tag, bool writable)
{
    assert(!tag && !writable);
    if (lost) return -1;
    index_fd = open("titles", O_RDONLY);
    assert(read(index_fd, hdr, sizeof(*hdr)) == sizeof(*hdr));
    complete("index");
    return index_fd;
}

static ssize_t read_index_entries(int fd, struct index_entry *entry, int count)
{
    assert(count == 1);
    ssize_t n = read(fd, entry, sizeof(*entry));
    complete("filter");
    return n;
}

static int read_tagfile_entry_and_tag(int fd, struct tagfile_entry *entry, char *buf, long size)
{
    assert(size > 1 && read(fd, buf, 1) == 1);
    entry->tag_length = 1;
    entry->idx_id = 0;
    complete("row");
    return e_SUCCESS;
}

static bool check_all_headers(void) { complete("commit"); return true; }
#include "search.inc"

static void mount_card(char title)
{
    struct master_header header = {{1}};
    struct index_entry row = {0, {sizeof(header.tch), 0}};
    FILE *f = fopen("master", "wb");
    assert(f && fwrite(&header, sizeof(header), 1, f) == 1);
    assert(fwrite(&row, sizeof(row), 1, f) == 1);
    fclose(f);
    f = fopen("titles", "wb");
    assert(f && fwrite(&header.tch, sizeof(header.tch), 1, f) == 1);
    fputc(title, f);
    fclose(f);
    lost = false;
    tc_stat.initialized = true;
    master = index_fd = -1;
    tagcache_commit_finalize();
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    signal = argv[1];
    mount_card('A');
    struct tagcache_search search;
    char buf[4];
    if (tagcache_search(&search, 0))
    {
        assert(!lost);
        search.filter_count = 1;
        search.filter_tag[0] = 1;
        assert(!tagcache_get_next(&search, buf, sizeof(buf)));
        tagcache_search_finish(&search);
    }
    assert(lost && check_event_queue() && !tagcache_is_usable());
    assert(!late_reads && !write_lock);
    if (master >= 0) assert(fcntl(master, F_GETFD) == -1 && errno == EBADF);
    if (index_fd >= 0) assert(fcntl(index_fd, F_GETFD) == -1 && errno == EBADF);
    assert(!tagcache_search(&search, 0));
    if (!strcmp(signal, "commit")) assert(tc_stat.readyvalid && !tc_stat.ready);

    signal = "none";
    mount_card('B');
    assert(!check_event_queue() && tagcache_is_usable());
    assert(tagcache_search(&search, 0));
    assert(tagcache_get_next(&search, buf, sizeof(buf)) && !strcmp(buf, "B"));
    assert(!tagcache_get_next(&search, buf, sizeof(buf)));
    tagcache_search_finish(&search);
    assert(!write_lock);
}
