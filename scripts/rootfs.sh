#!/usr/bin/env bash
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
space 6
checkout "$ROOT_URL" "$ROOT_REV" "$WORK/upstream"
make -C "$WORK/upstream" check
git -C "$WORK/upstream" apply "$PROJECT/patches/rootfs.patch"
bash -n "$WORK/upstream/build.sh"
sh -n "$WORK/upstream/overlay/usr/local/sbin/poco-wifi-start"
download "https://deb.debian.org/debian/$BB_PATH" "$BB_SHA" "$WORK/busybox.deb" ||
    download "https://snapshot.debian.org/archive/debian/$SNAPSHOT/$BB_PATH" "$BB_SHA" "$WORK/busybox.deb"
dpkg-deb -x "$WORK/busybox.deb" "$WORK/busybox"
unset WIFI_CONFIG_FILE WIFI_COUNTRY SSH_PUBLIC_KEY_FILE POCO_ASSET_DIR
export POCO_BUILD_DIR="$WORK/debian"
make -C "$WORK/upstream" build </dev/null
(cd "$POCO_BUILD_DIR" && sha256sum -c SHA256SUMS)
archive="$POCO_BUILD_DIR/debian12-chopin-rootfs.tar.gz"
python3 scripts/verify_rootfs.py "$archive" "$DOCKER"
mkdir -p "$DIST/debian"
mv "$archive" "$DIST/debian/rootfs.tar.gz"
mv "$WORK/packages.tsv" "$DIST/debian/"
dpkg-query -W > "$DIST/debian/host-packages.txt"
