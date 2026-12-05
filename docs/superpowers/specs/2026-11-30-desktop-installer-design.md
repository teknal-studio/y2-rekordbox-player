# Design: the Y2 desktop installer (Tauri), version 1

Written 2026-11-30 with Ben. Status: draft for Ben's approval. Nothing is
built yet.

This replaces `docs/plans/2026-11-03-tauri-installer.md` (obsolete: it assumes
the SPYCE V2.5 base) and the MVP brief in Part 1 of
`docs/plans/2026-11-10-desktop-app-handoff.md`. Part 2 of that handoff, what
we learned on the device, still stands and is worth reading.

## Intent

A DJ who has never opened a terminal installs our ROM on a factory-fresh
Innioasis Y2, from one app, on a Mac or a Windows PC. Ben's words: "I want to
make this idiot proof."

The app carries TEKNAL STUDIO branding. It is the first thing a new user sees
of the project.

## Goals

1. **Install.** Take a fresh Y2 to our ROM, start to finish, inside the app.
2. **Boot logo.** Keep the TEKNAL STUDIO logo, or use any image. The app
   animates it and shows a preview before anything is written.
3. **Mac and Windows** in version 1.

## Non-goals (later, not now)

- The Rockbox D-pad control scheme. Only the iPod scheme exists; the app has
  no controls setting.
- A guide on how the Y2 works.
- Automatic updates and re-flashing.
- Bug reports and feature requests.
- Backups, playlist or card tools, formatting the microSD card, Linux.

Keep the layout able to grow into the first three.

## Anti-goals

- **The user is never asked to choose a file path, open a terminal, or use a
  second app.**
- **We never publish Innioasis firmware.** Ben chose this on 2026-11-30 over
  hosting the full ROM. The README's promise, "This repo contains no firmware
  images", stays true.
- **No Claude or Anthropic attribution** anywhere: commits, app metadata, the
  about screen.
- **The app never flashes without the user pressing Install,** and never
  starts before every required checklist item is ticked.

## Constraints

- **The base** is Innioasis's stock Y2 "Original Software 3.2.1":
  `rom_y2.zip` from the `3.2.1` release of `y1-community/y1-stock-rom`,
  SHA-256 `7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a`.
- **The reference build** is `./build.sh` (Docker, `rom/build_rom.py`). It
  stays as the developer path and the source of truth for what the ROM is.
- **Flashing erases the Y2's internal storage.** The microSD card must be out.
- **During development, nothing is flashed without Ben's explicit OK,** and
  Ben does the flashing. The factory-fresh second Y2 is reserved for the final
  test.
- **Never publish device data:** ROM images, the signing key, backups.
- **Nothing has ever flashed our ROM from Windows.** Ben has a Windows PC to
  test on.

## Approaches

### Getting the ROM onto the user's computer

| | Full ROM on GitHub | Difference file (chosen) | Build natively in the app |
|---|---|---|---|
| What we publish | The whole ROM | Only what our build changes | The Rockbox APK and theme |
| Work in the app | None | Small | Large: an ext4 writer and an APK signer, on two systems |
| Publishes Innioasis firmware | Yes | No | No |
| Result | Identical to CI's | Identical to CI's, provable by checksum | Differs per user (own key) |

Ben picked the **difference file**. A full ROM is simplest but republishes
Innioasis's firmware with no written permission. A native build is the
riskiest and gives the user nothing extra. Measured on the 2026-11-29 build:
about 87 MB of the 860 MB `system.img` differs from stock when compared block
by block. Much of that is vendor apps that only moved when they were
re-signed, so a proper delta (see "The patch rule") should be far smaller.

A consequence: every user's ROM is signed with **one TEKNAL release key**,
held in CI secrets, instead of a key per user. Whoever holds that key can sign
system apps for every Y2 running our ROM.

### Flashing

| | A. Drive the proven tools (chosen) | B. Our own flasher | C. Hand off |
|---|---|---|---|
| How | Our app runs the manufacturer's flasher (Mac) and SP Flash Tool (Windows) behind our screens | Bundle mtkclient on both systems | Open the existing Updater for the user |
| User sees | One app | One app | Two apps |
| Brick risk | Lowest | Highest | Low |

Ben picked **A**. C fails "idiot proof". B owns the most dangerous work for no
gain the user would notice; on Windows x64 the community Updater keeps
mtkclient switched off.

## What gets built

