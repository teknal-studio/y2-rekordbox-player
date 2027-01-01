/* Run Rockbox's control replay, M3U indexing and track selection without
 * starting a decoder. Only the two-track, unshuffled queue is exercised. */
struct mutex { int unused; };
static char scratch[2048];
static unsigned long current_tick, indices[4];
static int ffilesize(int fd)
{
    struct stat st;
    assert(!fstat(fd, &st));
    return st.st_size;
}
#define file_exists db_file_exists
#define cpu_boost(...) ((void)0)
#define dc_thread_stop(...) ((void)0)
#define dc_thread_start(...) ((void)0)
#define dc_init_filerefs(...) ((void)0)
#define playlist_write_lock(...) ((void)0)
#define playlist_write_unlock(...) ((void)0)
#define core_allocatable() sizeof(scratch)
#define alloc_tempbuf(size) (*(size) = sizeof(scratch), 1)
#define core_get_data(handle) scratch
#define core_free(...) ((void)0)
#define STORAGE_ALIGN_BUFFER(...) ((void)0)
#define ALIGN_DOWN(n,a) ((n) & ~((a)-1))
#define talk_buffer_set_policy(...) ((void)0)
#define TIME_AFTER(a,b) ((a) > (b))
#define action_userabort(...) false
#define splash(...) ((void)0)
#define splashf(...) abort()
#define splash_progress(...) ((void)0)
#define splash_progress_set_delay(...) ((void)0)
#define NOTEF(...) ((void)0)
#define notify_buffer_full() abort()
#define notify_control_access_error() abort()
#define notify_access_error() abort()
#define usb_detect() 0
#define USB_INSERTED 1
#define iap_on_tracks_count(...) ((void)0)
#define convert_m3u_name(buf,n,size,tmp) ((void)(tmp), abort(), -1)
#define create_control_unlocked(...) abort()
#define remove_all_tracks_unlocked(...) (abort(), -1)
#define remove_track_unlocked(pl,pos,write) ((void)(pos), abort(), -1)
static int unexpected_sort(void) { abort(); }
#define sort_playlist_unlocked(...) unexpected_sort()
#define randomise_playlist_unlocked(pl,seed,write,first) ((void)(seed), abort(), -1)
#define update_control_unlocked(pl,cmd,pos,last,name,file,seek) ((void)(name), abort(), -1)
#ifndef alloca
#define alloca __builtin_alloca
#endif

static bool started;
#define playlist_get_filename_crc32(pl, index) ((unsigned)(index) + 10)
static void playlist_start(int index, unsigned long elapsed, unsigned long offset)
{
    assert(!lost && index == 1 && elapsed == 1234 && offset == 5678);
    started = true;
}
#include "resume.inc"

static void init_resume(void)
{
    current_playlist = (struct playlist_info){
        .fd = -1, .control_fd = -1, .control_filename = PLAYLIST_CONTROL_FILE,
        .indices = indices, .max_playlist_size = 4
    };
}

static void check_resume(const char *first, const char *second)
{
    char path[MAX_PATH];
    assert(global_status.resume_index == 1 && playlist_resume() == 0);
    assert(current_playlist.index == 1 && current_playlist.amount == 2);
    assert(!get_track_filename(&current_playlist, 0, path, sizeof(path)));
    assert(!strcmp(path, first));
    assert(!get_track_filename(&current_playlist, 1, path, sizeof(path)));
    assert(!strcmp(path, second));
    assert(!started);
    playlist_resume_track(global_status.resume_index, 11, 1234, 5678);
    assert(started);
    empty_playlist_unlocked(&current_playlist, true);
}
