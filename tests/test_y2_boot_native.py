"""Exercise the production JNI bridge and plugin frame gate with the build JDK."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import java_host
from helpers import ROOT
from test_y2_unplug_native import section

ANDROID = Path(ROOT, 'rockbox/firmware/target/hosted/android')

HARNESS = r"""
#include <jni.h>
#include <pthread.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>

static JNIEnv *env_ptr;
static jobject RockboxService_instance;
static jclass RockboxService_class;

/* A small RGB565 display with a custom backdrop. */
typedef unsigned short fb_data;
static fb_data fixture_frame[6], fixture_backdrop[] = {0, 1, 2, 3, 4, 5};
#define FBADDR(x,y) fixture_frame
#define FRAMEBUFFER_SIZE sizeof(fixture_frame)
#define lcd_get_backdrop() fixture_backdrop

#include "boot.inc"

JNIEXPORT void JNICALL Java_org_rockbox_BootBridge_start(JNIEnv *env, jobject service)
{
    env_ptr = env;
    RockboxService_instance = service;
    RockboxService_class = (*env)->GetObjectClass(env, service);
    boot_thread = pthread_self();
    assert(!y2_boot_present());
    y2_boot_event(Y2_BOOT_INPUT, 0, 0);
    y2_boot_event(Y2_BOOT_DATABASE, 0, 0);
    y2_boot_event(Y2_BOOT_STEP, 2, 5);
    y2_boot_event(Y2_BOOT_DONE, 0, 0);
    y2_boot_event(Y2_BOOT_OPEN, 0, 0);
    if (!boot_event) return;

    y2_boot_plugin(true);
    y2_boot_plugin_frame(); /* solid black */
    memcpy(fixture_frame, fixture_backdrop, sizeof(fixture_frame));
    y2_boot_plugin_frame(); /* restored backdrop */
    assert(opening);
    y2_boot_plugin(false);
    fixture_frame[5] = 17;
    y2_boot_plugin_frame(); /* returned without presenting */
    assert(opening);
    y2_boot_plugin(true);
    y2_boot_plugin_frame(); /* first plugin content */
    assert(!opening && !y2_boot_present());
}
"""

BRIDGE = r"""
package org.rockbox;

final class BootBridge {
    private native void start();
    private final Y2BootProgress boot = new Y2BootProgress();
    private boolean fail;
    private String step;

    private void onY2BootEvent(int event, int value, int total) {
        if (fail) throw new IllegalStateException();
        boot.nativeEvent(event, value, total);
        if (total > 0) step = boot.snapshot().count;
    }

    private void onY2BootUnavailable() { boot.unavailable(); }

    public static void main(String[] args) {
        System.loadLibrary("boot");
        BootBridge test = new BootBridge();
        test.fail = Boolean.parseBoolean(args[0]);
        test.start();
        Y2BootProgress boot = test.boot;
        assert boot.inputReady();
        assert boot.snapshot().visible != test.fail;
        if (!test.fail) {
            assert "Step 2 of 5".equals(test.step);
            assert "Checked music database".equals(boot.snapshot().newer);
            assert boot.framePosted(boot.frameToken(boot.attachSurface()));
            assert !boot.snapshot().visible;
        }
    }
}
"""


@java_host.skip_unless_available
class NativeBoot(unittest.TestCase):
    def test_plugin_frames_and_callback_failure(self):
        header = (ANDROID / 'system-target.h').read_text()
        system = (ANDROID / 'system-android.c').read_text()
        lcd = (ANDROID / 'lcd-android.c').read_text()
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / 'boot.inc').write_text(
                section(header, 'enum {\n    Y2_BOOT_INPUT', 'void y2_boot_event(')
                + section(system, 'static jmethodID boot_event;', '#endif')
                + section(lcd, 'static bool startup_plugin;', '#endif'))
            (tmp / 'boot.c').write_text(HARNESS)
            (tmp / 'BootBridge.java').write_text(BRIDGE)
            mounts = [(directory, '/src'), (java_host.compile_classes(), '/classes')]
            subprocess.run(java_host._docker(['sh', '-ec', '''
                cd /src
                headers="$(dirname "$(readlink -f "$(command -v javac)")")/../include"
                cc -shared -fPIC -I"$headers" -I"$headers/linux" boot.c -o libboot.so
                javac -source 1.7 -target 1.7 -nowarn -cp /classes -d . BootBridge.java
                for fail in false true; do
                    java -ea -cp .:/classes -Djava.library.path=. org.rockbox.BootBridge "$fail"
                done
            '''], mounts), check=True)
