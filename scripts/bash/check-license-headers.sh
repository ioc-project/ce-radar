#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-license-headers.sh — fail if a tracked, non-empty .py/.sh/.yml/.yaml file lacks a
# "Copyright (c)" notice or an "SPDX-License-Identifier" line in its first 4 lines.
# Usage: scripts/bash/check-license-headers.sh
#   Prints "file: missing <marker>" per gap and exits 1; prints nothing and exits 0 when clean.
#   Only tracked files are checked (git ls-files), so submodules, untracked output, virtual
#   environments and __pycache__ folders never appear; paths under .venv/ or __pycache__/ are
#   skipped anyway. Files listed under "files:" in deploy/cognition-fabric.lock are verbatim copies
#   of upstream platform files (changed only by re-copying), so they are skipped, and so is the tree under prefix= of
#   deploy/enforcement-proxy.lock (feature 021). Bash 3.2 compatible.
set -euo pipefail

cd "$(dirname "$0")/../.."

failed=0

# Verbatim vendored files (deploy/cognition-fabric.lock, lines after "files:").
LOCKED=""
if [ -f deploy/cognition-fabric.lock ]; then
  LOCKED="$(awk 'f && NF {print} /^files:/ {f=1}' deploy/cognition-fabric.lock)"
fi

# The enforcement proxy's vendored tree (feature 021): everything under prefix= of deploy/enforcement-proxy.lock.
PROXY_PREFIX=""
if [ -f deploy/enforcement-proxy.lock ]; then
  PROXY_PREFIX="$(sed -n 's/^prefix=//p' deploy/enforcement-proxy.lock | head -n 1)"
fi

while IFS= read -r -d '' f; do
  case "$f" in
    */.venv/* | .venv/* | */__pycache__/* | __pycache__/*) continue ;;
  esac
  if [ -n "$LOCKED" ] && printf '%s\n' "$LOCKED" | grep -qxF -- "$f"; then continue; fi
  if [ -n "$PROXY_PREFIX" ]; then case "$f" in "$PROXY_PREFIX"*) continue ;; esac; fi
  [ -f "$f" ] && [ -s "$f" ] || continue
  header="$(head -n 4 "$f")"
  case "$header" in
    *"Copyright (c)"*) ;;
    *) echo "$f: missing Copyright (c) notice"; failed=1 ;;
  esac
  case "$header" in
    *"SPDX-License-Identifier"*) ;;
    *) echo "$f: missing SPDX-License-Identifier"; failed=1 ;;
  esac
done < <(git ls-files -z -- '*.py' '*.sh' '*.yml' '*.yaml')

exit "$failed"
