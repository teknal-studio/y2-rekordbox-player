# Handoff: the Y2 desktop app (Tauri), MVP

Written 2026-11-10 at the end of a long device session, for the agent that
picks up the desktop app. Read it all before starting. Part 1 is the MVP
brief. Part 2 is what we learned on the device, most of which the app has to
encode. Part 3 is the state of the repos right now.

This supersedes parts of `docs/plans/2026-11-03-tauri-installer.md` (an
uncommitted draft). That draft assumed the SPYCE V2.5 `rom_y2.zip` base and
in-place patching. The base is now Innioasis's stock Y2 3.2.1, and the ROM is
rebuilt (see "How a ROM is built today"). Its welcome, wizard, backup and
updates ideas still stand for later phases.

---

## Part 1: The MVP

### What Ben asked for

A desktop app that does the Innioasis flashing software's job, plus
customisation. Long term it is also an onboarding guide: tutorial videos and
step-by-step instructions on how the Y2 works.

**MVP: one view.** It has three parts:

1. **Controls.** Choose the control scheme:
   - **iPod Classic** (default): what we built and Ben tested this session;
     see "The iPod Classic scheme" below.
   - **Rockbox D-pad**: the control scheme Rockbox has out of the box. The
     four click-wheel buttons are up, down, left and right, Centre is OK, and
     holding Centre opens the context menu.
2. **Boot logo.** Upload a PNG to replace the TEKNAL Studio logo. Preview it
   before building. It drives both the boot still (`logo.bin`) and the
   spinning boot animation (`bootanimation.zip`).
3. **Build and Flash.**
   - **Build** makes the custom ROM there and then, on the user's machine.
   - **Flash** writes it to a Y2 connected over USB.

Out of scope for the MVP: the onboarding guide and videos, backups, updates,
playlists, and theme choice. Keep the layout ready for them.

### Decisions to make early (with Ben)

**1. How the control scheme gets into the ROM.**

Today the scheme is compiled into Rockbox: `#ifdef INNIOASIS_Y2` blocks in the
keymap, the native button code, Java and `misc.c`. There are two options:

- **(a) Two Rockbox builds.** One APK per scheme; the app picks one. Simple,
  but every scheme doubles CI and kit size.
- **(b) A Rockbox setting (recommended).** Add a Y2 setting, for example
  `y2 controls: ipod|dpad`, and switch at runtime:
  - `get_context_mapping()` in `apps/keymaps/keymap-innioasis-y1.c` picks
    between two sets of tables.
  - The native Play/Previous/Next special-casing in
    `firmware/target/hosted/android/button-innioasis-y1.c` checks the setting.
  - `misc.c`'s iPod-style Previous checks the setting too.

  The app then only writes `y2 controls: …` into `defaults.cfg`, the
  first-boot settings file in the ROM. The user can also change it later on
  the device. One APK serves both schemes.

**2. How the build runs on a user's machine without Docker.**

Today's build needs Docker, debugfs, Java's apksigner and Python. Users won't
have those. The plan:

- **CI** builds the Rockbox APK (GPL; we can publish it with its source) and
  the theme resources.
- **The app** does only the ROM assembly, natively in Rust. Each step is
  listed in "How a ROM is built today". The hard parts are:
  - **Editing the ext4 `system.img`.** Today: debugfs put/rm/mkdir with
    owner, mode and SELinux label `u:object_r:system_file:s0`. Options: a Rust
    ext4 writer, or bundle e2fsprogs' `debugfs` per platform. A golden test
    should compare the result with the Docker build's.
  - **APK signing.** 48 platform apps are re-signed with the user's own
    platform key, and Rockbox runs as the system user (`sharedUserId
    android.uid.system`), so it must match. Options: a Rust APK signer (v1
    JAR signing is enough for Android 4.4), or bundle a JRE plus apksigner
    (heavy).
  - **The user's platform key.** Generate it once per user and keep it. It
    must never leave their machine. Losing it means the next ROM can't update
    in place (a full flash still works).
  - **Getting the base.** Download the stock 3.2.1 firmware on the user's
    machine and check its SHA-256. Never bundle or host Innioasis firmware.