Three pieces, in two repos (Ben's decision, 2026-11-30):

- **Piece 1, the release kit, lives in this repo**
  (`teknal-studio/y2-rekordbox-player`). It changes how the ROM is built and
  released.
- **Pieces 2 and 3, the app, live in `teknal-studio/y2-installer`,** a
  separate public repo. The app reads the kit from this repo's releases. This
  keeps ROM releases and app releases, and their version numbers, apart.

### 1. CI: the release kit

A GitHub Actions workflow, run on a version tag:

1. Downloads the stock firmware and checks its SHA-256.
2. Runs the existing Docker build with the release key (from secrets) and the
   TEKNAL STUDIO logo.
3. Publishes, as a GitHub release of this repo:
   - **A patch for each file the build changes:** `system.img`, `logo.bin`,
     and `boot.img` if it changes.
   - **A manifest** (JSON): a schema version, the kit version, the stock
     SHA-256 it applies to, the SHA-256 of each finished file, the list of
     files to flash, and where the boot animation sits inside `system.img`
     (a list of byte ranges, and its total size).
   - The source tag, for the GPL.

**The patch rule.** A patch is a delta against the stock file that copies
from stock wherever the data is unchanged (bsdiff, xdelta or
`zstd --patch-from` all do this). It must carry no vendor file content beyond
what re-signing and the vold patch actually change. A block-by-block patch
would break this: the build re-signs 48 vendor apps, and each one lands in new
blocks nearly whole. CI enforces the rule with a size ceiling on each patch
and fails the release if one is exceeded. (Claude's call, from the "never
publish Innioasis firmware" anti-goal.)

**The default logo comes from CI, not from the app.** With the TEKNAL STUDIO
logo, the app applies the patches and is done: the animation is already inside
the patched `system.img`, and the `logo.bin` patch turns the stock file into
ours. The `logo.bin` patch holds only our own still. The app's splash code
runs only for a custom logo. (Claude's call: it removes any need for the Rust
splash code to match Python byte for byte.)

**The reference build changes in two small ways** so the app can replace the
animation in place (Claude's call):

- `build.sh` pads the animation to a fixed size. `tools/make_splash.py`
  already has `--pad-to 658280` (the stock file's size) for this, but
  `build.sh` doesn't pass it today.
- `rom/build_rom.py` records which byte ranges of `system.img` hold
  `/system/media/bootanimation.zip`, for the manifest. The file may not be one
  continuous run, so the manifest carries a list.

**The default logo file must be in the repo** for CI to build. Today it is
`sources/teknal-logo.png`, which is git-ignored. See open question 4.

### 2. The app's core (Rust)

In order, when the user presses Install:

1. **Fetch.** Download the stock firmware from y1-community and our kit from
   our release. Resume interrupted downloads. Cache both.
2. **Check.** Verify the stock SHA-256 against the manifest. Stop with a clear
   message if it doesn't match.
3. **Assemble.** Unpack the stock files, apply the patches, and verify each
   finished file's SHA-256 against the manifest. At this point the ROM is
   byte-for-byte the one CI built.
4. **Logo, only if the user chose their own image.** Make the splash with a
   Rust port of `tools/make_splash.py`:
   - `logo.bin`: the stock file with its two boot images replaced.
   - The boot animation: the logo turning about its vertical axis, 40 frames,
     padded to the slot's size and written over the manifest's byte ranges.
     If the frames don't fit, lower the JPEG quality until they do.
   - It must look the same as the Python tool's output. It need not match it
     byte for byte.
5. **Flash.** Run the platform's flasher on the assembled folder (below).

**Which kit, and where the checksums live** (Claude's call):

- The app fetches the manifest of the latest release of this repo and uses it
  if its schema version is one the app understands. Otherwise it tells the
  user to get a newer app. So new ROM releases reach users without a new app.
- The manifest is trusted as far as an HTTPS download from our GitHub releases
  is, the same trust the app download itself has. Signing the manifest is a
  later hardening step.
- The third-party tools' addresses and SHA-256s (the Mac tool, SP Flash Tool,
  the Windows driver installer) are compiled into the app, not read from the
  manifest. The manifest never decides which programs get run. If one of those
  downloads moves, the fix is a new app release.

**Mac flashing.** The manufacturer's `InnioasisUpdater.app` 1.1.7 (from
`manufacturer_tool.dmg`, `y1-community/supplemental-apks` release `1.0`) has a
no-window mode:

```
InnioasisUpdater --flash-cli <extract_dir> <scatter_file> <scatter_platform> [package_path]
```

It prints `[PROGRESS] n`, `[STEP]`, `[LOG]` and `[RESULT] <0|1> <code>`. Result
codes include `DETECT_TIMEOUT`, `CONNECTION_FAILED` and `ROOT_REQUIRED`. The
app downloads the dmg on first run, checks a pinned SHA-256, keeps the tool in
its own data folder (not `/Applications`), runs it, and turns its lines into
our progress and messages.

Before flashing on a Mac, the app looks for programs known to hold the USB
bus and make the flasher time out: Pioneer's `FwUpdateManagerd` and the DJ
hardware `AutoLauncher` helpers, `Android File Transfer Agent`, and leftover
flasher processes. It names them and offers to quit them. Nearly every DJ's
Mac has these.

**Windows flashing.** SP Flash Tool v5.1904 in console mode, as the community
Updater (`y1-community/updater-ce-neo`) runs it:

```
flash_tool.exe -c download -s <scatter> -d MTK_AllInOne_DA.bin -t without -r
```

Run from the tool's folder, with short (8.3) paths, parsing its output. The
download agent must be the one beside `flash_tool.exe`. SP Flash Tool is
MediaTek's proprietary tool with no redistribution licence, so the app
downloads it on first run from the community's release assets and checks a
SHA-256 we pin; it is not bundled.

Windows also needs the MediaTek USB driver, a separate installer followed by
a restart. The app downloads it, launches it, and tells the user to restart.
On relaunch the app picks up where it left off.

### 3. The app's screens

Layout A from the mockups (`.superpowers/brainstorm/…/layout-v4.html`): the
window is split, with a drawn Y2 on the left and the content on the right. The
Y2's screen always shows the chosen logo turning, as the device will.

**Look.** From the TEKNAL STUDIO brand guide:

- Colours: Ink `#0B0B12` background, Off-white `#F4F4F8` text, Violet
  `#6D24EE` for the main button, Aqua `#12EEDB` for ticks and state. The
  gradient belongs to the logo only.
- Type: Chakra Petch Medium for headings, Atkinson Hyperlegible Next for body.
  Both are open-licensed and ship in the app. Bicubik does not ship; it appears
  only inside the logo image.
- Logo: the stacked lockup with white STUDIO, from Ben's source file, never
  retyped, at 160 px wide or more. No glows, shadows, recolouring or skew.
  The app icon is the TK mark.
- Avoid Violet text on Ink and white text on Aqua (the guide's contrast
  limits).

**Screen 1: what you need.** Headline "Your Crate In Your Pocket". Then
"You'll need these things to get started:" and five tick boxes:

1. **An Innioasis Y2 player**
2. **A microSD card.** "This card will act as if it were your USB stick
   plugged into club standard DJ gear. Export your library onto this card."
   Then: "Format it as MS-DOS (FAT32) for maximum compatibility. Leave it out
   of the Y2 until the install is finished."
3. **A paperclip or SIM ejector tool.** "Any small pin, to press the reset
   pinhole on the Y2."
4. **A USB-C cable.** "The one that came with your Y2 works great!"
5. **Optional: your DJ logo.** "To use as the boot logo. We'll animate it for
   you 😉"

The button "I have everything" lights up when the four required boxes are
ticked.

**Screen 2: logo and install.** Drop an image on the Y2's screen, or choose a
file; the preview updates at once. "Install on my Y2" starts the work, with
the warning "Installing erases everything stored on the Y2 itself."

**Screen 3: installing.** One progress list, each line ticking off: getting
the firmware, building your ROM, then "Take the card out, turn the Y2 off,
then plug it in" (the flasher waits for the device at this point), then
flashing. On Windows the driver step comes first, once. On a Mac the USB
helper check comes just before "plug it in".

**Screen 4: done.** "Unplug the Y2, press the pinhole once with your
paperclip, then turn it on. The first start takes a few minutes." Then: put
the card in.

**When something fails.** Each failure says what happened and what to do, in
plain words, and offers Try again. The flasher's codes map to our messages
(for `DETECT_TIMEOUT`: the Y2 wasn't seen; check it is off, the cable is the
data cable, and try another port).

This differs from the mockup's second screen in one way: there is no separate
"Connect your Y2" step before Install, because the flashers want the device
plugged in only after they start.

## Order of work

1. **Mac test first, no device:** confirm the manufacturer tool's no-window
   mode starts when called from another program. If it can't be driven, stop
   and revisit the flashing choice before building on it.
2. CI kit, with a test that patch plus stock equals the Docker build.
3. App core on the Mac, then the screens.
4. A real flash on Ben's Mac, with his OK.
5. Windows: driver, SP Flash Tool, then a real flash on Ben's PC, with his OK.
6. Final test on the factory-fresh Y2.

## Testing

- Rust unit tests for patching, checksums and the splash, using small
  synthetic files, never firmware.
- CI check: applying the kit to stock gives the Docker build's files, byte
  for byte.
- The splash port's output has the right structure (frame count, sizes, the
  slot's exact size, a valid `logo.bin`) and looks like the Python tool's.
- CI fails a release whose patch is over the size ceiling.
- The flasher's output parsing is tested against recorded output.
- Hardware: every real flash is Ben's, on his OK.

## Risks

1. **The Mac no-window mode has never been called from outside the app.** It
   may refuse, or want admin rights (`ROOT_REQUIRED`). Step 1 of the order of
   work exists to find out early.
2. **Windows driver trouble.** The community's docs name it the top failure:
   the driver not installed, no restart, or Windows security (Core isolation,
   Smart App Control) blocking it.
3. **Third-party downloads can move.** The stock firmware, the Mac tool and SP
   Flash Tool all come from y1-community releases. If the stock firmware
   moves, installs stop until a new kit points at it; if a tool moves, until a
   new app release does. Pinned checksums stop a swapped file from being used.
4. **The release key** is a single point of trust. Keep it only in CI secrets
   and in Ben's own backup.
5. **Large FAT32 cards.** Most cards over 32 GB ship as exFAT, and Windows
   can't format them as FAT32 with its own tool. Version 1 only tells the user.

## Left to the builder

- The patch format, within "The patch rule", and the size ceiling's value.
- The web framework inside Tauri v2. Suggested: Svelte, for size.
- How downloads are cached and resumed.
- The exact wording of error messages, in the voice of the screens above.

## Decided by Ben, 2026-12-01

1. **The app's name:** TEKNAL STUDIO Y2 Updater, in the title bar, the Dock
   and the installer.
2. **Signing the app itself:** none for now. Ben is getting an Apple Developer
   account; a Windows code-signing certificate comes later. Until then both
   systems warn before the app opens, which is fine on Ben's own machines and
   not for handing to users.
3. **The release key:** a new key made only for releases, kept in GitHub
   secrets and Ben's password manager. `keys/platform.pk8` stays for test
   builds.
4. **Logo files:** the default boot logo is the stacked lockup with white
   STUDIO, committed as `themes/boot-logo.png`. The app's icon is a drawn Y2
   with the TK mark on its screen (`assets/icon/` in `y2-installer`).
5. **The app's license:** GPL-3.0-or-later. The TEKNAL STUDIO name and logos
   are not licensed for reuse.

## Decided by Ben, 2026-12-02: the flasher is bundled, not downloaded

This replaces "Mac flashing" above and the Mac half of flashing approach A.

**Why.** The Mac flasher test passed: `InnioasisUpdater --flash-cli` runs with
no window when another program starts it. But the download the design relied
on, `manufacturer_tool.dmg` in `y1-community/supplemental-apks` release `1.0`,
has been removed (404 on 2026-12-02), and it was Innioasis's app, which we
can't host. A new user would have no way to get the flasher.

**What.** The app ships its own flasher, built from open source, as a helper
program inside the app (a Tauri sidecar):

- The engine is the `--flash-cli` worker of the community's Updater CE
  (`y1-community/updater-ce-neo`: `src/` under MIT, `vendor/mtkclient` under
  GPL-3), pinned to one commit. It is the same engine and the same line
  protocol as the manufacturer's 1.1.7 tool, whose mtkclient fork it vendors.
- **Not upstream mtkclient, and not our own write logic.** The community's
  notes say upstream differs "exactly where installs succeed or fail" on this
  chip: preloader mode, the legacy write path, the address probe against the
  device's own MBR/EBR, the preloader written last. We build their engine; we
  don't rewrite it.
- It is frozen with PyInstaller (Python, PySide6's QtCore, pyusb, libusb) and
  adds roughly 80 MB to the app.
- The engine waits for a device forever, so the app keeps its own timer.
- The same engine runs on Windows, so plan 3 may not need SP Flash Tool. x64
  Windows still needs the MediaTek driver.

**What this costs.** We now build and ship the flashing code, so a bad build
of it is ours. The check is unchanged: nothing reaches a user before a real
flash on Ben's Y2, with his OK, using the app's own bundled flasher.
