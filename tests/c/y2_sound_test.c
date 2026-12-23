/* Host boundary for the actual sound setters and startup settings order. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

#define INNIOASIS_Y2
#define PLATFORM_HAS_VOLUME_CHANGE
#define AUDIOHW_HAVE_MONO_VOLUME
#define AUDIOHW_HAVE_BALANCE
#define AUDIOHW_HAVE_BASS
#define AUDIOHW_HAVE_TREBLE
#define MAX(a,b) ((a) > (b) ? (a) : (b))
enum { SOUND_VOLUME, SOUND_BASS, SOUND_TREBLE, SOUND_BALANCE,
       SOUND_CHANNELS, SOUND_STEREO_WIDTH };
static struct { int bass, treble, balance, channel_config, stereo_width, volume_limit; }
    global_settings = { .bass = 12, .treble = 6 };
static struct { int volume; } global_status;
static bool audio_is_initialized;
static int live, prescale, writes;
#define sound_numdecimals(setting) ((void)(setting), 0)
#define sound_min(setting) (-99)
#define sound_max(setting) 0
#define audiohw_set_balance(value) ((void)(value))
#define audiohw_set_bass(value) ((void)(value))
#define audiohw_set_treble(value) ((void)(value))
static void audiohw_set_prescaler(int value) { prescale = value; }

int pcm_y2_volume(int steps, int limit)
{
    assert(steps == 0 && limit == 20);
    return live;
}

static void audiohw_set_volume(int value)
{
    printf("native:%d\n", value);
    writes++;
    live = value / 10;
}

#include "setters.inc"

static void sound_set(int setting, int value)
{
    switch (setting)
    {
        case SOUND_BASS: sound_set_bass(value); break;
        case SOUND_TREBLE: sound_set_treble(value); break;
        case SOUND_BALANCE: sound_set_balance(value); break;
        case SOUND_VOLUME: sound_set_volume(value); break;
    }
}

#include "settings_apply.inc"

int main(int argc, char **argv)
{
    assert(argc == 2 || argc == 3);
    live = atoi(argv[1]);
    int initial = live;
    sound_settings_apply();
    audio_is_initialized = true;
    sound_settings_apply();
    if (argc == 3)
    {
        sound_set_bass(3);
        sound_set_treble(9);
        return 0;
    }
    assert(writes == 0 && live == initial);
    assert(prescale == (live < -12 ? 120 : -live * 10));
    sound_set_volume(-40);
    assert(writes == 1 && live == -40);
    live = initial; /* Controller moved independently of the native cache. */
    sound_set_bass(3);
    sound_set_treble(9);
    assert(writes == 1 && live == initial);
    assert(prescale == (live < -9 ? 90 : -live * 10));
    return 0;
}
