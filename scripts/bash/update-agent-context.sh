#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# update-agent-context.sh — Update agent-specific context files with tech stack from plan.
# Usage: update-agent-context.sh <agent-type>
#   agent-type: claude | cursor | codex
set -euo pipefail
source "$(dirname "$0")/_common.sh"

ensure_git_repo

AGENT_TYPE="${1:-}"

if [ -z "$AGENT_TYPE" ]; then
  json_error "Missing required argument: agent type (claude, cursor, or codex)"
  exit 0
fi

# Map agent type to target file
case "$AGENT_TYPE" in
  claude)  TARGET_FILE="$REPO_ROOT/CLAUDE.md" ;;
  cursor)  TARGET_FILE="$REPO_ROOT/.cursor/rules/project-context.md" ;;
  codex)   TARGET_FILE="$REPO_ROOT/.codex/AGENTS.md" ;;
  *)
    json_error "Unknown agent type: $AGENT_TYPE. Supported: claude, cursor, codex"
    exit 0
    ;;
esac

spec_dir=$(get_spec_dir) || {
  json_error "No spec directory found for branch: $(get_branch_name)"
  exit 0
}

plan_file="$spec_dir/plan.md"
if [ ! -f "$plan_file" ]; then
  json_error "No plan.md found in $spec_dir. Run /speckit.plan first."
  exit 0
fi

# Extract tech stack from Technical Context section of plan.md
tech_lines=""
in_context=false
while IFS= read -r line; do
  if echo "$line" | grep -qE '^## Technical Context'; then
    in_context=true
    continue
  fi
  if [ "$in_context" = true ] && echo "$line" | grep -qE '^## '; then
    break
  fi
  if [ "$in_context" = true ] && echo "$line" | grep -qE '^\*\*[A-Z]'; then
    val=$(echo "$line" | sed 's/^\*\*[^*]*\*\*: *//')
    if [ -n "$val" ] && ! echo "$val" | grep -qiE 'NEEDS CLARIFICATION|N/A'; then
      if [ -n "$tech_lines" ]; then
        tech_lines="$tech_lines\n- $val"
      else
        tech_lines="- $val"
      fi
    fi
  fi
done < "$plan_file"

if [ -z "$tech_lines" ]; then
  tech_lines="- (no tech stack detected in plan.md)"
fi

# Build managed content block
managed_content="## Tech Stack (auto-generated from plan.md)\n\n$tech_lines"

BEGIN_MARKER="<!-- SPECKIT:BEGIN -->"
END_MARKER="<!-- SPECKIT:END -->"

# Create parent directories if needed
mkdir -p "$(dirname "$TARGET_FILE")"

if [ -f "$TARGET_FILE" ]; then
  # File exists: replace content between markers (or append markers)
  if grep -q "$BEGIN_MARKER" "$TARGET_FILE"; then
    # Replace between markers using awk
    awk -v begin="$BEGIN_MARKER" -v end_mark="$END_MARKER" -v content="$BEGIN_MARKER\n$managed_content\n$END_MARKER" '
      $0 == begin { print content; skip=1; next }
      skip && $0 == end_mark { skip=0; next }
      !skip { print }
    ' "$TARGET_FILE" > "$TARGET_FILE.tmp" && mv "$TARGET_FILE.tmp" "$TARGET_FILE"
  else
    # Append markers at end
    printf '\n%s\n%b\n%s\n' "$BEGIN_MARKER" "$managed_content" "$END_MARKER" >> "$TARGET_FILE"
  fi
else
  # Create new file with markers
  printf '# Project Context\n\n%s\n%b\n%s\n' "$BEGIN_MARKER" "$managed_content" "$END_MARKER" > "$TARGET_FILE"
fi

# Build tech_added JSON array
tech_added=$(printf '%b' "$tech_lines" | sed 's/^- //' | while IFS= read -r item; do
  printf '"%s",' "$(json_escape "$item")"
done | sed 's/,$//')

printf '{"updated":"%s","tech_added":[%s],"error":null}\n' \
  "$(json_escape "$(echo "$TARGET_FILE" | sed "s|$REPO_ROOT/||")")" \
  "$tech_added"
