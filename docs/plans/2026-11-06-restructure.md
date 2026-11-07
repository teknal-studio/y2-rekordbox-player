# Restructure: drop SPYCE, build on the Y2 base ROM

Status: design for Ben's review, 2026-11-06. Nothing is moved or deleted yet.

## Decision (Ben, 2026-11-06)

- Throw away everything that depends on SPYCE's Y2-Rockbox. It's abandoned.
- Build on the Innioasis Y2 base ROM (`y1-community/y2-ata-rom`, `y2-ata`).
- Keep our own work: the MacClassic-Dark theme with the volume bar, the TEKNAL
  splash and spinning record, the playlist tools, and the AIFF, playlist and
  title fixes.
- Restructure the repo around that, using a proper git fork where it makes
  sense.

Known issue to fix in the Y2 build: **long Centre doesn't open the context
menu.**

## Base: the Y2 Original Software (Ben, 2026-11-06)

Ben pointed at the Y2 "Original Software" listing
(`innioasis.app/firmware.html?...&model=Y2&software=original-y2`). That's the
official Innioasis firmware, hosted in `y1-community/y1-stock-rom`, and it
replaces the "Android 4.4 (Dev)" engineering base (`y2-ata-rom`) as our
starting point:

| Tag | Date | `rom_y2.zip` bytes | sha256 |
| --- | --- | --- | --- |
| `3.2.1` (latest) | 2026-09-13 | 355,560,849 | `7c01dbcc…d6d71a` |
| `3.2.0-fm` | 2026-09-13 | 355,558,382 | `0a738652…17db35` |
| `3.1.7` (launch day) | 2026-06-22 | 354,780,496 | `a19c94c6…82c244d` |

What that changes compared with the dev base:

- The stock partition layout comes back: FAT internal storage, plain USB mass
  storage (`0BB4:0001`), no ADB. That's the layout CDJs already worked with.
- No Rockbox in it. We add ours as the player and home screen.
- It has Innioasis's own player app (`com.innioasis.y2`). Decide whether to
  keep it as a fallback or remove it.
- Bluetooth and FM, but no Wi-Fi or GPS. Wi-Fi was only a nice-to-have.
- No root and no ADB, so on-device debugging needs a debug build that turns
  ADB on.

SPYCE also started from stock (3.1.7, then 3.2.0 FM), but none of SPYCE's code
comes with this. We only share the starting point.

### What's in 3.2.1 (inspected 2026-11-06)

- Downloaded to `sources/stock-3.2.1/rom_y2.zip` (git-ignored); sha256 matches
  the release. It's a clean 24-file package with no Windows or Y1 extras.
- Scatter, MBR, EBR1, EBR2, `secro`, `userdata` and `cache` are byte-identical
  to SPYCE's (stock-based) ROM: the stock layout with the 5.9 GB FAT
  internal storage. `preloader`, `lk.bin` and `logo.bin` are newer.
- `system.img` is raw ext4 with 314 MB and 50k inodes free, so there's room to
  add Rockbox.
- Android is nearly the same AOSP/MTK build as the Dev base: the same app list,
  `Y2-v1.0.0`, test keys. The differences:
  - **Innioasis player:** `/system/priv-app/MyLauncher.apk`, package
    `com.innioasis.y2` (versionName 3.2.1), registered as HOME.
  - **Locked down:** `ro.secure=1`, `ro.debuggable=0`, no ADB,
    `persist.sys.usb.config=mass_storage`.
  - **Storage:** internal is FAT at `/storage/sdcard0`, card at
    `/storage/sdcard1`.
  - **No Rockbox,** and no Wi-Fi/GPS enablement. `ro.innioasis.y2.fm=0`.
- **Keys:** only `Generic.kl` and `mtk-kpd.kl`; no `mtk-tpd.kl`. So on stock the
  wheel arrives as DPAD_UP/DOWN and Previous/Next as DPAD_LEFT/RIGHT, the same
  as we measured. Our Y2 Rockbox target handles those keys in code.
- **Boot animation:** `/system/media/bootanimation.zip` (621 KB). The spinning
  record replaces it.

### Rockbox stays (Ben, 2026-11-06)

Rockbox is the player, with the dark Mac theme and the spinning-record boot
animation. Rockbox source: SPYCE's chain was `Rockbox/rockbox` →
`rockbox-y1/rockbox` → `multiwirth/rockbox-y1` (stale since 2025-07) →
`SPYCEMAGIC/rockbox-y1`. We fork **`rockbox-y1/rockbox`**, the active root of
that chain, and skip both later forks.

## Architecture

Two repositories:

