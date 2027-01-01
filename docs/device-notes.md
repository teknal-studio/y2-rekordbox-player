# Device notes

Results from one Innioasis Y2 (stock firmware FM_3.2.4, MT6582, Android 4.4.2) with a 512 GB exFAT microSD holding a full rekordbox USB export, October–November 2026.

## USB storage

- Stock and Y2-Rockbox present pure USB mass storage (`0BB4:0001`), no ADB, with two LUNs: LUN 0 is internal storage (5.9 GB FAT32, no partition table), LUN 1 is the microSD as a whole disk (MBR).
- Works as a rekordbox device on a CDJ-3000, over Pro DJ Link, and on an OPUS-QUAD.
- Did not work on one XDJ-RX3 at a venue. Not reproduced. Pioneer says its players read only the first partition, so the card being LUN 1 is the main suspect. AlphaTheta lists exFAT as supported on the XDJ-RX3 (a forum post says from firmware 1.11).
- `rom/patch_vold.py` makes the card LUN 0 and internal storage LUN 1 (the ROM build applies it; stock 3.2.1 has the same vold as Y2-Rockbox V2.5). Stock 3.2.1's init.rc starts `/system/xbin/vold`, not `/system/bin/vold`, so the build patches both; patching only `/system/bin/vold` changed nothing. vold gives LUN 0 to the volume whose mount point equals `EXTERNAL_STORAGE` (`/storage/sdcard0`, internal), and the patch inverts that. A 2014 Prius head unit reads both LUNs: with the card as LUN 0 it still skipped the card (mostly AIFF and FLAC, which it can't play; 64 GB FAT32) and played an MP3 from internal storage. The kernel fixes the LUN count at two, so a second slot remains.
- The CDJ writes to the card: `export.pdb` grew from 774,144 to 790,528 bytes after use and still parses.
- macOS writes `._` files on exFAT and FAT. Removing them changes folder times, which matters for playlist order (see below).

## Playlists

