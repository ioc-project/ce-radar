#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-schema-drift.sh — fail when the vendored event schema differs from the one on the main
# branch of the SCOPE repository, which owns it.
# Usage: scripts/bash/check-schema-drift.sh
#   Exit 0: identical. Exit 1: drifted (prints a diff and how to update). Exit 2: the upstream
#   file could not be fetched (an error too: the check must not pass silently).
#   SCHEMA_UPSTREAM_URL overrides the source (the self-test uses a file:// URL);
#   SCHEMA_LOCAL overrides the vendored path. Bash 3.2 compatible.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCAL="${SCHEMA_LOCAL:-$ROOT/ioc-radar/schema/realtime-client-event.schema.json}"
URL="${SCHEMA_UPSTREAM_URL:-https://raw.githubusercontent.com/ioc-project/scope/main/integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json}"

[ -f "$LOCAL" ] || { echo "error: vendored schema $LOCAL not found" >&2; exit 2; }

TMP="$(mktemp "${TMPDIR:-/tmp}/schema-drift.XXXXXX")"
trap 'rm -f "$TMP"' EXIT

curl -fsS --retry 3 --retry-delay 2 --max-time 30 -o "$TMP" "$URL" 2>/dev/null || {
  echo "error: could not fetch the upstream schema from $URL" >&2
  exit 2
}
[ -s "$TMP" ] || { echo "error: the upstream schema at $URL is empty" >&2; exit 2; }

if cmp -s "$LOCAL" "$TMP"; then
  exit 0
fi

echo "error: ioc-radar/schema/realtime-client-event.schema.json differs from the main branch of ioc-project/scope:" >&2
diff -u "$LOCAL" "$TMP" >&2 || true
cat >&2 <<MSG

The schema is owned by the SCOPE repository. To update the copy:
  curl -fsSL "$URL" -o ioc-radar/schema/realtime-client-event.schema.json
then update the source commit in ioc-radar/schema/README.md and run the callback tests
(cd ioc-radar && uv run pytest tests/unit/test_events.py tests/contract).
MSG
exit 1
