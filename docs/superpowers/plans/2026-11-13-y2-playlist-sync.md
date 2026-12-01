# Y2 Playlist Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Y2 rebuilds its Playlists menu from the card's rekordbox `export.pdb` by itself, on internal storage, whenever the card brings a new export.

**Architecture:** Pure-Java pieces (database reader, tree writer, stamp, swap) live in the fork's Android source with no Android imports, so they run unchanged on the Mac's JDK for tests and under `dalvikvm` on the Y2 for timing. An Android coordinator watches the card mount, compares a stamp, and runs the sync on a background thread behind a sync screen. It reuses disk mode's "exit Rockbox, end the process" sequence, so Rockbox restarts with the new tree.

**Tech Stack:** Java (Android API 19, compiled by `rockbox/android/y1/android.make`), Python 3 unittest for host tests (Java compiled and run in the `y2-rockbox-build` Docker image, JDK 8), Rockbox C only if file times fail (Task 6).

**Spec:** `docs/superpowers/specs/2026-11-13-y2-playlist-sync-design.md`

## Global Constraints

- The Y2 never writes to the card (`/storage/sdcard1`, raw `/mnt/media_rw/sdcard1`). Reading `export.pdb` only.
- Generated playlists live on internal storage, in `/sdcard/Rekordbox Playlists` (raw `/mnt/media_rw/sdcard0/Rekordbox Playlists`). The generator owns this folder and replaces it wholesale. (My call on the name; the spec left it to the builder.)
- Output equals `tools/pdb_playlists.py --playlists OUT --card-root /storage/sdcard1` byte for byte: tree, file names, file contents, and modified times when times are written (`ORDER_EPOCH = 1577836800`, `ORDER_STEP = 10`).
- Track paths in `.m3u8` are absolute: `/storage/sdcard1` + the export's path.
- Nothing slow on Android's main thread. Parse and writes run on a background thread.
- All or nothing: the new tree replaces the live one only when complete. On failure the live tree stays.
- Java source in `rockbox/android/y1/src/org/rockbox/` is ASCII only (escape anything else as `\uXXXX`). New files go directly in that folder; `android.make` compiles `*.java` there but not new subfolders.
- Scale: 50,000 tracks and 1,000 playlists stay under a 48 MB Java heap. 20,000 tracks and 1,000 playlists sync in under 15 s on the Y2.
- A sync only follows a new export: the stamp (export size, modified time, generator version, outcome) is compared first, and a database that failed once isn't retried until it changes.
- No sync while a USB host holds the storage (`Y2DiskMode.holdsStart()`).
- Commits are authored as Ben (repo identity), with no Claude attribution, and only once Ben has OKed committing. Never push.

## Review Focus

- **Card pulled or Rockbox killed mid-sync:** the live tree is untouched, and the next run cleans up the leftover temporary folder. (Task 5 `test_failure_mid_write_keeps_live_tree`, `test_leftovers_are_cleaned`.)
- **Names that clash after cleaning, or differ only by case or by `ß`/`ss`:** de-duplicated exactly as the Python tool does, via `str.casefold()`. (Task 4 edge fixture.)
- **A huge library:** 50,000 tracks parse and write under a 48 MB heap. (Task 4 `test_large_library_under_small_heap`.)
- **A damaged, truncated or empty export:** no crash, a failure stamp, and the old tree kept. (Task 3 `test_truncated_database_fails_cleanly`, Task 5 stamp tests.)
- **A playlist entry for a track that isn't in the database:** skipped by both tools. (Task 1.)

---

### Task 0: Commit this week's work as the base

**Files:** everything currently modified or untracked in `rockbox/` (controls, disk mode, catalog folders patch, AIFF, title display, resource unpack fix, defaults) and in the main repo (`rom/build_rom.py`, `build.sh`, `themes/`, `tests/test_build_rom.py`, `tools/install_theme.py`, the submodule pointer, this spec and plan). Not `docs/plans/2026-11-03-tauri-installer.md`.

