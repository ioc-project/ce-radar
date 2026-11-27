#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Self-test for check-schema-drift.sh: offline, the "upstream" is a file:// URL.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK="$HERE/check-schema-drift.sh"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/drift-test.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
FAILED=0

run() { OUT="$(SCHEMA_LOCAL="$TMP/local.json" SCHEMA_UPSTREAM_URL="$1" "$CHECK" 2>&1)"; RC=$?; }
assert_rc() {
  if [ "$RC" -eq "$1" ]; then echo "PASS: $2"; else echo "FAIL: $2 (rc=$RC, want $1)"; FAILED=$((FAILED + 1)); fi
}
assert_out() {
  case "$OUT" in *"$1"*) echo "PASS: $2" ;; *) echo "FAIL: $2 (missing: $1)"; FAILED=$((FAILED + 1)) ;; esac
}

printf '{"a": 1}\n' >"$TMP/local.json"
printf '{"a": 1}\n' >"$TMP/same.json"
printf '{"a": 2}\n' >"$TMP/other.json"
: >"$TMP/empty.json"

run "file://$TMP/same.json"
assert_rc 0 "an identical schema passes"

run "file://$TMP/other.json"
assert_rc 1 "a differing schema fails"
assert_out '-{"a": 1}' "the diff shows the local line"
assert_out '+{"a": 2}' "the diff shows the upstream line"
assert_out "ioc-radar/schema/README.md" "the message says how to update"

run "file://$TMP/missing.json"
assert_rc 2 "an unreachable upstream is an error, not a pass"
assert_out "could not fetch" "the fetch error is named"

run "file://$TMP/empty.json"
assert_rc 2 "an empty upstream file is an error"

rm -f "$TMP/local.json"
run "file://$TMP/same.json"
assert_rc 2 "a missing vendored file is an error"

# the vendored file in the repository is byte-for-byte what the check compares
[ -s "$HERE/../../ioc-radar/schema/realtime-client-event.schema.json" ] && echo "PASS: the vendored schema exists" ||
  { echo "FAIL: the vendored schema is missing"; FAILED=$((FAILED + 1)); }

echo
if [ "$FAILED" -eq 0 ]; then echo "all assertions passed"; else echo "failed assertions: $FAILED"; exit 1; fi
