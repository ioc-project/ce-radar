#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# build-site.sh — build the documentation site and the interactive demo into one folder: the docs at the
# root, the demo under demo/. Publishes nothing.
# Usage: scripts/docs/build-site.sh <out-dir>
#   1. mkdocs build --strict into <out-dir> (needs uv)
#   2. npm ci and npm run build -- --base ./ in interactive-demo/frontend (needs Node 22 and npm)
#   3. copy the demo's dist/ to <out-dir>/demo/, without its CNAME and 404.html
#   4. check: <out-dir>/demo/index.html exists; the built demo's html and css reference no external script,
#      stylesheet or import; every link in docs/ and mkdocs.yml to a /demo URL on the site's own host starts
#      with site_url followed by demo/.
#   Exit 0 on success, 1 when a step fails (one line names it), 2 on a usage error. Bash 3.2 compatible.
# For tests only: BUILD_SITE_ROOT (repository root), BUILD_SITE_DOCS_CMD (gets the out folder as $1) and
# BUILD_SITE_DEMO_CMD (runs in interactive-demo/frontend and leaves dist/) replace the defaults.
set -euo pipefail

ROOT="${BUILD_SITE_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"
DOCS_CMD="${BUILD_SITE_DOCS_CMD:-uv run --no-project --python 3.13 --with-requirements docs/requirements.txt mkdocs build --strict -f mkdocs.yml -d \"\$1\"}"
DEMO_CMD="${BUILD_SITE_DEMO_CMD:-npm ci && npm run build -- --base ./}"

die() { echo "error: build-site: $1" >&2; exit 1; }

[ "$#" -eq 1 ] && [ -n "$1" ] || { echo "usage: scripts/docs/build-site.sh <out-dir>" >&2; exit 2; }
case "$1" in /*) OUT="$1" ;; *) OUT="$PWD/$1" ;; esac
case "$OUT" in
  / | "$ROOT" | "$HOME") echo "error: build-site: refusing $OUT as an output folder" >&2; exit 2 ;;
esac

if [ -z "${BUILD_SITE_DOCS_CMD:-}" ]; then
  command -v uv >/dev/null 2>&1 || die "uv is required to build the documentation; install it from https://docs.astral.sh/uv/"
fi
if [ -z "${BUILD_SITE_DEMO_CMD:-}" ]; then
  command -v npm >/dev/null 2>&1 || die "npm (Node 22) is required to build the interactive demo"
fi

DEMO_DIR="$ROOT/interactive-demo/frontend"

# 1. docs, strictly
rm -rf "$OUT"
echo "== documentation (mkdocs build --strict)"
(cd "$ROOT" && bash -c "$DOCS_CMD" _ "$OUT") || die "the documentation build failed (step 1)"

# 2. demo
echo "== interactive demo (npm ci, npm run build -- --base ./)"
rm -rf "$DEMO_DIR/dist"
(cd "$DEMO_DIR" && bash -c "$DEMO_CMD") || die "the interactive demo build failed (step 2)"

# 3. merge
[ -f "$DEMO_DIR/dist/index.html" ] || die "the demo build left no dist/index.html, so demo/index.html would be missing (step 3)"
mkdir -p "$OUT/demo"
cp -R "$DEMO_DIR/dist/." "$OUT/demo/"
rm -f "$OUT/demo/CNAME" "$OUT/demo/404.html"

# 4. checks
[ -f "$OUT/index.html" ] || die "$OUT/index.html is missing (step 4)"
[ -f "$OUT/demo/index.html" ] || die "$OUT/demo/index.html is missing (step 4)"

# No external script, stylesheet or import in the built demo (the js bundles are not scanned: they hold
# namespace URLs that are not requests).
ext="$(grep -rEho --include='*.html' '(src|href)="https?://[^"]*"' "$OUT/demo" 2>/dev/null || true)"
ext="$ext$(grep -rEho --include='*.css' "(@import|url\()[[:space:]]*['\"]?https?://[^)'\" ;]*" "$OUT/demo" 2>/dev/null || true)"
[ -z "$ext" ] || die "the built demo references an external resource: $(echo "$ext" | head -1) (step 4)"

# Links to the demo on the site's own host must start with site_url + demo/.
site_url="$(sed -n 's/^site_url:[[:space:]]*//p' "$ROOT/mkdocs.yml" | head -1 | tr -d "\"'" | tr -d '[:space:]')"
[ -n "$site_url" ] || die "site_url is not set in mkdocs.yml (step 4)"
case "$site_url" in */) ;; *) site_url="$site_url/" ;; esac
host="$(echo "$site_url" | sed -n 's|^\(https\{0,1\}://[^/]*/\).*|\1|p')"
[ -n "$host" ] || die "site_url is not an http(s) URL: $site_url (step 4)"
links="$(grep -rEho --include='*.md' --include='mkdocs.yml' "${host}[^[:space:])\"'<>]*/demo([/#?][^[:space:])\"'<>]*)?" "$ROOT/docs" "$ROOT/mkdocs.yml" 2>/dev/null || true)"
bad=""
while IFS= read -r link; do
  [ -n "$link" ] || continue
  case "$link" in "${site_url}demo/"* | "${site_url}demo") ;; *) bad="$link"; break ;; esac
done <<LINKS
$links
LINKS
[ -z "$bad" ] || die "a docs link to the demo does not start with ${site_url}demo/: $bad (step 4)"

echo "site built in $OUT (docs at /, demo at /demo/)"
