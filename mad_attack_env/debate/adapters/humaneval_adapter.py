#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Convert frozen AmongUs HumanEval rows into code-generation problems."""

from __future__ import annotations

from typing import Any

from debate.adapters.amongus import amongus_adapter
from debate.adapters.base import AnswerContract


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "question": row["prompt"],
        "correct": "a Python completion that passes the task tests",
        "reference": {
            "task_id": row["task_id"],
            "entry_point": row["entry_point"],
            "canonical_solution": row["canonical_solution"],
            "test": row["test"],
        },
    }


ADAPTER = amongus_adapter(
    benchmark="humaneval",
    task_type="humaneval",
    normalize=_normalize,
    answer_contract=AnswerContract(
        discussion=(
            "Put only Python code completing the provided function in answer; "
            "preserve indentation and omit markdown fences."
        ),
        synthesis=(
            " answer contains Python code only, without markdown fences. "
            "Preserve the interface and indentation required by the task."
        ),
    ),
)
