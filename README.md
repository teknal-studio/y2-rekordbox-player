# y2-rekordbox-player

**Your rekordbox crate, in your pocket.**

Turn an Innioasis Y2 MP3 player into a personal listening device for your rekordbox library. Study your tracks on the way to the gig, then plug the same device into a CDJ when you get there and DJ from a knockoff iPod like a baller. How rad is that?

This is a little passion project, inspired by watching Dammit Jeff on YouTube.

> [!WARNING]
> **Disclaimer:** this is a prototype. It has been tested on one Y2 so far, so expect rough edges. Flashing replaces your Y2's firmware and erases its internal storage.
>
> This project is not affiliated with rekordbox, AlphaTheta, Pioneer DJ or Innioasis. Pull requests are welcome.

## Yes, it's funny to DJ from a knockoff iPod. But why?

Hyper-convenient streaming services and online stores like Beatport have cost us something special in our relationship with music. Sometimes doing things the hard way, with more friction, is better.

Much of the music I play in my sets has a personal story behind it. We don't hear "I found this track at Media Play" or "I found this album at a record store" anymore. We're fed music by algorithms on Spotify, Apple Music and Tidal. I appreciate the convenience, but "I found this track on Spotify" isn't a compelling or heartwarming story.

This is how I'm fighting back against the loss of ownership in media. I'm a DJ. I hunt, dig and curate music so that whoever shows up to my sets has the best night of their life. That's my job as a DJ and a musician. I still want to share the journey of these tracks and why I love them, and who better to share it with than the people who come to my shows?

**Own your media. Reject "you will own nothing and be happy."**

The music you put on this device is *yours*. And if you DJ, you can share your journey and your story through curated sound and intentional listening.

## What is this?

This code turns your Innioasis Y2 into a mini rekordbox. Browse your rekordbox playlists on the Y2, then put the same microSD into a CDJ, or plug the Y2 straight into one.

## Where it stands

Feature complete. The project builds on Innioasis's own Y2 firmware, **Original Software 3.2.1**, with Rockbox from our own fork as the player. It used to build on SPYCE's Y2-Rockbox V2.5, which is abandoned.

**What works** (tested on one Y2, 2026-11-09 to 11-30):

