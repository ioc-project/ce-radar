#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# test-check-license-headers.sh — shows that check-license-headers.sh passes on files with the
# header in their first 4 lines and fails when the copyright notice or the SPDX line is missing.
# Usage: scripts/bash/test-check-license-headers.sh
#   Builds a throwaway git repository in a temporary folder (nothing in this repository is touched).
#   Prints one PASS/FAIL line per assertion; exits 1 if any assertion fails. Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CHECK="$ROOT/scripts/bash/check-license-headers.sh"
C='#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates'
S='#  SPDX-License-Identifier: Apache-2.0'

FAILED=0
TMP=""

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; FAILED=$((FAILED + 1)); }

cleanup() { [ -z "$TMP" ] || rm -rf "$TMP"; }
trap cleanup EXIT

new_repo() {
  TMP="$(mktemp -d "${TMPDIR:-/tmp}/check-headers.XXXXXX")"
  mkdir -p "$TMP/scripts/bash"
  cp "$CHECK" "$TMP/scripts/bash/check-license-headers.sh"
  (cd "$TMP" && git init -q)
}

# run_check: sets RC and OUT from the check run inside the temporary repo.
run_check() {
  (cd "$TMP" && git add -A)
  set +e
  OUT="$(cd "$TMP" && bash scripts/bash/check-license-headers.sh 2>&1)"
  RC=$?
  set -e
}

assert_rc() { # assert_rc <expected> <message>
  if [ "$RC" -eq "$1" ]; then pass "$2"; else fail "$2 (exit $RC, expected $1; output: $OUT)"; fi
}

assert_out_contains() { # assert_out_contains <text> <message>
  case "$OUT" in *"$1"*) pass "$2" ;; *) fail "$2 (output: $OUT)" ;; esac
}

# (a) files with both markers pass, for each file type, including a shebang file
new_repo
printf '%s\n%s\nx = 1\n' "$C" "$S" >"$TMP/a.py"
printf '#!/usr/bin/env bash\n%s\n%s\necho hi\n' "$C" "$S" >"$TMP/b.sh"
printf '%s\n%s\nkey: value\n' "$C" "$S" >"$TMP/c.yml"
printf -- '---\n%s\n%s\nkey: value\n' "$C" "$S" >"$TMP/d.yaml"
run_check
assert_rc 0 "files with the header pass"
cleanup

# (b) missing copyright fails and names the file
new_repo
printf '%s\nx = 1\n' "$S" >"$TMP/a.py"
run_check
assert_rc 1 "a missing copyright notice fails"
assert_out_contains "a.py: missing Copyright (c) notice" "the failure names the file and the notice"
cleanup

# (c) missing SPDX only fails
new_repo
printf '%s\nx = 1\n' "$C" >"$TMP/a.py"
run_check
assert_rc 1 "a missing SPDX line fails"
assert_out_contains "a.py: missing SPDX-License-Identifier" "the failure names the SPDX line"
cleanup

# (d) the window is 4 lines: line 4 passes, line 5 fails
new_repo
printf 'l1\nl2\n%s\n%s\n' "$C" "$S" >"$TMP/in.py"
run_check
assert_rc 0 "markers on lines 3-4 pass"
cleanup
new_repo
printf 'l1\nl2\nl3\nl4\n%s\n%s\n' "$C" "$S" >"$TMP/out.py"
run_check
assert_rc 1 "markers on lines 5-6 fail"
cleanup

# (e) empty files are ignored
new_repo
: >"$TMP/__init__.py"
run_check
assert_rc 0 "an empty file is ignored"
cleanup

# (f) .venv and __pycache__ paths are ignored
new_repo
mkdir -p "$TMP/.venv/lib" "$TMP/pkg/__pycache__"
printf 'x = 1\n' >"$TMP/.venv/lib/m.py"
printf 'x = 1\n' >"$TMP/pkg/__pycache__/m.py"
run_check
assert_rc 0 "files under .venv/ and __pycache__/ are ignored"
cleanup

# (g) other extensions are not checked
new_repo
printf 'plain\n' >"$TMP/notes.txt"
run_check
assert_rc 0 "other file types are not checked"
cleanup

# (h) files listed in deploy/cognition-fabric.lock are verbatim upstream copies: skipped; others still fail
new_repo
mkdir -p "$TMP/deploy/scripts"
printf 'echo vendored\n' >"$TMP/deploy/scripts/vendored.sh"
printf 'source=x\ncommit=y\ntemplate=.env.example\nfiles:\ndeploy/scripts/vendored.sh\n' >"$TMP/deploy/cognition-fabric.lock"
run_check
assert_rc 0 "a locked file without a header is skipped"
printf 'echo own\n' >"$TMP/deploy/scripts/own.sh"
run_check
assert_rc 1 "an unlocked file without a header still fails"
assert_out_contains "deploy/scripts/own.sh: missing Copyright (c) notice" "the failure names the unlocked file"
case "$OUT" in *vendored.sh*) fail "the locked file is not reported" ;; *) pass "the locked file is not reported" ;; esac
cleanup

# (i) feature 021: the enforcement proxy's vendored tree (prefix= of deploy/enforcement-proxy.lock) is skipped
new_repo
mkdir -p "$TMP/deploy/enforcement-proxy/scripts"
printf 'echo vendored\n' >"$TMP/deploy/enforcement-proxy/scripts/run.sh"
printf 'source=x\ncommit=y\ntemplate=t\nprefix=deploy/enforcement-proxy/\nfiles:\nscripts/run.sh\n' >"$TMP/deploy/enforcement-proxy.lock"
run_check
assert_rc 0 "a vendored proxy file without a header is skipped"
printf 'echo own\n' >"$TMP/deploy/own.sh"
run_check
assert_rc 1 "an unlisted file without a header still fails"
cleanup

echo
if [ "$FAILED" -eq 0 ]; then
  echo "all assertions passed"
else
  echo "failed assertions: $FAILED"
  exit 1
fi
