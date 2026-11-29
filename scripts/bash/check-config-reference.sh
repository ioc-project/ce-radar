#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-config-reference.sh — fail if docs/configuration/index.md and the settings the service reads differ.
# Usage: scripts/bash/check-config-reference.sh [PAGE]
#   Runs scripts/docs/check-config-reference.py in the ioc-radar environment (uv; offline once `uv sync`
#   has been run in ioc-radar/). Exit 0 equal, 1 differences, 2 page unreadable. Bash 3.2 compatible.
set -euo pipefail

cd "$(dirname "$0")/../.."

command -v uv >/dev/null 2>&1 || {
  echo "error: uv is required to check the configuration reference; install it from https://docs.astral.sh/uv/" >&2
  exit 1
}

# The page path is resolved against the caller's directory by Python after the cd above, so make it absolute.
args=()
if [ "$#" -gt 0 ]; then
  case "$1" in
    /*) args=("$1") ;;
    *) args=("$OLDPWD/$1") ;;
  esac
fi

exec uv run --quiet --project ioc-radar python scripts/docs/check-config-reference.py ${args[@]+"${args[@]}"}
