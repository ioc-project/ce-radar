#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# setup-plan.sh — Detect current feature context and set up the plan template.
# Usage: setup-plan.sh --json
set -euo pipefail
source "$(dirname "$0")/_common.sh"

ensure_git_repo

JSON_OUTPUT=false

while [ $# -gt 0 ]; do
  case "$1" in
    --json) JSON_OUTPUT=true; shift ;;
    -*) json_error "Unknown flag: $1"; exit 0 ;;
    *) shift ;;
  esac
done

branch=$(get_branch_name)

if [ "$branch" = "main" ] || [ "$branch" = "master" ] || [ "$branch" = "HEAD" ]; then
  json_error "Not on a feature branch. Current branch: $branch"
  exit 0
fi

spec_dir=$(get_spec_dir) || {
  json_error "No spec directory found for branch: $branch. Create one with /speckit.specify first."
  exit 0
}

spec_file="$spec_dir/spec.md"
plan_file="$spec_dir/plan.md"
template="$REPO_ROOT/.specify/templates/plan-template.md"

if [ ! -f "$spec_file" ]; then
  json_error "spec.md not found in $spec_dir. Run /speckit.specify first."
  exit 0
fi

if [ -f "$plan_file" ] && [ -s "$plan_file" ]; then
  :
elif [ -f "$template" ]; then
  cp "$template" "$plan_file"
else
  touch "$plan_file"
fi

json_obj \
  "FEATURE_SPEC" "$spec_file" \
  "IMPL_PLAN" "$plan_file" \
  "SPECS_DIR" "$spec_dir" \
  "BRANCH" "$branch"
