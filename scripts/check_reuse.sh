#!/usr/bin/env bash
# Optional reuse is restricted to our own successful pinned compatibility builds.
set -Eeuo pipefail
# shellcheck source=scripts/lib.sh
source scripts/lib.sh
[[ $KERNEL_RUN =~ ^[1-9][0-9]{0,15}$ ]] || die 'invalid run'
[[ -z $KERNEL_REF && $CHOPIN_PROFILE == compatibility ]] || die 'reuse requires locked compatibility kernel'
sha=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$KERNEL_RUN" --jq \
    'select(.conclusion=="success" and .event=="workflow_dispatch" and .head_branch=="main" and
    (.path==".github/workflows/kernel.yml" or .path==".github/workflows/build.yml") and .head_repository.full_name==.repository.full_name) | .head_sha')
[[ $sha =~ ^[a-f0-9]{40}$ ]] || die 'untrusted kernel run'
git fetch --no-tags --depth=1 origin "$sha"
git diff --exit-code HEAD "$sha" -- .github/workflows/kernel.yml scripts/{kernel,lib,features,verify_kernel,deps}.* \
    config/{lock.env,common,compatibility,docker} patches/{fbcon,features}.patch
[[ $(cat dist/kernel/kernel.commit) == "$SOURCE_REV" ]] || die 'unexpected source'
python3 scripts/verify_kernel.py dist/kernel
