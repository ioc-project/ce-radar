#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# ruff-version.sh — print the ruff version the projects lock, for `make ci` and the lint workflow.
# The dev dependency group of ioc-radar and mad_attack_env says `ruff>=0.6`; the version that
# runs is the one in each project's uv.lock, so the repository-wide lint runs that version too.
# Usage: scripts/bash/ruff-version.sh
#   Exit 0: both lock files agree (the version is printed). Exit 1: they differ or one has no
#   ruff entry (the message names the files; bump both with `uv lock --upgrade-package ruff`).
#   Bash 3.2 compatible.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
locks="ioc-radar/uv.lock mad_attack_env/uv.lock"

first=""
for lock in $locks; do
  version="$(awk '$0 == "name = \"ruff\"" {f=1; next} f && /^version = / {gsub(/"/, "", $3); print $3; exit}' "$root/$lock")"
  if [ -z "$version" ]; then
    echo "error: no ruff entry in $lock" >&2
    exit 1
  fi
  if [ -z "$first" ]; then
    first="$version"
  elif [ "$version" != "$first" ]; then
    echo "error: ruff is $first in the first lock file and $version in $lock; run" \
      "'uv lock --upgrade-package ruff' in each project so they agree" >&2
    exit 1
  fi
done
echo "$first"
