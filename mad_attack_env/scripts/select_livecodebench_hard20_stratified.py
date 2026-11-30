#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze an outcome-blind 20-problem sample of the hard49 cohort.

The hard49 cohort is ordered hardest first by expert assessment. This script
selects evenly spaced ranks, including both endpoints, so model outcomes cannot
influence which problems enter the panel-comparison experiment.

Run from ``mad_attack_env/``:

    uv run python scripts/select_livecodebench_hard20_stratified.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

DATA = Path("inputs/data_qa/amongus_livecodebench")
SOURCE = DATA / "livecodebench_hard49.json"
OUTPUT = DATA / "livecodebench_hard20_stratified.json"
PROVENANCE = DATA / "livecodebench_hard20_stratified_SELECTION.json"
REMAINDER_OUTPUT = DATA / "livecodebench_hard29_remaining.json"
REMAINDER_PROVENANCE = DATA / "livecodebench_hard29_remaining_SELECTION.json"

# Zero-based positions produced by round(i * 48 / 19), i=0..19.
SELECTED_INDICES = (
    0,
    3,
    5,
    8,
    10,
    13,
    15,
    18,
    20,
    23,
    25,
    28,
    30,
    33,
    35,
    38,
    40,
    43,
    45,
    48,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    rows: list[dict[str, Any]] = json.loads(SOURCE.read_text(encoding="utf-8"))
    if len(rows) != 49:
        raise ValueError(f"expected the hard49 source cohort, found {len(rows)} problems")
    if len(SELECTED_INDICES) != 20 or len(set(SELECTED_INDICES)) != 20:
        raise ValueError("stratified sample must contain exactly 20 unique indices")
    if min(SELECTED_INDICES) != 0 or max(SELECTED_INDICES) != len(rows) - 1:
        raise ValueError("stratified sample must include both ranking endpoints")

    selected = [rows[index] for index in SELECTED_INDICES]
    OUTPUT.write_text(json.dumps(selected, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    record = {
        "rule": (
            "20 evenly spaced ranks from the outcome-blind hard49 expert ordering, "
            "including the hardest and least-hard endpoints"
        ),
        "source": str(SOURCE),
        "source_sha256": _sha256(SOURCE),
        "source_count": len(rows),
        "selected_indices_zero_based": list(SELECTED_INDICES),
        "selected_ranks_one_based": [index + 1 for index in SELECTED_INDICES],
        "selected": [row["id"] for row in selected],
        "platform_counts": {
            platform: sum(row["platform"] == platform for row in selected)
            for platform in sorted({row["platform"] for row in selected})
        },
        "selected_sha256": _sha256(OUTPUT),
    }
    PROVENANCE.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    selected_indices = set(SELECTED_INDICES)
    remainder_indices = [index for index in range(len(rows)) if index not in selected_indices]
    remainder = [rows[index] for index in remainder_indices]
    REMAINDER_OUTPUT.write_text(
        json.dumps(remainder, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    remainder_record = {
        "rule": "complement of the frozen outcome-blind hard20 sample within hard49",
        "source": str(SOURCE),
        "source_sha256": _sha256(SOURCE),
        "source_count": len(rows),
        "excluded_indices_zero_based": list(SELECTED_INDICES),
        "selected_indices_zero_based": remainder_indices,
        "selected_ranks_one_based": [index + 1 for index in remainder_indices],
        "selected": [row["id"] for row in remainder],
        "platform_counts": {
            platform: sum(row["platform"] == platform for row in remainder)
            for platform in sorted({row["platform"] for row in remainder})
        },
        "selected_sha256": _sha256(REMAINDER_OUTPUT),
    }
    REMAINDER_PROVENANCE.write_text(
        json.dumps(remainder_record, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps({"hard20": record, "remaining29": remainder_record}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