**3. Flashing.** Mac first: Ben is on macOS.

- **macOS:** Ben flashes with the manufacturer's `InnioasisUpdater.app`
  1.1.7 (from `manufacturer_tool.dmg`; see the memory note
  `y2-mac-flash-tool`). It is notarized, and internally runs a `flash-cli`
  subprocess (mtkclient over libusb). For the MVP, either:
  - drive that app or its CLI (check the arguments it uses), or
  - hand off to it with the ROM path ready.

  Writing our own flasher is a later, careful step. Updater CE disabled
  mtkclient installs for the Y2 because they "brick devices".
- **Windows:** later, through SP Flash Tool in console mode, as Updater CE
  does.

### Suggested shape

```
Tauri v2 app
  UI (one view): Controls [iPod Classic | Rockbox D-pad]   Logo [drop PNG, preview still + animation]
                 [Build ROM] → progress, ROM SHA-256      [Flash] → steps + live device state
  Rust core:
    base     download + verify stock 3.2.1, cache it
    kit      our Rockbox APK + theme tree + defaults.cfg (from CI, versioned)
    romkit   the build_rom.py steps in Rust (system.img, re-signing, boot.img, scatter zip)
    splash   tools/make_splash.py in Rust (logo.bin + bootanimation.zip)
    flash    drive/hand off to InnioasisUpdater on macOS
    device   USB detection (MTK preloader/BROM, the Y2 as a drive)
```

Port `tools/make_splash.py` early. It is small and already tested
(`tests/test_make_splash.py`), and it gives the logo picker a real preview:
the still, and the animation's frames.

---

## Part 2: What we learned

### Device and firmware facts

- **Hardware and OS.** Innioasis Y2: MT6582, Android 4.4.2.
- **Stock 3.2.1:** `ro.secure=1`, no ADB, no `/sbin/adbd`, and SELinux is
  enforcing.
- **The release base** is "Original Software 3.2.1": the y1-community
  `y1-stock-rom` release `3.2.1`, sha256
  `7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a`.
- **The partition list** comes from `MT6582_Android_scatter.txt`.
- **Partitions the build touches:** `system.img` (ext4), `boot.img` (MTK
  header plus ramdisk) and `logo.bin` (the LOGO partition, max 3 MiB).
- **Storage:**
  - `/storage/sdcard0` is internal storage (FAT). Rockbox's home,
    `/sdcard/.rockbox`, lives there.
  - `/storage/sdcard1` is the microSD. Ben's crate card is 512 GB **exFAT**.
- **Screen and controls.** The screen is 480×360. The click wheel has a
  wheel, Centre, Back (top), Previous (left), Next (right) and Play/Pause
  (bottom). The volume keys are on the side.
- **Key layout.** The ROM overrides the key layout in
  `rom/overlay/system/usr/keylayout/mtk-tpd.kl`:

  | Button | Android key |
  |---|---|
  | Wheel | MEDIA_PLAY / MEDIA_PAUSE (works with the screen off) |
  | Previous / Next | MEDIA_PREVIOUS / MEDIA_NEXT |
  | Centre | ENTER |
  | Back | BACK |
  | Play | MEDIA_PLAY_PAUSE |

### How a ROM is built today

The reference is `rom/build_rom.py`, run in Docker by `build.sh`.
`ADB=1 ./build.sh` makes a test build with root ADB.

1. Copy the stock scatter and its download files.
2. Re-sign every app signed with the platform key (48 of them) with our key.
   Remove the stock launcher (`MyLauncher.apk`).
3. **Rockbox:**
   - The APK goes in `/system/priv-app/org.rockbox.apk`.
   - `librockbox.so` goes in `/system/lib`.
   - The codecs and `libmisc.so` (the resource zip) go in `/system/lib/rockbox`.
4. **Theme and defaults go into libmisc.so** (`add_resources()`):
   - The `themes/rockbox/.rockbox/` tree: the MacClassic-Dark images, cfg
     and backdrop, plus **`defaults.cfg`**.
   - `themes/MacClassic-Dark-Y2DJ.wps`.
