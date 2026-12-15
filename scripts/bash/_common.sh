#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# _common.sh — Shared helper functions for spec-kit bootstrap scripts.
# Source this file at the top of each script: source "$(dirname "$0")/_common.sh"
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

ensure_git_repo() {
  if ! git -C "$REPO_ROOT" rev-parse --git-dir >/dev/null 2>&1; then
    json_error "Not a git repository"
    exit 0
  fi
}

get_branch_name() {
  git -C "$REPO_ROOT" rev-parse --abbrev-ref HEAD
}

# Find the spec directory matching the current branch.
# Extracts the <prefix>-name suffix from the branch (prefix = YYYY-MM-DD for new
# specs, NNN for older ones), then looks for specs/<prefix>-name/.
# Falls back to the sole specs/ child if only one exists.
get_spec_dir() {
  local branch suffix

  branch=$(get_branch_name)
  suffix=$(echo "$branch" | sed 's|.*/||')

  # Direct match: branch suffix is a spec dir name (e.g., feat/2026-12-15-auth -> specs/2026-12-15-auth)
  if [ -d "$REPO_ROOT/specs/$suffix" ]; then
    echo "$REPO_ROOT/specs/$suffix"
    return 0
  fi

  # Fallback: if only one spec dir exists, use it
  local count
  count=$(find "$REPO_ROOT/specs" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | wc -l | tr -d ' ')
  if [ "$count" = "1" ]; then
    find "$REPO_ROOT/specs" -maxdepth 1 -mindepth 1 -type d 2>/dev/null | head -1
    return 0
  fi

  return 1
}

# Escape a string for safe inclusion in a JSON value.
json_escape() {
  local s="$1"
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  s="$(printf '%s' "$s" | tr '\n' ' ' | tr '\t' ' ')"
  printf '%s' "$s"
}

json_error() {
  printf '{"error":"%s"}\n' "$(json_escape "$1")"
}

# Build a JSON object from key=value pairs.
# Usage: json_obj "key1" "val1" "key2" "val2"
json_obj() {
  local out="{"
  local first=true
  while [ $# -ge 2 ]; do
    if [ "$first" = true ]; then
      first=false
    else
      out="$out,"
    fi
    out="$out\"$1\":\"$(json_escape "$2")\""
    shift 2
  done
  out="$out}"
  printf '%s\n' "$out"
}
