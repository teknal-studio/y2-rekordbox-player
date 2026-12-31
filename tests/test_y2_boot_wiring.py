"""Boundaries between the host-tested model, Android callbacks and native startup."""
from pathlib import Path
import unittest

import java_host
from helpers import ROOT

JAVA = Path(ROOT, java_host.SRC)
APPS = Path(ROOT, 'rockbox/apps')
ANDROID = Path(ROOT, 'rockbox/firmware/target/hosted/android')


def java(name):
    return (JAVA / (name + '.java')).read_text()


class BootWiring(unittest.TestCase):
    def ordered(self, source, *needles):
        offset = 0
        for needle in needles:
            pos = source.find(needle, offset)
            self.assertGreaterEqual(pos, 0, needle)
            offset = pos + len(needle)

    def test_postponed_start(self):
        service = java('RockboxService')
        self.ordered(service, 'private void startService()', 'getExternalStorageState()',
                     'Stage.WAIT', 'ACTION_MEDIA_MOUNTED', 'ACTION_RETRY_START',
                     'Y2StartGate.SHARED.prepare()', 'Thread rb =', 'loadConfig();',
                     'Stage.CHECK', 'readFirstLine(stampFile)', 'Stage.LOAD',
                     'System.loadLibrary("rockbox")', 'boot.complete()')
        self.ordered(service, 'rb.setDaemon(false)', 'if (boot != null)',
                     'rb.start();', 'return;', 'lock.wait()')

    def test_archive_and_defaults(self):
        self.ordered(java('RockboxService'), 'if (doExtract)', 'Stage.UNPACK',
                     'zipfile.size()', 'while(e.hasMoreElements())',
                     'if (!entry.isDirectory())', 'dest.close()', 'boot.count(',
                     'writeText(stampFile', 'boot.complete()', 'catch', 'boot.fail()',
                     'if (!rockboxConfig.exists())', 'Stage.DEFAULTS',
                     'writeText(rockboxConfig', 'boot.complete()', 'catch', 'boot.fail()')

    def test_handover_during_preparation(self):
        self.ordered(java('RockboxService'), 'if (!Y2StartGate.SHARED.claimStart())',
                     'boot.cancel()', 'Y2RockboxHandover.startCancelled()', 'return;',
                     'nativeRunning = nativeStarted = true', 'main();', 'boot.cancel()',
                     'Y2StartGate.SHARED.exited()', 'Y2RockboxHandover.rockboxExited()')

    def test_hosted_order(self):
        main = (APPS / 'main.c').read_text()
        hosted = main[main.index('static void init(void)\n{'):]
        hosted = hosted[:hosted.index('#else /* ! (CONFIG_PLATFORM & PLATFORM_HOSTED)')]
        self.ordered(hosted, 'button_init();', 'Y2_BOOT_INPUT', 'Y2_BOOT_SETTINGS',
                     'settings_load();', 'settings_apply(true);', 'Y2_BOOT_DONE',
                     'Y2_BOOT_DATABASE', 'init_tagcache();', 'Y2_BOOT_DONE',
                     'Y2_BOOT_PLAYLISTS', 'playlist_init();', 'Y2_BOOT_DONE',
                     'Y2_BOOT_AUDIO', 'audio_init();', 'Y2_BOOT_DONE',
                     'Y2_BOOT_THEME', 'settings_apply_skins();', 'Y2_BOOT_DONE')
        self.ordered(main, 'clear_display();', 'validate_start_directory_init();',
                     'Y2_BOOT_OPEN', 'root_menu();')
        self.ordered(main, 'while (!tagcache_is_initialized())', 'tagcache_get_commit_step()',
                     'Y2_BOOT_STEP', 'tagcache_get_max_commit_step()')

    def test_first_screen(self):
        self.ordered((APPS / 'root_menu.c').read_text(), 'root_menu_setup_screens();',
                     'do_menu(&root_menu_')
        self.ordered((APPS / 'action.c').read_text(), 'send_event(GUI_EVENT_ACTIONUPDATE',
                     'action_poll_button(last, cur)')
        self.ordered((APPS / 'gui/wps.c').read_text(), 'skin_update(WPS',
                     'send_event(GUI_EVENT_ACTIONUPDATE')
        # Restoring a playlist or database polls for abort while a blank
        # screen or wait splash is still showing. An action update alone
        # can't distinguish this from a composed screen.
        self.assertNotIn('y2_boot_present()', (APPS / 'gui/viewport.c').read_text())
        self.ordered((APPS / 'gui/list.c').read_text(), 'void gui_synclist_draw(',
                     'list_draw(&screens[i]', 'skin_mark_dirty(i)', 'y2_boot_present()')
        self.ordered((APPS / 'gui/wps.c').read_text(), 'skin_update(WPS, i, SKIN_REFRESH_ALL)',
                     'y2_boot_present()', 'send_event(GUI_EVENT_ACTIONUPDATE')

    def test_plugin_clear_and_return(self):
        self.ordered((APPS / 'plugin.c').read_text(), 'lcd_clear_display();',
                     'y2_boot_plugin(true)', 'p_hdr->entry_point(', 'y2_boot_plugin(false)')
        lcd = (ANDROID / 'lcd-android.c').read_text()
        for draw in ('void lcd_update(void)', 'void lcd_update_rect('):
            self.ordered(lcd.split(draw)[1].split('\n}')[0],
                         'y2_boot_plugin_frame()', 'update_full(env_ptr)' if 'void)' in draw else 'if (display_on)')

    def test_exit_survives_late_input(self):
        activity = java('RockboxActivity')
        self.ordered(activity, 'void attachPlayer()', 'Y2RockboxHandover.handingOver()',
                     'keyLock(false)', 'void onResume()', 'Y2RockboxHandover.handingOver()',
                     'keyLock(false)', 'void onPause()', 'Y2RockboxHandover.handingOver()',
                     'keyLock(true)')
        self.ordered(java('Y2RockboxHandover'), 'void exitThen(', 'inputReady()',
                     'nativeButtonHandler(KEYCODE_EXIT, true)', 'postDelayed(timeout')

    def test_event_contract(self):
        import re
        pattern = r'\bY2_BOOT_([A-Z]+)\s*=\s*(\d+)'
        ids = dict(re.findall(pattern, (ANDROID / 'system-target.h').read_text()))
        self.assertIn('PRESENT', ids)
        self.assertEqual(len(set(ids.values())), len(ids))
        self.assertEqual(ids, dict(re.findall(pattern, java('Y2BootProgress'))))
        self.assertIn('"onY2BootEvent", "(III)V"', (ANDROID / 'system-android.c').read_text())

    def test_early_home(self):
        activity = java('RockboxActivity')
        self.ordered(activity, 'if (!RockboxFramebuffer.IS_Y2)', 'System.loadLibrary(',
                     'new Y2BootOverlay(', 'setContentView(', 'startService(intent)')
        self.ordered(activity, 'void onResume()', 'startup.resume()', 'void onPause()',
                     'startup.pause()', 'keyLock(true)')
        self.ordered(java('RockboxYesno'), 'show()', 'OnDrawListener', 'promptDrawn()')

    def test_post_success(self):
        fb = java('RockboxFramebuffer')
        for update in fb.split('private void update(ByteBuffer')[1:]:
            self.ordered(update.split('\n    }')[0], 'frameToken(', 'lockCanvas(',
                         'if (c == null)', 'return;', 'unlockCanvasAndPost(', 'framePosted(')
        self.ordered(fb, 'void surfaceChanged(', 'attachSurface()', 'forceFullRedraw()',
                     'void surfaceDestroyed(', 'detachSurface(')

    def test_late_surface_uses_calling_jni_environment(self):
        button = (ANDROID / 'button-innioasis-y1.c').read_text()
        self.ordered(button, 'RockboxFramebuffer_forceFullRedraw(', 'y2_lcd_redraw(env)')
        lcd = (ANDROID / 'lcd-android.c').read_text()
        self.ordered(lcd, 'update_full(JNIEnv *env)', 'CallVoidMethod(env,',
                     'y2_lcd_redraw(JNIEnv *env)', 'update_full(env)')