- [ ] **Step 1:** Ask Ben for the OK to commit. Stop here until he gives it.
- [ ] **Step 2:** Run the main repo tests: `cd tests && python3 -m unittest test_boot_image test_build_rom test_package_rom`. Expected: `OK`.
- [ ] **Step 3:** In `rockbox/`, commit on `y2` in logical commits (controls; disk mode; playlist catalog folders + AIFF + titles; resource unpack and first-boot defaults), each message saying what changed on the Y2 and why.
- [ ] **Step 4:** In the main repo, commit the theme/splash/build work and the submodule pointer on `base-rom`. Fix the README sections that say the rekordbox-order patch and the theme aren't in the new ROM.
- [ ] **Step 5:** `git status --short` in both repos shows only `docs/plans/2026-11-03-tauri-installer.md`.

### Task 1: The Python reference skips dangling entries

**Files:**
- Modify: `tools/pdb_playlists.py` (`write_playlists`)
- Test: `tests/test_pdb_playlists.py`

**Interfaces:**
- Produces: `pdb_fixture.sample_dangling()` → bytes of a database whose playlist "Gaps" lists track IDs 1, 999 and 2, where 999 doesn't exist.

- [ ] **Step 1: Write the failing test** in `test_pdb_playlists.py`:

```python
def test_dangling_entries_are_skipped(self):
    out = self.write(pdb_fixture.sample_dangling())
    lines = read(out, "Gaps.m3u8").splitlines()
    self.assertEqual([l for l in lines if l.startswith("/")],
                     ["/storage/sdcard1/Contents/a/one.aiff",
                      "/storage/sdcard1/Contents/b/two.aiff"])
```