5. **Splash** (`--splash`): replaces `logo.bin` and
   `/media/bootanimation.zip`. They're made by `tools/make_splash.py` from a
   PNG and the stock `logo.bin`. Only the two boot-logo images change; the
   charging screens stay.
6. **Overlay:** `rom/overlay/system`, the key layouts so far.
7. **Test builds only (`--adb`):** edit the boot.img ramdisk
   (`rom/boot_image.py`): set ADB props, add `/sbin/adbd` copied from another
   Y2 boot.img, and add an init.rc service that turns ADB on after boot. A
   release build doesn't do this.
8. **Package:** a zip the flasher accepts (`rom/package_rom.py`).

Tests: `cd tests && python3 -m unittest test_boot_image test_build_rom
test_package_rom`. All 18 pass. `tests/test_make_splash.py` covers the
splash tool.

### Rockbox on the Y2: what the app must get right

- **Paths are `/sdcard/.rockbox/...`, not `/.rockbox/...`.** This build's
  `ROCKBOX_DIR` is `/sdcard/.rockbox` (`tools/configure`, target 311). A cfg
  that names `/.rockbox/wps/X.wps` makes Rockbox look for
  `/sdcard/.rockbox/wps//.rockbox/wps/X.wps`, and Now Playing silently falls
  back to the plain text "failsafe" screen. This cost us hours.
  - Write full `/sdcard/.rockbox/...` paths.
  - Write `-` for "no icon set".
- **First-boot settings.** When there is no `config.cfg`, the Java side
  (`android/y1/.../RockboxService.java`) writes one and appends
  `/sdcard/.rockbox/defaults.cfg` from the ROM.
  - **This is where the app's choices go:** theme, control scheme, playlist
    folder, pause on unplug, auto-off.
  - It only applies on a fresh install: an existing `config.cfg` wins.
  - The app should say so, or offer to reset settings.
- **Resource updates.** `libmisc.so` is re-unpacked to `/sdcard/.rockbox`
  whenever it changes.
  - What triggers it: a stamp in Rockbox's private storage, holding the
    file's mtime and size.
  - Two bugs in the old logic, both fixed this session: it compared dates
    (the Y2's clock starts in 2022, and FAT can't keep the dates), and on
    later unpacks it wrote into a junk path in private storage.
- **Theme.** The default theme is MacClassic-Dark with Ben's volume bar.
  - It shows album art, read from art embedded in the files: baseline JPEGs,
    including in AIFF files' ID3 chunk.
  - The volume bar is hidden until the volume changes, then shows for 6 s
    (`%?mv(6)<%Vd(v)|>`).
  - `checkwps` validates a theme. Build it with
    `tools/configure --target=311 --lcdwidth=480 --lcdheight=360 --type=C`.
- **Defaults Ben wants:**
  - the playlist folder on the card: `playlist catalog directory:
    /storage/sdcard1/Playlists`;
  - `sort playlists: oldest`;
  - start directory `/storage/sdcard1/`;
  - `pause on headphone unplug: pause` (Rockbox's default is off; Ben wants
    it to pause).
- **Volume:**
  - The volume keys change Android's music volume, with no Android pop-up.
  - Rockbox follows the change through `VOLUME_CHANGED_ACTION`, and starts
    the 6 s bar timer.
  - In Now Playing, the wheel also changes the volume.

### The iPod Classic scheme (Ben tested it and likes it: "peak nostalgia")

| Button | Lists and menus | Now Playing |
|---|---|---|
| Wheel | move, accelerating when spun fast (Ben chose to keep it) | volume |
| Centre | open/select | play/pause |
| Hold Centre | context menu, opening **while still held** (at about 0.3 s) | context menu, opening while held |
| Back | up one level; at the top, back to the previous screen | back to the list the track was picked from, with it selected |
| Hold Back | nothing | main menu |
| Previous / Next | **always change track**, never navigate | short press skips; hold seeks |
| Previous, more than 3 s into a track | restarts the track (like an iPod) | the same |
| Play/Pause | pause/resume **on every screen** | pause/resume |
| Volume keys | volume, no Android pop-up | the same, and the volume bar shows |

What Ben said that shaped it:

