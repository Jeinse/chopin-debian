#!/usr/bin/env bash
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
download "$MAGISK_URL" "$MAGISK_SHA" "$WORK/Magisk.apk"
unzip -p "$WORK/Magisk.apk" lib/x86_64/libmagiskboot.so > "$WORK/magiskboot"
chmod 0755 "$WORK/magiskboot"
file "$WORK/magiskboot"
sha256sum "$WORK/magiskboot"
