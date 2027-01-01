/* Real scanner, sort, commit and history transfer, with a minimal host port. */
#include <assert.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <stdalign.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "y2_card.h"

#define Y2_DATABASE
#define INNIOASIS_Y2
#define MAX_PATH 260
#define BIT_N(n) (1UL << (n))
#define MIN(a,b) ((a)<(b)?(a):(b))
#define ALIGN_BUFFER(pos,left,alignment) do { while ((pos) % (alignment)) { (pos)++; (left)--; } } while(0)
#define NO_INLINE
#define DB_LOG(...)
#define logf(...)
#define cpu_boost(x)
#define yield()
#define do_timed_yield()
#define SHAREDBSS_ATTR
struct mutex { int unused; };
#define mutex_lock(m)
#define mutex_unlock(m)
#define register_storage_idle_func(callback)
#define USR_CANCEL (y2_write_failed || y2_card_cancelled())
#define check_event_queue() USR_CANCEL
#define PA_SEP_HARD 0
#define strmemccpy(dest,src,n) snprintf(dest,n,"%s",src)
#define mkdir(path) mkdir(path,0700)
#define open_pathfmt(buf,n,flags,...) (snprintf(buf,n,__VA_ARGS__),open(buf,flags,0600))
#define file_exists(path) (access(path,R_OK)==0)
#define dir_exists(path) file_exists(path)
#define is_dotdir_name(p) (!strcmp(p,".") || !strcmp(p,".."))
#define ATTR_LINK 2
#define ATTR_DIRECTORY 1
#define AFMT_UNKNOWN 0
#define probe_file_format(p) (strstr(p,".mp3") != NULL)
#define METADATA_EXCLUDE_ID3_PATH 0
#define crc_32(ptr,n,seed) ((seed)*33u + *(ptr))
#define find_entry_disk(...) (-1)
#define delete_entry(...) false

static bool y2_write_failed, y2_committed, short_write;
static ssize_t host_write(int fd, const void *data, size_t n)
{
    if (short_write) return write(fd,data,n-1);
    return write(fd,data,n);
}
#define write host_write

/* Inject one failure per scan. Permission bits alone are unreliable when
 * running the harness as root in the build image. */
static int stat_error, open_error, read_error, metadata_error;
static const char *blocked_dir = "card/private";

static DIR *host_opendir(const char *path)
{
    if (open_error && !strcmp(path, blocked_dir)) {
        errno = open_error;
        open_error = 0;
        return NULL;
    }
    return opendir(path);
}
#define opendir host_opendir

static struct dirent *host_readdir(DIR *dir)
{
    struct dirent *entry = readdir(dir);
    if (!entry && read_error) {
        errno = read_error;
        read_error = 0;
    }
    return entry;
}
#define readdir host_readdir

struct dirinfo { int attribute; long mtime; };
static struct dirinfo dir_get_info(DIR *dir, struct dirent *e)
{
    (void)dir;
    if (stat_error && !strcmp(e->d_name, ".android_secure")) {
        errno = stat_error;
        stat_error = 0;
        return (struct dirinfo){0};
    }
    return (struct dirinfo){e->d_type == DT_DIR ? ATTR_DIRECTORY :
                           e->d_type == DT_LNK ? ATTR_LINK : 0, 123};
}
static off_t ffilesize(int fd)
{
    struct stat st;
    assert(!fstat(fd, &st));
    return st.st_size;
}
static void path_append(char *p, int base, char *name, size_t n)
{
    (void)base;
    snprintf(p+1,n,"/%s",name);
}
struct mp3entry {
    int year, discnum, tracknum, length, bitrate;
    int64_t y2_mount;
    unsigned y2_database;
    long tagcache_idx, playcount, playtime, lastplayed, elapsed, offset;
    int rating, score;
    const char *path;
    char *title, *artist, *album, *genre_string, *composer, *comment, *albumartist, *grouping;
};
static bool get_metadata_afmt(struct mp3entry *info, int fd, const char *path, int type, int opts)
{
    (void)fd; (void)type; (void)opts;
    static char artist[64];
    if (metadata_error && !strcmp(path, "card/private.mp3")) {
        errno = metadata_error;
        metadata_error = 0;
        return false;
    }
    FILE *f = fopen(path, "r");
    if (!f) return false;
    assert(fgets(artist,sizeof(artist),f));
    fclose(f);
    *info = (struct mp3entry){.artist=artist,.title="Title",.length=100};
    return true;
}
void tagcache_commit_finalize(void);
int tagcache_get_max_commit_step(void);
static int generation, cancel_step = -1, last_step, tracks_seen;
static void progress(int tracks, int step, int maximum)
{
    y2_card_progress(tracks,step,maximum);
    struct y2_status s;
    y2_card_state(&s);
    assert(s.tracks == tracks && s.step == step && s.maximum == maximum);
    if (!step) {
        assert(s.phase == Y2_SCANNING);
        tracks_seen = tracks;
    } else {
        assert(s.phase == Y2_INDEXING && step <= maximum && tracks == tracks_seen);
        last_step = step;
    }
    if (step == cancel_step) {
        cancel_step = -1;
        y2_card_mount(++generation,false,"");
        assert(!y2_card_ready() && y2_card_cancelled());
    }
}
#define y2_card_progress progress
/* Run tagcache_thread on its own thread. At each of two precise points,
 * let the Android-side thread deliver events before Rockbox continues. */
