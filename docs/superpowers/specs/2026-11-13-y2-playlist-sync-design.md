# The Y2 keeps its rekordbox playlists in sync by itself

Date: 2026-11-13. Status: design, approach A and trigger option 1 approved by Ben, awaiting doc approval.

## Why

The Playlists menu on the Y2 comes from `Playlists/` folders of `.m3u8` files that `tools/pdb_playlists.py` and `tools/stamp_card_playlists.py` write onto the card, run by hand on the Mac. Nothing reruns them after a rekordbox export, so the Y2's playlists drift from rekordbox. New playlists are missing, renamed and deleted ones linger (`cp -R` merges), and moved tracks go missing. Ben wants the Y2 to show his current rekordbox tree, in rekordbox order and with its folders, after every export, with nothing to run.

## Goals

- After a rekordbox export to the card, the next Rockbox start on the Y2 shows exactly the rekordbox playlist tree: same folders, same playlists, same order, same tracks.
- No step for Ben. The export might go to the card in the Mac's slot or through the Y2's disk mode; the result is the same.
- A start with no new export costs no noticeable time.
- A failed sync never leaves the Y2 worse off: the previous playlists stay.

## Non-goals

- Editing playlists on the Y2 and writing them back to rekordbox.
- Rockbox's own database browser (artists, albums) built from `export.pdb`.
- Hot cues, beat grids, waveforms or any other rekordbox data beyond playlists.
- Retiring the Mac tools. `tools/pdb_playlists.py` stays the reference implementation and a fallback.

## Anti-goals (a failure even if it works)

