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
# Extracts the NNN-name suffix from the branch, then looks for specs/NNN-name/.
# Falls back to the sole specs/ child if only one exists.
get_spec_dir() {
  local branch suffix spec_dir

  branch=$(get_branch_name)
  suffix=$(echo "$branch" | sed 's|.*/||')

  # Direct match: branch suffix is a spec dir name (e.g., feat/001-auth -> specs/001-auth)
  if [ -d "$REPO_ROOT/specs/$suffix" ]; then
    echo "$REPO_ROOT/specs/$suffix"
    return 0
  fi

  # Try matching just the NNN- prefix from the suffix
  local num_prefix
  num_prefix=$(echo "$suffix" | grep -oE '^[0-9]{3}-' 2>/dev/null || true)
  if [ -n "$num_prefix" ]; then
    spec_dir=$(find "$REPO_ROOT/specs" -maxdepth 1 -type d -name "${num_prefix}*" 2>/dev/null | head -1)
    if [ -n "$spec_dir" ]; then
      echo "$spec_dir"
      return 0
    fi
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
