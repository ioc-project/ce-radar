#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Fail when the configuration reference page and the settings the service reads differ.

Usage: check-config-reference.py [PAGE]   (default: docs/configuration/index.md)

The expected set is ENV_PREFIX + <field name upper-cased> for every field of
``ioc_radar.config.Settings``. The page lists a setting as the first cell of a table row, in backticks.
Tables under the heading ``Retired settings`` are not checked. The tunables stored in the cognition
store (``ioc_radar.store_config``) are lower-case first cells under the headings ``Server entry (`default`)``
and ``Application entries (key = MAS id)``; they must equal the fields of ``ServerConfig`` and ``ApplicationConfig``. The environment and ``.env`` are never read
and no setting value is printed.

Exit codes: 0 sets equal, 1 missing or unknown settings, 2 the page is unreadable or has no setting table.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DEFAULT_PAGE = "docs/configuration/index.md"
RETIRED_HEADING = "retired settings"
ROW = re.compile(r"^\|\s*`(?P<name>[A-Z][A-Z0-9_]*)`\s*\|")
# Stored tunables are lower-case names in the first cell, under one of these two headings.
STORED_ROW = re.compile(r"^\|\s*`(?P<name>[a-z][a-z0-9_]*)`\s*\|")
STORED_HEADINGS = {"server entry (`default`)": "server", "application entries (key = mas id)": "application"}


def documented(text: str) -> set[str]:
    """Settings in the first column of table rows outside the retired-settings section."""
    names: set[str] = set()
    retired = False
    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
        if heading:
            retired = heading.group(1).strip().lower() == RETIRED_HEADING
            continue
        match = ROW.match(line)
        if match and not retired:
            names.add(match.group("name"))
    return names


def documented_stored(text: str) -> dict[str, set[str]]:
    """Stored tunables listed under the two cognition-store headings."""
    found: dict[str, set[str]] = {"server": set(), "application": set()}
    section: str | None = None
    for line in text.splitlines():
        heading = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
        if heading:
            section = STORED_HEADINGS.get(heading.group(1).strip().lower())
            continue
        match = STORED_ROW.match(line)
        if match and section:
            found[section].add(match.group("name"))
    return found


def main(argv: list[str]) -> int:
    page = Path(argv[1] if len(argv) > 1 else DEFAULT_PAGE)
    try:
        text = page.read_text(encoding="utf-8")
    except OSError as err:
        print(f"cannot read {page}: {err.__class__.__name__}", file=sys.stderr)
        return 2

    listed = documented(text)
    if not listed:
        print(f"no setting table found in {page}", file=sys.stderr)
        return 2

    from ioc_radar.config import ENV_PREFIX, Settings
    from ioc_radar.store_config import APPLICATION_FIELDS, SERVER_FIELDS

    read = {ENV_PREFIX + name.upper() for name in Settings.model_fields}
    missing = sorted(read - listed)
    unknown = sorted(listed - read)
    if missing:
        print(f"missing from {page}: {', '.join(missing)}")
    if unknown:
        print(f"not read by the service: {', '.join(unknown)}")
    stored = documented_stored(text)
    problems = bool(missing or unknown)
    for kind, fields in (("server", SERVER_FIELDS), ("application", APPLICATION_FIELDS)):
        absent = sorted(set(fields) - stored[kind])
        extra = sorted(stored[kind] - set(fields))
        if absent:
            print(f"stored {kind} tunables missing from {page}: {', '.join(absent)}")
        if extra:
            print(f"stored {kind} tunables the service does not store: {', '.join(extra)}")
        problems = problems or bool(absent or extra)
    if problems:
        return 1
    print(f"{len(read)} settings documented in {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
