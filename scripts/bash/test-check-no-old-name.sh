#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# test-check-no-old-name.sh — shows that check-no-old-name.sh passes on a clean tree and fails when a
# reference to the previous project name, to the removed techniques repository or to a retired OXP
# name comes back, and that the allowlist and the exclusions work.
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
OXP="ox""p"
OXP_UP="OX""P"
OXP_MIX="Ox""p"
OLD_SUB="ioc-scaling-""$OXP"
OLD_CLIENT="$OXP""-client"
REGISTRY="outshift""-pypi"
CREDS="ARTIFACTORY""_USERNAME"
UV_CREDS="UV_INDEX_OUTSHIFT""_PYPI_USERNAME"
REG_HOST="artifactory.devhub""-cloud.cisco.com"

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
  mkdir -p "$TMP/scripts/bash" "$TMP/specs" "$TMP/docs/migrations" "$TMP/cognition-fabric" "$TMP/src" "$TMP/deploy"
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

# (f) no path is excluded as a submodule any more (feature 016): only locked vendored files are skipped
new_repo
printf '%s\n' "$TECHNIQUES" >"$TMP/cognition-fabric/file.md"
run_check
assert_rc 1 "a mention under the former submodule path is checked like any other file"
cleanup

# (g) a folder next to docs/migrations is not exempt
new_repo
mkdir -p "$TMP/docs/other"
printf '%s\n' "$TECHNIQUES" >"$TMP/docs/other/note.md"
run_check
assert_rc 1 "a mention elsewhere under docs/ fails"
cleanup

# (h) the retired OXP names fail in any case (feature 015)
new_repo
printf 'lower %s\n' "$OXP" >"$TMP/src/module.py"
run_check
assert_rc 1 "oxp in lower case fails"
assert_out_contains "src/module.py:1" "the failure names the file and line"
cleanup

new_repo
printf 'UPPER %s\n' "$OXP_UP" >"$TMP/src/module.py"
run_check
assert_rc 1 "OXP in upper case fails"
cleanup

new_repo
printf 'Mixed %s\n' "$OXP_MIX" >"$TMP/src/module.py"
run_check
assert_rc 1 "Oxp in mixed case fails"
cleanup

# (i) the retired package, registry and submodule names fail
for name in "$OLD_CLIENT" "$REGISTRY" "$CREDS" "$UV_CREDS" "$REG_HOST" "$OLD_SUB"; do
  new_repo
  printf 'x = %s\n' "$name" >"$TMP/src/module.py"
  run_check
  assert_rc 1 "$name fails"
  cleanup
done

# (j) the allowlist lets a platform image path pass, only in its listed file and only when
# nothing else on the line is a retired name
new_repo
mkdir -p "$TMP/scripts/bash"
printf 'image: ghcr.io/cisco-eti/%s/container-images/%s-worker-norm\n' "$OXP" "$OXP" >"$TMP/scripts/bash/test-stack.sh"
run_check
assert_rc 0 "the platform image path passes in its listed file"
cleanup

new_repo
printf 'image: ghcr.io/cisco-eti/%s/container-images/%s-worker-norm\n' "$OXP" "$OXP" >"$TMP/src/module.py"
run_check
assert_rc 1 "the platform image path fails in a file that is not listed"
assert_out_contains "src/module.py:1" "the failure names the unlisted file"
cleanup

new_repo
mkdir -p "$TMP/scripts/bash"
printf 'image: cisco-eti/%s/ and %s_up\n' "$OXP" "$OXP" >"$TMP/scripts/bash/test-stack.sh"
run_check
assert_rc 1 "a listed file with another retired name on the same line fails"
cleanup

# (j2) a spec folder name linked from the README is history and passes; the same name in code fails
new_repo
printf 'see specs/001-%s-health-monitor/spec.md\n' "$OXP" >"$TMP/README.md"
run_check
assert_rc 0 "a spec folder name linked from the README passes"
cleanup

new_repo
printf 'see specs/001-%s-health-monitor/spec.md\n' "$OXP" >"$TMP/src/module.py"
run_check
assert_rc 1 "a spec folder name in code fails"
cleanup

# (k) the submodule and history stay excluded for the new names
new_repo
printf '%s\n' "$OXP" >"$TMP/specs/old.md"
printf '%s\n' "$OLD_SUB" >"$TMP/docs/migrations/note.md"
run_check
assert_rc 0 "specs/ and docs/migrations/ are excluded for the new names"
cleanup

# (l) files listed in deploy/cognition-fabric.lock are verbatim upstream copies and are skipped; others fail
new_repo
printf 'source=x\ncommit=y\ntemplate=.env.example\nfiles:\ndeploy/docker-compose.yml\n' >"$TMP/deploy/cognition-fabric.lock"
printf 'service: %s-api\n' "$OXP" >"$TMP/deploy/docker-compose.yml"
run_check
assert_rc 0 "a retired name in a locked vendored file passes"
printf 'service: %s-api\n' "$OXP" >"$TMP/deploy/own.yml"
run_check
assert_rc 1 "the same name in an unlocked file fails"
cleanup

# (i) feature 021: the enforcement proxy's vendored tree (prefix= of deploy/enforcement-proxy.lock) is skipped
new_repo
mkdir -p "$TMP/deploy/enforcement-proxy"
printf 'service: %s-api\n' "$OXP" >"$TMP/deploy/enforcement-proxy/compose.yaml"
printf 'source=x\ncommit=y\ntemplate=t\nprefix=deploy/enforcement-proxy/\nfiles:\ncompose.yaml\n' >"$TMP/deploy/enforcement-proxy.lock"
run_check
assert_rc 0 "a retired name in a vendored proxy file passes"
printf 'service: %s-api\n' "$OXP" >"$TMP/deploy/own.yml"
run_check
assert_rc 1 "the same name in an unlisted file fails"
cleanup

echo
if [ "$FAILED" -eq 0 ]; then
  echo "all assertions passed"
else
  echo "failed assertions: $FAILED"
  exit 1
fi