- The stock player shows `.m3u8` files but does nothing when one is opened, so Rockbox is required.
- `tools/pdb_playlists.py` reads `PIONEER/rekordbox/export.pdb` and writes a nested `Playlists/` tree that mirrors the rekordbox folders and playlists.
- Track paths must be absolute (`/storage/sdcard1/Contents/...`). Rockbox's `path_remove_dot_segments` removes only one level of consecutive `..`, so relative paths from nested playlists fail.
- Order: Rockbox sorts the catalog by name or date. The generator stamps modified times in rekordbox order (10 seconds apart, wider than FAT's 2-second resolution), and `sort playlists: oldest` in the Rockbox config uses them. `tools/stamp_card_playlists.py` reapplies the times after copying to a card and cleaning `._` files.
- Settings to load once from Files (a `.cfg` opened in the file browser is applied):

  ```
  playlist catalog directory: /storage/sdcard1/Playlists
  sort playlists: oldest
  ```

- After a new rekordbox export, regenerate and restamp. The goal is to read `export.pdb` on the device instead, so a plain rekordbox sync is enough.

## Fixes from the old SPYCE build

The old build patched SPYCE's V2.5 source with these. That build is gone
(`git log -- build/patches` has the patches). The fork's `y2` branch
carries the AIFF, folder and title fixes (commit `7f78b163ea`). The new
base handles volume keys in Java and storage in its own disk mode code
(`Y2DiskMode`, `RockboxService`), so the launch, volume and storage
patches were not carried over as they were.

| Patch | Problem | Fix |
|---|---|---|
| `y2dj-playlists-aiff.patch` | 455 of 696 AIFFs skipped: rekordbox/Core Audio writes a 4 KiB `FLLR` chunk and the codec only searched the first 1024 bytes | Search the first 8192 bytes |
| same | Playlist catalog hid folders | Show directories when the M3U filter is on, sorted with playlists |
| same | Back from a nested playlist went to the top-level Playlists folder | Reopen the folder that holds the playlist, and count levels from the Playlists folder, so Back goes up one level at a time |
| `y2dj-launch-guard.patch` | After turning USB storage off, Rockbox sometimes stuck on "Restoring storage..." because a stale preference denied its own restart | Allow Rockbox's own restart when both saved routes are blank and the boot route property says Rockbox |
| `y2dj-title-display.patch` | Playlist track lists showed file names | Default Track Display to "Title from ID3 tags" (falls back to the file name) |
| `y2dj-volume-keys.patch` | The volume buttons did nothing. The keypad reports each press as a 40–75 ms down/up pair (seen in `y2_p12_volume_hold_v5.log`), and the polled button path can miss it | Post volume presses through the button queue, like the wheel, and log `RockboxVolume:` markers for each volume key |
| `y2dj-storage-guard.patch` | After unplugging from a CDJ-3000, Rockbox came up with default settings (yellow menus, small font). Android restarted the `START_STICKY` Rockbox service while internal storage was still shared over USB; it found no `config.cfg` and began saving defaults (`config.cfg.new`). `y2dj-launch-guard.patch` let that restart through, because the restarted process reads blank route preferences | `RockboxService.doStart` refuses to start Rockbox, and stops the service, unless `/storage/sdcard0` is mounted and writable. The activity's storage gate starts it once storage is back |

Titles come from file tags, not from rekordbox, so titles edited only in rekordbox will differ.

The launch guard fix can't be triggered on demand. Look for `staleRouteRecovered=true` in the marker log to see it act.

## Hold

Hold (spec `docs/superpowers/specs/2026-11-29-hold-design.md`) lives in the
Android layer of the fork. `Y2Hold.java` decides, `Y2HoldOverlay.java`
draws and buzzes. Every button event for Rockbox goes through
`RockboxFramebuffer.buttonHandler`/`buttonHandlerRepeat`, now Java wrappers
around the natives. That includes the media button broadcasts that carry
the wheel with the screen off. So one gate covers all of them.

Back never reaches Rockbox while it's down. Java hands over each whole
press on release through `nativeBackPress`:

- a short press is `BUTTON_MENU` then `BUTTON_MENU|BUTTON_REL`;
- a long press (0.3 to 1 s) adds `BUTTON_MENU|BUTTON_REPEAT` between the two.

So in lists, Back acts on release rather than on press. The theme's padlock
is MacClassic-Dark's own `%?mh` slot, which `nativeSetHold` feeds. Hold is
not remembered: a new Rockbox process (reboot, disk mode) starts with it
off.

Checked on the device (2026-11-30): locking, unlocking, cancelling,
the blocked message and the padlock all work as designed. With the screen
off, some presses were missed; the logs had rolled over before they could
be read, so the cause is open. A hold log (each key and what `Y2Hold` did
with it) would show whether those presses reach Java at all.

Known small gaps from the code review, left as they are: pressing Power
during a Back hold still counts the release as a press; a blocked press
during the unlock ring hides the ring; the static `current` overlay keeps
its Activity alive; `Y2Hold.on()` is unused.

## Long sessions

Playback ran 1 h 39 min on battery with no drops (2026-11-29). After
unplugging from a computer, Rockbox came back with its theme and
playlists. `RockboxService` writes `idle poweroff: 15` into a new
config: the Y2 turns off after 15 minutes stopped or paused.

## Flashing

- The Innioasis Updater flashes a full ROM over a plain plug-in (no buttons): it drives mtkclient with the Y2 preloader and `MTK_AllInOne_DA.bin`. Take the card out first. After "Flash Complete", unplug, press the pinhole once, then power on.
- A full ROM flash resets internal storage, including Rockbox settings.
- Boot keys: Volume Up boots the other player (stock), Volume Down opens Boot Settings.

## Backup

- mtkclient can read the whole eMMC (`rf`, about 2.4 MB/s, 7.8 GB). The eMMC has no GPT; the MBR sits at 12 MiB.
- So far it has only worked in BROM mode (hold Volume Up + Volume Down while plugging in) with `--preloader preloader_eastaeon82_wet_kk.bin`. The next test is the Updater's plain plug-in method with its DA loader.
- A backup includes `/data` and device identifiers. Keep it private.
- Restoring from a backup has not been tested.

## First use on a running Y2

Device testing caught an insertion that left the library empty until the
tester opened Music Database and confirmed initialization. The agreed
behavior after that test is to scan every card automatically, including
first use. A verified card ID lets the Y2 keep history after a successful
scan. With no reliable ID the library lasts for that mount only.

## Card removal after indexing

On the Y2, removing a second card after indexing could leave Rockbox
unresponsive. The database worker waits on a queue between checks even
after the progress screen closes. A host reproduction showed that posting
to that queue from Android’s media receiver could race the worker’s
timeout and put the same thread on Rockbox’s runnable list twice.

`Y2CardMonitor` now invalidates the native library before updating the
screen. The receiver never waits for a search to close or wakes the
Rockbox queue. The worker checks for a new mount every 200 ms while idle
and waits for existing readers to release the old index before rebuilding.
The host test `test_eject_after_indexing_and_repeated_swaps` exercises
both immediate removal and removal after cleanup, including open searches.

## Y2 database rescans — device checks pending

The host tests use fixture mounts and synthetic IDs. The shipping app’s access to the removable card ID and storage usage on a physical Y2 remain unverified.

- Check as the shipping app on Android 4.4. Resolve the single raw `/mnt/media_rw/sdcard1` entry in `/proc/self/mountinfo` through `/sys/dev/block/<major>:<minor>`. For a partition, follow its parent disk. Confirm `device/type` reports SD and the app can read a stable 32-digit hexadecimal `device/cid` across cold boot, reinsertion and USB return. Confirm two cards differ. Keep actual IDs private. If the mapping is unavailable or ambiguous, check that a full scan still starts and no history carries over between mounts.
- Start without media and wait for the main menu. Insert a card that has never been indexed, leave the controls alone and verify that progress appears without a prompt. After it closes, open Music Database and check the tracks. Repeat with a card from older firmware, with no rekordbox export and after playlist sync.
- Boot with a new card and then with a recognized card. Verify one scan per mount. Test Back, reopening Music Database, Hold, volume and waking the screen on a large library. After a failed first scan, verify that reinsertion and Initialize Now both retry.
- Check whether the app can list protected entries such as `.android_secure` but cannot read them. On a card with a protected folder and an excessively long path, verify that ordinary tracks still appear. If the card root is unreadable, verify that the player shows “Database not updated” and keeps the last complete index.
- Compare artist and track lists after editing files off the player and swapping A → B → A. Include matching paths with different ratings and resume positions. Try an empty card and check disk mode during scanning. Check the feature makes no writes to the card.
- Open a track’s context menu in Database, then swap in a known card without pressing a key. Check that progress opens immediately. Repeat with the quick screen and Shortcuts, including reinserting the same card. Closing a screen must never restore the old selection or start playback from it.
- Boot with card A and remove it when its library is ready. Insert B, wait for indexing to finish and remove B. Check immediately that the wheel and Back still work and that Music Database cannot open B’s tracks. Insert A again without restarting. Repeat with removal both as progress closes and several seconds later.
- Pull the card during scanning and indexing, replace it immediately, and repeat with a process restart. Verify the old screen closes, no previous library or pending commit prompt appears, and a new scan can finish. Measure peak internal usage with a previous index and replacement present, then test low space. The last complete slot should survive failure.
