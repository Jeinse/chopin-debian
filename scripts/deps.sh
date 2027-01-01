#!/usr/bin/env bash
set -euo pipefail
packages=(ca-certificates git curl python3 cpio gzip xz-utils file)
case "$1" in
    kernel) packages+=(bc bison build-essential device-tree-compiler flex libelf-dev libssl-dev rsync) ;;
    rootfs) packages+=(qemu-user-static binfmt-support debootstrap debian-archive-keyring tar openssh-client binutils acl attr) ;;
    package) packages+=(unzip device-tree-compiler lz4 shellcheck qemu-user-static binutils) ;;
    *) exit 2 ;;
esac
sudo apt-get -o Acquire::Retries=4 update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${packages[@]}"
df -h .
