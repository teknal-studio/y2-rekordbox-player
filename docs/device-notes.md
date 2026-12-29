# Device notes

Results from one Innioasis Y2 (stock firmware FM_3.2.4, MT6582, Android 4.4.2) with a 512 GB exFAT microSD holding a full rekordbox USB export, October–November 2026.

## USB storage

- Stock and Y2-Rockbox present pure USB mass storage (`0BB4:0001`), no ADB, with two LUNs: LUN 0 is internal storage (5.9 GB FAT32, no partition table), LUN 1 is the microSD as a whole disk (MBR).
- Works as a rekordbox device on a CDJ-3000, over Pro DJ Link, and on an OPUS-QUAD.
- Did not work on one XDJ-RX3 at a venue. Not reproduced. Pioneer says its players read only the first partition, so the card being LUN 1 is the main suspect. AlphaTheta lists exFAT as supported on the XDJ-RX3 (a forum post says from firmware 1.11).
- `rom/patch_vold.py` makes the card LUN 0 and internal storage LUN 1 (the ROM build applies it; stock 3.2.1 has the same vold as Y2-Rockbox V2.5). Stock 3.2.1's init.rc starts `/system/xbin/vold`, not `/system/bin/vold`, so the build patches both; patching only `/system/bin/vold` changed nothing. vold gives LUN 0 to the volume whose mount point equals `EXTERNAL_STORAGE` (`/storage/sdcard0`, internal), and the patch inverts that. A 2014 Prius head unit reads both LUNs: with the card as LUN 0 it still skipped the card (mostly AIFF and FLAC, which it can't play; 64 GB FAT32) and played an MP3 from internal storage. The kernel fixes the LUN count at two, so a second slot remains.
- The CDJ writes to the card: `export.pdb` grew from 774,144 to 790,528 bytes after use and still parses.
- macOS writes `._` files on exFAT and FAT. Removing them changes folder times, which matters for playlist order (see below).

## Bluetooth music on the stock 3.2.1 base

### Airplane mode

Stock 3.2.1 defaults to airplane mode on. `rom/patch_airplane.py` changes
only `def_airplane_mode_on` in the SettingsProvider resource table before
signing. Android reads this default when it creates the settings database
on empty userdata. Bluetooth still defaults to off. The stock airplane
mode radio list (`cell,wifi,nfc,wimax`) omits Bluetooth, so this change
alone doesn't establish the cause of a Bluetooth failure.

Checked both packaged ROMs with `aapt dump --values resources`. In the
production and debug providers, airplane mode and Bluetooth both default
to off. The four airplane-mode value bytes were the only changes to the
provider payload apart from signing. Both radio lists and the optimized
code matched stock. Both images kept stock userdata, and the production
boot image matched stock with ADB absent.

The production-only Y2 had Bluetooth failures. Music worked on the debug
Y2 with the latest firmware. Neither unit was connected during the ROM
checks, so the live airplane mode and Bluetooth power settings on both
players are unknown.

Before flashing, check Settings → Android System Settings → More… →
Airplane mode if available. On a debug unit also read
`adb shell settings get global airplane_mode_on` and
`adb shell settings get global airplane_mode_radios`. Record the firmware,
airplane mode and Bluetooth power on each unit. If airplane mode is on,
test the affected player before and after turning it off, keeping the same
firmware, pairings, track and volume. Note any Bluetooth power change.
A full flash erases this evidence along with the saved pairings.

| On-device check after a full flash | Production | Debug |
|---|---|---|
| Normal startup with airplane mode off, still off after a cold reboot | Unverified | Unverified |
| Manually enabled airplane mode survives a Rockbox restart and reboot | Unverified | Unverified |
| Radio activity and idle battery use compared with the same unit before flashing | Unverified | Unverified |

After checking persistence, turn airplane mode off again and enable
Bluetooth normally. For each receiver, record the setting, first connection
and reconnect separately. Check that the Sony plays only through the
headphones and that its controls work. For the parked Prius, confirm
that “Connect for music” on the head unit routes playback to the car.
Keep any untested or failing case open even if the setting checks pass.

### Mixer and receiver checks

The Y2 volume replay reproduced a silent transition when Android muted the
old output and reported the new A2DP output already unmuted. If it reported
the new route while still muted, the opposite could happen on unmute. With
the player at 8/20 and Bluetooth at 16/20, the two orders gave 0/20 and
16/20. Both now give 8/20 in the replay, without a system volume write.
This tests the mixer logic. The receiver checks below still need hardware.

In a comparison build, the Bluetooth, MtkBt and Settings app contents
matched stock apart from re-signing. All three verified against the new
platform certificate. The BlueAngel Bluetooth and A2DP drivers and the
audio policy were byte-identical to stock. This leaves the incoming
music request and the paired device's media preference to check on the Y2.

| Receiver | Observation before this change | First connection with fix | Saved pairing reconnect |
|---|---|---|---|
| Sony WH-1000XM4 | The v1.1.3 Y2 returned no scan results with the headphones in pairing mode and the second player off. The second Y2 played through them on a test ROM. | Unverified | Unverified |
| Sony XBN-1000 | The v1.1.3 Y2 discovered and paired with these headphones earlier. In the silent playback report, controls worked and the timer advanced. A2DP playing state was unknown. | Unverified | Unverified |
| 2014 Prius | “Connect for music” fails on the head unit. The last successful profile step is unknown. | Unverified | Unverified |

The comparison changes both the player and the firmware. Before changing
any pairings, check the saved list separately from new scan results and
try a second discoverable accessory in the same scan. The volume replay
cannot explain a missing scan result.

Start on battery with a track known to play over the speaker and wired
headphones. Disconnect other hosts and use one receiver at a time. Record
the firmware version, which end initiated the connection and where sound
was heard. Check Play before adjusting volume, then pause, resume and
skip. Repeat after disconnecting without removing the pairing. For the
parked Prius, start from the head unit on both attempts. A Y2-initiated
connection is a separate diagnostic check.

USB sharing stops Rockbox. On a development unit, reconnect USB after
each attempt and inspect the preceding Bluetooth and audio events with
`adb logcat -d -v time`. Distinguish bonding, A2DP connection and playback,
and the active music output. Keep raw logs and device addresses private.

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
