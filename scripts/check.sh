#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
for file in scripts/*.sh; do bash -n "$file"; done
for file in ramdisk/init system/firstboot; do sh -n "$file"; done
shellcheck -S warning -x scripts/*.sh ramdisk/init system/firstboot
python3 -m compileall -q scripts system tests
python3 -m unittest discover -s tests -v