#define HZ 100
enum { SYS_TIMEOUT = 100, SYS_POWEROFF, SYS_REBOOT, SYS_USB_CONNECTED };
struct queue_event { int id; };
#define tagcache_import_changelog() assert(0)
#define usb_acknowledge(...) assert(0)
#define usb_wait_for_disconnect(...) assert(0)
#define queue_post(...) assert(0 && "mount callbacks must not enter the Rockbox scheduler")
static int paused[2], resume_worker[2], wait_ticks;
static bool stop_at_ready;

static void pause_worker(char where)
{
    char cmd;
    assert(write(paused[1], &where, 1) == 1);
    assert(read(resume_worker[0], &cmd, 1) == 1);
    if (cmd == 'X')
        pthread_exit(NULL);
}

void y2_card_notify(void)
{
    if (stop_at_ready && y2_card_ready())
        pause_worker('R'); /* published, still finishing slot cleanup */
}

static void wait_for_event(struct queue_event *ev, int ticks)
{
    wait_ticks = ticks;
    pause_worker('I'); /* idle after all database work */
    ev->id = SYS_TIMEOUT;
}
#define queue_wait_w_tmo(q, ev, ticks) wait_for_event(ev, ticks)
#include "core.inc"
int tagcache_get_max_commit_step(void) { return SORTED_TAGS_COUNT+1; }

#define CID "sys/179:9/device/cid"
#define A "1123456789abcdef0123456789abcdef"
#define B "2123456789abcdef0123456789abcdef"
static void put(const char *name, const char *data)
{
    FILE *f = fopen(name,"w");
    assert(f && fputs(data,f)>=0 && !fclose(f));
}

static void mount_card(const char *cid)
{
    last_step = tracks_seen = 0;
    char dir[512];
    put(CID,cid);
    y2_card_mount(++generation,true,getcwd(dir,sizeof(dir)));
    y2_card_work(y2_build_database);
}

static void track(const char *name, const char *artist, int rating, int set)
{
    struct master_header h;
    struct tagcache_header t;
    struct index_entry idx;
    int master = open_master_fd(&h,true), paths = open_tag_fd(&t,tag_filename,false);
    int artists = open_tag_fd(&t,tag_artist,false);
    assert(master>=0 && paths>=0 && artists>=0);
    char path[TAGCACHE_BUFSZ];
    bool found = false;
    for (int i=0; i<h.tch.entry_count; ++i) {
        assert(read_index_entries(master,&idx,1)==sizeof(idx));
        assert(y2_filename(paths,&idx,path));
        if (strcmp(name,path)) continue;
        found = true;
        struct tagfile_entry e;
        assert(lseek(artists,idx.tag_seek[tag_artist],SEEK_SET)>=0);
        assert(read_tagfile_entry_and_tag(artists,&e,path,sizeof(path))==e_SUCCESS);
        assert(!strcmp(path,artist));
        assert(idx.tag_seek[tag_rating]==rating);
        assert(idx.tag_seek[tag_playcount]==rating*2);
        assert(idx.tag_seek[tag_lastoffset]==rating*123);
        if (set) {
            idx.tag_seek[tag_rating] = set;
            idx.tag_seek[tag_playcount] = set*2;
            idx.tag_seek[tag_lastoffset] = set*123;
            assert(lseek(master,-(off_t)sizeof(idx),SEEK_CUR)>=0);
            assert(write_index_entries(master,&idx,1)==sizeof(idx));
        }
    }
    close(paths); close(master); close(artists);
    assert(found);
}

