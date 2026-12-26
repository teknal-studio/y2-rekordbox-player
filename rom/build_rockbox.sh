#!/usr/bin/env bash
# Builds the Rockbox fork (target 311, Innioasis Y2) into an unsigned APK.
# Runs inside the y2-rockbox-build container; ./build.sh calls it.
#   /repo  this repository (read-only is fine)
#   $1     output folder (gets rockbox_unsigned.apk and the build logs)
# NO_SYSTEM_UID=1 drops android.uid.system from the manifest, for a test
# install on a firmware that isn't signed with our key.
set -euo pipefail
OUT=$1
SRC=/tmp/rockbox
B=$SRC/android/y1/build
mkdir -p "$OUT"
rm -rf "$SRC" && cp -a /repo/rockbox/. "$SRC" && rm -rf "$SRC/.git"
cd "$SRC"
python3 /repo/rom/firmware_version.py > apps/y2_firmware_version.h
if [ -n "${NO_SYSTEM_UID:-}" ]; then
  sed -i 's/ *android:sharedUserId="android.uid.system"//' android/y1/AndroidManifest.xml
  ! grep -q sharedUserId android/y1/AndroidManifest.xml
  echo "test build: no system uid"
fi
# NDK r10e misdetects the host under Rosetta
sed -i 's/^\( *\)${make_toolchain} --toolchain=/\1${make_toolchain} --system=linux-x86_64 --toolchain=/' tools/configure
grep -q -- '--system=linux-x86_64 --toolchain' tools/configure
# the build wants exactly these SDK parts
SDK=/tmp/sdk; mkdir -p $SDK/build-tools $SDK/platforms
ln -sfn /opt/sdk/build-tools/28.0.3 $SDK/build-tools/28.0.3
ln -sfn /opt/sdk/platforms/android-19 $SDK/platforms/android-19
export ANDROID_SDK_PATH=$SDK JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64
mkdir -p "$B" && cd "$B"
../../../tools/configure --target=311 --lcdwidth=480 --lcdheight=360 --type=n \
  > "$OUT/configure.log" 2>&1 || { tail -20 "$OUT/configure.log"; exit 1; }
for t in "" classes zip unsigned-apk; do
  echo "make ${t:-all}"
  make -j8 $t > "$OUT/make-${t:-all}.log" 2>&1 || { tail -40 "$OUT/make-${t:-all}.log"; exit 1; }
done
cp rockbox_unsigned.apk "$OUT/"
