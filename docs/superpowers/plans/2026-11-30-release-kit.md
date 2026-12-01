# Release Kit and Flasher Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove the Mac flasher can be driven from another program, and make CI publish a release kit (difference files plus a manifest) that turns the stock firmware into our ROM.

**Architecture:** This is plan 1 of 3 for the desktop installer. It covers steps 1 and 2 of the spec's order of work and touches only the existing Python build and CI. The kit is made with `zstd --patch-from`, which copies unchanged data from the stock file, so a patch never carries whole vendor files. Plan 2 (the Tauri app on the Mac) and plan 3 (Windows) are written after Task 1 passes, because the spec says to revisit the flashing choice if it fails.

**Tech Stack:** Python 3 (stdlib, `unittest`), the `zstd` command-line tool (1.5 or newer), the existing Docker build, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-30-desktop-installer-design.md`

## Global Constraints

- Never publish Innioasis firmware: no ROM zip, no `system.img`, no whole vendor file in any release, artifact or commit.
- No Claude or Anthropic attribution anywhere. Commit as the repo's configured git identity.
- Commit only when Ben has said to commit in this run. Never push, tag or create a release yourself: those are Ben's.
- Nothing is flashed, and no flashing tool is run, without Ben's explicit OK. Ben does it himself.
- Never touch the `DJ_CRATE` card or the factory-fresh second Y2.
- Stock base: `rom_y2.zip` from the `3.2.1` release of `y1-community/y1-stock-rom`, SHA-256 `7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a`.
- Tests use small synthetic files, never firmware. Run them from `tests/` with `python3 -m unittest <module> -v`.
- Another session may be running `./build.sh` in this checkout. Don't delete or overwrite `build/out/rom_y2*.zip`; use `OUT=build/kit-test` for builds this plan asks for.
- Boot animation slot: exactly `658280` bytes (the stock file's size).
- Patch size ceilings: `system.img` 48 MiB, every other file 1 MiB. (Measured 2026-11-30: `system.img` patch 32.3 MB, `logo.bin` patch 6.9 KB.)

## Review Focus

1. **A truncated or wrong stock file.** The kit must refuse to be made from a stock folder whose `system.img` doesn't match; the app will later trust `stock_sha256`. Pinned in Task 4.
2. **A boot animation that isn't exactly 658280 bytes** (a logo too detailed to fit, or padding skipped). The build must fail, not ship a ROM the app can't re-logo. Pinned in Task 2.
3. **A fragmented animation file.** debugfs may write it in several runs; the recorded ranges must cover all of them in order. Pinned in Task 3.
4. **A patch that silently carries vendor data** (someone swaps the patch tool for a block diff). The ceiling must fail the build. Pinned in Task 4.
5. **A release that uploads the ROM by accident.** The workflow must refuse any file that isn't a patch or the manifest. Pinned in Task 5.

---

### Task 1: Gate: can the Mac flasher be driven from outside? (Ben runs it)

This is a manual check with **no Y2 connected**. It needs Ben's OK before it is run, and Ben runs the command himself.

**Files:**
- Create: `docs/flasher-probe.md` (the recorded result)

- [ ] **Step 1: Prepare an unpacked ROM folder**

```bash
mkdir -p /tmp/y2-probe && unzip -o -q build/out/rom_y2.zip -d /tmp/y2-probe && ls /tmp/y2-probe/MT6582_Android_scatter.txt
```

Expected: the scatter path prints.

- [ ] **Step 2: Ask Ben to run the probe, with no Y2 plugged in and the Y2 nowhere near a cable**

```bash
/Applications/InnioasisUpdater.app/Contents/MacOS/InnioasisUpdater --flash-cli /tmp/y2-probe /tmp/y2-probe/MT6582_Android_scatter.txt MT6582 2>&1 | tee /tmp/y2-probe.log
```

Pass: lines starting `[STEP]`, `[LOG]` or `[PROGRESS]` appear, and it ends with `[RESULT] 1 DETECT_TIMEOUT` (or another `[RESULT]` line) with no window opening. Also note whether it asks for a password or prints `ROOT_REQUIRED`.

Fail: a window opens, it exits with no `[RESULT]` line, or macOS blocks it.

- [ ] **Step 3: Write `docs/flasher-probe.md`**

Record the date, the exact command, the full output, how long it waited before timing out, and one line: "Pass" or "Fail". On Fail, stop this plan's follow-ups (plans 2 and 3) and tell Ben: the flashing choice in the spec needs revisiting. Tasks 2 to 5 below are still worth doing either way.

---

### Task 2: The build pads the boot animation to the slot size

**Files:**
- Modify: `build.sh` (the `make_splash.py` call)
- Modify: `rom/build_rom.py` (new constant and check)
- Test: `tests/test_build_rom.py`

**Interfaces:**
- Produces: `build_rom.BOOTANIMATION_SIZE = 658280`; `build_rom.check_splash(folder: str) -> None`, which raises `SystemExit` with a message naming the file and both sizes when `folder/bootanimation.zip` isn't exactly `BOOTANIMATION_SIZE` bytes.

- [ ] **Step 1: Write the failing tests** in `tests/test_build_rom.py`

```python
class CheckSplash(unittest.TestCase):
    def _folder(self, size):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(os.path.join(tmp.name, "bootanimation.zip"), "wb") as f:
            f.write(b"\0" * size)
        return tmp.name

    def test_slot_size_is_the_stock_files(self):
        self.assertEqual(build_rom.BOOTANIMATION_SIZE, 658280)

    def test_accepts_the_exact_size(self):
        build_rom.check_splash(self._folder(658280))

    def test_rejects_a_smaller_animation(self):
        with self.assertRaises(SystemExit) as e:
            build_rom.check_splash(self._folder(658279))
        self.assertIn("658280", str(e.exception))

    def test_rejects_a_bigger_animation(self):
        with self.assertRaises(SystemExit):
            build_rom.check_splash(self._folder(658281))