- **The Y2 writes anything to the card.** The card stays exactly as rekordbox wrote it (Ben's decision). The generated playlists live on internal storage.
- **A sync that freezes the screen** or triggers Android's "isn't responding" pop-up (see the disk-mode deadlock, 2026-11-10).
- **A half-written playlist tree** after a pulled card, a crash or a damaged database.
- **Rockbox browsing or playing from a folder that's being replaced.**

## Constraints

- Android 4.4 on an MT6582, slow storage writes through Android's FUSE layer. Rockbox runs as the system user (uid 1000, groups include media_rw 1023).
- The card is exFAT, mounted at `/storage/sdcard1` (raw mount `/mnt/media_rw/sdcard1`). Internal storage is vfat at `/storage/sdcard0` = `/sdcard` (raw `/mnt/media_rw/sdcard0`), about 5.9 GB.
- Android checks the card again after every mount, which takes about 16 s for Ben's 512 GB card. The card is unavailable meanwhile.
- Java 6/7-era Android API 19, built by the fork's `android/y1/android.make`. Every `.java` file in `android/y1/src/org/rockbox/` is compiled in. Java source must be ASCII (escape anything else).
- Rockbox sorts the playlist catalog by name unless `sort playlists: oldest`, which sorts by modified time. The Mac tool's order rides on modified times (`ORDER_EPOCH` 2020-01-01 plus 10 s per position). Android's normal storage path (`/sdcard`, FUSE) is known not to set file times reliably (`RockboxService` libmisc stamp, 2026-11-09).
- Track paths in `.m3u8` must be absolute (`/storage/sdcard1/Contents/...`). Rockbox doesn't resolve deep `../` chains (see `write_playlists` in the Mac tool).

## Approaches

- **A. A Java generator in Rockbox's Android service (picked).** When the card mounts and `export.pdb` has changed, a Java port of `pdb_playlists.py` rebuilds the playlist tree on internal storage before Rockbox starts. Rockbox's core barely changes. It's testable on the Mac against the existing synthetic database (`tests/pdb_fixture.py`) and comparable with the Python tool's output. The risk is file times on the Y2 (see Ordering), with a fallback.
- **B. The same generator in C inside Rockbox.** Ordering could stay in memory without file times, but it means much more code in a harder place to test and a native rebuild per change, with no visible benefit. Rejected.
- **C. No files: Rockbox's Playlists menu reads `export.pdb` live.** It could never be stale, but it's the biggest and riskiest change (a new browser inside Rockbox's menus, playing from database entries) and the hardest to keep when merging rockbox-y1 upstream. Rejected.

Ben picked A on 2026-11-13.

## Decided

- **Where:** generated playlists go on internal storage; the card is never written. Rockbox's `playlist catalog directory` points there (the first-boot defaults in `themes/rockbox/.rockbox/defaults.cfg`, and Ben's own config on his test Y2).
- **When (Ben, option 1):** Rockbox starts as soon as its home is mounted, as it does today, without waiting for the card. When the card finishes mounting (at boot, after disk mode, or a card put in while Rockbox runs), the Y2 compares `export.pdb` with the last sync. Unchanged: nothing happens. Changed: the sync screen covers Rockbox, Rockbox exits cleanly the way disk mode makes it exit, the playlists sync, and Rockbox restarts with the new tree. A restart only ever happens right after a new export. (Option 2, waiting for the card before every start, was rejected: it would add the card's 16 s check to every boot.)
- **How it looks:** a full-screen "SYNCING PLAYLISTS" screen in the style of the disk mode screen (`Y2DiskModeActivity`), with a count such as "12 of 212". Rockbox reopens afterwards with the new tree in place.
- **Off the main thread:** the parse and the writes run on a background thread. The main thread only shows the screen and starts Rockbox at the end.
- **All or nothing:** the tree is built in a temporary folder next to the live one and swapped in only when complete. On any failure the old tree stays, the screen says "Playlists not updated" briefly, and Rockbox starts as usual.

## Design

### Trigger and flow

Rockbox starts as it does today (`RockboxService.startService()`: once its home is mounted and no USB host holds the storage). Playlist sync watches the card separately, on the Y2 only:

1. On every `MEDIA_MOUNTED` for the card (`/storage/sdcard1`), and once at service start in case the card was already mounted, look for `PIONEER/rekordbox/export.pdb`. No card or no export: nothing to do.
2. Compare the export's size and modified time, plus the generator's version, with the stamp of the last sync attempt (app private storage, like `libmisc.stamp`). The stamp records successes and failures, so a database that failed once isn't retried on every start; a new export, or a new generator version, is tried again. Match: nothing happens.
3. Otherwise sync:
   - show the sync screen over Rockbox;
   - if Rockbox's core is running, have it exit cleanly, reusing disk mode's exit (the Y2's SYS_REBOOT key, with its timeout fallback);
   - generate on a background thread and swap the tree in;
   - write the stamp;
   - end the process so Android restarts Rockbox fresh, as disk mode does (Rockbox's native state can't start twice in one process).

   If Rockbox's core hasn't started yet (the card mounted before Rockbox got going), hold its start until the sync ends instead of exiting it.
4. While a USB host holds the storage, nothing syncs. Disk mode owns that time; the sync runs on the card's next mount after the unplug.

This covers every way a new export arrives: a boot with the card from the Mac's slot, a return from disk mode, or a card swapped while the Y2 is on (if Android ends Rockbox when the card goes, Rockbox restarts without it and the sync runs when the card mounts).

### The generator

A Java class (say `Y2PlaylistSync`) ported from `tools/pdb_playlists.py`:
- **Parsing:** read `export.pdb` into memory and parse the same four tables (tracks 0, artists 2, playlist tree 7, playlist entries 8) with the same offsets and DeviceSQL string rules.
- **Writing:** for each playlist, the same `#EXTM3U`/`#EXTINF` format and the same absolute paths under `/storage/sdcard1`. It mirrors the tree with the same file name cleaning and the same de-duplication of clashing names.
- **Equivalence:** for the same database, its tree, file names and file contents match the Python tool's `--playlists` output byte for byte.
- **Dangling entries (my call):** a playlist entry whose track isn't in the tracks table is skipped, not fatal. The Python tool crashes on it today (`tracks[tid]`); it changes to skip too, so the two stay equivalent.

### Ordering

Rekordbox order must survive into the Y2's Playlists menu, folders included. The first step of the work is to check on the device whether the system user can set modified times on internal storage through the raw mount (`/mnt/media_rw/sdcard0`), and whether those times show up through `/sdcard` where Rockbox reads them.
- **If they do:** write the tree through the raw mount with the Mac tool's times, and keep `sort playlists: oldest`.
- **If they don't:** the generator writes an order list per folder, and a small change to the fork's playlist catalog (`apps/playlist_catalog.c` / `apps/filetree.c`, where the rekordbox-order patch already lives) sorts by it.

The builder picks based on the device result. Either way the order Ben sees is the same.

### Location and swap

The live tree is a dedicated folder on internal storage that the generator owns and replaces wholesale. The temporary tree is built beside it, then the folders are renamed: live to old, temporary to live, then old deleted. A leftover temporary or old folder from an interrupted run is cleaned up on the next run. The exact folder name is the builder's call. It should be clearly the rekordbox mirror, because Rockbox playlists saved by hand into it would be replaced by the next sync.

### The sync screen

A small activity like `Y2DiskModeActivity`: full screen, black, monospace, swallows the buttons. It shows "SYNCING PLAYLISTS" and "rekordbox -> Y2" with a count of playlists written, then on failure "Playlists not updated" for about 2 s. It closes when the sync ends.

## Scale (Ben: "I am light. Some people will have 10k+ tracks")

Ben's library is small. The design has to hold for large ones: 10,000 to 50,000 tracks, around 1,000 playlists, 100,000+ playlist entries, an `export.pdb` of tens of MB.
- **Memory:** don't load the whole database onto the Java heap or build objects for every track's 21 strings. Map the file (`FileChannel.map`) or read it by page. Index track rows by ID, then decode only the fields a playlist needs (title, artist, duration, path), and only for tracks that some playlist uses. The Y2's Java heap limit is small (check `dalvik.vm.heapgrowthlimit`), so the generator must stay well under it at the 50,000-track size.
- **Time:** writing files dominates. Write through the raw mount (`/mnt/media_rw/sdcard0`) if the device check allows, which skips FUSE, and buffer each file in one write. Target: a 20,000-track, 1,000-playlist export syncs in under 15 s on the Y2, with the screen counting so it never looks stuck. If that's out of reach, the next step is rewriting only the playlists that changed. That's not planned up front.
- **Tests:** a generator for large synthetic databases (built on `tests/pdb_fixture.py`) at 10k and 50k tracks, used for the equivalence tests against the Python tool and for timing on the Mac and the Y2.

## Before this work

The fork's playlist folder patch (folders in the catalog, Back one level at a time, reopening at the folder), the controls and disk mode are uncommitted in `rockbox/`, and the theme and build changes in the main repo. They're committed first, with Ben's OK, so this work builds on a known base.

## Left to the builder

- The class layout, threading primitive and how the screen gets progress updates.
- The exact live folder name, and moving Ben's test Y2 config to it.
- How `Y2DiskMode` and the sync share the "exit Rockbox, end the process" sequence.
- Host-side Java tests: compiled with the build image's JDK against the fixture from `tests/pdb_fixture.py`, comparing with the Python tool's output.
- Updating the README (it still describes the manual flow, and wrongly says the rekordbox-order patch and the theme aren't in the new ROM).

## Measured so far

Ben's export (2026-11-13, copied read-only from the Y2's card over disk mode): `export.pdb` 800 KB, 805 tracks, 15 folders, 212 playlists, 2,609 playlist entries; the generated tree is about 1 MB. The Python tool generates it in 0.16 s on the Mac.

On the Y2 (2026-11-13), the Java sync (`Y2PlaylistStore`, run with `dalvikvm -Xmx48m`, writing to `/data/local/tmp`, ext4, with times) took: Ben's export 0.9 s; a synthetic 20,000-track, 1,000-playlist export 13.4 s; 50,000 tracks, 1,000 playlists 16.4 s. None ran out of the 48 MB heap. Writing to internal storage (vfat behind FUSE, or its raw mount) may be slower; the first device build logs the sync time and whether file times could be set.
