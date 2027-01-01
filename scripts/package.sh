#!/usr/bin/env bash
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
(cd "$DIST/kernel" && sha256sum -c SHA256SUMS)
(cd "$DIST" && sha256sum -c initramfs.sha256)
python3 scripts/verify_kernel.py "$DIST/kernel"
python3 scripts/verify_rootfs.py "$DIST/debian/rootfs.tar.gz" "$DOCKER"
mv "$DIST/debian/rootfs.tar.gz" "$DIST/rootfs.tar.gz"
cp -r README.md docs config/lock.env scripts/preflight.py "$DIST/"
dpkg-query -W > "$DIST/packaging-host.txt"
if [[ -z ${FIRMWARE:-} ]]; then
    [[ ${BUNDLE:-false} != true && -z ${FIRMWARE_SHA:-} && -z ${BOOT_BYTES:-} ]] || die 'Missing stock firmware'
    echo 'Components only. No firmware, boot image or installation kit.'
    exit 0
fi
space 12
[[ $BOOT_BYTES =~ ^(0x[0-9a-fA-F]{1,8}|[1-9][0-9]{1,9})$ ]] || die 'Set boot_bytes to measured boot size'
scripts/tools.sh
python3 scripts/firmware.py --firmware="$FIRMWARE" --digest="${FIRMWARE_SHA:-}" --work "$WORK"
cp "$WORK/firmware.json" "$DIST/"
args=()
if [[ -e $WORK/dtbo.img ]]; then args+=(--dtbo "$WORK/dtbo.img"); fi
if [[ $CHOPIN_PROFILE == headless ]]; then args+=(--headless); fi
python3 scripts/boot.py "$WORK/stock.img" "$DIST/kernel/Image" "$DIST/initramfs.cpio.gz" \
    "$WORK/magiskboot" "$DIST" --capacity "$BOOT_BYTES" "${args[@]}"
