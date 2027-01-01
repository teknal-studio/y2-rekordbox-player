"""Host simulations of terminal Y2 playback cancellation."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT
import java_host
from test_y2_unplug_native import function, section
from test_y2_unplug_output import run_output_harness

APPS = Path(ROOT) / 'rockbox/apps'


class CardAudio(unittest.TestCase):
    def test_cancel_blocked_folder_advance(self):
        playlist = (APPS / 'playlist.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'folder.inc').write_text(
                function(playlist, 'static int check_subdir_for_music(')
                + function(playlist, 'static int get_next_dir(char *dir, int direction)\n{')
                + function(playlist, 'static int create_and_play_dir(int direction, bool play_last)\n{')
                + section(playlist, 'int playlist_resume(void)\n{', '    char *buffer;')
                + '    return 0;\n}\n')
            exe = tmp / 'folder'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-pthread', '-I', tmp, 'tests/c/y2_card_folder_test.c',
                            '-o', exe], cwd=ROOT, check=True)
            for mode in ('recursive', 'random'):
                with self.subTest(mode=mode):
                    subprocess.run([exe, mode], check=True, timeout=5)

    def test_stop_and_late_read(self):
        playback = (APPS / 'playback.c').read_text()
        buffering = (APPS / 'buffering.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'stop.inc').write_text(
                function(playback, 'void audio_y2_request_card_stop(')
                + function(playback, 'static void audio_stop_playback(void)\n{')
                + section(playback, 'void audio_playback_handler(', '        /** Control messages **/')
                + '        default: abort();\n        }\n        abort();\n    }\n}\n')
            (tmp / 'read.inc').write_text(
                function(buffering, 'static bool buffer_handle(')
                + function(buffering, 'static struct memory_handle *prep_bufdata('))
            exe = tmp / 'card'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-pthread', '-I', tmp, '-I', APPS,
                            'tests/c/y2_card_audio_test.c', '-o', exe], cwd=ROOT, check=True)
            for mode in ('playing', 'paused', 'starting', 'idle', 'crossfade', 'codec', 'error'):
                with self.subTest(mode=mode):
                    subprocess.run([exe, mode], check=True, timeout=5)


BLOCKED = r"""
    private final java.util.concurrent.CountDownLatch writing =
        new java.util.concurrent.CountDownLatch(1);
    private final java.util.concurrent.CountDownLatch finish =
        new java.util.concurrent.CountDownLatch(1);
    int writes;
    boolean fresh;
    private int write(byte[] data, int off, int size) {
        assert !Thread.holdsLock(volume) && !Thread.holdsLock(volume.outputLock);
        assert data[off] == 1 && ++writes == 1;
        if (fresh) {
            assert left == .25f && right == 1;
            return size;
        }
        buffered = true;
        writing.countDown();
        try { finish.await(); } catch (InterruptedException e) { throw new AssertionError(e); }
        assert left == 0 && right == 0;
        buffered = true; // late device completion
        return size;
    }
    public static void main(String[] args) throws Exception {
        System.loadLibrary("writer");
        RockboxPCM pcm = new RockboxPCM();
        pcm.run(args[0]);
    }
    void run(String mode) throws Exception {
        init();
        retiring = true;
        if (mode.equals("early")) onCardLost();
        volume.headset(1, true);
        volume.start(null);
        volume.balance(.25f, 1);
        registerOutput();
        if (mode.equals("early")) {
            assert left == 0 && right == 0;
            return;
        }
        assert left == .25f && right == 1;
        if (mode.equals("fresh")) {
            fresh = true;
            assert writes == 0;
            assert nativeWrite(new byte[1], 1) == 1 && writes == 1;
            return;
        }
        failFlush = mode.equals("failed");
        Thread writer = new Thread() {
            public void run() { nativeWrite(new byte[2], 2); }
        };
        writer.start();
        writing.await();
        if (mode.equals("unplug")) {
            wired = false;
            volume.headset(0, false);
        }
        RockboxService.stopForCardLoss();
        RockboxService.stopForCardLoss();
        assert RockboxService.stopRequests() == 1;
        assert left == 0 && right == 0 && !playing && (failFlush || !buffered);
        wired = false;
        volume.observed();
        volume.silence(true);
        volume.silence(false);
        volume.balance(1, 1);
        startNonTrack(7);
        volume.releaseWiredPause(7);
        assert left == 0 && right == 0 && !playing;
        finish.countDown();
        writer.join();
        assert writes == 1 && !playing && (failFlush || !buffered);
        assert left == 0 && right == 0;
    }
"""


@java_host.skip_unless_available
class CardOutput(unittest.TestCase):
    def test_inflight_audio(self):
        service = (Path(ROOT) / java_host.SRC / 'RockboxService.java').read_text()
        system = (APPS.parent / 'firmware/target/hosted/android/system-android.c').read_text()
        playback = (APPS / 'playback.c').read_text()
        java = """
class RockboxService {
    private static boolean cardLost, cardInitialized = true;
    private static native void invalidateCard();
    static native int stopRequests();
""" + section(service, '    static void stopForCardLoss()', '\n    }') + '\n    }\n}\n'
        native = """
static bool audio_is_initialized = true;
static int posts;
enum { Q_AUDIO_STOP = 2 };
static void audio_queue_post(long id, int data) {
    assert(!locked && id == Q_AUDIO_STOP && !data);
    posts++;
}
JNIEXPORT jint JNICALL Java_org_rockbox_RockboxService_stopRequests(JNIEnv *env, jclass cls) {
    return posts;
}
""" + function(playback, 'void audio_y2_request_card_stop(') + function(
            system, 'JNIEXPORT void JNICALL\nJava_org_rockbox_RockboxService_invalidateCard(')
        run_output_harness(BLOCKED, ['blocked', 'failed', 'early', 'unplug', 'fresh'],
                           java, native)