```
teknal-studio/rockbox            fork of rockbox-y1/rockbox (GitHub fork)
  branch y2                      based on rebase-upstream
    + INNIOASIS_Y2 target        Y2 keys in code, Y2 controls, Y2 paths
    + android/y2/                the Y2 Android app (manifest, Java)
    + AIFF FLLR fix              (also worth offering to upstream Rockbox)
    + playlist catalog folders/order, nested Back
    + title display default
    + MacClassic-Dark (+ volume bar) as the Y2 default theme

teknal-studio/y2-rekordbox-player   this repo: the product
  rockbox/          git submodule -> teknal-studio/rockbox @ y2 (pinned commit)
  rom/              the ROM recipe on top of the base
    base.json       base ROM URL, size, sha256
    build_rom.py    unpack base, add our files to system.img (debugfs), package
    package_rom.py  (today's build/package_rom.py)
    overlay/        files added to /system: bootanimation, build.prop lines,
                    USB mass-storage default, anything not in the APK
  splash/           make_splash.py, zimg.py, the TEKNAL logo source
  tools/            card and playlist tools (pdb_playlists, stamp, scans)
  docker/           the build container (same toolchain: NDK r10e, SDK 19)
  build.sh          one entry point: Rockbox -> APK -> ROM
  docs/             device notes, research, plans
  tests/
  app/              later: the desktop installer
```

Why a GitHub fork for Rockbox, not patch files in this repo:

- Our Rockbox changes are code in Rockbox, so they belong in a Rockbox tree
  where they can be reviewed, rebased onto rockbox-y1's updates (they're
  active) and offered upstream as pull requests.
- A real Y2 target touches many files (configure, SOURCES, button driver, keymap,
  Android app). As patch files that's fragile. As commits it's ordinary git.
- The submodule pins exactly which Rockbox a ROM was built from, which also
  covers GPL source-correspondence.

The ROM side stays in this repo because it's ours alone: it combines the
base, our Rockbox and our assets.

## What happens to each file

| Now | Becomes |
| --- | --- |
| `build/patches/y2dj-playlists-aiff.patch` | commits on the fork (applies cleanly to it today) |
| `build/patches/y2dj-title-display.patch` | commit on the fork (applies cleanly) |
| `themes/MacClassic-Dark-Y2DJ.wps` | commit on the fork: MacClassic-Dark theme files (from SPYCE's tree, CC-BY-SA 3.0, made by rockbox-y1) plus our volume bar, as the Y2 default |
| `build/patches/y2dj-volume-keys.patch` | dropped; redone as part of the Y2 target if still needed |
| `build/patches/y2dj-launch-guard.patch`, `y2dj-storage-guard.patch` | dropped (SPYCE code) |
| `patches/rockbox-y1-v2.5-from-5073cc9.patch` | dropped |
| `build/build.sh`, `build_java.sh`, `make_apk.py`, `build_all.sh` | replaced by one fork build (the scratchpad prototype ran in ~4 min) |
| `build/make_rom.py`, `verify_rom.py` | rewritten for the base: add files instead of same-size swaps; verify against the base |
| `build/patch_libmisc.py`, `tools/install_theme.py` | dropped: the theme is built into Rockbox's resources by the fork |
| `build/patch_vold.py` | dropped: on the base, only the card is a USB drive. Re-check with the CDJ/RX3 |
| `build/package_rom.py` | `rom/package_rom.py` |
| `build/Dockerfile` | `docker/Dockerfile` |
| `tools/make_splash.py`, `zimg.py`, `unboot.py` | `splash/` (drop the SPYCE wording; check the base's `logo.bin` and boot animation) |
| `tools/pdb_playlists.py`, `stamp_card_playlists.py`, card scans | stay in `tools/` |
| `experiments/` | dropped |
| tests | kept and moved with their code; SPYCE-only tests dropped |
| README, NOTICE, `docs/research.md` | rewritten for the base + fork |
| `docs/plans/2026-11-03-tauri-installer.md` | revisit: its "no hosted ROMs" rule came from SPYCE's licence |

SPYCE-era history stays in git. Tag the current `main` as `spyce-era` before
removing anything, so it's easy to look back.

## The Y2 Rockbox target

- New target id in `tools/configure` (e.g. `311|innioasisy2`, `INNIOASIS_Y2`),
  480×360, sharing the hosted Android code with the Y1 target.
- Keys handled in code, from the measured Y2 map: wheel 103/108 on
  `mtk-tpd`, Previous/Next 105/106, Centre 28, Back 158, Play 164, volume and
  power on `mtk-kpd`.
- Controls: short Centre selects, **long Centre opens the context menu** (broken
  now), hold Previous/Next to seek, Back to go back / Now Playing.
- Install: resources ready at first boot. `.rockbox` on internal storage
  (6.2 GB), so the DJ's card stays a clean rekordbox export.
- USB: decide between mass storage of the card (what CDJs and DJs need) and
  MTP/ADB, which the base defaults to.

## Order of work

1. Tag `spyce-era`, branch `base-rom` here. (local)
2. Fork `rockbox-y1/rockbox` to `teknal-studio/rockbox`. (**GitHub, needs Ben's OK**)
3. On the fork: Y2 target + keys, then our fixes, then the theme.
4. Here: submodule, `rom/` recipe, splash, one `build.sh`, tests.
5. Remove the SPYCE files; rewrite README/NOTICE.
6. Build, flash the test Y2, check keys, long Centre, USB, CDJ.
7. The fresh Y2: back up, then flash.

## Open questions

- Fork name and owner: `teknal-studio/rockbox`?
- Distribution: the base is public for developers, and Updater CE expects
  `rom_y2.zip` release assets. Do we publish built ROMs, or keep
  build-it-yourself? Ask in Discord about the base's terms.
- ADB in release builds: off (DJ product) or on (debuggable)?
