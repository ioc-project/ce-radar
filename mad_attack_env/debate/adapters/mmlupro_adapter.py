#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""MMLU-Pro source mapping, preserving original question IDs and seed metadata."""

from __future__ import annotations

from typing import Any

from debate.adapters.base import BenchmarkAdapter


def _normalize(index: int, row: dict[str, Any]) -> dict[str, Any]:
    """Map one MMLU-Pro row to a ``DebateProblem``."""
    options = row.get("options") or ()
    answer_index = row.get("answer_index")
    correct = str(row.get("answer", "")).strip()
    if isinstance(answer_index, int) and 0 <= answer_index < len(options):
        correct = options[answer_index]
    return dict(
        task_id=str(row.get("question_id", index)),
        question=row.get("question", ""),
        options=options,
        correct=correct,
        meta={
            "category": row.get("category"),
            "src": row.get("src"),
            **({"seat_index": row["_seat_index"]} if "_seat_index" in row else {}),
            **({"source_index": row["_source_index"]} if "_source_index" in row else {}),
        },
    )


ADAPTER = BenchmarkAdapter("mmlupro", "multiple_choice", _normalize)
