#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# install-speckit.sh — Install Spec-Driven Development (SDD) skills into any git repo.
#
# Downloads from cisco-eti/repo-template and installs speckit skills,
# agent context files, and helper scripts. Does NOT install /skills (Grid catalog).
# For Grid skills, use install-skills.sh instead.
#
# Skills are installed as subdirectories under the agent's skills folder:
#   .claude/skills/speckit.<name>/SKILL.md   (Claude Code)
#   .agents/skills/speckit.<name>/SKILL.md   (universal: Cursor, OpenCode, etc.)
#
# Usage:
#   bash install-speckit.sh [--agents claude,agents] [--version v1.2.0] [--dry-run]
#
# Run directly from GitHub:
#   git clone --depth 1 git@github.com:cisco-eti/repo-template.git /tmp/repo-template
#   bash /tmp/repo-template/scripts/bash/install-speckit.sh
#   rm -rf /tmp/repo-template
#
# Flags:
#   --agents LIST  Comma-separated agent names (default: claude,agents)
#                  claude  → .claude/skills/
#                  agents  → .agents/skills/  (universal — use for cursor, opencode, etc.)
#   --all-agents   Install for all supported agents
#   --version TAG  Pin to a specific release tag (default: latest release)
#   --global       Install to tool's global config dir (e.g. ~/.claude/skills for claude)
#   --dry-run      Show what would be installed without making changes
#   --force        Overwrite existing files
#   --edge         Use the main branch instead of a release (for testing)
set -euo pipefail

TEMPLATE_REPO="cisco-eti/repo-template"
VERSION="latest"
AGENTS="claude,agents"
ALL_AGENTS=false
DRY_RUN=false
FORCE=false
EDGE=false
GLOBAL=false

# bash 3.2 compatible (macOS ships bash 3.2; declare -A requires bash 4+)
get_skills_dir() {
  case "$1" in
    claude)   echo ".claude/skills" ;;
    agents)   echo ".agents/skills" ;;
    *)        echo "" ;;
  esac
}

get_global_dir() {
  case "$1" in
    claude)   echo "$HOME/.claude/skills" ;;
    *)        echo "" ;;
  esac
}

ALL_AGENT_NAMES="claude,agents"

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)    DRY_RUN=true; shift ;;
    --force)      FORCE=true; shift ;;
    --edge)       EDGE=true; shift ;;
    --global)     GLOBAL=true; shift ;;
    --all-agents) ALL_AGENTS=true; shift ;;
    --agents)     AGENTS="$2"; shift 2 ;;
    --agents=*)   AGENTS="${1#*=}"; shift ;;
    --version)    VERSION="$2"; shift 2 ;;
    --version=*)  VERSION="${1#*=}"; shift ;;
    -h|--help)
      grep '^#' "$0" | head -25 | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *) echo "Unknown flag: $1. Use --help for usage."; exit 1 ;;
  esac
done

$ALL_AGENTS && AGENTS="$ALL_AGENT_NAMES"

# ── Helpers ────────────────────────────────────────────────────────────────────
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
INSTALLED=0; SKIPPED=0

_blue()  { printf '\033[0;34m%s\033[0m\n' "$*"; }
_green() { printf '\033[0;32m  ✓  %s\033[0m\n' "$*"; INSTALLED=$((INSTALLED+1)); }
_yellow(){ printf '\033[0;33m  ~  %s\033[0m (exists — use --force to overwrite)\n' "$*"; SKIPPED=$((SKIPPED+1)); }
_cyan()  { printf '\033[0;36m  ○  %s\033[0m [dry-run]\n' "$*"; }

copy_file() {
  local rel="$1" src="$TMP/template/$1" dst="$REPO_ROOT/$1"
  [ -f "$src" ] || return 0
  if $DRY_RUN; then _cyan "$rel"; return; fi
  mkdir -p "$(dirname "$dst")"
  if [ -f "$dst" ] && ! $FORCE; then _yellow "$rel"; return; fi
  cp "$src" "$dst"; _green "$rel"
}

# ── Resolve version and fetch template ─────────────────────────────────────────
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