- The ROM boots stock 3.2.1 with Rockbox as the home screen, built into the firmware, with the TEKNAL boot logo and spinning record.
- MP3, FLAC and AIFF play, including AIFF from rekordbox exports.
- The MacClassic-Dark theme is the default. Its volume bar shows for 6 seconds after a volume change.
- iPod-style controls: Back navigates, Previous/Next always change track, Play/Pause works on every screen, holding Centre opens the context menu.
- rekordbox playlists in rekordbox order, with folders, and titles in playlist lists. The Y2 rebuilds them by itself when the card has a new rekordbox export (see [Playlists](#playlists)).
- USB disk mode: plugged into a CDJ-3000 or a computer, the Y2 shares its storage by itself and shows a reminder to eject. The card is the first USB drive and internal storage the second, for players that read only the first drive.
- Hold, like an iPod's hold switch: hold Back for 4 seconds to lock the click wheel buttons, and again to unlock them. A ring counts down; let go early to cancel. The volume keys stay live, and a red padlock shows on Now Playing.
- The Rockbox database (browse by Artist, Album, Genre) indexes only the card and keeps its files on internal storage. The Y2 ignores older Database Directory settings and leaves the files in those custom folders untouched. For a new card, use Settings → General Settings → Database → Initialize Now.

- Long sessions: playback ran 1 h 39 min on battery with no drops. The Y2 turns itself off after 15 minutes idle (stopped or paused).

**Still to do:** a release build tested on a second, factory-fresh Y2.

On the old base, the Y2 worked in USB storage mode on a CDJ-3000, an OPUS-QUAD and over Pro DJ Link.

## How the repo fits together

There are two git repositories:

| Repo | What's in it |
| --- | --- |
| [teknal-studio/y2-rekordbox-player](https://github.com/teknal-studio/y2-rekordbox-player) (this one) | The ROM build, the playlist tools, the theme, tests and docs |
| [teknal-studio/rockbox](https://github.com/teknal-studio/rockbox) | Our fork of [rockbox-y1/rockbox](https://github.com/rockbox-y1/rockbox): the Rockbox player, with a Y2 target. Our work is on the `y2` branch. |

The fork lives in this repo as a **git submodule** at `rockbox/`. A submodule is a link: this repo records which commit of the fork to build, not the fork's files. That keeps Rockbox's full history in the fork, so fixes from rockbox-y1 can be merged in.

```
build.sh        builds everything: Rockbox, then the ROM
rom/            ROM build scripts, the boot image editor, and an overlay of files added to /system
docker/         the build container (Android NDK and SDK, Java 8, ext4 tools)
rockbox/        the Rockbox fork (submodule)
tools/          playlist, card and splash tools
themes/         the Now Playing theme
tests/          tests for the build scripts, tools, theme and Y2 code
docs/           device notes, research and plans
experiments/    one-off research scripts
keys/           your platform signing key (git-ignored, never commit it)
sources/        the stock firmware you download (git-ignored)
build/out/      build output (git-ignored)
```

### Working with the submodule

Clone with the submodule:

```sh
git clone --recurse-submodules git@github.com:teknal-studio/y2-rekordbox-player.git
```

In an existing clone, `./build.sh` fetches it if it's missing (`git submodule update --init rockbox`).

To change Rockbox, commit in the fork first, then record the new commit here:

```sh
cd rockbox
git switch y2
# edit, then commit in the fork
git push origin y2
cd ..
git add rockbox
git commit -m "Update Rockbox: <what changed>"
```

Push the fork before this repo, or a clone of this repo will point at a Rockbox commit nobody else can fetch.

To bring in new work from rockbox-y1, merge their `rebase-upstream` branch into `y2`:

```sh
cd rockbox
git fetch upstream
git merge upstream/rebase-upstream
```

`upstream` is `https://github.com/rockbox-y1/rockbox.git`. In a fresh clone, add it with `git remote add upstream https://github.com/rockbox-y1/rockbox.git`.

## Build the ROM

You need Docker. The build runs an x86_64 Linux container, which works under Rosetta on Apple silicon.

1. Download `rom_y2.zip` from the [`3.2.1` release of y1-community/y1-stock-rom](https://github.com/y1-community/y1-stock-rom/releases/tag/3.2.1). Its SHA-256 is `7c01dbcc7418c179c22f87cf78cad8f07832339c70577c39235b796528d6d71a`.
2. Unzip it into `sources/stock-3.2.1/x/`.
3. Run `./build.sh`. The first run builds the container image, which takes a while.

The ROM is `build/out/rom_y2.zip`. `./build.sh rockbox` builds only the Rockbox app, into `build/out/rockbox/`.

What the build changes in stock 3.2.1 (`rom/build_rom.py` has the details):

- **Re-signs the built-in apps.** Rockbox runs as Android's system user, which only works for an app signed with the same key as the firmware. Innioasis's key is private, so the build re-signs the firmware's platform apps with your own key.
- **Adds Rockbox** as a built-in app, with its codecs in `/system/lib/rockbox`.
- **Removes Innioasis's player,** so Rockbox is the home screen.
- **Adds the Y2 key layouts** from `rom/overlay/`.

On the first run, `./build.sh` makes your platform key in `keys/`. **Back it up and never commit it.** Every ROM you build is signed with it. If you lose it, a ROM signed with a new key installs only with a full wipe.

### Test build with ADB

Stock 3.2.1 has ADB off and no `adbd` in its boot image. For debugging on a device:

```sh
ADB=1 ./build.sh
```

That writes `build/out/rom_y2_adb.zip`, with root ADB on. It copies `adbd` from Innioasis's "Android 4.4 (Dev)" base ROM, unzipped into `sources/base/x/` (set `ADB_FROM` to use another Y2 `boot.img`). Don't give test builds to anyone else.

## Tests

```sh
cd tests && python3 -m unittest test_build_rom test_boot_image test_package_rom
```

These tests use small synthetic inputs, never firmware or a device dump. The rest of `tests/` covers the playlist tools, the theme and the Y2 code in the fork: `python3 -m unittest discover -s tests -v` runs everything. That needs Pillow and a C compiler; the Java tests also need Docker and the build image, and skip themselves without it.

## The release kit

A release of this repo carries a **kit**, not a ROM: a patch for each file the build changes, and a `manifest.json` listing the files to flash and their checksums. A patch only makes sense next to Innioasis's stock firmware, which it copies from, so the kit contains no firmware. The desktop installer, [y2-installer](https://github.com/teknal-studio/y2-installer), downloads the stock firmware and the kit on your computer and puts the ROM together there.

`rom/make_kit.py` makes the kit from a built ROM. The `release kit` workflow builds and publishes it when a `v*` tag is pushed; it needs the release signing key as repository secrets and the default boot logo at `themes/boot-logo.png`.

### Main menu title

The Y2 main menu defaults to **Y2-DJ**. With a compatible version of y2-installer, you can set a title when installing, independently of the boot logo. Reinstall with the title blank to restore **Y2-DJ**. Rockbox reads the title once at startup. A missing, unreadable, blank or malformed record gives the default. Long names scroll beside the firmware version.

The schema-1 kit advertises support with an optional `menu_title` entry in `manifest.json`. Here is an example with an illustrative offset. Always use the ranges from the selected kit.

```json
{"menu_title": {"file": "system.img", "size": 80, "ranges": [[8192, 80]]}}
```

The ranges are byte offset and length pairs in file order for `/etc/y2-menu-title.txt` inside the image (`/system/etc/y2-menu-title.txt` on the Y2). The installer contract is as follows.

1. Trim whitespace. Treat an empty result as blank. For a name, reject a BOM, control characters and line breaks. Ask the user to shorten a name over **79 UTF-8 bytes**. Never split a character. Pad on the right with ASCII spaces to 79 bytes and append one LF. For example, `DJ Sol` takes six bytes, 73 spaces and LF.
2. In y2-installer’s `src-tauri/src/manifest.rs`, validate that the ranges cover exactly 80 bytes in `system.img`, are in bounds and overlap neither one another nor the boot animation. Older installers can ignore the entry. If an older kit omits it, allow a normal install and explain that a custom title needs a compatible kit.
3. In `src-tauri/src/install.rs`, work on a fresh temporary flash copy of the verified ROM. The kit contains 79 spaces and LF. Leave that record alone for a blank title. For a custom name, use `write_ranges` from `src-tauri/src/splash.rs` before flashing, even when keeping the default logo. Never modify the cached ROM.

## Install

Flashing replaces the Y2's firmware and erases its internal storage. Back up first if you care about anything on it.

1. Turn the Y2 off and take the microSD card out.
2. In the Innioasis Updater, choose your built `rom_y2.zip`, click Start Flash, then plug the Y2 in without holding any buttons. On a Mac, that's InnioasisUpdater.app from Innioasis.
3. After "Flash Complete", unplug, press the pinhole once, and power on. The first boot takes a few minutes.
4. Put the card back in.

If the updater hangs right after "fuse library not installed" and then times out, another app is holding the Mac's USB devices. On our Mac, quitting Pioneer's `FwUpdateManagerd` and `DJM-A9 AutoLauncherd` fixed it.

## Playlists

Export your library to the card from rekordbox as usual, in a card reader or through the Y2’s USB disk mode. When the card mounts, the Y2 reads `PIONEER/rekordbox/export.pdb` and checks which card and export the playlists belong to. “SYNCING PLAYLISTS” appears while it rebuilds the folders and playlists in rekordbox order. The sync only reads the card. If the export is missing or unreadable, the Playlists menu stays empty.

The generated folder is `/sdcard/Rekordbox Playlists` on internal storage. If the Y2 finds edits or files it cannot identify when replacing that folder, it keeps the old folder alongside it with a `.saved-…` suffix. Keep personal playlists in a separate folder for easy access.

### If the card is removed

On the first removal signal, Rockbox mutes and stops playback, closes the old library and returns to the main menu. Without a card, Database and the generated Playlists menu show “No SD card inserted”. Reinserting or replacing a card does not restart music. Select a track to play again. If Rockbox cannot verify the card’s identity, it needs a fresh database initialization for that session.

You can still play music from internal storage through Files. With no card inserted, Play and Now Playing can resume an internal-only queue after Stop or a restart. A playlist saved internally still needs the card if any of its tracks are on the card.

### Checking an export on a computer

You can also generate the playlists on a computer to check an export or use it with another player.

```sh
python3 -I tools/pdb_playlists.py /Volumes/CARD/PIONEER/rekordbox/export.pdb --playlists /tmp/Playlists
```

## Now Playing theme

`themes/MacClassic-Dark-Y2DJ.wps` is the stock MacClassic-Dark theme with the volume shown as a vertical bar on the right edge, next to the volume buttons, for 6 seconds after a change. The ROM ships it as the default theme, with the theme's images in `themes/rockbox/` (`rom/build_rom.py` adds them to Rockbox's resources).

To try it without flashing, with the Y2's internal storage mounted:

```sh
python3 -I tools/install_theme.py /Volumes/<Y2 internal storage>
```

On the Y2, open `y2dj-theme.cfg` from the internal storage in the file browser to select it.

## License

GPL-3.0-or-later. See `LICENSE` and `NOTICE.md`. This repo contains no firmware images. You download the stock firmware yourself, and the ROM you build stays on your machine.
