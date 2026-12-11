#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-compose-drift.sh — fail when the vendored Cognition Fabric platform files (listed in
# deploy/cognition-fabric.lock) or the platform block of .env.example differ from the main branch of
# ioc-project/cognition-fabric, which owns them, or when .env.example defines a key twice.
# Usage: scripts/bash/check-compose-drift.sh
#   Also covers the enforcement proxy's vendored files (deploy/enforcement-proxy.lock, feature 021) and
#   the proxy block of .env.proxy.example; COMPOSE_UPSTREAM_BASE_PROXY overrides that source.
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

# ---- The enforcement proxy's vendored files (feature 021): deploy/enforcement-proxy.lock ----
# Same rules, with the upstream layout kept under the lock's prefix= (the launcher finds its siblings
# from its own location) and the proxy's own settings block in .env.example.
PROXY_BASE="${COMPOSE_UPSTREAM_BASE_PROXY:-https://raw.githubusercontent.com/ioc-project/enforcement-proxy/main}"
PLOCK="$ROOT/deploy/enforcement-proxy.lock"
PBEGIN='# BEGIN enforcement-proxy integration.env.sample'
PEND='# END enforcement-proxy integration.env.sample'

fetch_proxy() { # fetch_proxy <upstream path> <output file>
  curl -fsS --retry 3 --retry-delay 2 --max-time 30 -o "$2" "$PROXY_BASE/$1" 2>/dev/null ||
    err "could not fetch the upstream file $1 from $PROXY_BASE"
  [ -s "$2" ] || err "the upstream file $1 at $PROXY_BASE is empty"
}

[ -f "$PLOCK" ] || err "lock file $PLOCK not found"
PFILES="$(awk 'f && NF {print} /^files:/ {f=1}' "$PLOCK")"
[ -n "$PFILES" ] || err "lock file $PLOCK has no 'files:' list"
PPREFIX="$(sed -n 's/^prefix=//p' "$PLOCK" | head -n 1)"
[ -n "$PPREFIX" ] || err "lock file $PLOCK has no 'prefix=' line"
PSETTINGS="$ROOT/$(sed -n 's/^settings=//p' "$PLOCK" | head -n 1)"
PTEMPLATE="$(sed -n 's/^template=//p' "$PLOCK" | head -n 1)"
[ -n "$PTEMPLATE" ] || err "lock file $PLOCK has no 'template=' line"
[ -f "$PSETTINGS" ] || err "the proxy settings template $PSETTINGS (settings= in $PLOCK) not found"

pn=0
while IFS= read -r f; do
  [ -n "$f" ] || continue
  [ -f "$ROOT/$PPREFIX$f" ] || err "the vendored file $PPREFIX$f listed in the lock file does not exist"
  pn=$((pn + 1))
  fetch_proxy "$f" "$TMP/pup.$pn"
  if ! cmp -s "$ROOT/$PPREFIX$f" "$TMP/pup.$pn"; then
    drifted="$drifted $PPREFIX$f"
    echo "error: $PPREFIX$f differs from the main branch of ioc-project/enforcement-proxy:" >&2
    diff -u "$ROOT/$PPREFIX$f" "$TMP/pup.$pn" >&2 || true
  fi
done <<EOF_PFILES
$PFILES
EOF_PFILES

if ! grep -qxF -- "$PBEGIN" "$PSETTINGS" || ! grep -qxF -- "$PEND" "$PSETTINGS"; then
  err "$PSETTINGS lacks the '$PBEGIN' / '$PEND' marker lines"
fi
awk -v b="$PBEGIN" -v e="$PEND" '$0 == e {f = 0} f {print} $0 == b {f = 1}' "$PSETTINGS" >"$TMP/pblock"
fetch_proxy "$PTEMPLATE" "$TMP/pup.template"
if ! cmp -s "$TMP/pblock" "$TMP/pup.template"; then
  drifted="$drifted $(basename "$PSETTINGS")"
  echo "error: the enforcement-proxy block of $(basename "$PSETTINGS") differs from $PTEMPLATE on the main branch of ioc-project/enforcement-proxy:" >&2
  diff -u "$TMP/pblock" "$TMP/pup.template" >&2 || true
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

The enforcement proxy files (deploy/enforcement-proxy/, listed in deploy/enforcement-proxy.lock) are owned by
ioc-project/enforcement-proxy: copy each listed file from its upstream path to deploy/enforcement-proxy/<path>,
replace the lines between the '$PBEGIN' and '$PEND' markers in .env.proxy.example with the upstream
$PTEMPLATE, set commit= in deploy/enforcement-proxy.lock, then run this check and scripts/bash/test-stack.sh
(see docs/migrations/021-enforcement-proxy-stack.md)
MSG
exit 1
