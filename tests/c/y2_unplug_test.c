/* Host boundaries for the Y2 disconnect and the normal headphone policy. */
#include <assert.h>
#include <limits.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

#define INNIOASIS_Y2
#define AUDIO_STATUS_PLAY 1
#define AUDIO_STATUS_PAUSE 2
#define logf(...) ((void)0)
#define LOGFQUEUE(...) ((void)0)
#define iap_on_play_status(status) ((void)(status))
#define audio_on_codec_complete(status) abort()
#define backlight_on() ((void)0)
struct queue_event { long id; intptr_t data; };
#include "audio_thread.h"

static bool audio_is_initialized, ff_rw_mode, codec_skip_pending;
static struct { bool fade_on_stop; int unplug_mode; } global_settings;
static int posts, pauses, resumes;
static struct queue_event posted;
static bool fading;

void audio_queue_post(long id, intptr_t data)
{
    posted = (struct queue_event){id, data};
    posts++;
}

static void pcmbuf_fade(bool fade, bool in)
{
    (void)in;
    fading = fade;
}

static void pcmbuf_pause(bool pause)
{
    if (pause) pauses++;
    else resumes++;
}

#include "state.inc"
#include "pause.inc"

static void dispatch(struct queue_event *ev)
{
    switch (ev->id)
    {
        #include "dispatch.inc"
        default: abort();
    }
}

#define audio_status() play_status
#define pause_action(update) audio_on_pause(true, global_settings.fade_on_stop)
#define unpause_action(update) audio_on_pause(false, global_settings.fade_on_stop)
#include "headphones.inc"

/* Observe which command the actual multimedia key handler would enqueue. */
#undef pause_action
#undef unpause_action
#define pause_action(update) (command = true)
#define unpause_action(update) (command = false)
#define playlist_resume() (-1)
#define playlist_start(...) abort()
#define BUTTON_MULTIMEDIA_PLAYPAUSE 1
static int command;
static int media_key(int event)
{
    switch (event)
    {
        #include "play_key.inc"
        default: abort();
    }
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    global_settings.unplug_mode = atoi(argv[1]);
    global_settings.fade_on_stop = true;
    set_play_status(PLAY_PLAYING);
    assert(audio_y2_request_wired_pause() == 0);
    set_play_status(PLAY_STOPPED);
    audio_is_initialized = true;
    assert(audio_y2_request_wired_pause() == 0);
    set_play_status(PLAY_PAUSED);
    assert(audio_y2_request_wired_pause() == 0 && posts == 0);
    set_play_status(PLAY_PLAYING);
    int id = audio_y2_request_wired_pause();
    assert(id > 0 && audio_y2_wired_pause_id() == id);
    assert(audio_y2_request_wired_pause() == id && posts == 1);
    assert(posted.id == Q_AUDIO_Y2_UNPLUG && posted.data == id);
    assert(play_status == PLAY_PLAYING && pauses == 0);
    assert(!audio_y2_wired_playback_resumed());
    command = -1;
    media_key(BUTTON_MULTIMEDIA_PLAYPAUSE);
    assert(command == false);
    struct queue_event first = posted;
    dispatch(&first);
    dispatch(&first);
    assert(play_status == PLAY_PAUSED && pauses == 1 && !fading);
    assert(!audio_y2_wired_playback_resumed());
    hp_unplug_change(true);
    assert(resumes == 0 && play_status == PLAY_PAUSED);
    assert(audio_y2_request_wired_pause() == id && posts == 1);
    struct queue_event play = {Q_AUDIO_PAUSE, command};
    dispatch(&play);
    assert(play_status == PLAY_PLAYING && resumes == 1 && fading);
    assert(audio_y2_wired_pause_id() == 0);
    assert(audio_y2_wired_playback_resumed());
    dispatch(&first);
    assert(play_status == PLAY_PLAYING && pauses == 1);

    int next = audio_y2_request_wired_pause();
    assert(next > 0 && next != id && posts == 2);
    dispatch(&first);
    assert(play_status == PLAY_PLAYING);
    set_play_status(PLAY_STOPPED);
    assert(audio_y2_wired_pause_id() == 0);
    assert(!audio_y2_wired_playback_resumed());
    set_play_status(PLAY_PLAYING);
    assert(audio_y2_wired_playback_resumed());
    dispatch(&posted);
    assert(play_status == PLAY_PLAYING && pauses == 1);

    /* The generic Bluetooth policy still respects the saved mode. */
    hp_unplug_change(false);
    assert(play_status == (global_settings.unplug_mode ? PLAY_PAUSED : PLAY_PLAYING));
    hp_unplug_change(true);
    assert(play_status == (global_settings.unplug_mode == 1 ? PLAY_PAUSED : PLAY_PLAYING));
    assert(global_settings.unplug_mode == atoi(argv[1]) && global_settings.fade_on_stop);
    return 0;
}
