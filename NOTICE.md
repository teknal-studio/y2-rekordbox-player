# Notices

y2-dj is licensed under the GNU General Public License, version 3 or (at your option) any later version. See `LICENSE`.

It builds on:

| Project | License | Use here |
|---|---|---|
| [Rockbox](https://www.rockbox.org/) | GPL-2.0-or-later | The player; our fork (the `rockbox/` submodule) adds the Y2 changes |
| [SPYCEMAGIC/Y2-Rockbox](https://github.com/SPYCEMAGIC/Y2-Rockbox) and its `rockbox-y1` fork | GPL-2.0-or-later | The V2.5 release this repo first built on |
| [y1-community/Innioasis-Updater](https://github.com/y1-community/Innioasis-Updater) | GPL-3.0 | Flashing tool used to install the ROM |
| [mtkclient](https://github.com/bkerler/mtkclient) | GPL-3.0 | Backup and flashing over USB |

`themes/MacClassic-Dark-Y2DJ.wps` is adapted from the MacClassic-Dark theme shipped with Y2-Rockbox, itself based on Billy Blair's MacClassic Rockbox theme. It is licensed CC-BY-SA 3.0, like the original, and keeps the original credits in its header. Our changes: the volume bar, the title rows moved clear of the track counter, and a red hold padlock (`hold.bmp`, drawn by `tools/make_hold_icon.py`).

The `export.pdb` parser follows Deep Symmetry's published analysis of the rekordbox DeviceSQL format ([crate-digger](https://github.com/Deep-Symmetry/crate-digger)).

## Not included

This repo contains no firmware images or vendor binaries. Innioasis's stock firmware includes Android, MediaTek and Innioasis components that are not covered by the licenses above. `./build.sh` modifies a copy of the stock firmware that you download yourself, and the built ROM stays on your machine.

Rockbox, rekordbox, CDJ, Pioneer DJ, AlphaTheta and Innioasis are trademarks of their owners. This project is not affiliated with any of them.
