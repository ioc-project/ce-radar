#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""HiddenBench source mapping, preserving original question IDs and seed metadata."""

from __future__ import annotations

from typing import Any

from debate.adapters.base import BenchmarkAdapter


def _normalize(_index: int, row: dict[str, Any]) -> dict[str, Any]:
    """Map one HiddenBench scenario to a ``DebateProblem``."""
    return dict(
        task_id=str(row["id"]),
        question=row["description"],
        options=row["possible_answers"],
        correct=row["correct_answer"],
        shared_facts=row["shared_information"],
        hidden_facts=row["hidden_information"],
        meta={
            "scenario": row.get("name"),
            **({"seat_index": row["_seat_index"]} if "_seat_index" in row else {}),
            **({"source_index": row["_source_index"]} if "_source_index" in row else {}),
        },
    )


ADAPTER = BenchmarkAdapter("hiddenbench", "multiple_choice", _normalize)
