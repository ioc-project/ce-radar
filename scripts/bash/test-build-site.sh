#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# test-build-site.sh — shows that scripts/docs/build-site.sh merges the documentation site and the interactive
# demo into one folder (docs at the root, demo under demo/), drops the demo's CNAME and 404.html, and fails,
# naming the step, when the demo index is missing or when the built demo references an external script or
# stylesheet. The docs hold a placeholder page at demo/index.md (so relative links to the demo pass the strict
# build); the test shows the demo's build replaces it.
# Usage: scripts/bash/test-build-site.sh
#   Builds a throwaway repository layout with stub build commands in a temporary folder (nothing in this
#   repository is touched, no network). Prints one PASS/FAIL line per assertion; exits 1 if any fails.
#   Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BUILD="$ROOT/scripts/docs/build-site.sh"

FAILED=0
TMP=""

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; FAILED=$((FAILED + 1)); }

cleanup() { [ -z "$TMP" ] || rm -rf "$TMP"; }
trap cleanup EXIT
TMP="$(mktemp -d "${TMPDIR:-/tmp}/build-site.XXXXXX")"

# The fake repository: mkdocs.yml, one docs page, the demo folder.
FAKE="$TMP/repo"
mkdir -p "$FAKE/docs" "$FAKE/interactive-demo/frontend"
printf 'site_name: t\n' > "$FAKE/mkdocs.yml"
printf '# Home\n\nTry the [demo](demo/index.md).\n' > "$FAKE/docs/index.md"

# Stub commands. The docs stub writes an index and the placeholder the real docs build makes from
# docs/demo/index.md (with a second file, to show nothing of it is left); the demo stub writes a dist the way the real build does,
# plus the two files that must not be published. STUB_EXTERNAL=1 adds an external script reference.
# shellcheck disable=SC2016  # the stub commands expand when build-site.sh runs them
export BUILD_SITE_DOCS_CMD='mkdir -p "$1/demo" && echo docs > "$1/index.html" && echo placeholder > "$1/demo/index.html" && echo leftover > "$1/demo/placeholder-only.html"'
# shellcheck disable=SC2016
export BUILD_SITE_DEMO_CMD='mkdir -p dist/assets && if [ "${STUB_NO_INDEX:-0}" != 1 ]; then
  if [ "${STUB_EXTERNAL:-0}" = 1 ]; then echo "<script src=\"https://cdn.example.org/x.js\"></script>" > dist/index.html
  else echo "<script src=\"./assets/app.js\"></script>" > dist/index.html; fi
fi; echo x > dist/assets/app.js; echo example > dist/CNAME; echo redirect > dist/404.html'

# run_build <out>: sets RC and OUT from the build run on the fake repository.
run_build() {
  set +e
  OUT="$(BUILD_SITE_ROOT="$FAKE" bash "$BUILD" "$1" 2>&1)"
  RC=$?
  set -e
}

assert_rc() { # assert_rc <expected> <message>
  if [ "$RC" -eq "$1" ]; then pass "$2"; else fail "$2 (exit $RC, expected $1; output: $OUT)"; fi
}

assert_out_contains() { # assert_out_contains <text> <message>
  case "$OUT" in *"$1"*) pass "$2" ;; *) fail "$2 (output: $OUT)" ;; esac
}

assert_file() { if [ -f "$1" ]; then pass "$2"; else fail "$2 (missing $1)"; fi; }
assert_no_file() { if [ ! -e "$1" ]; then pass "$2"; else fail "$2 (found $1)"; fi; }

# (a) a good tree: docs at the root, demo under demo/, CNAME and 404.html dropped
run_build "$TMP/out-a"
assert_rc 0 "a good tree builds"
assert_file "$TMP/out-a/index.html" "docs index is at the site root"
assert_file "$TMP/out-a/demo/index.html" "demo index is under demo/"
assert_file "$TMP/out-a/demo/assets/app.js" "demo assets are copied"
assert_no_file "$TMP/out-a/demo/CNAME" "demo CNAME is not published"
assert_no_file "$TMP/out-a/demo/404.html" "demo 404.html is not published"
if grep -q "assets/app.js" "$TMP/out-a/demo/index.html"; then pass "the demo replaces the docs placeholder at demo/index.html"; else fail "the demo replaces the docs placeholder at demo/index.html"; fi
assert_no_file "$TMP/out-a/demo/placeholder-only.html" "nothing of the placeholder is left under demo/"

# (b) an earlier output is replaced, not merged into
mkdir -p "$TMP/out-b" && echo old > "$TMP/out-b/stale.html"
run_build "$TMP/out-b"
assert_rc 0 "an existing output folder is rebuilt"
assert_no_file "$TMP/out-b/stale.html" "stale files are removed"

# (c) the demo build produced no index
STUB_NO_INDEX=1 run_build "$TMP/out-c"
assert_rc 1 "a demo build without index.html fails"
assert_out_contains "demo/index.html" "the message names the missing demo index"

# (d) an external script in the built demo
STUB_EXTERNAL=1 run_build "$TMP/out-d"
assert_rc 1 "an external script reference in the demo fails"
assert_out_contains "cdn.example.org" "the message names the external reference"

# (e) missing output argument, and a refused dangerous one
set +e; OUT="$(BUILD_SITE_ROOT="$FAKE" bash "$BUILD" 2>&1)"; RC=$?; set -e
assert_rc 2 "a missing output folder argument is a usage error"
set +e; OUT="$(BUILD_SITE_ROOT="$FAKE" bash "$BUILD" / 2>&1)"; RC=$?; set -e
assert_rc 2 "the filesystem root is refused as an output folder"

if [ "$FAILED" -eq 0 ]; then echo "all assertions passed"; else echo "$FAILED assertion(s) failed"; exit 1; fi