- **"I want back to be the main form of navigation… really try to emulate the
  original iPod as much as possible."**
- **On the context menu:** with no feedback, a hold-and-release context menu
  feels broken. "There's no ui to show that the long press was done." So it
  opens while the button is still held.
- **Back from Now Playing must return to the playlist view of that track.**

Where it lives in the fork:

- `apps/keymaps/keymap-innioasis-y1.c`: the `#ifdef INNIOASIS_Y2` tables.
- `firmware/target/hosted/android/button-innioasis-y1.c`:
  - Play posts `BUTTON_MULTIMEDIA_PLAYPAUSE`.
  - On Previous/Next, a short press posts `BUTTON_MULTIMEDIA_PREV/NEXT`. A
    press held past 0.3 s stays a held button, so it seeks.
- `apps/misc.c`:
  - the iPod-style Previous;
  - the volume-change time for `%mv`.
- `android/y1/.../RockboxFramebuffer.java`:
  - the volume keys, with no pop-up;
  - Centre no longer shuts the device down after 5 s on the Y2.

**Known gap:** Rockbox's on-screen keyboard and settings screens lost
Previous/Next. In settings screens the wheel moves through the list and
changes values. The keyboard isn't checked yet.

### The Rockbox D-pad scheme (the other option)

This is what Rockbox has out of the box. Ben's description: up, down, left
and right on the four click-wheel buttons, Centre is OK, and holding Centre
opens the context menu.

- **Base it on Rockbox's generic Android keymap**, the `ANDROID_PAD` one in
  `apps/keymaps/keymap-android.c`. SPYCE V2.5 used it, and it's in
  `sources/v2.5/.../rockbox-y1`. A list of how SPYCE's controls behaved was
  made this session, comparing them file by file with the fork's.
- **Map the buttons:**
  - Back → up;
  - Play/Pause → down;
  - Previous → left;
  - Next → right;
  - the wheel still scrolls.
- **Confirm the details with Ben:**
  - what the wheel does;
  - whether the volume keys behave as in the iPod scheme.

### Auto-off: the next big topic (not designed yet)

This matters for gigs: "I can't risk having this thing turn off while it's
plugged into a deck" during a 2-hour set.

- **Rockbox's idle poweroff.** It is 15 min (`idle poweroff: 15`, written by
  RockboxService).
  - It only counts while nothing is playing.
  - Rockbox already skips it while a charger is detected
    (`firmware/powermgmt.c` `handle_auto_poweroff`, `CONFIG_CHARGING`). Not
    tested on a deck.
- **Proposed:** a Y2 hard guard, so auto-off never fires while anything is
  connected over USB or the card is shared. Then test on a CDJ with auto-off
  set to 1 min.
- **Android can still shut down** on a critically low battery.
- **The app should expose the auto-off setting** (off, or minutes).

### USB disk mode (built, flashed? not yet)

The bug Ben hit with a CDJ-3000: the third connection never showed "Turn on
USB storage". The log showed why:

- After USB storage is turned off, Android re-checks the 512 GB exFAT card.
  It takes **16 s** and blocks MountService.
- Unplugging during the check left MountService's share state broken.
- The stock pop-up is unreliable on this firmware anyway. SPYCE's source says
  so too.

**Fix (in the fork, built into the latest test ROM, not tested yet):**
`android/y1/.../Y2DiskMode.java`.

- On `UMS_CONNECTED`, Rockbox calls `StorageManager.enableUsbMassStorage()`
  by reflection. It runs as the system user, so it has
  `MOUNT_UNMOUNT_FILESYSTEMS`.
- It waits until both volumes are mounted first, and retries on each
  `MEDIA_MOUNTED`.
- The service's blocking "wait for storage" loop is gone. It now waits for a
  `MEDIA_MOUNTED` broadcast instead.
- **Expected side effect:** vold kills processes holding files on a volume it
  shares, so Rockbox is killed and restarts after unplugging. What the screen
  shows while shared is unknown.

To watch it work, run a filtered logger on the device that survives
disconnect:

