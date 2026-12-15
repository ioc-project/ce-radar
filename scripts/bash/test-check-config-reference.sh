#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# test-check-config-reference.sh — shows that check-config-reference.sh passes on a configuration page that
# lists exactly the settings the service reads, and fails, naming the setting, when one is missing or one
# the service does not read is listed, and when the page does not exist.
# Usage: scripts/bash/test-check-config-reference.sh
#   Builds throwaway pages in a temporary folder (nothing in this repository is touched).
#   Prints one PASS/FAIL line per assertion; exits 1 if any assertion fails. Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CHECK="$ROOT/scripts/bash/check-config-reference.sh"

FAILED=0
TMP=""

pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; FAILED=$((FAILED + 1)); }

cleanup() { [ -z "$TMP" ] || rm -rf "$TMP"; }
trap cleanup EXIT
TMP="$(mktemp -d "${TMPDIR:-/tmp}/check-config-ref.XXXXXX")"

command -v uv >/dev/null 2>&1 || { echo "error: uv is required" >&2; exit 1; }

# The page is built from the service's own settings, independently of the check under test.
BASE="$TMP/complete.md"
(cd "$ROOT/ioc-radar" && uv run --quiet python - <<'PY'
from ioc_radar.config import ENV_PREFIX, Settings

print("# Configuration\n\n## Service\n\n| Setting | Meaning | Default | Notes |\n|---|---|---|---|")
for name in Settings.model_fields:
    print(f"| `{ENV_PREFIX}{name.upper()}` | test | x | |")
from ioc_radar.store_config import APPLICATION_FIELDS, SERVER_FIELDS

for heading, fields in (
    ("Server entry (`default`)", SERVER_FIELDS),
    ("Application entries (key = MAS id)", APPLICATION_FIELDS),
):
    print(f"\n## {heading}\n\n| Stored tunable | Setting | Notes |\n|---|---|---|")
    for field in fields:
        print(f"| `{field}` | x | |")
print("\n## Retired settings\n\n| Setting | Meaning | Default | Notes |\n|---|---|---|---|")
print("| `IOCCE_RETIRED_EXAMPLE` | ignored | none | |")
PY
) > "$BASE"

FIRST="$(grep -m1 -o '`IOCCE_[A-Z0-9_]*`' "$BASE" | tr -d '`')"
[ -n "$FIRST" ] || { echo "error: no settings found to build the fixture" >&2; exit 1; }

# run_check: sets RC and OUT from the check run on the page given as argument.
run_check() {
  set +e
  OUT="$(bash "$CHECK" "$1" 2>&1)"
  RC=$?
  set -e
}

assert_rc() { # assert_rc <expected> <message>
  if [ "$RC" -eq "$1" ]; then pass "$2"; else fail "$2 (exit $RC, expected $1; output: $OUT)"; fi
}

assert_out_contains() { # assert_out_contains <text> <message>
  case "$OUT" in *"$1"*) pass "$2" ;; *) fail "$2 (output: $OUT)" ;; esac
}

# (a) a page that lists exactly the settings passes; a retired setting under its heading is not checked
run_check "$BASE"
assert_rc 0 "complete page passes"

# (b) a setting removed from the page is reported as missing, by name
grep -v "\`$FIRST\`" "$BASE" > "$TMP/missing.md"
run_check "$TMP/missing.md"
assert_rc 1 "page missing a setting fails"
assert_out_contains "$FIRST" "the missing setting is named"

# (c) a setting the service does not read is reported as unknown, by name
{ cat "$BASE"; } | sed 's/^## Retired settings$/| `IOCCE_INVENTED_SETTING` | x | x | |\n\n## Retired settings/' > "$TMP/extra.md"
run_check "$TMP/extra.md"
assert_rc 1 "page listing an unknown setting fails"
assert_out_contains "IOCCE_INVENTED_SETTING" "the unknown setting is named"

# (e) a stored tunable removed from the page, or one that is not stored, is named
grep -v '^| `max_ended_sessions`' "$BASE" > "$TMP/stored-missing.md"
run_check "$TMP/stored-missing.md"
assert_rc 1 "page missing a stored tunable fails"
assert_out_contains "max_ended_sessions" "the missing stored tunable is named"

sed 's/^## Retired settings$/## Server entry (`default`)\n\n| `invented_tunable` | x | |\n\n## Retired settings/' "$BASE" > "$TMP/stored-extra.md"
run_check "$TMP/stored-extra.md"
assert_rc 1 "page listing a tunable that is not stored fails"
assert_out_contains "invented_tunable" "the unknown stored tunable is named"

# (d) a page that does not exist is an error of its own
run_check "$TMP/does-not-exist.md"
assert_rc 2 "missing page exits 2"

if [ "$FAILED" -ne 0 ]; then
  echo "$FAILED assertion(s) failed"
  exit 1
fi
echo "All assertions passed."