/* Exercise the actual playback callbacks and command queue. Each card has
 * exactly one track here, so we only stub the path-to-index lookup and UI. */
struct track_event { struct mp3entry *id3; unsigned flags; };
struct tagcache_search { int idx_id; };
static struct { bool runtimedb, autoresume_enable; } global_settings = {true,true};
static struct mp3entry playing;
static int lookups;
static bool tagcache_find_index(struct tagcache_search *search, const char *path)
{
    ++lookups;
    search->idx_id = 0;
    return !strcmp(path,"card/song.mp3");
}
static long tagcache_get_numeric(struct tagcache_search *search, int tag)
{
    struct index_entry idx;
    assert(get_index(-1,search->idx_id,&idx,false));
    return tag == tag_virt_autoscore ? 0 : idx.tag_seek[tag];
}
static void swap_during_rating(int *rating)
{
    *rating = 9;
    mount_card(B);
    playing = (struct mp3entry){.path="card/song.mp3",.y2_mount=2,
                               .tagcache_idx=1,.y2_database=y2_card_ready()};
}
#define TEF_AUTO_SKIP 1
#define tagcache_search_finish(tcs)
#define audio_current_track() (&playing)
#define set_int_ex(label,unit,voice,value,...) swap_during_rating(value)
#define splash(...)
#include "callbacks.inc"

static void playback(void)
{
    playing = (struct mp3entry){.path="card/song.mp3",.y2_mount=1,.length=80000};
    struct track_event event = {&playing,0};
    tagtree_buffer_event(0,&event);
    assert(playing.rating==4 && playing.playcount==8 && playing.offset==492);
    playing.elapsed = 20000;
    playing.offset = 17000;
    tagtree_track_finish_event(0,&event);
    assert(!COMMAND_QUEUE_IS_EMPTY);
    struct mp3entry saved = playing;
    set_rating_inline(); /* changes to card B while the editor is open */
    assert(y2_card_ready() && COMMAND_QUEUE_IS_EMPTY && !playing.rating);
    event.id3 = &saved;
    tagtree_track_finish_event(0,&event);
    assert(COMMAND_QUEUE_IS_EMPTY);
    tagtree_buffer_event(0,&event); /* metadata buffered on A before a swap */
    assert(!saved.tagcache_idx && lookups==1);
    track("card/song.mp3","First",0,0);
    mount_card(A);
    struct index_entry idx;
    assert(get_index(-1,0,&idx,false));
    assert(idx.tag_seek[tag_rating]==4 && idx.tag_seek[tag_playcount]==9);
    assert(idx.tag_seek[tag_lastelapsed]==20000 && idx.tag_seek[tag_lastoffset]==17000);
    assert(idx.tag_seek[tag_playtime]==35000);
}

static void *worker(void *unused)
{
    (void)unused;
    tagcache_thread();
    return NULL;
}

static void await_worker(char expected)
{
    char where;
    assert(read(paused[0], &where, 1) == 1 && where == expected);
}

