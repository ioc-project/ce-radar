#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Self-test for check-compose-drift.sh: offline, the "upstream" is a file:// URL on a temporary folder.
# Usage: scripts/bash/test-check-compose-drift.sh
#   Prints one PASS/FAIL line per assertion; exits 1 if any assertion fails. Bash 3.2 compatible.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK="$HERE/check-compose-drift.sh"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/compose-drift-test.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
FAILED=0
BEGIN='# BEGIN cognition-fabric .env.example'
END='# END cognition-fabric .env.example'
PBEGIN='# BEGIN enforcement-proxy integration.env.sample'
PEND='# END enforcement-proxy integration.env.sample'

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; FAILED=$((FAILED + 1)); }
assert_rc() { if [ "$RC" -eq "$1" ]; then pass "$2"; else fail "$2 (rc=$RC, want $1; output: $OUT)"; fi; }
assert_out() { case "$OUT" in *"$1"*) pass "$2" ;; *) fail "$2 (missing: $1; output: $OUT)" ;; esac; }

# A fresh upstream and a matching local copy: two locked files, the template, the lock file.
fixture() {
  rm -rf "$TMP/up" "$TMP/local"
  mkdir -p "$TMP/up/deploy/scripts" "$TMP/local/deploy/scripts"
  printf 'services: {}\n' >"$TMP/up/deploy/docker-compose.yml"
  printf '#!/bin/sh\necho hi\n' >"$TMP/up/deploy/scripts/init.sh"
  printf 'A=1\n# a comment\nB=2\n' >"$TMP/up/.env.example"
  cp "$TMP/up/deploy/docker-compose.yml" "$TMP/local/deploy/docker-compose.yml"
  cp "$TMP/up/deploy/scripts/init.sh" "$TMP/local/deploy/scripts/init.sh"
  {
    printf 'IOCCE_PORT=9100\n\n%s\n' "$BEGIN"
    cat "$TMP/up/.env.example"
    printf '%s\n' "$END"
  } >"$TMP/local/.env.example"
  printf 'source=https://github.com/ioc-project/cognition-fabric\ncommit=abc\ntemplate=.env.example\nfiles:\ndeploy/docker-compose.yml\ndeploy/scripts/init.sh\n' \
    >"$TMP/local/deploy/cognition-fabric.lock"
  # The enforcement proxy: upstream layout under a prefix, its own lock file and settings block.
  mkdir -p "$TMP/pup/scripts/runtime" "$TMP/local/deploy/enforcement-proxy/scripts/runtime"
  printf '#!/bin/sh\necho up\n' >"$TMP/pup/scripts/runtime/run.sh"
  printf 'P=1\nQ=2\n' >"$TMP/pup/sample.env"
  cp "$TMP/pup/scripts/runtime/run.sh" "$TMP/local/deploy/enforcement-proxy/scripts/runtime/run.sh"
  { printf 'IOCCE_ENFORCEMENT_PROXY=false\n%s\n' "$PBEGIN"; cat "$TMP/pup/sample.env"; printf '%s\nQ=7\n' "$PEND"; } >"$TMP/local/.env.proxy.example"
  printf 'source=https://github.com/ioc-project/enforcement-proxy\ncommit=def\ntemplate=sample.env\nprefix=deploy/enforcement-proxy/\nsettings=.env.proxy.example\nfiles:\nscripts/runtime/run.sh\n' \
    >"$TMP/local/deploy/enforcement-proxy.lock"
}

run() {
  OUT="$(COMPOSE_ROOT="$TMP/local" COMPOSE_UPSTREAM_BASE="file://$TMP/up" COMPOSE_UPSTREAM_BASE_PROXY="file://$TMP/pup" "$CHECK" 2>&1)"
  RC=$?
}

fixture
run
assert_rc 0 "an identical copy passes"

fixture
printf 'services: {a: 1}\n' >"$TMP/local/deploy/docker-compose.yml"
run
assert_rc 1 "an edited vendored file fails"
assert_out "deploy/docker-compose.yml" "the failure names the file"
assert_out "-services: {a: 1}" "the diff shows the local line"
assert_out "+services: {}" "the diff shows the upstream line"
assert_out "cognition-fabric.lock" "the message says how to update"

fixture
printf 'A=1\n# a comment\nB=3\n' >"$TMP/up/.env.example"
run
assert_rc 1 "a changed upstream template fails"
assert_out ".env.example" "the failure names the template"

fixture
sed 's/^B=2$/B=9/' "$TMP/local/.env.example" >"$TMP/local/e" && mv "$TMP/local/e" "$TMP/local/.env.example"
run
assert_rc 1 "an edited template block fails"

fixture
sed 's/^IOCCE_PORT=9100$/IOCCE_PORT=9200/' "$TMP/local/.env.example" >"$TMP/local/e" && mv "$TMP/local/e" "$TMP/local/.env.example"
run
assert_rc 0 "the repo-local keys outside the block are not compared"

