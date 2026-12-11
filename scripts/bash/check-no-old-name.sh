#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# check-no-old-name.sh — fail if a tracked file still uses a retired name: the project's previous name,
# the removed techniques repository (feature 014), and the retired OXP names (feature 015).
# Usage: scripts/bash/check-no-old-name.sh
#   Prints file:line of every match and exits 1; prints nothing and exits 0 when clean.
#   Matching is case-insensitive.
#   Excludes specs/ (history), docs/migrations/ (the migration notes have to name the old names),
#   the files listed under "files:" in deploy/cognition-fabric.lock (verbatim copies of upstream
#   platform files, changed only by re-copying, so their names are not ours to rename), this script
#   and its test (they have to contain the patterns), and the tree under prefix= of
#   deploy/enforcement-proxy.lock (feature 021, verbatim copies of the proxy's files).
#   ALLOW lists names that another project owns: one "path<TAB>regex" per line, each with a comment.
#   The allowed text is cut out of a line of that file and the rest is checked again, so a line
#   that also holds a retired name still fails.
set -euo pipefail

cd "$(dirname "$0")/../.."

# One alternative per retired name.
# The retired platform name ("oxp", any case) also covers its package, registry credentials, submodule
# and the config, metric and class names built on it.
pattern='ioc_ce_security_detections|ioc-ce-security-detections|ioc\.ce\.security-detections|ioc-governance-security-detections-techniques|oxp|outshift-pypi|ARTIFACTORY_|UV_INDEX_OUTSHIFT_PYPI|artifactory\.devhub-cloud'

# Names owned by other projects, or history, stay: "path<TAB>regex of the allowed text", one
# comment per group. Matching is on the lower-cased text.
#  - "oxp-worker-norm" and "cisco-eti/oxp/": the platform's container image path, a test fixture.
#  - spec folder names such as 001-oxp-health-monitor: history, linked from the READMEs.
#  - ".ioc-chip.oxp": a CSS class of the documentation theme copied byte for byte from the SCOPE site.
ALLOW="$(printf '%s\n' \
  'README.md	[0-9][0-9][0-9]-[a-z0-9-]*oxp[a-z0-9-]*' \
  'ioc-radar/README.md	[0-9][0-9][0-9]-[a-z0-9-]*oxp[a-z0-9-]*' \
  'ioc-radar/tests/contract/health_report.openapi.yaml	[0-9][0-9][0-9]-[a-z0-9-]*oxp[a-z0-9-]*' \
  'scripts/bash/test-stack.sh	oxp-worker-norm|cisco-eti/oxp/' \
  'docs/assets/extra.css	ioc-chip\.oxp')"

# Pathspec exclusions for the vendored files (empty array expansion is safe on bash 3.2 this way).
VENDORED=()
if [ -f deploy/cognition-fabric.lock ]; then
  while IFS= read -r f; do
    [ -n "$f" ] && VENDORED+=(":!$f")
  done <<EOF_LOCK
$(awk 'f && NF {print} /^files:/ {f=1}' deploy/cognition-fabric.lock)
EOF_LOCK
fi

# The enforcement proxy's vendored tree (feature 021): prefix= of deploy/enforcement-proxy.lock.
if [ -f deploy/enforcement-proxy.lock ]; then
  proxy_prefix="$(sed -n 's/^prefix=//p' deploy/enforcement-proxy.lock | head -n 1)"
  [ -z "$proxy_prefix" ] || VENDORED+=(":!${proxy_prefix%/}")
fi

matches=$(git grep -n -I -i -E "$pattern" -- . \
  ':!specs' \
  ':!docs/migrations' \
  ${VENDORED[@]+"${VENDORED[@]}"} \
  ':!scripts/bash/check-no-old-name.sh' \
  ':!scripts/bash/test-check-no-old-name.sh' || true)

# Drop allowlisted text (matches are file:line:text), keep what still holds a retired name.
if [ -n "$matches" ]; then
  matches=$(printf '%s\n' "$matches" | PATTERN="$pattern" ALLOW="$ALLOW" awk '
    BEGIN {
      n = split(ENVIRON["ALLOW"], entries, "\n")
      for (i = 1; i <= n; i++) {
        if (entries[i] == "") continue
        split(entries[i], parts, "\t")
        apath[++count] = parts[1]
        are[count] = parts[2]
      }
    }
    {
      split($0, f, ":")
      text = tolower(substr($0, length(f[1]) + length(f[2]) + 3))
      for (j = 1; j <= count; j++) {
        if (f[1] == apath[j]) gsub(are[j], "", text)
      }
      if (text ~ tolower(ENVIRON["PATTERN"])) print
    }')
fi

matches=$(printf '%s\n' "$matches" | cut -d: -f1,2 | sed '/^$/d' || true)

if [ -n "$matches" ]; then
  printf '%s\n' "$matches"
  exit 1
fi
