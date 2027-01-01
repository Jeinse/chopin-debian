#!/usr/bin/env bash
set -euo pipefail
cfg="$OUT_DIR/.config"
flags=()
while read -r -a line; do
    for option in "${line[@]}"; do flags+=(--enable "$option"); done
done < <(cat "$PROJECT/config/common" "$PROJECT/config/$CHOPIN_PROFILE")
"$KERNEL_DIR/scripts/config" --file "$cfg" --keep-case "${flags[@]}" \
    --set-str UEVENT_HELPER_PATH '' --disable INITRAMFS_FORCE --disable DEBUG_INFO
