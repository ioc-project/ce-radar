#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# sync-template.sh — helper script for the /speckit.sync-template skill.
# Outputs JSON so the agent can parse state without running multiple shell commands.
#
# Usage: sync-template.sh [--check] [--force] [v1.2.0]
# Outputs:
#   {"current_version":"1.0.0","source":"cisco-eti/repo-template","overrides":[],"error":null}
#   or {"error":"<message>"}
set -euo pipefail

UPSTREAM_FILE=".specify/upstream.yml"

if [ ! -f "$UPSTREAM_FILE" ]; then
  echo '{"error":"Missing .specify/upstream.yml — run speckit.sync-template for setup instructions."}'
  exit 0
fi

# Parse upstream.yml with basic shell (no yq dependency assumed)
current_version=$(grep '^version:' "$UPSTREAM_FILE" | sed 's/version: *"\([^"]*\)".*/\1/')
source_repo=$(grep '^source:' "$UPSTREAM_FILE" | sed 's/source: *//')

# Collect overrides (lines under `overrides:` that start with `  - `)
overrides=$(awk '/^overrides:/{flag=1;next} flag && /^  - /{print $2} flag && !/^  -/{flag=0}' "$UPSTREAM_FILE" | tr '\n' ',' | sed 's/,$//')
overrides_json="[$(echo "$overrides" | sed 's/,/","/g' | sed 's/^/"/' | sed 's/$/"/' | sed 's/^""$//' )]"

echo "{\"current_version\":\"${current_version}\",\"source\":\"${source_repo}\",\"overrides\":${overrides_json},\"error\":null}"
