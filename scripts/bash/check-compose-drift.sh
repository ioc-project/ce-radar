#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-compose-drift.sh — fail when the vendored Cognition Fabric platform files (listed in
# deploy/cognition-fabric.lock) or the platform block of .env.example differ from the main branch of
# ioc-project/cognition-fabric, which owns them, or when .env.example defines a key twice.
# Usage: scripts/bash/check-compose-drift.sh
#   Exit 0: identical. Exit 1: drifted (prints a diff per file and how to update). Exit 2: the check
#   could not run (lock file missing or without a file list, a vendored file or the template markers
#   missing, an upstream file could not be fetched or is empty): an error too, never a silent pass.
#   COMPOSE_UPSTREAM_BASE overrides the source (default: the raw files of the main branch; the
#   self-test uses a file:// URL); COMPOSE_ROOT overrides the repository root. Read-only.
#   Bash 3.2 compatible.
set -euo pipefail

ROOT="${COMPOSE_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
BASE="${COMPOSE_UPSTREAM_BASE:-https://raw.githubusercontent.com/ioc-project/cognition-fabric/main}"
LOCK="$ROOT/deploy/cognition-fabric.lock"
TEMPLATE="$ROOT/.env.example"
BEGIN='# BEGIN cognition-fabric .env.example'
END='# END cognition-fabric .env.example'

TMP="$(mktemp -d "${TMPDIR:-/tmp}/compose-drift.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

err() { echo "error: $*" >&2; exit 2; }

[ -f "$LOCK" ] || err "lock file $LOCK not found"
FILES="$(awk 'f && NF {print} /^files:/ {f=1}' "$LOCK")"
[ -n "$FILES" ] || err "lock file $LOCK has no 'files:' list"
UPSTREAM_TEMPLATE="$(sed -n 's/^template=//p' "$LOCK" | head -n 1)"
[ -n "$UPSTREAM_TEMPLATE" ] || err "lock file $LOCK has no 'template=' line"
[ -f "$TEMPLATE" ] || err "settings template $TEMPLATE not found"

fetch() { # fetch <upstream path> <output file>
  curl -fsS --retry 3 --retry-delay 2 --max-time 30 -o "$2" "$BASE/$1" 2>/dev/null ||
    err "could not fetch the upstream file $1 from $BASE"
  [ -s "$2" ] || err "the upstream file $1 at $BASE is empty"
}

drifted=""
n=0

# The vendored files: byte for byte.
while IFS= read -r f; do
  [ -n "$f" ] || continue
  [ -f "$ROOT/$f" ] || err "the vendored file $f listed in the lock file does not exist"
  n=$((n + 1))
  fetch "$f" "$TMP/up.$n"
  if ! cmp -s "$ROOT/$f" "$TMP/up.$n"; then
    drifted="$drifted $f"
    echo "error: $f differs from the main branch of ioc-project/cognition-fabric:" >&2
    diff -u "$ROOT/$f" "$TMP/up.$n" >&2 || true
  fi
done <<EOF_FILES
$FILES
EOF_FILES

# The template: the platform block of .env.example, byte for byte.
if ! grep -qxF -- "$BEGIN" "$TEMPLATE" || ! grep -qxF -- "$END" "$TEMPLATE"; then
  err "$TEMPLATE lacks the '$BEGIN' / '$END' marker lines"
fi
awk -v b="$BEGIN" -v e="$END" '$0 == e {f = 0} f {print} $0 == b {f = 1}' "$TEMPLATE" >"$TMP/block"
fetch "$UPSTREAM_TEMPLATE" "$TMP/up.template"
if ! cmp -s "$TMP/block" "$TMP/up.template"; then
  drifted="$drifted .env.example"
  echo "error: the platform block of .env.example differs from $UPSTREAM_TEMPLATE on the main branch of ioc-project/cognition-fabric:" >&2
  diff -u "$TMP/block" "$TMP/up.template" >&2 || true
fi

# No key may be defined twice in the whole template (the repo-local keys and the platform block).
dups="$(grep -E '^[A-Z][A-Z0-9_]*=' "$TEMPLATE" | sed 's/=.*//' | sort | uniq -d || true)"
if [ -n "$dups" ]; then
  drifted="$drifted duplicate-keys"
  echo "error: .env.example defines these keys more than once (defined more than once):" >&2
  printf '%s\n' "$dups" | sed 's/^/  /' >&2
fi

[ -z "$drifted" ] && exit 0

cat >&2 <<MSG

The platform files are owned by ioc-project/cognition-fabric and are changed here only by re-copying.
To update the copy:
  1. copy each file listed in deploy/cognition-fabric.lock from deploy/ of the upstream repository
     (same relative path) over the local one;
  2. replace the lines between the BEGIN and END markers in .env.example with the upstream
     $UPSTREAM_TEMPLATE;
  3. set commit= in deploy/cognition-fabric.lock to the upstream commit you copied from;
  4. run: scripts/bash/check-compose-drift.sh and scripts/bash/test-stack.sh
(see docs/migrations/016-vendor-cognition-fabric-compose.md)
MSG
exit 1
