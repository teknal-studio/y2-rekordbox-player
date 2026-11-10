#!/usr/bin/env bash
# Makes our platform signing key: keys/platform.pk8 and keys/platform.x509.pem.
# The ROM's system apps and Rockbox are signed with it, so it's what lets
# Rockbox be Android's system user. Keep it private (keys/ is git-ignored)
# and back it up: a ROM signed with a new key can only be flashed with userdata.
set -euo pipefail
DIR=${1:-keys}
[ -e "$DIR/platform.pk8" ] && { echo "$DIR/platform.pk8 exists, leaving it"; exit 0; }
mkdir -p "$DIR" && chmod 700 "$DIR"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
openssl genrsa -out "$TMP/key.pem" 2048 2>/dev/null
openssl req -new -x509 -sha256 -days 10950 -key "$TMP/key.pem" \
  -subj "/O=TEKNAL Studio/CN=TEKNAL Y2 platform" -out "$DIR/platform.x509.pem"
openssl pkcs8 -topk8 -nocrypt -outform DER -in "$TMP/key.pem" -out "$DIR/platform.pk8"
chmod 600 "$DIR/platform.pk8"
echo "made $DIR/platform.pk8 and $DIR/platform.x509.pem"
