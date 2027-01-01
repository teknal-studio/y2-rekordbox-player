#include <assert.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#define INNIOASIS_Y2
struct queue_event { long id; intptr_t data; };
#include "audio_thread.h"

static bool lost, audio_is_initialized, ff_rw_mode, track_skip_is_manual;
static int stops, halted, cleared, unloaded, posts, closes;
static int skip_pending, track_event_flags;
static struct { bool fade_on_stop; } global_settings = { true };
enum { PLAY_STOPPED, PLAY_PAUSED, PLAY_PLAYING, STATE_IDLE, STATE_ENDED,
       TEF_NONE, TEF_AUTO_SKIP, TRACK_SKIP_NONE, TRACK_SKIP_AUTO, SYS_USB_CONNECTED };
static int play_status, filling;
static bool y2_card_lost(void) { return lost; }
void audio_queue_post(long id, intptr_t data) {
    assert(id == Q_AUDIO_STOP && !data);
    posts++;
}
#define logf(...) ((void)0)
#define halt_decoding_track(stop) (halted++)
#define pcmbuf_play_stop() (stops++)
#define codec_unload() (unloaded++)
#define audio_playlist_track_finish() abort()
#define remove_event(...) ((void)0)
#define remove_event_ex(...) ((void)0)
#define track_list_clear(...) (cleared++)
#define set_play_status(status) (play_status = status)
#define wipe_track_metadata(...) ((void)0)
#define cancel_cpu_boost() ((void)0)
#define add_playbacklog(...) abort()
#define pcmbuf_fade(fade, in) assert(!(fade))
#define audio_wait_fade_complete() abort()
#define LOGFQUEUE(...) ((void)0)
/* No transition handler may run. They would advance the playlist,
   refill the buffer or restart output on the next track. */
#define audio_on_codec_complete(...) abort()
#define audio_on_codec_seek_complete() abort()
#define audio_on_track_changed() abort()
#include "stop.inc"

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static bool reading, done, error;
static ssize_t delayed_read(void) {
    pthread_mutex_lock(&lock);
    reading = true;
    pthread_cond_signal(&changed);
    while (!done) pthread_cond_wait(&changed, &lock);
    pthread_mutex_unlock(&lock);
    return error ? -1 : 1;
}
struct memory_handle {
    int fd, type;
    off_t start, end, filesize;
    size_t data, widx, ridx;
    off_t pos;
    int signaled;
    char path[2];
};
static struct memory_handle handle = { .fd = 4, .filesize = 2 };
#define find_handle(id) ((void)(id), &handle)
#define TYPE_ID3 1
#define TYPE_RAW_ATOMIC 3
#define GUARD_BUFSIZE 10
#define queue_send(...) abort()
#define sleep(...) abort()
#define TYPE_CODEC 2
#define open(...) (abort(), -1)
#define lseek(...) abort()
#define get_metadata_ex(...) abort()
#define trigger_cpu_boost() ((void)0)
#define send_event(...) abort()
#define BUFFERING_DEFAULT_FILECHUNK 10
#define buffer_len 10
#define MIN(a,b) ((a)<(b)?(a):(b))
#define mutex_lock(...) ((void)0)
#define mutex_unlock(...) ((void)0)
#define ringbuf_offset(...) 0
#define ringbuf_add_cross_full(a,b,c) (c)
#define ringbuf_add(a,b) ((a)+(b))
#define read(...) delayed_read()
#define yield() abort()
#define queue_empty(...) false
static void close_fd(int *fd) { if (*fd >= 0) closes++; *fd = -1; }
#include "read.inc"

static void *reader(void *arg) {
    assert(!buffer_handle(1, 0));
    return arg;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    error = !strcmp(argv[1], "error");
    audio_is_initialized = strcmp(argv[1], "starting") != 0;
    play_status = !strcmp(argv[1], "paused") ? PLAY_PAUSED :
                  !strcmp(argv[1], "idle") || !audio_is_initialized ? PLAY_STOPPED : PLAY_PLAYING;
    int expected = play_status != PLAY_STOPPED;
    bool crossfade = !strcmp(argv[1], "crossfade");
    bool codec = !strcmp(argv[1], "codec");
    if (crossfade || codec) {
        skip_pending = TRACK_SKIP_AUTO;
        track_event_flags = TEF_AUTO_SKIP;
    }
    pthread_t thread;
    pthread_create(&thread, NULL, reader, NULL);
    pthread_mutex_lock(&lock);
    while (!reading) pthread_cond_wait(&changed, &lock);
    lost = true;
    audio_y2_request_card_stop();
    audio_y2_request_card_stop();
    assert(posts == audio_is_initialized && !closes);
    done = true;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&lock);
    pthread_join(thread, NULL);
    assert(!handle.end && closes == 1 && !buffer_handle(1, 0));
    size_t size = 2;
    handle.end = handle.filesize;
    assert(!prep_bufdata(1, &size, false));
    handle.type = TYPE_RAW_ATOMIC;
    assert(prep_bufdata(1, &size, false) == &handle);
    if (crossfade || codec) {
        assert(play_status == PLAY_PLAYING && skip_pending != TRACK_SKIP_NONE);
        struct queue_event first = { crossfade ? Q_AUDIO_TRACK_CHANGED : Q_AUDIO_CODEC_COMPLETE, 0 };
        audio_playback_handler(&first);
        assert(play_status == PLAY_STOPPED && skip_pending == TRACK_SKIP_NONE);
        assert(track_event_flags == TEF_NONE && stops == 1 && posts == 1);
    }
    int stale[] = { Q_AUDIO_PLAY, Q_AUDIO_STOP, Q_AUDIO_Y2_UNPLUG, Q_AUDIO_SKIP,
                    Q_AUDIO_CODEC_COMPLETE, Q_AUDIO_TRACK_CHANGED, Q_AUDIO_BUFFERING, Q_AUDIO_PAUSE };
    for (size_t i = 0; i < sizeof(stale)/sizeof(stale[0]); i++) {
        struct queue_event ev = { stale[i], 0 };
        audio_playback_handler(&ev);
        assert(ev.id != Q_AUDIO_PLAY && play_status == PLAY_STOPPED);
    }
    assert(stops == expected && halted == expected && cleared == expected && unloaded == expected);
}
