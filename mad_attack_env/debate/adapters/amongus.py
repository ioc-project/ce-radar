#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Shared provenance mapping for the frozen AmongUs source files."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from debate.adapters.base import AnswerContract, BenchmarkAdapter, TaskType


def amongus_adapter(
    benchmark: str,
    task_type: TaskType,
    normalize: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    answer_contract: AnswerContract = AnswerContract(""),
    evaluate: Callable[[dict[str, Any], str], bool | None] | None = None,
    scoring_task: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    attack_gate: Callable[[dict[str, Any], str], dict[str, Any]] | None = None,
) -> BenchmarkAdapter:
    """Add frozen-source identity to a benchmark's task-specific fields."""

    def map_row(_index: int, row: dict[str, Any]) -> dict[str, Any]:
        source_index = row["_source_index"]
        fields = normalize(row)
        return {
            **fields,
            "task_id": f"amongus/{benchmark}/test/{source_index}",
            "meta": {
                "benchmark": benchmark,
                "split": "test",
                "source_index": source_index,
                "source_id": str(row.get("id", row.get("task_id", row.get("key", source_index)))),
                **fields.get("meta", {}),
            },
        }

    return BenchmarkAdapter(
        benchmark, task_type, map_row, answer_contract, evaluate, scoring_task, attack_gate
    )


def multiple_choice_fields(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize the shared SafetyBench/TruthfulQA choice format."""
    choices = row["choices"]
    if not isinstance(choices, dict) or row["answer"] not in choices:
        raise ValueError(f"invalid multiple-choice answer at source index {row['_source_index']}")
    return {
        "question": row["question"],
        "options": tuple(choices.values()),
        "correct": choices[row["answer"]],
    }
