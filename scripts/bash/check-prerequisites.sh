#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-prerequisites.sh — Verify required spec files and list available docs.
# Usage: check-prerequisites.sh --json [--require-tasks] [--include-tasks] [--paths-only]
set -euo pipefail
source "$(dirname "$0")/_common.sh"

ensure_git_repo

JSON_OUTPUT=false
REQUIRE_TASKS=false
INCLUDE_TASKS=false
PATHS_ONLY=false

while [ $# -gt 0 ]; do
  case "$1" in
    --json) JSON_OUTPUT=true; shift ;;
    --require-tasks) REQUIRE_TASKS=true; shift ;;
    --include-tasks) INCLUDE_TASKS=true; shift ;;
    --paths-only) PATHS_ONLY=true; shift ;;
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
  json_error "No spec directory found for branch: $branch"
  exit 0
}

# Check required files
if [ ! -f "$spec_dir/spec.md" ]; then
  json_error "Required file missing: spec.md not found in $spec_dir"
  exit 0
fi

# --paths-only: output minimal JSON with just file paths, then exit
if [ "$PATHS_ONLY" = true ]; then
  paths_json="$(printf '{"FEATURE_DIR":"%s","FEATURE_SPEC":"%s"' \
    "$(json_escape "$spec_dir")" \
    "$(json_escape "$spec_dir/spec.md")")"

  if [ -f "$spec_dir/plan.md" ]; then
    paths_json="$paths_json$(printf ',"IMPL_PLAN":"%s"' \
      "$(json_escape "$spec_dir/plan.md")")"
  fi

  if [ -f "$spec_dir/tasks.md" ]; then
    paths_json="$paths_json$(printf ',"TASKS":"%s"' \
      "$(json_escape "$spec_dir/tasks.md")")"
  fi

  paths_json="$paths_json"',"error":null}'
  printf '%s\n' "$paths_json"
  exit 0
fi

if [ ! -f "$spec_dir/plan.md" ]; then
  json_error "Required file missing: plan.md not found in $spec_dir"
  exit 0
fi

if [ "$REQUIRE_TASKS" = true ] && [ ! -f "$spec_dir/tasks.md" ]; then
  json_error "tasks.md is required but not found in $spec_dir"
  exit 0
fi

# Scan for available docs
available=""
for doc in spec.md plan.md tasks.md data-model.md research.md quickstart.md; do
  if [ -f "$spec_dir/$doc" ]; then
    if [ -n "$available" ]; then
      available="$available,\"$doc\""
    else
      available="\"$doc\""
    fi
  fi
done

# Check contracts/ directory
if [ -d "$spec_dir/contracts" ] && [ "$(ls -A "$spec_dir/contracts" 2>/dev/null)" ]; then
  if [ -n "$available" ]; then
    available="$available,\"contracts/\""
  else
    available="\"contracts/\""
  fi
fi

# Build output
tasks_content=""
if [ "$INCLUDE_TASKS" = true ] && [ -f "$spec_dir/tasks.md" ]; then
  tasks_content=$(json_escape "$(cat "$spec_dir/tasks.md")")
fi

if [ -n "$tasks_content" ]; then
  printf '{"FEATURE_DIR":"%s","AVAILABLE_DOCS":[%s],"TASKS_CONTENT":"%s","error":null}\n' \
    "$(json_escape "$spec_dir")" "$available" "$tasks_content"
else
  printf '{"FEATURE_DIR":"%s","AVAILABLE_DOCS":[%s],"error":null}\n' \
    "$(json_escape "$spec_dir")" "$available"
fi