static void eject_after_indexing(void)
{
    char cwd[512];
    assert(getcwd(cwd, sizeof(cwd)));
    assert(!pipe(paused) && !pipe(resume_worker));
    pthread_t thread;
    unsigned reader = 0;
    /* Boot with A, remove A, insert B, wait for indexing and remove B.
     * Repeat without restarting and also eject right at publication. */
    for (int i=0; i<16; ++i) {
        const char *artist = i%2 ? "Second" : "First";
        put(CID, i%2 ? B : A);
        put("card/song.mp3", artist);
        stop_at_ready = i%4 == 3;
        y2_card_mount(++generation, true, cwd);
        if (i == 0)
            assert(!pthread_create(&thread, NULL, worker, NULL));
        else
            assert(write(resume_worker[1], "T", 1) == 1);
        if (reader) {
            /* The new mount must wait for the outgoing search to close.
             * The worker can still return to its timed wait in the meantime. */
            await_worker('I');
            assert(y2_card_state(NULL) == Y2_CHECKING && !y2_card_busy());
            assert(!y2_card_enter(reader));
            y2_card_leave();
            reader = 0;
            assert(write(resume_worker[1], "T", 1) == 1);
        }
        await_worker(stop_at_ready ? 'R' : 'I');
        unsigned id = y2_card_ready();
        assert(id == (unsigned)i+1 && y2_card_busy() == stop_at_ready);
        assert(last_step == tagcache_get_max_commit_step());
        track("card/song.mp3", artist, 0, 0);

        /* Hold one search across an idle eject and one at publication.
         * Android passes no files directory on removal. */
        if (i == 5 || i == 7) {
            assert(y2_card_enter(id));
            reader = id;
        }
        y2_card_mount(++generation, false, NULL);
        assert(y2_card_state(NULL) == Y2_ABSENT);
        assert(!y2_card_ready() && !y2_card_enter(id));
        assert(wait_ticks > 0 && wait_ticks <= HZ/5);
        if (stop_at_ready) {
            assert(write(resume_worker[1], "T", 1) == 1);
            await_worker('I');
            assert(!y2_card_busy() && !y2_card_ready());
        }
    }
    assert(write(resume_worker[1], "X", 1) == 1);
    assert(!pthread_join(thread, NULL));
    close(paused[0]); close(paused[1]);
    close(resume_worker[0]); close(resume_worker[1]);
}

static void expect_song(void)
{
    mount_card(A);
    assert(y2_card_ready() && tracks_seen==1 && current_tcmh.tch.entry_count==1);
    track("card/song.mp3","First",4,0);
}

static void expect_failure(void)
{
    mount_card(A);
    assert(y2_card_state(NULL)==Y2_FAILED && !y2_card_ready());
}