```

- [ ] **Step 2: Run** `cd tests && python3 -m unittest test_build_rom -v`. Expected: the four new tests fail with `AttributeError`.

- [ ] **Step 3: Implement** `BOOTANIMATION_SIZE` and `check_splash` in `rom/build_rom.py`, and call `check_splash(a.splash)` in `main()` right after `if a.splash:`.

- [ ] **Step 4: Pass the padding in `build.sh`**: add `--pad-to 658280` to the `python3 -I tools/make_splash.py` call.

- [ ] **Step 5: Run** `cd tests && python3 -m unittest test_build_rom test_make_splash -v`. Expected: all pass.

- [ ] **Step 6: Commit** (only if Ben said to commit): `git add build.sh rom/build_rom.py tests/test_build_rom.py && git commit -m "Build: pad the boot animation to the stock size, and check it"`

---

### Task 3: The build records where the boot animation sits in system.img

**Files:**
- Modify: `rom/build_rom.py`
- Test: `tests/test_build_rom.py`

**Interfaces:**
- Consumes: `BOOTANIMATION`, `BOOTANIMATION_SIZE`, `run`, `sha256_of` from `rom/build_rom.py`.
- Produces:
  - `build_rom.parse_extents(text: str, block_size: int) -> list[tuple[int, int]]`: byte `(offset, length)` pairs in file order, from `debugfs -R "dump_extents PATH"` output. Only leaf rows count (rows whose logical and physical columns are both ranges `a - b`).
  - `build_rom.clip_ranges(ranges, size: int) -> list[tuple[int, int]]`: the same ranges cut so their lengths sum to exactly `size`; raises `SystemExit` if they sum to less.
  - `build_rom.read_ranges(img: str, ranges) -> bytes`.
  - A sidecar file next to the ROM zip, `<out>.info.json`: `{"bootanimation": {"file": "system.img", "size": 658280, "ranges": [[offset, length], ...]}}`. Written only when `--splash` is given.

- [ ] **Step 1: Write the failing tests**

```python
EXTENTS = """\
debugfs 1.46.5 (30-Dec-2021)
Level Entries       Logical      Physical Length Flags
 0/ 1   1/  1     0 -   160  9000             161
 1/ 1   1/  2     0 -    99 12000 - 12099    100
 1/ 1   2/  2   100 -   160 20000 - 20060     61
"""


