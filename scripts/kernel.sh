#!/usr/bin/env bash
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
space 10
export KERNEL_DIR="$WORK/source" TOOLCHAIN_DIR="$CACHE/clang" OUT_DIR="$WORK/obj" DIST_DIR="$DIST/kernel"
export KBUILD_BUILD_USER=debian KBUILD_BUILD_HOST=chopin KBUILD_BUILD_VERSION=1
KBUILD_BUILD_TIMESTAMP=$(date -u -d "@$SOURCE_DATE_EPOCH" -R)
export KBUILD_BUILD_TIMESTAMP
wrapper="$WORK/wrapper"
checkout "$WRAPPER_URL" "$WRAPPER_REV" "$wrapper"
checkout "$SOURCE_URL" "${KERNEL_REF:-$SOURCE_REV}" "$KERNEL_DIR"
if [[ ! -d $TOOLCHAIN_DIR/.git ]]; then
    checkout "$CLANG_URL" "$CLANG_REV" "$TOOLCHAIN_DIR"
fi
[[ $(git -C "$TOOLCHAIN_DIR" rev-parse HEAD) == "$CLANG_REV" ]] || die 'Compiler revision mismatch'
[[ -z $(git -C "$TOOLCHAIN_DIR" status --porcelain --ignored) ]] || die 'Dirty compiler'
"$TOOLCHAIN_DIR/bin/clang" --version
source_sha=$(git -C "$KERNEL_DIR" rev-parse HEAD)
mkdir -p "$DIST_DIR"
echo "$source_sha" > "$DIST_DIR/kernel.commit"
# Make the wrapper validate the actual source. Never fake the vendor suffix.
sed -i -e "s/^KERNEL_REVISION=.*/KERNEL_REVISION=$source_sha/" \
    -e "s/^KERNEL_RELEASE=.*/KERNEL_RELEASE=4.14.186-g${source_sha:0:9}/" "$wrapper/SOURCE.lock"
git -C "$wrapper" apply "$PROJECT/patches/features.patch"
if [[ $CHOPIN_PROFILE == compatibility ]]; then
    # Exclude all peripheral policies, even hunks outside #ifdef.
    mkdir "$WORK/unused"
    mv "$wrapper"/patches/{000[89],001[0-5]}-*.patch "$WORK/unused/"
    git -C "$KERNEL_DIR" apply "$PROJECT/patches/fbcon.patch"
fi
(cd "$wrapper" && ./scripts/prepare-source.sh && python3 tests/check-hold-policy.py "$KERNEL_DIR" && ./scripts/build.sh)
(cd "$DIST_DIR" && sha256sum -c SHA256SUMS && gzip -dc Image.gz | cmp - Image)
python3 scripts/verify_kernel.py "$DIST_DIR"
git -C "$KERNEL_DIR" diff --stat
dpkg-query -W > "$DIST_DIR/host-packages.txt"
