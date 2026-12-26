#!/usr/bin/env bash
# Build the TEKNAL Y2 ROM.
#
#   ./build.sh            Rockbox from the fork, then the ROM: build/out/rom_y2.zip
#   ./build.sh rockbox    only the Rockbox APK
#
# Needs Docker and, in sources/stock-3.2.1/x, Innioasis's stock Y2 Original
# Software 3.2.1 unzipped (see docs/plans/2026-11-06-restructure.md).
# On the first run it makes our platform signing key in keys/ (git-ignored).
#
# Environment:
#   Y2_FIRMWARE_VERSION=release identifier (unset shows Version unknown)
#   BASE=dir          stock firmware folder (default sources/stock-3.2.1/x)
#   OUT=dir           output folder (default build/out)
#   ADB=1             test build with root ADB on: build/out/rom_y2_adb.zip
#                     (adbd comes from ADB_FROM, default sources/base/x/boot.img)
#   SPLASH_LOGO=png   boot logo and animation (default themes/boot-logo.png,
#                     or sources/teknal-logo.png, whichever exists;
#                     SPLASH_LOGO= keeps the stock splash).
#                     Needs Pillow on the host.
#   NO_SYSTEM_UID=1   Rockbox without the system user, for a test install
#                     on a firmware that isn't ours (no ROM is built)
set -euo pipefail
cd "$(dirname "$0")"

IMAGE=y2-rockbox-build
BASE=${BASE:-sources/stock-3.2.1/x}
OUT=${OUT:-build/out}
WHAT=${1:-rom}

die() { echo "build.sh: $*" >&2; exit 1; }
in_docker() { docker run --rm --platform linux/amd64 -v "$PWD":/repo -w /repo \
  -e Y2_FIRMWARE_VERSION="${Y2_FIRMWARE_VERSION:-}" \
  -e NO_SYSTEM_UID="${NO_SYSTEM_UID:-}" "$IMAGE" "$@"; }

command -v docker >/dev/null || die "needs Docker"
docker image inspect "$IMAGE" >/dev/null 2>&1 || {
  echo "building the $IMAGE image (once, takes a while)"
  docker build --platform linux/amd64 -t "$IMAGE" docker/
}
[ -f rockbox/tools/configure ] || git submodule update --init rockbox

echo "== Rockbox"
mkdir -p "$OUT/rockbox"
in_docker bash rom/build_rockbox.sh "/repo/$OUT/rockbox"
[ "$WHAT" = rockbox ] && { ls -l "$OUT/rockbox/rockbox_unsigned.apk"; exit 0; }
[ -n "${NO_SYSTEM_UID:-}" ] && die "NO_SYSTEM_UID builds are for test installs; run ./build.sh rockbox"

echo "== ROM"
[ -f "$BASE/MT6582_Android_scatter.txt" ] || die "no stock firmware in $BASE"
[ -f keys/platform.pk8 ] || in_docker bash rom/make_keys.sh keys
if [ -z "${SPLASH_LOGO+set}" ]; then
  SPLASH_LOGO=themes/boot-logo.png
  [ -f "$SPLASH_LOGO" ] || SPLASH_LOGO=sources/teknal-logo.png
fi
SPLASH=
if [ -n "$SPLASH_LOGO" ] && [ -f "$SPLASH_LOGO" ]; then
  echo "== boot splash from $SPLASH_LOGO"
  python3 -I tools/make_splash.py "$SPLASH_LOGO" "$OUT/splash" \
    --stock-logo-bin "$BASE/logo.bin" --pad-to 658280
  SPLASH="/repo/$OUT/splash"
fi
in_docker python3 rom/build_rom.py \
  --base "/repo/$BASE" \
  --rockbox "/repo/$OUT/rockbox/rockbox_unsigned.apk" \
  --key /repo/keys/platform.pk8 --cert /repo/keys/platform.x509.pem \
  --overlay /repo/rom/overlay \
  --work /tmp/rom-work \
  ${SPLASH:+--splash "$SPLASH"} \
  ${ADB:+--adb --adb-from "/repo/${ADB_FROM:-sources/base/x/boot.img}"} \
  --out "/repo/$OUT/rom_y2${ADB:+_adb}.zip"