class Extents(unittest.TestCase):
    def test_leaf_rows_in_file_order_as_bytes(self):
        self.assertEqual(build_rom.parse_extents(EXTENTS, 4096),
                         [(12000 * 4096, 100 * 4096), (20000 * 4096, 61 * 4096)])

    def test_clips_the_last_range_to_the_file_size(self):
        r = build_rom.clip_ranges([(4096, 8192), (40960, 4096)], 8192 + 10)
        self.assertEqual(r, [(4096, 8192), (40960, 10)])

    def test_rejects_ranges_shorter_than_the_file(self):
        with self.assertRaises(SystemExit):
            build_rom.clip_ranges([(4096, 4096)], 5000)

    def test_reads_ranges_in_order(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"aaaaBBBBccccDDDD")
            f.flush()
            self.assertEqual(build_rom.read_ranges(f.name, [(12, 4), (4, 2)]), b"DDDDBB")
```

- [ ] **Step 2: Run** `cd tests && python3 -m unittest test_build_rom -v`. Expected: the new tests fail with `AttributeError`.

- [ ] **Step 3: Implement** the three functions.

- [ ] **Step 4: Wire into `main()`**, after the e2fsck check and only when `a.splash`: read the block size from the image's superblock (little-endian `u32` at byte `1024 + 24`, block size `1024 << value`); run `debugfs -R "dump_extents /media/bootanimation.zip" img`; build the ranges with `parse_extents` then `clip_ranges(..., BOOTANIMATION_SIZE)`; **verify** `read_ranges(img, ranges)` equals the bytes of `a.splash/bootanimation.zip` and `sys.exit` if not; write `<a.out>.info.json`.

- [ ] **Step 5: Run** the unit tests again. Expected: all pass.

- [ ] **Step 6: Build check** (needs Docker and the stock firmware; skip and say so if another build is running): `OUT=build/kit-test ./build.sh`, then `cat build/kit-test/rom_y2.zip.info.json`. Expected: `"size": 658280` and at least one range.

- [ ] **Step 7: Commit** (only if Ben said to): `git commit -m "Build: record where the boot animation sits in system.img"`

---

### Task 4: `rom/make_kit.py` makes the patches and the manifest

**Files:**
- Create: `rom/make_kit.py`
- Test: `tests/test_make_kit.py`

**Interfaces:**
- Consumes: `package_rom.SCATTER`, `package_rom.download_files(scatter_text) -> list[str]`; the `.info.json` from Task 3.
- Produces:
  - `make_kit.CEILINGS = {"system.img": 48 * 2**20}`, `make_kit.DEFAULT_CEILING = 2**20`, `make_kit.SCHEMA = 1`.
  - `make_kit.make_patch(stock: str, new: str, out: str) -> None`: runs `zstd -q -f --patch-from=STOCK --long=31 -19 NEW -o OUT`, then decodes it back to a temp file and raises `SystemExit` unless the result is identical to `new`.
  - `make_kit.build(stock_dir, rom_dir, info, version, tag, out_dir, stock_zip_sha256, stock_zip_size) -> dict`: writes patches and `manifest.json` into `out_dir` and returns the manifest.
  - CLI: `python3 rom/make_kit.py --stock DIR --rom ZIP --version V --tag T --stock-zip ZIP --out DIR` (reads `ZIP.info.json` beside `--rom`; unpacks `--rom` to a temp folder).

**Manifest shape** (the app in plan 2 reads exactly this):

```json
{
  "schema": 1,
  "kit_version": "1.0.0",
  "source": {"repo": "teknal-studio/y2-rekordbox-player", "tag": "v1.0.0"},
  "stock": {
    "url": "https://github.com/y1-community/y1-stock-rom/releases/download/3.2.1/rom_y2.zip",
    "sha256": "7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a",
    "size": 0
  },
  "scatter": "MT6582_Android_scatter.txt",
  "files": [
    {"name": "boot.img", "size": 0, "sha256": "..."},
    {"name": "system.img", "size": 0, "sha256": "...", "stock_sha256": "...",
     "patch": {"name": "system.img.patch", "size": 0, "sha256": "..."}}
  ],
  "bootanimation": {"file": "system.img", "size": 658280, "ranges": [[0, 0]]}
}
```

`files` lists the scatter itself plus every file `download_files` names, in that order. A file identical to stock has no `patch` and no `stock_sha256`. `bootanimation` is copied from the info file.

- [ ] **Step 1: Write the failing tests** in `tests/test_make_kit.py`. Each test builds a stock folder and a ROM folder in a temp dir with a two-file scatter (use `package_rom`'s own test scatter text from `tests/test_package_rom.py` as the model). Skip the class with `unittest.skipUnless(shutil.which("zstd"), "needs zstd")`.

```python
def test_patch_round_trips(self):
    make_kit.make_patch(self.stock("system.img"), self.rom("system.img"), self.out("p"))
    back = self.decode(self.stock("system.img"), self.out("p"))
    self.assertEqual(back, self.read(self.rom("system.img")))

