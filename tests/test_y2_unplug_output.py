"""Run the Android writer and its non-track handoff against a queued AudioTrack."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import java_host
from helpers import ROOT
from test_y2_unplug_native import function, section


# The first write is in flight as the mixer switches sources. The second
# write must play the new sample without exposing the first one.
WRITER = r"""
#include <jni.h>
#include <stdbool.h>
#include <assert.h>
#define INNIOASIS_Y2
#define MIN(a,b) ((a)<(b)?(a):(b))
static int card_invalid;
#define y2_card_lost() __atomic_load_n(&card_invalid, __ATOMIC_ACQUIRE)
#define pcm_is_playing() true
#define pcm_play_dma_status_callback(s) ((void)0)
static jmethodID start_nontrack_method, write_method;
static int wired_flush_id;
static bool locked;
static void lock_audio(void) { assert(!locked); locked = true; }
static void unlock_audio(void) { assert(locked); locked = false; }
static const void *pcm_data_start;
static size_t pcm_data_size;
static bool next(const void **data, size_t *size) {
    static const char samples[] = { 1, 2 };
    static int i;
    *size = i < 2 ? 1 : 0;
    *data = samples + i++;
    return *size != 0;
}
#define pcm_play_dma_complete_callback(s,p,n) next(p,n)
JNIEXPORT void JNICALL Java_org_rockbox_RockboxPCM_channelStart(JNIEnv *env, jobject obj) {
    assert(!locked);
    wired_flush_id = 7;
}
JNIEXPORT void JNICALL Java_org_rockbox_RockboxPCM_init(JNIEnv *env, jobject obj) {
    jclass cls = (*env)->GetObjectClass(env, obj);
    start_nontrack_method = (*env)->GetMethodID(env, cls, "startNonTrack", "(I)V");
    write_method = (*env)->GetMethodID(env, cls, "writeAudio", "([BII)I");
}
"""

OUTPUT = r"""
package org.rockbox;
import org.rockbox.Y2VolumeController.Snapshot;

class AudioTrack {
    boolean playing = true, buffered, failFlush, retiring;
    float left, right;
    void pause() { assert (playing || retiring) && left == 0 && right == 0; playing = false; }
    void flush() {
        assert !playing && (buffered || retiring);
        if (failFlush) throw new IllegalStateException();
        buffered = false;
    }
    void play() { assert !playing && !buffered; playing = true; }
}

class RockboxPCM extends AudioTrack implements Y2VolumeController.Port {
    private final Y2VolumeController volume = new Y2VolumeController(this);
    private boolean wired = true;
    private native void init();
    private native void channelStart();
    private native int nativeWrite(byte[] data, int size);
    public Snapshot read() { return new Snapshot(wired ? "wired" : "speaker", 10, 20, false, -1); }
    public void save(Snapshot state) {}
    public void publish(int value, boolean initial) {}
    public void write(int index) { throw new AssertionError(); }
    public int jackState() { return wired ? 1 : 0; }
    public void scheduleRouteCheck(Runnable check) { throw new AssertionError(); }
    public int requestWiredPause() { assert left == 0 && right == 0; return 7; }
    public void stereo(float l, float r) {
        if (buffered) assert l == 0 && r == 0;
        left = l; right = r;
    }
"""

TRACK = r"""
    private int write(byte[] data, int off, int size) {
        assert playing && !Thread.holdsLock(volume);
        if (data[off] == 1) {
            channelStart();
            buffered = true;
        } else {
            assert data[off] == 2 && !buffered && left == .25f && right == 1;
        }
        return size;
    }
    public static void main(String[] args) {
        System.loadLibrary("writer");
        new RockboxPCM().run(Boolean.parseBoolean(args[0]));
    }
    void run(boolean reinsert) {
        init();
        volume.headset(1, true);
        volume.start(null);
        wired = false;
        volume.headset(0, false);
        volume.observed();
        if (reinsert) {
            wired = true;
            volume.headset(1, false);
            volume.observed();
        }
        volume.balance(.25f, 1);
        startNonTrack(6); // A stale handoff cannot flush a different pull.
        assert volume.wiredPauseId() == 7 && left == 0 && right == 0;
        assert nativeWrite(new byte[2], 2) == 2;
        assert volume.wiredPauseId() == 0 && !buffered && playing;
    }
"""


def run_output_harness(script, modes, java_extra='', native_extra=''):
    java = (Path(ROOT) / java_host.SRC / 'RockboxPCM.java').read_text()
    native = (Path(ROOT) / 'rockbox/firmware/target/hosted/android/pcm-android.c').read_text()
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (tmp / 'RockboxPCM.java').write_text(
            OUTPUT + script + section(java, '    private static volatile boolean cardLost;',
                                      '    private void postVolume(') + '}\n' + java_extra)
        (tmp / 'writer.c').write_text(WRITER + native_extra + function(
            native, 'JNIEXPORT jint JNICALL\nJava_org_rockbox_RockboxPCM_nativeWrite('))
        mounts = [(directory, '/src'), (java_host.compile_classes(), '/classes')]
        cmd = java_host._docker(['sh', '-ec', '''
            cd /src
            headers="$(dirname "$(readlink -f "$(command -v javac)")")/../include"
            cc -shared -fPIC -I"$headers" -I"$headers/linux" writer.c -o libwriter.so
            javac -source 1.7 -target 1.7 -nowarn -cp /classes -d . RockboxPCM.java
            for mode in "$@"; do
                timeout 15 java -ea -cp .:/classes -Djava.library.path=. org.rockbox.RockboxPCM "$mode"
            done
        ''', 'sh', *modes], mounts)
        subprocess.run(cmd, check=True)


@java_host.skip_unless_available
class NonTrackOutput(unittest.TestCase):
    def test_flush_after_inflight_write_on_speaker_and_after_reinsertion(self):
        run_output_harness(TRACK, ['true', 'false'])