fixture
printf 'C=3\n' >>"$TMP/local/.env.example"
run
assert_rc 0 "text after the END line is not compared"

fixture
{ cat "$TMP/local/.env.example"; printf 'A=5\n'; } >"$TMP/dupfile" && mv "$TMP/dupfile" "$TMP/local/.env.example"
run
assert_rc 1 "a key defined twice in the template fails"
assert_out "defined more than once" "the duplicate key is named as such"
assert_out "A" "the duplicate key is named"

fixture
rm "$TMP/local/deploy/scripts/init.sh"
run
assert_rc 2 "a missing vendored file is an error"
assert_out "deploy/scripts/init.sh" "the missing file is named"

fixture
rm "$TMP/up/deploy/scripts/init.sh"
run
assert_rc 2 "an upstream file that cannot be fetched is an error, not a pass"
assert_out "could not fetch" "the fetch error is named"

fixture
: >"$TMP/up/deploy/docker-compose.yml"
run
assert_rc 2 "an empty upstream file is an error"

fixture
printf 'source=x\n' >"$TMP/local/deploy/cognition-fabric.lock"
run
assert_rc 2 "a lock file without a file list is an error"

fixture
rm "$TMP/local/deploy/cognition-fabric.lock"
run
assert_rc 2 "a missing lock file is an error"

fixture
grep -v "^$END\$" "$TMP/local/.env.example" >"$TMP/local/e" && mv "$TMP/local/e" "$TMP/local/.env.example"
run
assert_rc 2 "a template without the END marker is an error"

# The real lock file in this repository lists files that exist.
missing=""
while IFS= read -r f; do
  [ -z "$f" ] || [ -f "$HERE/../../$f" ] || missing="$missing $f"
done <<EOF_LOCK
$(awk 'f && NF {print} /^files:/ {f=1}' "$HERE/../../deploy/cognition-fabric.lock")
EOF_LOCK
if [ -z "$missing" ]; then pass "every file in the real lock file exists"; else fail "files in the lock file are missing:$missing"; fi

# --- enforcement proxy files (feature 021) ---

fixture
printf '#!/bin/sh\necho changed\n' >"$TMP/local/deploy/enforcement-proxy/scripts/runtime/run.sh"
run
assert_rc 1 "an edited vendored proxy file fails"
assert_out "deploy/enforcement-proxy/scripts/runtime/run.sh" "the failure names the proxy file with its local path"
assert_out "enforcement-proxy.lock" "the message says how to update the proxy copy"

fixture
printf '#!/bin/sh\necho newer\n' >"$TMP/pup/scripts/runtime/run.sh"
run
assert_rc 1 "a changed upstream proxy file fails"

fixture
rm "$TMP/local/deploy/enforcement-proxy/scripts/runtime/run.sh"
run
assert_rc 2 "a missing vendored proxy file is an error"
assert_out "deploy/enforcement-proxy/scripts/runtime/run.sh" "the missing proxy file is named"

fixture
rm "$TMP/pup/scripts/runtime/run.sh"
run
assert_rc 2 "a proxy file that cannot be fetched is an error, not a pass"

fixture
rm "$TMP/local/deploy/enforcement-proxy.lock"
run
assert_rc 2 "a missing proxy lock file is an error"

fixture
sed 's/^P=1$/P=9/' "$TMP/local/.env.proxy.example" >"$TMP/local/e" && mv "$TMP/local/e" "$TMP/local/.env.proxy.example"
run
assert_rc 1 "an edited proxy settings block fails"
assert_out ".env.proxy.example" "the failure names the proxy settings file"

fixture
grep -v "^$PEND\$" "$TMP/local/.env.proxy.example" >"$TMP/local/e" && mv "$TMP/local/e" "$TMP/local/.env.proxy.example"
run
assert_rc 2 "a proxy settings block without the END marker is an error"

fixture
rm "$TMP/local/.env.proxy.example"
run
assert_rc 2 "a missing proxy settings template is an error"

fixture
printf 'source=x\nprefix=deploy/enforcement-proxy/\n' >"$TMP/local/deploy/enforcement-proxy.lock"
run
assert_rc 2 "a proxy lock file without a file list is an error"

# The real proxy lock file lists files that exist under its prefix.
missing=""
prefix="$(sed -n 's/^prefix=//p' "$HERE/../../deploy/enforcement-proxy.lock" | head -n 1)"
while IFS= read -r f; do
  [ -z "$f" ] || [ -f "$HERE/../../$prefix$f" ] || missing="$missing $f"
done <<EOF_LOCK
$(awk 'f && NF {print} /^files:/ {f=1}' "$HERE/../../deploy/enforcement-proxy.lock")
EOF_LOCK
if [ -z "$missing" ]; then pass "every file in the real proxy lock file exists"; else fail "files in the proxy lock file are missing:$missing"; fi

echo
if [ "$FAILED" -eq 0 ]; then echo "all assertions passed"; else echo "failed assertions: $FAILED"; exit 1; fi