def test_unchanged_file_has_no_patch(self):
    m = self.build()
    boot = next(f for f in m["files"] if f["name"] == "boot.img")
    self.assertNotIn("patch", boot)
    self.assertFalse(os.path.exists(self.out("boot.img.patch")))

def test_changed_file_records_both_hashes_and_the_patch(self):
    m = self.build()
    f = next(f for f in m["files"] if f["name"] == "system.img")
    self.assertEqual(f["sha256"], sha256(self.read(self.rom("system.img"))))
    self.assertEqual(f["stock_sha256"], sha256(self.read(self.stock("system.img"))))
    self.assertEqual(f["patch"]["sha256"], sha256(self.read(self.out("system.img.patch"))))

def test_manifest_header(self):
    m = self.build()
    self.assertEqual(m["schema"], 1)
    self.assertEqual(m["stock"]["sha256"], "7c01" + "0" * 60)   # the value passed in
    self.assertEqual(m["bootanimation"], {"file": "system.img", "size": 658280, "ranges": [[4096, 658280]]})

def test_patch_over_the_ceiling_fails(self):
    # ROM system.img is 2 MiB of os.urandom, nothing in common with stock
    with mock.patch.dict(make_kit.CEILINGS, {"system.img": 2**20}):
        with self.assertRaises(SystemExit) as e:
            self.build(rom_system=os.urandom(2 * 2**20))
    self.assertIn("system.img", str(e.exception))

def test_missing_stock_file_fails(self):
    os.remove(self.stock("system.img"))
    with self.assertRaises(SystemExit):
        self.build()

def test_only_patches_and_manifest_are_written(self):
    self.build()
    self.assertEqual(sorted(os.listdir(self.out_dir)), ["manifest.json", "system.img.patch"])
```

- [ ] **Step 2: Run** `cd tests && python3 -m unittest test_make_kit -v`. Expected: fails with `ModuleNotFoundError: make_kit`.

- [ ] **Step 3: Implement** `rom/make_kit.py`. Hash files in 1 MiB chunks; never read `system.img` whole into memory.

- [ ] **Step 4: Run** the tests. Expected: all pass.

- [ ] **Step 5: Real check** (needs the Task 3 build output): 

```bash
python3 rom/make_kit.py --stock sources/stock-3.2.1/x --rom build/kit-test/rom_y2.zip --version 0.0.0-test --tag test --stock-zip /path/to/stock/rom_y2.zip --out build/kit-test/kit && ls -la build/kit-test/kit
```

Expected: `manifest.json`, `system.img.patch` around 32 MB, `logo.bin.patch` under 100 KB, and nothing else. If the stock zip isn't on this machine, say so and skip.

- [ ] **Step 6: Commit** (only if Ben said to): `git commit -m "Kit: patches and a manifest that turn stock 3.2.1 into our ROM"`

---

### Task 5: The release workflow

**Blocked until Ben answers two of the spec's open questions:** which key is the release key (it goes into repo secrets, by Ben), and which logo file is the default boot logo and whether it may be committed. Do Steps 1 to 3 without them; stop before Step 4 if they're still open.

**Files:**
- Create: `.github/workflows/release-kit.yml`
- Create: `rom/check_release_files.py`
- Test: `tests/test_check_release_files.py`
- Modify: `build.sh` (default logo path), `README.md` (one paragraph on the kit)

**Interfaces:**
- Produces: `check_release_files.check(folder: str) -> list[str]`: the files to upload, sorted; raises `SystemExit` naming the offender if the folder holds anything but `manifest.json` and `*.patch`, or has no `manifest.json`.
- Secrets Ben creates: `PLATFORM_KEY_PK8_B64` (base64 of the `.pk8`), `PLATFORM_CERT_PEM`.
- Default logo: `themes/boot-logo.png` (committed by Ben). `build.sh` uses it when it exists, before falling back to `sources/teknal-logo.png`.

- [ ] **Step 1: Write the failing tests**

```python
def test_accepts_manifest_and_patches(self):
    self.touch("manifest.json", "system.img.patch", "logo.bin.patch")
    self.assertEqual(check_release_files.check(self.dir),
                     ["logo.bin.patch", "manifest.json", "system.img.patch"])