int main(int argc, char **argv)
{
    assert(argc==2);
    if (!strcmp(argv[1],"eject")) {
        eject_after_indexing();
        return 0;
    }
    put("card/song.mp3","First");
    mount_card(A);
    assert(y2_card_ready() && current_tcmh.tch.entry_count==1);
    track("card/song.mp3","First",0,4);
    assert(tracks_seen==1 && last_step==tagcache_get_max_commit_step());
    if (!strcmp(argv[1],"ambiguous")) {
        /* The CID exists, but two raw mounts claim the slot. The rating
         * above must stay local to this run, even across a cold restart. */
        assert(access("y2-db/" A "/current",F_OK)==-1 && errno==ENOENT);
        assert(access("y2-db/anonymous/current",F_OK)==-1 && errno==ENOENT);
    } else if (!strcmp(argv[1],"cancel")) {
        for (int i=0; i<2; ++i) {
            cancel_step = i ? 3 : 0;
            mount_card(A);
            assert(cancel_step == -1 && y2_card_state(NULL) == Y2_ABSENT);
            assert(!y2_card_busy());
            mount_card(A);
            assert(y2_card_ready());
            track("card/song.mp3","First",4,0);
        }
    } else if (!strcmp(argv[1],"ignore")) {
        assert(!mkdir("card/excluded"));
        assert(!mkdir("card/excluded/keep"));
        put("card/excluded/database.ignore","");
        put("card/excluded/skip.mp3","Skip");
        put("card/excluded/.android_secure","Private");
        stat_error = EACCES;
        put("card/excluded/keep/database.unignore","");
        put("card/excluded/keep/track.mp3","Keep");
        put("card/unsupported.txt","Other");
        mount_card(A);
        assert(y2_card_ready() && tracks_seen==2 && current_tcmh.tch.entry_count==2);
        assert(!stat_error);
        track("card/excluded/keep/track.mp3","Keep",0,0);
    } else if (!strcmp(argv[1],"playback")) {
        playback();
    } else if (!strcmp(argv[1],"anonymous")) {
        assert(!unlink("mountinfo"));
        mount_card("bad");
        assert(y2_card_ready() && tracks_seen==1);
        track("card/song.mp3","First",0,8);
        put("card/song.mp3","Changed");
        put("card/second.mp3","Second");
        mount_card("bad");
        assert(y2_card_ready() && tracks_seen==2);
        track("card/song.mp3","Changed",0,0);
        track("card/second.mp3","Second",0,0);
        put("mountinfo","19 1 179:9 / /mnt/media_rw/sdcard1 rw\n");
        mount_card(A);
        track("card/song.mp3","Changed",4,0);
    } else if (!strcmp(argv[1],"history")) {
        mount_card(B);
        track("card/song.mp3","First",0,8);
        put("card/another.mp3","Other");
        mount_card(A);
        track("card/song.mp3","First",4,0);
        track("card/another.mp3","Other",0,0);
        mount_card(B);
        track("card/song.mp3","First",8,0);
    } else if (!strcmp(argv[1],"stat") || !strcmp(argv[1],"open") ||
               !strcmp(argv[1],"metadata")) {
        int *error;
        if (!strcmp(argv[1],"stat")) {
            put("card/.android_secure","Private");
            error = &stat_error;
        } else if (!strcmp(argv[1],"open")) {
            assert(!mkdir(blocked_dir));
            put("card/private/skip.mp3","Private");
            error = &open_error;
        } else {
            put("card/private.mp3","Private");
            error = &metadata_error;
        }
        const int local[] = { EACCES, EPERM, ENAMETOOLONG };
        for (size_t i=0; i<sizeof(local)/sizeof(local[0]); ++i) {
            *error = local[i];
            expect_song();
            assert(!*error);
        }
        const int fatal[] = { EIO, ENODEV, EMFILE, ENFILE, ENOMEM };
        for (size_t i=0; i<sizeof(fatal)/sizeof(fatal[0]); ++i) {
            *error = fatal[i];
            expect_failure();
            assert(!*error);
        }
        *error = EACCES;
        expect_song(); /* failed scans never displaced the previous history */
    } else if (!strcmp(argv[1],"long")) {
        /* Each component fits, but their combined length exceeds curpath.
         * This host port has no MAX_PATH limit in dir_get_info. */
        char path[TAGCACHE_BUFSZ+MAX_PATH] = "card";
        while (strlen(path) < sizeof(curpath)) {
            size_t len = strlen(path);
            snprintf(path+len, sizeof(path)-len, "/%0190d", 1);
            assert(!mkdir(path));
        }
        expect_song();
    } else if (!strcmp(argv[1],"io")) {
        blocked_dir = "card";
        open_error = EACCES;
        expect_failure();
        assert(!open_error);
        assert(!mkdir("card/sub"));
        read_error = EACCES; /* can't trust a partial directory listing */
        expect_failure();
        assert(!read_error);
        read_error = EIO;
        expect_failure();
        assert(!read_error);
        expect_song();
        assert(!rename("card","missing"));
        expect_failure();
    } else if (!strcmp(argv[1],"browser")) {
        unsigned original = y2_card_ready();
        assert(y2_card_enter(original));
        mount_card(B);
        assert(!y2_card_ready() && !y2_card_enter(original));
        y2_card_leave();
        y2_card_work(y2_build_database);
        assert(y2_card_ready());
        track("card/song.mp3","First",0,0);
        mount_card(A);
        assert(y2_card_ready() && !y2_card_enter(original));
        track("card/song.mp3","First",4,0);
    } else {
        put("card/song.mp3","Changed");
        put("card/new.mp3","Added");
        assert(!symlink("../mountinfo", "card/link.mp3"));
        mount_card(A);
        assert(y2_card_ready() && current_tcmh.tch.entry_count==2);
        track("card/song.mp3","Changed",4,0);
        track("card/new.mp3","Added",0,0);
        short_write = true;
        mount_card(A);
        assert(y2_card_state(NULL) == Y2_FAILED);
        short_write = false;
        mount_card(A);
        track("card/song.mp3","Changed",4,0);
        unlink("card/song.mp3"); unlink("card/new.mp3");
        mount_card(A);
        assert(y2_card_ready() && current_tcmh.tch.entry_count==0);
    }
}
