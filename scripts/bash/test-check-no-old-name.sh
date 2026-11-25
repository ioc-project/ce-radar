#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# test-check-no-old-name.sh — shows that check-no-old-name.sh passes on a clean tree and fails when a
# reference to the previous project name or to the removed techniques repository comes back.
# Usage: scripts/bash/test-check-no-old-name.sh
#   Builds a throwaway git repository in a temporary folder (nothing in this repository is touched),
#   copies the check script into it and runs the check against planted files.
#   Prints one PASS/FAIL line per assertion; exits 1 if any assertion fails. Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CHECK="$ROOT/scripts/bash/check-no-old-name.sh"
# Spelled in parts so this file never contains the strings the check looks for.
TECHNIQUES="ioc-governance-security-detections-""techniques"
OLD_NAME="ioc-ce-security-""detections"

FAILED=0
TMP=""

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; FAILED=$((FAILED + 1)); }

cleanup() { [ -z "$TMP" ] || rm -rf "$TMP"; }
trap cleanup EXIT

# A repo with the check script and a few clean files; every file is added to the index because the
# check only looks at tracked files.
new_repo() {
  TMP="$(mktemp -d "${TMPDIR:-/tmp}/check-names.XXXXXX")"
  mkdir -p "$TMP/scripts/bash" "$TMP/specs" "$TMP/docs/migrations" "$TMP/cognition-fabric" "$TMP/src"
  cp "$CHECK" "$TMP/scripts/bash/check-no-old-name.sh"
  printf '# readme\n' >"$TMP/README.md"
  printf 'clean\n' >"$TMP/src/module.py"
  (cd "$TMP" && git init -q && git add -A)
}

# run_check: sets RC and OUT from the check run inside the temporary repo.
run_check() {
  (cd "$TMP" && git add -A)
  set +e
  OUT="$(cd "$TMP" && bash scripts/bash/check-no-old-name.sh 2>&1)"
  RC=$?
  set -e
}

assert_rc() { # assert_rc <expected> <message>
  if [ "$RC" -eq "$1" ]; then pass "$2"; else fail "$2 (exit $RC, expected $1; output: $OUT)"; fi
}

assert_out_contains() { # assert_out_contains <text> <message>
  case "$OUT" in *"$1"*) pass "$2" ;; *) fail "$2 (output: $OUT)" ;; esac
}

assert_out_empty() { # assert_out_empty <message>
  if [ -z "$OUT" ]; then pass "$1"; else fail "$1 (output: $OUT)"; fi
}

# (a) the check script is clean on a tree without references
new_repo
run_check
assert_rc 0 "a clean tree passes"
assert_out_empty "a clean tree prints nothing"
cleanup

# (b) the removed repository's name in a tracked file fails and is reported as file:line
new_repo
printf 'see %s for details\n' "$TECHNIQUES" >>"$TMP/README.md"
run_check
assert_rc 1 "a reference to the techniques repository fails"
assert_out_contains "README.md:2" "the failure names file and line"
cleanup

# (c) the previous project name still fails
new_repo
printf 'name = %s\n' "$OLD_NAME" >"$TMP/src/module.py"
run_check
assert_rc 1 "the previous project name fails"
assert_out_contains "src/module.py:1" "the failure names the file"
cleanup

# (d) history under specs/ is ignored
new_repo
printf '%s\n' "$TECHNIQUES" >"$TMP/specs/old.md"
run_check
assert_rc 0 "a mention under specs/ is ignored"
cleanup

# (e) the migration note may name the removed submodule
new_repo
printf 'git submodule deinit -f %s\n' "$TECHNIQUES" >"$TMP/docs/migrations/note.md"
run_check
assert_rc 0 "a mention under docs/migrations/ is ignored"
cleanup

# (f) the other submodules are not checked
new_repo
printf '%s\n' "$TECHNIQUES" >"$TMP/cognition-fabric/file.md"
run_check
assert_rc 0 "a mention inside another submodule is ignored"
cleanup

# (g) a folder next to docs/migrations is not exempt
new_repo
mkdir -p "$TMP/docs/other"
printf '%s\n' "$TECHNIQUES" >"$TMP/docs/other/note.md"
run_check
assert_rc 1 "a mention elsewhere under docs/ fails"
cleanup

echo
if [ "$FAILED" -eq 0 ]; then
  echo "all assertions passed"
else
  echo "failed assertions: $FAILED"
  exit 1
fi