_fetch_template() {
  local ref="${1:-main}"
  _blue "Fetching ${TEMPLATE_REPO}@${ref}..."
  git clone --depth 1 --branch "$ref" --quiet \
    "git@github.com:${TEMPLATE_REPO}.git" "$TMP/template" 2>/dev/null && return
  git clone --depth 1 --branch "$ref" --quiet \
    "https://github.com/${TEMPLATE_REPO}.git" "$TMP/template"
}

if $EDGE; then
  _fetch_template main
  RESOLVED_VERSION="main"
else
  if [ "$VERSION" = "latest" ]; then
    RESOLVED_VERSION="main"
  else
    RESOLVED_VERSION="$VERSION"
  fi
  _fetch_template "$RESOLVED_VERSION"
fi
echo ""

_blue "Installing speckit skills from ${TEMPLATE_REPO}@${RESOLVED_VERSION}..."
echo ""

# ── Agent context files ────────────────────────────────────────────────────────
_blue "Agent context files (CLAUDE.md, AGENTS.md)..."
copy_file "CLAUDE.md"
copy_file "AGENTS.md"
echo ""

# ── Helper scripts ─────────────────────────────────────────────────────────────
_blue "Helper scripts..."
copy_file "scripts/bash/_common.sh"
echo ""

# ── Speckit skills (each command is a subdirectory with SKILL.md) ─────────────
IFS=',' read -ra AGENT_LIST <<< "$AGENTS"
for agent in "${AGENT_LIST[@]}"; do
  agent="${agent// /}"
  skills_dir="$(get_skills_dir "$agent")"
  if [ -z "$skills_dir" ]; then
    printf '\033[0;33m  !  Unknown agent: %s (supported: %s)\033[0m\n' "$agent" "$ALL_AGENT_NAMES"
    continue
  fi
  src_dir="$TMP/template/$skills_dir"
  [ -d "$src_dir" ] || { printf '\033[0;33m  !  No skills for: %s\033[0m\n' "$agent"; continue; }

  if $GLOBAL; then
    global_dir="$(get_global_dir "$agent")"
    if [ -z "$global_dir" ]; then
      printf '\033[0;33m  ~  %s: no global install path known — installing per-repo\033[0m\n' "$agent"
    else
      _blue "Speckit skills for ${agent} (global: ${global_dir})..."
      find "$src_dir" -mindepth 2 -maxdepth 2 -name "SKILL.md" | sort | while IFS= read -r f; do
        skill_dir="$(basename "$(dirname "$f")")"
        dst_dir="$global_dir/$skill_dir"
        dst="$dst_dir/SKILL.md"
        if $DRY_RUN; then _cyan "$dst"; continue; fi
        mkdir -p "$dst_dir"
        if [ -f "$dst" ] && ! $FORCE; then _yellow "$dst"; continue; fi
        cp "$f" "$dst"; _green "$dst"
      done
      echo ""
      continue
    fi
  fi

  _blue "Speckit skills for ${agent} (${skills_dir})..."
  find "$src_dir" -mindepth 2 -maxdepth 2 -name "SKILL.md" | sort | while IFS= read -r f; do
    skill_dir="$(basename "$(dirname "$f")")"
    copy_file "$skills_dir/$skill_dir/SKILL.md"
  done
  echo ""
done

# ── Summary ─────────────────────────────────────────────────────────────────────
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if $DRY_RUN; then
  echo "Dry-run complete (${RESOLVED_VERSION}). Re-run without --dry-run to apply."
else
  echo "Speckit installed! version=${RESOLVED_VERSION} agents=${AGENTS}"
  echo "  Installed : $INSTALLED files"
  echo "  Skipped   : $SKIPPED files (already exist)"
  echo ""
  echo "Next steps:"
  echo "  1. Start the SDD workflow:"
  echo "       /speckit.specify <feature description>"
  echo "       /speckit.plan"
  echo "       /speckit.tasks"
  echo "       /speckit.implement"
  echo ""
  echo "  For Grid skills: bash install-skills.sh"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
