#!/usr/bin/env bash
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
space 2
scripts/tools.sh
export MAGISKBOOT="$WORK/magiskboot"
scripts/check.sh
download "https://deb.debian.org/debian/$BB_PATH" "$BB_SHA" "$WORK/busybox.deb" ||
    download "https://snapshot.debian.org/archive/debian/$SNAPSHOT/$BB_PATH" "$BB_SHA" "$WORK/busybox.deb"
dpkg-deb -x "$WORK/busybox.deb" "$WORK/busybox"
python3 scripts/ramdisk.py "$WORK/busybox/bin/busybox" "$DIST/initramfs.cpio.gz"
(cd "$DIST" && sha256sum initramfs.cpio.gz > initramfs.sha256)
