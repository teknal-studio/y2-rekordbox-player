/* Host boundaries for the Y2 disconnect and the normal headphone policy. */
#include <assert.h>
#include <limits.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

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

/* Exercise real channel starts, including the playback slot that video
 * plugins reuse after stopping the music engine. */
enum pcm_mixer_channel { PCM_MIXER_CHAN_PLAYBACK, PCM_MIXER_CHAN_VOICE };
enum { CHANNEL_STOPPED, CHANNEL_PLAYING, CHANNEL_PAUSED };
struct mixer_play_cbs { void (*get_more)(const void **, size_t *); };
static struct mixer_channel {
    int status;
    const void *start;
    size_t size, last_size;
    const struct mixer_play_cbs *play_cbs;
} channels[2];
static uint32_t downmix_buf[2];
static int wired_flush_id;
#define ALIGN_AUDIOBUF(addr, size) ((void)0)
#define pcm_play_lock() ((void)0)
#define pcm_play_unlock() ((void)0)
#define mixer_deactivate_channel(chan) ((void)0)
#define mixer_activate_channel(chan) ((void)0)
#define chan_call_buffer_hook(chan) ((void)0)
#define mixer_start_pcm() ((void)0)
#define channel_stopped(chan) ((chan)->status = CHANNEL_STOPPED)
#include "mixer.inc"

static uint32_t sample = 123;
static void video_get_more(const void **start, size_t *size)
{
    *start = &sample;
    *size = sizeof sample;
}

static void test_nontrack_output(bool video)
{
    set_play_status(PLAY_PLAYING);
    channels[PCM_MIXER_CHAN_PLAYBACK].status = CHANNEL_PLAYING;
    downmix_buf[0] = downmix_buf[1] = 42;
    int id = audio_y2_request_wired_pause();
    assert(id > 0);
    mixer_channel_play_data(PCM_MIXER_CHAN_VOICE, NULL, &sample, sizeof sample);
    assert(!wired_flush_id); /* pending pause, track still in the mix */
    dispatch(&posted);
    assert(play_status == PLAY_PAUSED);
    mixer_channel_play_data(PCM_MIXER_CHAN_VOICE, NULL, &sample, sizeof sample);
    assert(!wired_flush_id); /* audio thread paused, mixer not yet paused */
    channels[PCM_MIXER_CHAN_PLAYBACK].status = CHANNEL_PAUSED;
    assert(!pcm_y2_prepare_channel(true)); /* not a plugin while music owns the slot */
    if (video)
    {
        channels[PCM_MIXER_CHAN_PLAYBACK].status = CHANNEL_STOPPED;
        set_play_status(PLAY_STOPPED);
    }
    enum pcm_mixer_channel channel = video ? PCM_MIXER_CHAN_PLAYBACK : PCM_MIXER_CHAN_VOICE;
    mixer_channel_play_data(channel, NULL, NULL, 0);
    assert(!wired_flush_id && downmix_buf[0] == 42);
    const struct mixer_play_cbs cbs = { video_get_more };
    if (video)
        mixer_channel_play_data(channel, &cbs, NULL, 0);
    else
        mixer_channel_play_data(channel, NULL, &sample, sizeof sample);
    assert(wired_flush_id == id);
    assert(downmix_buf[0] == 0 && downmix_buf[1] == 0);
    assert(channels[channel].start == &sample && sample == 123);
    assert(!audio_y2_wired_playback_resumed());
    assert(audio_y2_wired_pause_id() == (video ? 0 : id));
    assert(audio_y2_request_wired_pause() == 0);
    hp_unplug_change(true);
    assert(play_status == (video ? PLAY_STOPPED : PLAY_PAUSED));
    wired_flush_id = 0;
    downmix_buf[0] = sample;
    mixer_channel_play_data(channel, NULL, &sample, sizeof sample);
    assert(!wired_flush_id && downmix_buf[0] == sample);
    if (!video)
    {
        media_key(BUTTON_MULTIMEDIA_PLAYPAUSE);
        struct queue_event play = {Q_AUDIO_PAUSE, command};
        dispatch(&play);
        assert(play_status == PLAY_PLAYING && !audio_y2_wired_pause_id());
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
    test_nontrack_output(false);
    test_nontrack_output(true);
    return 0;
}
