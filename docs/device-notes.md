# Device notes

Results from one Innioasis Y2 (stock firmware FM_3.2.4, MT6582, Android 4.4.2) with a 512 GB exFAT microSD holding a full rekordbox USB export, October–November 2026.

## Y2 startup progress

The still and spinning record run before the Rockbox home screen can
report live work. For both a first boot after flashing and a repeat boot,
time power-on to the first **STARTING UP** frame separately from that
frame to the first usable screen. Record the card and export state with
each measurement. Neither interval has been measured on hardware for YF-6.

The archive count includes folders. A database step counts index work,
not tracks. When a count pauses, only the dots should move. A repeat boot
with current player files and an existing configuration should skip
unpacking and defaults. Waking the screen should return directly to the player.

On-device checks still outstanding include the artwork transition, slow
storage with and without a card, a database update, a setup warning, USB
and playlist handovers, and the first interactive frame for the menu,
restored playback and a prompt. Check the wheel, hold and volume after wake.

## USB storage

- Stock and Y2-Rockbox present pure USB mass storage (`0BB4:0001`), no ADB, with two LUNs: LUN 0 is internal storage (5.9 GB FAT32, no partition table), LUN 1 is the microSD as a whole disk (MBR).
- Works as a rekordbox device on a CDJ-3000, over Pro DJ Link, and on an OPUS-QUAD.
- Did not work on one XDJ-RX3 at a venue. Not reproduced. Pioneer says its players read only the first partition, so the card being LUN 1 is the main suspect. AlphaTheta lists exFAT as supported on the XDJ-RX3 (a forum post says from firmware 1.11).
- `rom/patch_vold.py` makes the card LUN 0 and internal storage LUN 1 (the ROM build applies it; stock 3.2.1 has the same vold as Y2-Rockbox V2.5). Stock 3.2.1's init.rc starts `/system/xbin/vold`, not `/system/bin/vold`, so the build patches both; patching only `/system/bin/vold` changed nothing. vold gives LUN 0 to the volume whose mount point equals `EXTERNAL_STORAGE` (`/storage/sdcard0`, internal), and the patch inverts that. A 2014 Prius head unit reads both LUNs: with the card as LUN 0 it still skipped the card (mostly AIFF and FLAC, which it can't play; 64 GB FAT32) and played an MP3 from internal storage. The kernel fixes the LUN count at two, so a second slot remains.
- The CDJ writes to the card: `export.pdb` grew from 774,144 to 790,528 bytes after use and still parses.
- macOS writes `._` files on exFAT and FAT. Removing them changes folder times, which matters for playlist order (see below).

## SD card loss on the Y2

At startup or after USB sharing, Android can report the card as unmounted before it starts checking it. Rockbox keeps the library unavailable during that interval and preserves the index, queue and resume position until it can verify the card. A recorded removal still takes priority. Once checking begins, an unmount counts as a loss.

The host replay also covers USB disconnect while internal storage is still shared. Rockbox remembers that USB took the storage through the temporary unmount. When internal storage returns, Rockbox checks the card again. The same verified card keeps its saved library and playback position. A different or absent card clears that card’s library and queue.

On an ordinary start without a card, Rockbox keeps an internal-only queue and its resume position. It checks the saved playlist commands and any referenced internal M3U for removable paths before replay. A recorded loss or card replacement still ends the previous playback session. Host tests replay the queue after Stop and restart, including relative filenames, mixed storage and a card entry late in a long queue.

Rockbox treats Android’s eject, unmount and removal notifications for `/storage/sdcard1` as a single loss. USB sharing has its own handover. The retiring process mutes its AudioTrack before storage cleanup, cancels playback and leaves a private marker so a restart opens the main menu. The new process checks the removable SD CID before reusing an internal index. An ambiguous or inaccessible CID limits indexing to the current session. Playlist reuse also requires matching hashes of the export and generated files.

Host tests use simulated media events, a fake AudioTrack, JNI and native Rockbox functions. They cover a blocked write and read, delayed callbacks, interrupted browsing, a handover timeout, a replacement export with the same size and timestamp and preservation of user files. The service replay rejects writes to a read-only card fixture and compares its file manifest before and after.

These are host results. The Y2’s access to the CID, Android notification delay, time to audible silence, physical output behavior and time for the launcher to return to the menu have not been measured on hardware. No live card pull or live playback test was performed.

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
