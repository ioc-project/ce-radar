#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# bootstrap.sh — Add or upgrade speckit SDD infrastructure in any git repo.
#
# Downloads from the latest GitHub Release of cisco-eti/repo-template by default.
# Works for greenfield (new) and brownfield (existing) repos.
#
# Usage:
#   bash bootstrap.sh [--version v1.2.0] [--dry-run] [--force]
#
# Run directly from GitHub (always installs latest release):
#   curl -sS https://raw.githubusercontent.com/cisco-eti/repo-template/main/scripts/bash/bootstrap.sh | bash
#
# Flags:
#   --version TAG  Pin to a specific release tag (default: latest release)
#   --dry-run      Show what would be installed without making changes
#   --force        Overwrite existing files
#   --edge         Use the main branch instead of a release (for testing)
set -euo pipefail

TEMPLATE_REPO="cisco-eti/repo-template"
VERSION="latest"
DRY_RUN=false
FORCE=false
EDGE=false

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)     DRY_RUN=true; shift ;;
    --force)       FORCE=true; shift ;;
    --edge)        EDGE=true; shift ;;
    --version)     VERSION="$2"; shift 2 ;;
    --version=*)   VERSION="${1#*=}"; shift ;;
    -h|--help)
      grep '^#' "$0" | head -20 | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *) echo "Unknown flag: $1. Use --help for usage."; exit 1 ;;
  esac
done

# ── Helpers ────────────────────────────────────────────────────────────────────
REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
INSTALLED=0; SKIPPED=0; ERRORS=0

_blue()  { printf '\033[0;34m%s\033[0m\n' "$*"; }
_green() { printf '\033[0;32m  ✓  %s\033[0m\n' "$*"; }
_yellow(){ printf '\033[0;33m  ~  %s\033[0m (exists — use --force to overwrite)\n' "$*"; }
_cyan()  { printf '\033[0;36m  ○  %s\033[0m [dry-run]\n' "$*"; }
_red()   { printf '\033[0;31m  ✗  %s\033[0m\n' "$*"; }

copy_file() {
  local rel="$1" src="$TMP/template/$1" dst="$REPO_ROOT/$1"
  [ -f "$src" ] || { _red "$rel (missing from release)"; ERRORS=$((ERRORS+1)); return; }
  if $DRY_RUN; then _cyan "$rel"; return; fi
  mkdir -p "$(dirname "$dst")"
  if [ -f "$dst" ] && ! $FORCE; then _yellow "$rel"; SKIPPED=$((SKIPPED+1)); return; fi
  cp "$src" "$dst"; _green "$rel"; INSTALLED=$((INSTALLED+1))
}

copy_dir_merge() {
  local rel="$1" src="$TMP/template/$1"
  [ -d "$src" ] || { _red "$rel/ (missing from release)"; ERRORS=$((ERRORS+1)); return; }
  while IFS= read -r f; do
    copy_file "$rel/${f#$src/}"
  done < <(find "$src" -type f)
}

# ── Resolve version and fetch template ─────────────────────────────────────────
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