def test_refuses_a_rom_zip(self):
    self.touch("manifest.json", "rom_y2.zip")
    with self.assertRaises(SystemExit) as e:
        check_release_files.check(self.dir)
    self.assertIn("rom_y2.zip", str(e.exception))

def test_refuses_an_image(self):
    self.touch("manifest.json", "system.img")
    with self.assertRaises(SystemExit):
        check_release_files.check(self.dir)

def test_refuses_a_folder_without_a_manifest(self):
    self.touch("system.img.patch")
    with self.assertRaises(SystemExit):
        check_release_files.check(self.dir)
```

- [ ] **Step 2: Run, see them fail, implement `rom/check_release_files.py`** (with a CLI that prints the list, one per line), **run, see them pass.**

- [ ] **Step 3: Write `.github/workflows/release-kit.yml`**

  - Triggers: `push` of tags `v*`, and `workflow_dispatch` with a boolean input `publish` (default false).
  - `permissions: contents: write`. `runs-on: ubuntu-latest`.
  - Steps, in order:
    1. `actions/checkout@v4` with `submodules: true`.
    2. Download the stock zip from the URL in Global Constraints; `echo "<sha256>  rom_y2.zip" | sha256sum -c`; unzip so that `sources/stock-3.2.1/x/MT6582_Android_scatter.txt` exists.
    3. Write the key: `keys/platform.pk8` from `PLATFORM_KEY_PK8_B64` (base64-decode), `keys/platform.x509.pem` from `PLATFORM_CERT_PEM`. Fail if either secret is empty.
    4. `pip install pillow`, then `./build.sh`.
    5. `python3 rom/make_kit.py --stock sources/stock-3.2.1/x --rom build/out/rom_y2.zip --version "${GITHUB_REF_NAME#v}" --tag "$GITHUB_REF_NAME" --stock-zip rom_y2.zip --out kit`.
    6. `python3 rom/check_release_files.py kit`.
    7. Only on a tag push, or when `publish` is true: `gh release create "$GITHUB_REF_NAME" $(python3 rom/check_release_files.py kit | sed 's|^|kit/|') --title ... --notes ...` with `GH_TOKEN: ${{ github.token }}`.
  - No `actions/upload-artifact` step anywhere: build outputs must not leave the runner.

- [ ] **Step 4: Point `build.sh` at the committed logo** and add the README paragraph: what the kit is, that it holds no firmware, and that Ben publishes it by pushing a `v*` tag.

- [ ] **Step 5: Run** `python3 -m unittest discover -s tests -v`. Expected: everything passes (Java tests skip without Docker).

- [ ] **Step 6: Commit** (only if Ben said to): `git commit -m "CI: build and publish the release kit on a version tag"`

- [ ] **Step 7: Hand to Ben.** Tell him the workflow has never run. The first run is his: add the two secrets, then start it by hand from the Actions page with `publish` off, and check the log shows `system.img.patch` under 48 MiB and no upload.