```bash
adb shell 'trap "" HUP; logcat -v time -f /data/local/tmp/usb.log -r 2048 -n 3 \
  UsbDeviceManager:V StorageNotification:V MountService:V VoldConnector:V Vold:V \
  DirectVolume:V UsbStorageActivity:V Y2DiskMode:V RockboxService:V *:S </dev/null >/dev/null 2>&1 &'
```

**For the app's onboarding:** teach "eject on the deck, then unplug".
Mention the 16 s check after unplugging.

### Flashing and working with the device

- **Never flash without Ben's explicit OK. Ben flashes himself.**
- **After a flash:** press the pinhole once, then it boots.
- **The flash hangs at "fuse library not installed", then DETECT_TIMEOUT.**
  - The "fuse" line is harmless.
  - The cause is Pioneer's USB helpers (`FwUpdateManagerd`, `DJM-A9
    AutoLauncherd`) and `Android File Transfer Agent` holding USB.
  - Ben kills them himself (see the memory note `flash-hang-pioneer-helpers`).
  - **A DJ's Mac will have these.** The app must detect them and tell the
    user, or offer to quit them.
- **ADB test builds** (`ADB=1`) give root ADB. Useful tricks:
  - **Swap a library without flashing:** `mount -o remount,rw /system`, then
    push it.
  - **Screenshots of Rockbox:** `screencap` comes back black. Read
    `/dev/graphics/fb0` instead: 480×1080, 3 frames of 480×360, BGRA. Frames
    can be stale.
  - **`input keyevent` doesn't reach Rockbox.** Ask Ben to press buttons.
  - **Restarting Rockbox:** `am force-stop` races with the sticky service,
    which restarts at once with the old settings and can save them over a
    pushed `config.cfg`. Kill the process, push, then start it again, and
    check the result.
  - **The device shell has no sed, head or tail.** Edit files on the Mac and
    push them.
- **Rockbox's `DEBUGF` is compiled out of release builds.** For temporary
  logging, use `__android_log_print`, and remove it afterwards.

### Ben's rules (always)

- **Never add Claude or Anthropic attribution:** commits, PRs, comments, app
  metadata, the about screen. Commit as Ben's configured git identity.
- **Commit or push only when Ben asks.** No force-push without asking.
- **Never publish device data:** eMMC backups, card snapshots,
  `hwparam.json`, the keystore, ROM images. The platform key in `keys/` is
  private.
- **Never touch the DJ_CRATE card in the Mac's SD slot** unless Ben names it.
  Reading files from the card in the Y2, over ADB, was fine for diagnosis.
- **The factory-fresh second Y2** is only for the final full-ROM test, with
  Ben's OK, and backed up first.
- **Don't commit `docs/plans/2026-11-03-tauri-installer.md`** unless Ben says
  so.

---

## Part 3: State of the repos right now

- **Main repo** `teknal-studio/y2-rekordbox-player`, branch `base-rom`:
  - **Pushed:** up to `2d5877f`.
  - **Uncommitted:**
    - the theme and resource merge, and the splash wiring
      (`rom/build_rom.py`, `build.sh`);
    - `themes/rockbox/` (MacClassic-Dark files and `defaults.cfg`);
    - the theme's 6 s volume bar;
    - the `install_theme.py` path fix;
    - new tests in `tests/test_build_rom.py`.
- **Fork** `teknal-studio/rockbox`, branch `y2`, the submodule at `rockbox/`:
  - **Pushed:** up to `7bb8cac626`.
  - **Uncommitted:** all of this session's Rockbox work:
    - the playlist, Back and AIFF patches, and the title display;
    - the resource-unpack fix and first-boot defaults (RockboxService);
    - the iPod controls (keymap, native buttons, misc.c, Java);
    - disk mode (`Y2DiskMode.java`) and the non-blocking storage wait.
  - **Ben hasn't asked to commit it yet.** The usual flow: commit in the
    fork first, push the fork, then commit the new submodule pointer in the
    main repo.
- **On Ben's test Y2:** the build with the iPod controls (sha256
  `afceed0c…`). Disk mode is built (`8a23fd88…`) but not flashed yet.
- **README.md** documents the two-repo layout and the submodule, and
  explains how to build. Update it when the app lands.
