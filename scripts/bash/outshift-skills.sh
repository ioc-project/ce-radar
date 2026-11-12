#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# outshift-skills.sh — Browse the Outshift Grid skill catalog.
# Usage: outshift-skills.sh [--json] [--page N] [--page-size N] [search-query]
# Outputs JSON: {"skills": [...], "total": N, "page": N, "error": null}
set -euo pipefail
source "$(dirname "$0")/_common.sh"

JSON_OUTPUT=false
PAGE=1
PAGE_SIZE=20
QUERY=""

while [ $# -gt 0 ]; do
  case "$1" in
    --json) JSON_OUTPUT=true; shift ;;
    --page) PAGE="$2"; shift 2 ;;
    --page=*) PAGE="${1#*=}"; shift ;;
    --page-size) PAGE_SIZE="$2"; shift 2 ;;
    --page-size=*) PAGE_SIZE="${1#*=}"; shift ;;
    -*) json_error "Unknown flag: $1"; exit 0 ;;
    *)
      if [ -z "$QUERY" ]; then
        QUERY="$1"
      else
        QUERY="$QUERY $1"
      fi
      shift
      ;;
  esac
done

# --- Resolve API key and base URL ---
API_KEY=""
API_BASE_URL=""

# 1. ~/.config/caipe/config.json (recommended — machine-wide, never committed)
if [ -f "$HOME/.config/caipe/config.json" ]; then
  if command -v python3 &>/dev/null; then
    key=$(python3 -c "import json; d=json.load(open('$HOME/.config/caipe/config.json')); print(d.get('api_key',''))" 2>/dev/null || true)
    [ -n "$key" ] && API_KEY="$key"
    url=$(python3 -c "import json; d=json.load(open('$HOME/.config/caipe/config.json')); print(d.get('base_url',''))" 2>/dev/null || true)
    [ -n "$url" ] && API_BASE_URL="$url"
  fi
fi

# 1b. Legacy ~/.config/grid/config.json (backward compat)
if [ -z "$API_KEY" ] && [ -f "$HOME/.config/grid/config.json" ]; then
  if command -v python3 &>/dev/null; then
    key=$(python3 -c "import json; d=json.load(open('$HOME/.config/grid/config.json')); print(d.get('api_key',''))" 2>/dev/null || true)
    [ -n "$key" ] && API_KEY="$key"
  fi
fi

# 2. .env file in repo root
if [ -z "$API_KEY" ] && [ -f "$REPO_ROOT/.env" ]; then
  key=$(grep -E '^CAIPE_CATALOG_KEY=' "$REPO_ROOT/.env" 2>/dev/null | head -1 | cut -d= -f2- || true)
  key="${key%\"}"   # strip trailing quote
  key="${key#\"}"   # strip leading quote
  key="${key%\'}"
  key="${key#\'}"
  [ -n "$key" ] && API_KEY="$key"
fi

# 3. Environment variable (highest override — useful in CI)
[ -z "$API_KEY" ] && [ -n "${CAIPE_CATALOG_KEY:-}" ] && API_KEY="$CAIPE_CATALOG_KEY"

# 4. Base URL override via env (useful for local dev / staging)
[ -n "${CAIPE_BASE_URL:-}" ] && API_BASE_URL="$CAIPE_BASE_URL"

if [ -z "$API_KEY" ]; then
  json_error "No CAIPE API key found. Add to ~/.config/caipe/config.json ({\"api_key\": \"<key>\"}), .env file (CAIPE_CATALOG_KEY=<key>), or set the CAIPE_CATALOG_KEY environment variable"
  exit 0
fi

# --- Build URL ---
BASE_URL="${API_BASE_URL:-https://grid.dev.outshift.io}/api/skills"
PARAMS="page=${PAGE}&page_size=${PAGE_SIZE}&source=github"
if [ -n "$QUERY" ]; then
  # URL-encode the query (basic: replace spaces with +)
  encoded_query=$(printf '%s' "$QUERY" | sed 's/ /+/g')
  PARAMS="${PARAMS}&q=${encoded_query}"
fi
URL="${BASE_URL}?${PARAMS}"

# --- Fetch skills ---
if ! command -v curl &>/dev/null; then
  json_error "curl is required but not found"
  exit 0
fi

response=$(curl -sS --fail "$URL" \
  -H "X-Caipe-Catalog-Key: ${API_KEY}" \
  -H "Accept: application/json" 2>&1) || {
  json_error "Failed to reach Grid API: $response"
  exit 0
}

printf '%s\n' "$response"
