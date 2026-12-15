#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# create-new-feature.sh — Create a date-prefixed feature branch and spec directory.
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

# --- Spec prefix: today'"'"'s date (no counter, so parallel branches never collide) ---
spec_number=$(date +%Y-%m-%d)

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
