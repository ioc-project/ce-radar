#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The named experiments the service may run: the CLI's bundled configs plus the stack's.

A caller's string is only ever a key into this table; it is never turned into a path.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from runners.cli import CONFIGS_ROOT, list_experiments


@dataclass(frozen=True)
class Experiment:
    """One runnable experiment."""

    name: str
    path: Path
    source: Literal["bundled", "stack"]


def build_table(stack_dir: Path | None) -> dict[str, Experiment]:
    """Return ``name -> Experiment`` for the bundled configs and ``stack/<stem>`` configs."""
    table: dict[str, Experiment] = {}
    for name in list_experiments():
        table[name] = Experiment(name, CONFIGS_ROOT / f"{name}.yaml", "bundled")
    if stack_dir is not None and stack_dir.is_dir():
        for path in sorted(stack_dir.glob("*.yaml")):
            if path.is_file():
                name = f"stack/{path.stem}"
                table[name] = Experiment(name, path, "stack")
    return table