(Use the file's existing helpers for writing to a temp folder and reading files; add `sample_dangling()` to `pdb_fixture.py`, built with `build()` like `sample()`.)

- [ ] **Step 2:** Run `cd tests && python3 -m unittest test_pdb_playlists -v`. Expected: the new test errors with `KeyError: 999`.
- [ ] **Step 3:** In `write_playlists`, skip entries whose track ID isn't in `tracks`.
- [ ] **Step 4:** Run the same command. Expected: `OK`.
- [ ] **Step 5:** Commit: "Playlist tool: skip playlist entries whose track isn't in the export".

### Task 2: Large and edge-case databases for tests

**Files:**
- Modify: `tests/pdb_fixture.py`
- Test: `tests/test_pdb_fixture.py` (new)

**Interfaces:**
- Produces:
  - `pdb_fixture.large(n_tracks: int, n_playlists: int, per_playlist: int, n_folders: int, seed: int = 1) -> bytes`: deterministic. Tracks spread over many pages; playlists spread over nested folders (up to 3 deep); every artist, title and path distinct; about 1 in 20 names non-ASCII (UTF-16 strings); some deleted rows and an index page per table.
  - `pdb_fixture.edge() -> bytes`: one folder holding playlists named `"A/B"`, `"A-B"`, `"Straße"`, `"STRASSE"`, `" Lead space"`, `"Trail dot."`, `"Q?"`, `"Q_"`, an empty playlist, a playlist inside an empty-named folder, and a 300-track playlist.

- [ ] **Step 1: Write the failing tests:** `test_large_counts` (`pdb_playlists.load()` on `large(10000, 500, 40, 30)` returns 10000 tracks and 500 playlists with entries) and `test_edge_names` (`write_playlists` on `edge()` yields exactly the de-duplicated names the Python tool produces; record them in the test as the expected list after one run, reviewing them by eye).
- [ ] **Step 2:** Run `cd tests && python3 -m unittest test_pdb_fixture -v`. Expected: FAIL, `large` not defined.
- [ ] **Step 3:** Implement `large()` and `edge()` with `build()`, `page()` and the row builders already in the file.
- [ ] **Step 4:** Run the same command. Expected: `OK`, and `large(50000, 1000, 100, 60)` builds in under 30 s.
- [ ] **Step 5:** Commit: "Test databases: large libraries and awkward names".

### Task 3: Java reader for export.pdb

**Files:**
- Create: `rockbox/android/y1/src/org/rockbox/Y2Pdb.java`
- Create: `tests/java_host.py` (compile and run the pure-Java classes in Docker)
- Test: `tests/test_y2_playlist_sync.py` (new)

**Interfaces:**
- Produces, in `Y2Pdb` (no `android.*` imports):
  - `static Y2Pdb open(java.io.File pdb) throws java.io.IOException`: maps the file read-only (`FileChannel.map`) and parses only the headers and the tree, entries and artists tables. It records each track row's offset by ID without decoding strings. It throws `IOException` on a bad header, a page out of range, or a table loop.
  - `static final class Node { int id; int parent; int sort; boolean folder; String name; }`
  - `java.util.List<Node> children(int parent)`: sorted by `sort`, the way Python's `children()` sorts.
  - `int[] entries(int playlistId)`: track IDs in rekordbox order (by entry index), empty if none.
  - `static final class Track { String artist; String title; String path; int duration; }`
  - `Track track(int id)`: decodes that row's fields on demand; `null` if the ID isn't in the tracks table.
- Produces, in `tests/java_host.py`: `run_java(main_class: str, *args: str, heap_mb: int = 256) -> subprocess.CompletedProcess`. It compiles every pure-Java `Y2*.java` file listed in `JAVA_FILES` into a temp class folder inside `y2-rockbox-build` (`javac -source 1.7 -target 1.7 -encoding US-ASCII`) and runs it with `-Xmx{heap_mb}m`. Test cases that need it skip when Docker or the image is missing.

- [ ] **Step 1: Write the failing tests** in `test_y2_playlist_sync.py`, driving a tiny `main` in `Y2Pdb` (`java org.rockbox.Y2Pdb PDB` prints `tracks=N playlists=M folders=F` and, per playlist in tree order, `path<TAB>track-count`):
  - `test_reader_matches_python_on_sample`: the Java listing equals one built from `pdb_playlists.load()` + `walk()` on `sample()`.
  - `test_reader_matches_python_on_large`: same on `large(10000, 500, 40, 30)`.
  - `test_truncated_database_fails_cleanly`: on `sample()[:6000]`, exit code 2 and stderr starts with `bad export.pdb:`.
- [ ] **Step 2:** Run `cd tests && python3 -m unittest test_y2_playlist_sync -v`. Expected: FAIL, no `Y2Pdb`.
- [ ] **Step 3:** Implement `Y2Pdb` by porting `Pdb`, `dstring` and `load()` from `tools/pdb_playlists.py`: same offsets, same page and row-group walk, same handling of index pages (`flags & 0x40`), deleted rows and the `0x1FFF` large-count marker. Read through a `ByteBuffer` in little-endian order.
- [ ] **Step 4:** Run the same command. Expected: `OK`.
- [ ] **Step 5:** Commit (fork, then main repo): "Y2: read rekordbox playlists from export.pdb in Java" / "Host tests for the Java playlist reader".

### Task 4: Java writer, equal to the Python tool

**Files:**
- Create: `rockbox/android/y1/src/org/rockbox/Y2PlaylistWriter.java`
- Modify: `tests/java_host.py` (add the file to `JAVA_FILES`)
- Test: `tests/test_y2_playlist_sync.py`

**Interfaces:**
- Consumes: `Y2Pdb` (Task 3).
- Produces, in `Y2PlaylistWriter` (no `android.*` imports):
  - `interface Progress { void playlistWritten(int done, int total); }`
  - `static int[] write(Y2Pdb db, java.io.File outDir, String cardRoot, boolean setTimes, Progress progress) throws java.io.IOException`: mirrors the tree into `outDir`, which must not exist yet, and returns `{folders, playlists}`. Each file is built in memory and written with one `write()` call.
  - `static String fsName(String name)`, `static String casefold(String s)`, `static String pyStrip(String s)`: package-visible ports of `fs_name`, `str.casefold()` (`toUpperCase(Locale.ROOT).toLowerCase(Locale.ROOT)`, which maps `ß` to `ss`) and `str.strip()` (every character Python's `isspace()` accepts).
  - `main(String[] a)`: `java org.rockbox.Y2PlaylistWriter PDB OUTDIR [--times]` writes with card root `/storage/sdcard1` and prints `wrote F folders and P playlists in MS ms`.

- [ ] **Step 1: Write the failing tests:**
  - `test_writer_equals_python_on_sample` and `test_writer_equals_python_on_edge`: run both tools, then compare the sorted list of relative paths and each file's bytes.
  - `test_writer_times_equal_python`: with `--times`, every file and folder's `st_mtime` matches the Python output's.
  - `test_writer_equals_python_on_large`: `large(10000, 500, 40, 30)`, same comparison.
  - `test_large_library_under_small_heap`: `run_java(..., heap_mb=48)` on `large(50000, 1000, 100, 60)` exits 0.
  - `test_refuses_existing_outdir`: exit code 2 when `OUTDIR` exists.
- [ ] **Step 2:** Run `cd tests && python3 -m unittest test_y2_playlist_sync -v`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement `Y2PlaylistWriter` by porting `write_playlists` (`numbered` off): same `#EXTM3U` / `#EXTINF:{duration},{artist} - {title}` lines, `\n` endings, UTF-8, the trailing newline, de-duplication with ` (2)`, ` (3)` by `casefold`, and times `ORDER_EPOCH + pos * ORDER_STEP` set children first. Skip dangling entries (Task 1).
- [ ] **Step 4:** Run the same command. Expected: `OK`.
- [ ] **Step 5:** Commit (fork, then main repo): "Y2: write the rekordbox playlist tree in Java, matching tools/pdb_playlists.py".

### Task 5: Stamp and all-or-nothing swap

**Files:**
- Create: `rockbox/android/y1/src/org/rockbox/Y2PlaylistStore.java`
- Modify: `tests/java_host.py`
- Test: `tests/test_y2_playlist_sync.py`

**Interfaces:**
- Consumes: `Y2Pdb`, `Y2PlaylistWriter` (Tasks 3–4).
- Produces, in `Y2PlaylistStore` (no `android.*` imports):
  - `static final int GENERATOR_VERSION = 1;` (bump when output changes)
  - `static String stampOf(java.io.File pdb)`: `size:mtime:GENERATOR_VERSION`.
  - `static boolean needsSync(java.io.File pdb, java.io.File stampFile)`: true unless `stampFile` holds `stampOf(pdb)` followed by ` ok` or ` failed`.
  - `static boolean sync(java.io.File pdb, java.io.File live, String cardRoot, boolean setTimes, java.io.File stampFile, Y2PlaylistWriter.Progress p)`. It cleans leftover `live + ".new"` and `live + ".old"` folders, writes into `live + ".new"`, renames live to `.old` and `.new` to live, deletes `.old`, and writes the stamp with ` ok`. On any exception it deletes `.new`, leaves live alone, writes the stamp with ` failed` and returns false.
  - `main`: `java org.rockbox.Y2PlaylistStore PDB LIVE STAMP [--times] [--fail-after N]`. `--fail-after` throws after N playlists, for tests only.

- [ ] **Step 1: Write the failing tests:**
  - `test_sync_replaces_live_tree`: an old live tree holding `Gone.m3u8` is replaced by the sample's tree, and `Gone.m3u8` is gone.
  - `test_failure_mid_write_keeps_live_tree`: with `--fail-after 1`, the live tree is byte-identical to before, `.new` is absent, the stamp ends with ` failed`, and the exit code is 1.
  - `test_failed_export_is_not_retried`: right after the failed run, `needsSync` (exposed by `main` as `--check`, which prints `needed` or `current`) prints `current`. After touching the pdb's mtime it prints `needed`.
  - `test_leftovers_are_cleaned`: pre-existing `.new` and `.old` folders are gone after a successful sync.
- [ ] **Step 2:** Run the tests. Expected: FAIL.
- [ ] **Step 3:** Implement `Y2PlaylistStore`. Write the stamp to `stampFile + ".tmp"`, then rename it over `stampFile`.
- [ ] **Step 4:** Run the tests. Expected: `OK`.
- [ ] **Step 5:** Commit (fork, then main repo): "Y2: sync the playlist tree all or nothing, with a stamp".

### Task 6: On the device: file times, speed and memory

This task decides the ordering mechanism. It needs the test Y2 on root ADB with the card in, and a build containing Tasks 3–5 flashed (Ben flashes).

- [ ] **Step 1:** Check that times set through the raw mount show through `/sdcard`:
  `adb shell 'mkdir -p /mnt/media_rw/sdcard0/t && touch -t 202001010000.10 /mnt/media_rw/sdcard0/t/a && ls -l /sdcard/t/a'` (as root), and then as the system user from Java: `adb shell 'dalvikvm -cp /system/priv-app/org.rockbox.apk org.rockbox.Y2PlaylistStore /storage/sdcard1/PIONEER/rekordbox/export.pdb /mnt/media_rw/sdcard0/t/live /mnt/media_rw/sdcard0/t/stamp --times'`. Expected: `ls -l /sdcard/t/live` shows 2020-01-01 times. If `dalvikvm` runs as root here, repeat with `su system -c` or from a test intent so the result reflects uid 1000.
- [ ] **Step 2:** Push `large(20000, 1000, 100, 60)` to `/sdcard/t/big.pdb` and time a sync with the command above. Expected: under 15 s. Record the time and the peak RSS in the spec's "Measured so far".
- [ ] **Step 3:** Run on Ben's own export the same way. Record the time.
- [ ] **Step 4: Decide.** If times show through `/sdcard`, keep `sort playlists: oldest` and use the raw mount path with `setTimes = true`; Task 6b is skipped. If they don't, do Task 6b.
- [ ] **Step 5:** `adb shell rm -r /sdcard/t`. Commit the measurements in the spec.

### Task 6b (only if file times fail): order list read by Rockbox's catalog

**Files:**
- Modify: `rockbox/android/y1/src/org/rockbox/Y2PlaylistWriter.java` (write `.order` per folder: one name per line in rekordbox order)
- Modify: `rockbox/apps/filetree.c` (for `SHOW_M3U` listings under the catalog dir: if the folder has `.order`, sort by its line order, and put unlisted names after in name order)
- Test: `tests/test_y2_playlist_sync.py` (`test_order_file_lists_rekordbox_order`), plus a device check

- [ ] **Step 1:** Write `test_order_file_lists_rekordbox_order`: for `sample()`, each folder's `.order` lists its children in the order of Python's `children()`, using the written (cleaned, de-duplicated) names.
- [ ] **Step 2:** Run it; it fails.
- [ ] **Step 3:** Implement the writer side, then the `filetree.c` sort (read `.order` once per directory load, map names to positions, and give the comparison function position-first ordering).
- [ ] **Step 4:** Run the test (`OK`). On the device, the Playlists menu lists the sample export in rekordbox order with `sort playlists: alphabetical`.
- [ ] **Step 5:** Commit: "Y2: order rekordbox playlists by an order list where file times can't be set".

### Task 7: Coordinator and sync screen

**Files:**
- Create: `rockbox/android/y1/src/org/rockbox/Y2RockboxHandover.java` (the exit-and-end sequence, moved out of `Y2DiskMode`)
- Create: `rockbox/android/y1/src/org/rockbox/Y2PlaylistSync.java`
- Create: `rockbox/android/y1/src/org/rockbox/Y2PlaylistSyncActivity.java`
- Modify: `Y2DiskMode.java` (use `Y2RockboxHandover`), `RockboxService.java` (start `Y2PlaylistSync` on the Y2; hold the native start while it syncs), `android/y1/AndroidManifest.xml` (the activity, `launchMode="singleTask"`, `taskAffinity=""`, `excludeFromRecents`)

**Interfaces:**
- Consumes: `Y2PlaylistStore.needsSync/sync` (Task 5); `Y2DiskMode.holdsStart()`; `RockboxService.nativeRunning`, `nativeStarted`.
- Produces:
  - `Y2RockboxHandover.exitThen(Context ctx, Runnable afterExit)`: if Rockbox's core runs, post the Y2 exit key (`KEYCODE_MEDIA_STOP`) and call `afterExit` when `main()` returns, or after the 2000 ms timeout. Otherwise call it at once.
  - `Y2RockboxHandover.endProcess()`: ends the process only if `RockboxService.nativeStarted`.
  - `Y2PlaylistSync.start(Context ctx)`, called from `RockboxService.onCreate` on the Y2. It checks once at start and again on each `MEDIA_MOUNTED` for `/storage/sdcard1`.
  - `static boolean Y2PlaylistSync.holdsStart()`: true while a sync is pending or running.
  - `Y2PlaylistSyncActivity.show(Context)`, `.progress(int done, int total)`, `.failed()` (shows "Playlists not updated" for 2000 ms, then closes), `.hide()`.

- [ ] **Step 1:** Move the exit/end sequence from `Y2DiskMode` into `Y2RockboxHandover` without changing behaviour. Build: `./build.sh rockbox`. Expected: build succeeds.
- [ ] **Step 2:** Implement `Y2PlaylistSync`:
  - On a check, return if `Y2DiskMode.holdsStart()`, if there's no `/storage/sdcard1/PIONEER/rekordbox/export.pdb`, or if `needsSync` is false.
  - Otherwise show the screen, then `exitThen(...)` and on a background thread `Y2PlaylistStore.sync(pdb, live, "/storage/sdcard1", setTimes, stamp, progress)`. `live`, `setTimes` and the path come from Task 6's outcome; the stamp is `getFilesDir()/playlists.stamp`.
  - Then on the main thread: `hide()` or `failed()`, and `endProcess()` if Rockbox's core had run, else let `startService` continue.
- [ ] **Step 3:** Implement `Y2PlaylistSyncActivity` in the style of `Y2DiskModeActivity`: title `SYNCING PLAYLISTS`, a line `rekordbox -> Y2` (written as an ASCII arrow), and a count line `12 of 212`. Update the count on change only.
- [ ] **Step 4:** In `RockboxService.startService()`, add `|| Y2PlaylistSync.holdsStart()` to the existing postpone condition, and re-check it in the postponed receiver.
- [ ] **Step 5:** Build the test ROM (`ADB=1 ./build.sh`). Expected: `rom_y2_adb.zip` written, no `error:` in `build/out/rockbox/make-*.log`.
- [ ] **Step 6:** Commit (fork): "Y2: sync rekordbox playlists when the card brings a new export".

### Task 8: Point Rockbox at the generated tree

**Files:**
- Modify: `themes/rockbox/.rockbox/defaults.cfg` (`playlist catalog directory: /sdcard/Rekordbox Playlists`; and `sort playlists: oldest` only if Task 6 kept file times)
- Modify: `README.md` ("Put your playlists on the card" becomes "Playlists": the automatic sync, where the tree lives, that the card isn't written, and the Mac tools as a fallback)
- Test: `tests/test_build_rom.py` (`test_defaults_point_at_generated_playlists`: `defaults.cfg` names `/sdcard/Rekordbox Playlists`)

- [ ] **Step 1:** Write the test; run `cd tests && python3 -m unittest test_build_rom -v`; it fails.
- [ ] **Step 2:** Edit `defaults.cfg` and the README.
- [ ] **Step 3:** Run the tests. Expected: `OK`.
- [ ] **Step 4:** Commit (main repo, with the submodule pointer): "Playlists come from the Y2's own sync now".

### Task 9: End-to-end on the test Y2

Ben flashes the Task 7/8 build. On his test Y2 only, using his own card, read-only.

- [ ] **Step 1: First boot with his card:** the sync screen counts to 212, Rockbox restarts, and Playlists shows his rekordbox tree in rekordbox order with folders. `adb shell ls "/sdcard/Rekordbox Playlists"` matches the Python tool's output for the same `export.pdb`.
- [ ] **Step 2: Reboot without changes:** no sync screen. `playlists.stamp` is unchanged. Rockbox starts with no delay.
- [ ] **Step 3: Card untouched:** compare a `tools/card_manifest.py snap` of the card (over disk mode) taken before Step 1 with one taken now. The `diff` shows no changes made by the Y2.
- [ ] **Step 4: Disk mode return** with no new export: no sync. Ben moves a playlist in rekordbox, exports, and returns: one sync, and the new order shows.
- [ ] **Step 5:** Update Ben's own config's `playlist catalog directory` on the test Y2 if it still points at the card. Record the timings in the spec.
