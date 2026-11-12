#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# create-new-feature.sh — Create a numbered feature branch and spec directory.
# Usage: create-new-feature.sh --json --short-name "user-auth" "Add user authentication"
set -euo pipefail
source "$(dirname "$0")/_common.sh"

ensure_git_repo

JSON_OUTPUT=false
SHORT_NAME=""
DESCRIPTION=""

while [ $# -gt 0 ]; do
  case "$1" in
    --json) JSON_OUTPUT=true; shift ;;
    --short-name) SHORT_NAME="$2"; shift 2 ;;
    --short-name=*) SHORT_NAME="${1#*=}"; shift ;;
    -*) json_error "Unknown flag: $1"; exit 0 ;;
    *)
      if [ -z "$DESCRIPTION" ]; then
        DESCRIPTION="$1"
      else
        DESCRIPTION="$DESCRIPTION $1"
      fi
      shift
      ;;
  esac
done

if [ -z "$SHORT_NAME" ]; then
  json_error "Missing required flag: --short-name"
  exit 0
fi

if [ -z "$DESCRIPTION" ]; then
  json_error "Missing required argument: feature description"
  exit 0
fi

# --- Spec number auto-detection ---
# Scan local specs/ directories for NNN- prefix
local_max=$( (ls -d "$REPO_ROOT"/specs/[0-9][0-9][0-9]-* 2>/dev/null || true) \
  | sed 's|.*/||;s/-.*//;s/^0*//' \
  | sort -n | tail -1 || true)
local_max="${local_max:-0}"

# Scan remote branch names for NNN- patterns
remote_max=$( (git -C "$REPO_ROOT" branch -r 2>/dev/null || true) \
  | { grep -oE '[0-9]{3}-[a-z]' || true; } \
  | sed 's/-.*//' \
  | sed 's/^0*//' \
  | sort -n | tail -1)
remote_max="${remote_max:-0}"

# Pick the higher of the two and add 1
if [ "$local_max" -ge "$remote_max" ] 2>/dev/null; then
  max_num="$local_max"
else
  max_num="$remote_max"
fi
next_num=$((max_num + 1))
spec_number=$(printf "%03d" "$next_num")

# --- Create branch, directory, spec file ---
branch_name="feat/${spec_number}-${SHORT_NAME}"
spec_dir_name="${spec_number}-${SHORT_NAME}"
spec_dir="$REPO_ROOT/specs/$spec_dir_name"
spec_file="$spec_dir/spec.md"
template="$REPO_ROOT/.specify/templates/spec-template.md"

git -C "$REPO_ROOT" checkout -b "$branch_name" 2>/dev/null || {
  json_error "Failed to create branch: $branch_name (may already exist)"
  exit 0
}

mkdir -p "$spec_dir/checklists"

if [ -f "$template" ]; then
  cp "$template" "$spec_file"
else
  touch "$spec_file"
fi

json_obj \
  "BRANCH_NAME" "$branch_name" \
  "SPEC_FILE" "$spec_file" \
  "FEATURE_DIR" "$spec_dir"
