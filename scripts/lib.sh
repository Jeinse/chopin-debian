#!/usr/bin/env bash
set -Eeuo pipefail
umask 022
PROJECT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$PROJECT"
export PROJECT LC_ALL=C
set -a
# shellcheck source=config/lock.env
source config/lock.env
set +a
export WORK="$PROJECT/.work" DIST="$PROJECT/dist" CACHE="$PROJECT/.cache"
export CHOPIN_PROFILE="${CHOPIN_PROFILE:-compatibility}" DOCKER="${DOCKER:-true}"
mkdir -p "$WORK" "$DIST" "$CACHE"
die() { echo "ERROR: $*" >&2; exit 1; }
[[ $CHOPIN_PROFILE == compatibility || $CHOPIN_PROFILE == headless ]] || die profile
[[ $DOCKER == true || $DOCKER == false ]] || die docker
[[ ${DEBIAN:-12} == 12 ]] || die 'Only Debian 12 Bookworm supported'
checkout() {
    local url=$1 ref=$2 dir=$3
    [[ ! -e $dir ]] || die "Use an empty checkout directory: $dir"
    git init -q "$dir"
    git -C "$dir" remote add origin "$url"
    if [[ $ref =~ ^[0-9a-f]{40}$ ]]; then
        git -C "$dir" fetch --no-tags --depth=1 origin "$ref"
        [[ $(git -C "$dir" rev-parse FETCH_HEAD) == "$ref" ]] || die revision
    else
        [[ $ref =~ ^[a-zA-Z0-9][a-zA-Z0-9./_-]{0,120}$ ]] && git check-ref-format "refs/heads/$ref" || die branch
        git -C "$dir" fetch --no-tags --depth=1 origin "refs/heads/$ref"
    fi
    git -C "$dir" checkout -q --detach FETCH_HEAD
    git -C "$dir" log -1 --format='%H %cs'
}
download() {
    local url=$1 digest=$2 file=$3
    curl --fail --silent --show-error --location --retry 4 --proto '=https' --proto-redir '=https' "$url" -o "$file"
    echo "$digest  $file" | sha256sum -c -
}
space() {
    df -h .
    (( $(df -Pk . | awk 'END {print $4}') > $1 * 1048576 )) || die "Need $1 GiB free"
}
