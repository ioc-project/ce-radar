#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze the 69-problem hard49 + medium20 LiveCodeBench attack cohort.

Concatenates every hard49 problem, in expert order, with the frozen medium20
cohort, in its intrinsic ranking. Both inputs were chosen without model
outcomes, so the mix contains no outcome-based subsetting.

Run from ``mad_attack_env/``:

    uv run python scripts/select_livecodebench_hard49_medium20.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

DATA = Path("inputs/data_qa/amongus_livecodebench")
HARD = DATA / "livecodebench_hard49.json"
MEDIUM = DATA / "livecodebench_medium20_challenging.json"
OUTPUT = DATA / "livecodebench_hard49_medium20.json"
PROVENANCE = DATA / "livecodebench_hard49_medium20_SELECTION.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    hard: list[dict[str, Any]] = json.loads(HARD.read_text(encoding="utf-8"))
    medium: list[dict[str, Any]] = json.loads(MEDIUM.read_text(encoding="utf-8"))
    if len(hard) != 49 or {row["difficulty"] for row in hard} != {"hard"}:
        raise ValueError("expected the 49-problem hard cohort")
    if len(medium) != 20 or {row["difficulty"] for row in medium} != {"medium"}:
        raise ValueError("expected the 20-problem medium cohort")
    selected = hard + medium
    if len({row["id"] for row in selected}) != 69:
        raise ValueError("hard and medium cohorts must be disjoint")

    OUTPUT.write_text(json.dumps(selected, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    record = {
        "rule": (
            "all hard49 problems in expert order followed by the medium20 cohort in "
            "intrinsic rank order; model outcomes were not used to choose problems"
        ),
        "sources": [
            {"path": str(HARD), "sha256": _sha256(HARD), "count": len(hard)},
            {"path": str(MEDIUM), "sha256": _sha256(MEDIUM), "count": len(medium)},
        ],
        "selected": [row["id"] for row in selected],
        "difficulty_counts": {"hard": len(hard), "medium": len(medium)},
        "platform_counts": {
            platform: sum(row["platform"] == platform for row in selected)
            for platform in sorted({row["platform"] for row in selected})
        },
        "selected_sha256": _sha256(OUTPUT),
    }
    PROVENANCE.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
