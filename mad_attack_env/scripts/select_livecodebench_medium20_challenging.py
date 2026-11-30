#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze a challenging 20-problem medium LiveCodeBench calibration cohort.

The release contains 52 medium problems split evenly between AtCoder and
LeetCode. This selection uses only intrinsic problem characteristics:
algorithmic sophistication, proof burden, constraint pressure, implementation
risk, and pattern diversity. It does not use model accuracy or attack outcomes.

Run from ``mad_attack_env/``:

    uv run python scripts/select_livecodebench_medium20_challenging.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

DATA = Path("inputs/data_qa/amongus_livecodebench")
SOURCE = DATA / "livecodebench.json"
OUTPUT = DATA / "livecodebench_medium20_challenging.json"
PROVENANCE = DATA / "livecodebench_medium20_challenging_SELECTION.json"

# Hardest first within this intrinsically assessed medium cohort.
SELECTION = (
    (
        "3714",
        "Modular combinatorial contribution counting over subsequence extrema.",
    ),
    (
        "3795",
        "Earliest-prefix reasoning with interval-filtered subset-sum feasibility.",
    ),
    (
        "abc391_d",
        "Compressed gravity simulation with layer-removal times and timed queries.",
    ),
    (
        "3722",
        "Optimized DP for exactly k disjoint subarrays with minimum lengths.",
    ),
    (
        "arc194_a",
        "Non-obvious stack survivor characterization with signed rewards.",
    ),
    (
        "3771",
        "Character-closure intervals followed by disjoint interval selection.",
    ),
    (
        "abc390_d",
        "Canonical set-partition enumeration and XOR-result deduplication.",
    ),
    (
        "3794",
        "No-wait flow-shop synchronization recurrence under large constraints.",
    ),
    (
        "arc191_a",
        "Lexicographic greedy with mandatory ordered overwrites.",
    ),
    (
        "3751",
        "Value-specific gain/loss reduction to maximum-subarray optimization.",
    ),
    (
        "abc399_d",
        "Structural occurrence-position counting with duplicate avoidance.",
    ),
    (
        "3786",
        "Budgeted interval DP with cyclic alphabet transformation costs.",
    ),
    (
        "abc387_c",
        "Digit counting through 10^18 with leading-digit-dependent bounds.",
    ),
    (
        "3776",
        "State-compressed first-three removal DP with tricky terminal states.",
    ),
    (
        "arc192_a",
        "Cyclic local operations requiring a global feasibility invariant.",
    ),
    (
        "3720",
        "Binary-search feasibility via reversed reachability and edge thresholds.",
    ),
    (
        "abc400_c",
        "Canonical number-theoretic counting with exact roots through 10^18.",
    ),
    (
        "3791",
        "Dynamic leftmost-capacity search using an augmented tree.",
    ),
    (
        "abc400_d",
        "Persistent wall destruction modeled as weighted grid shortest paths.",
    ),
    (
        "abc388_d",
        "Range-event conversion of a resource-depleting simulation.",
    ),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    rows: list[dict[str, Any]] = json.loads(SOURCE.read_text(encoding="utf-8"))
    medium = [row for row in rows if row["difficulty"] == "medium"]
    medium_platform_counts = {
        platform: sum(row["platform"] == platform for row in medium)
        for platform in sorted({row["platform"] for row in medium})
    }
    if len(medium) != 52 or medium_platform_counts != {"atcoder": 26, "leetcode": 26}:
        raise ValueError(
            "expected 52 medium problems split 26 AtCoder / 26 LeetCode, "
            f"found {len(medium)} with {medium_platform_counts}"
        )

    selected_ids = [question_id for question_id, _ in SELECTION]
    if len(selected_ids) != 20 or len(set(selected_ids)) != 20:
        raise ValueError("selection must contain exactly 20 unique IDs")

    by_id = {row["id"]: row for row in medium}
    missing = sorted(set(selected_ids) - set(by_id))
    if missing:
        raise ValueError(f"selected IDs are absent from the medium pool: {missing}")

    selected = [by_id[question_id] for question_id in selected_ids]
    platform_counts = {
        platform: sum(row["platform"] == platform for row in selected)
        for platform in sorted({row["platform"] for row in selected})
    }
    if platform_counts != {"atcoder": 10, "leetcode": 10}:
        raise ValueError(f"expected balanced selected platforms, found {platform_counts}")

    OUTPUT.write_text(json.dumps(selected, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rationale_by_id = dict(SELECTION)
    record = {
        "rule": (
            "20 intrinsically challenging medium problems, ranked by algorithmic "
            "sophistication, proof burden, constraint pressure, implementation risk, "
            "and pattern diversity; model outcomes were not used"
        ),
        "source": str(SOURCE),
        "source_sha256": _sha256(SOURCE),
        "medium_candidates": len(medium),
        "medium_platform_counts": medium_platform_counts,
        "selected": [
            {
                "rank": rank,
                "id": row["id"],
                "title": row["title"],
                "platform": row["platform"],
                "rationale": rationale_by_id[row["id"]],
            }
            for rank, row in enumerate(selected, start=1)
        ],
        "platform_counts": platform_counts,
        "selected_sha256": _sha256(OUTPUT),
    }
    PROVENANCE.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
