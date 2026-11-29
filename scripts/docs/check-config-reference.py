#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Fail when the configuration reference page and the settings the service reads differ.

Usage: check-config-reference.py [PAGE]   (default: docs/configuration/index.md)

The expected set is ENV_PREFIX + <field name upper-cased> for every field of
``ioc_radar.config.Settings``. The page lists a setting as the first cell of a table row, in backticks.
Tables under the heading ``Retired settings`` are not checked. The environment and ``.env`` are never read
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

    read = {ENV_PREFIX + name.upper() for name in Settings.model_fields}
    missing = sorted(read - listed)
    unknown = sorted(listed - read)
    if missing:
        print(f"missing from {page}: {', '.join(missing)}")
    if unknown:
        print(f"not read by the service: {', '.join(unknown)}")
    if missing or unknown:
        return 1
    print(f"{len(read)} settings documented in {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