# Shallow-clone the template repo into a temp dir.
# SSH is the primary transport (works for private repos with a GitHub SSH key).
_fetch_template() {
  local ref="${1:-main}"
  _blue "Fetching ${TEMPLATE_REPO}@${ref}..."
  git clone --depth 1 --branch "$ref" --quiet \
    "git@github.com:${TEMPLATE_REPO}.git" "$TMP/template" 2>/dev/null && return
  # HTTPS fallback: works when GITHUB_TOKEN is set or credentials are cached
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

# ── Detect upgrade vs fresh install ────────────────────────────────────────────
INSTALLED_VERSION=""
if [ -f "$REPO_ROOT/.specify/upstream.yml" ]; then
  INSTALLED_VERSION=$(grep '^version:' "$REPO_ROOT/.specify/upstream.yml" \
    | sed 's/version: *"\([^"]*\)".*/\1/' 2>/dev/null || echo "")
fi

if [ -n "$INSTALLED_VERSION" ]; then
  if [ "$INSTALLED_VERSION" = "$RESOLVED_VERSION" ]; then
    _blue "Already at ${RESOLVED_VERSION} — running in refresh mode (use --force to re-copy all files)"
  else
    _blue "Upgrading from ${INSTALLED_VERSION} → ${RESOLVED_VERSION}"
    FORCE=true  # upgrade always overwrites
  fi
  MODE="upgrade"
else
  non_git_files=$(find "$REPO_ROOT" -maxdepth 2 \
    -not -path '*/.git/*' -not -path '*/.git' \
    -not -name '.gitignore' -not -name '.gitkeep' \
    -type f 2>/dev/null | wc -l | tr -d ' ')
  if [ "$non_git_files" -eq 0 ]; then
    MODE="greenfield"
    _blue "Greenfield repo — installing full template (${RESOLVED_VERSION})"
  else
    MODE="brownfield"
    _blue "Brownfield repo — installing speckit tooling, merge mode (${RESOLVED_VERSION})"
  fi
fi
echo ""

# ── Install skills + speckit via dedicated scripts ─────────────────────────────
# Delegate to the focused install scripts to avoid duplication.
# Pass through --force/--dry-run flags; the template is already cloned.
DELEGATE_FLAGS=""
$DRY_RUN && DELEGATE_FLAGS="$DELEGATE_FLAGS --dry-run"
$FORCE && DELEGATE_FLAGS="$DELEGATE_FLAGS --force"

_blue "Installing skills (via install-skills.sh)..."
if [ -f "$TMP/template/scripts/bash/install-skills.sh" ]; then
  bash "$TMP/template/scripts/bash/install-skills.sh" $DELEGATE_FLAGS
else
  # Fallback: install directly if delegated script missing from older release
  _blue "Agent context files..."
  copy_file "CLAUDE.md"
  copy_file "AGENTS.md"
  _blue "Skills helper scripts..."
  copy_file "scripts/bash/outshift-skills.sh"
  copy_file "scripts/bash/_common.sh"
  _blue "Skills command..."
  copy_file ".claude/skills/skills/SKILL.md"
  copy_file ".agents/skills/skills/SKILL.md"
fi
echo ""

_blue "Installing speckit (via install-speckit.sh)..."
if [ -f "$TMP/template/scripts/bash/install-speckit.sh" ]; then
  bash "$TMP/template/scripts/bash/install-speckit.sh" $DELEGATE_FLAGS
else
  # Fallback: install directly if delegated script missing from older release
  _blue "Speckit skills..."
  find "$TMP/template/.claude/skills" -name "SKILL.md" 2>/dev/null | sort | while IFS= read -r f; do
    skill_dir="$(basename "$(dirname "$f")")"
    copy_file ".claude/skills/$skill_dir/SKILL.md"
  done
  find "$TMP/template/.agents/skills" -name "SKILL.md" 2>/dev/null | sort | while IFS= read -r f; do
    skill_dir="$(basename "$(dirname "$f")")"
    copy_file ".agents/skills/$skill_dir/SKILL.md"
  done
fi
echo ""

# ── Additional infrastructure (bootstrap-only) ────────────────────────────────
_blue "Speckit templates (.specify/)..."
copy_dir_merge ".specify"
echo ""

_blue "Living documentation (docs/plans/)..."
copy_dir_merge "docs/plans"
echo ""

_blue "CI/CD workflows (.github/workflows/)..."
copy_dir_merge ".github/workflows"
echo ""

_blue "Repo config files..."
copy_file "renovate.json"
copy_file ".markdownlint-cli2.jsonc"
copy_file ".legitignore"
echo ""

if [ "$MODE" = "greenfield" ]; then
  _blue "Specs directory..."
  if $DRY_RUN; then _cyan "specs/"; else mkdir -p "$REPO_ROOT/specs"; _green "specs/"; fi
  echo ""
fi

# ── Summary ─────────────────────────────────────────────────────────────────────
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if $DRY_RUN; then
  echo "Dry-run complete (${RESOLVED_VERSION}). Re-run without --dry-run to apply."
else
  echo "Bootstrap complete! mode=${MODE} version=${RESOLVED_VERSION}"
  echo "  Installed : $INSTALLED files"
  echo "  Skipped   : $SKIPPED files (already exist)"
  [ "$ERRORS" -gt 0 ] && echo "  Errors    : $ERRORS files"
  echo ""
  echo "Next steps:"
  echo "  1. Set up CAIPE API key: mkdir -p ~/.config/caipe"
  echo "                           echo '{\"api_key\": \"<key>\", \"base_url\": \"https://grid.outshift.io\"}' > ~/.config/caipe/config.json"
  echo "  2. Browse skills:        /skills"
  echo "  3. Start SDD workflow:   /speckit.specify <description>"
  echo ""
  echo "Individual installers:"
  echo "  Skills only:   bash install-skills.sh"
  echo "  Speckit only:  bash install-speckit.sh"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
