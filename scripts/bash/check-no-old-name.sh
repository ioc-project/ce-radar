#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-no-old-name.sh — fail if a tracked file still uses the project's previous name.
# Usage: scripts/bash/check-no-old-name.sh
#   Prints file:line of every match and exits 1; prints nothing and exits 0 when clean.
#   Excludes specs/ (history), the submodules and this script (it has to contain the patterns).
set -euo pipefail

cd "$(dirname "$0")/../.."

pattern='ioc_ce_security_detections|ioc-ce-security-detections|ioc\.ce\.security-detections'

matches=$(git grep -n -I -E "$pattern" -- . \
  ':!specs' \
  ':!cognition-fabric' \
  ':!ioc-scaling-oxp' \
  ':!ioc-governance-security-detections-techniques' \
  ':!scripts/bash/check-no-old-name.sh' | cut -d: -f1,2 || true)

if [ -n "$matches" ]; then
  printf '%s\n' "$matches"
  exit 1
fi
