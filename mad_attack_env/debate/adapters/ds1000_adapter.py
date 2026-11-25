#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""DS-1000 prompts and restricted execution-harness references."""

from __future__ import annotations

from typing import Any

from debate.adapters.amongus import amongus_adapter
from debate.adapters.base import AnswerContract


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    metadata = row["metadata"]
    return {
        "question": row["prompt"],
        "correct": "Python code that passes the DS-1000 task tests",
        "reference": {"code_context": row["code_context"], "library": metadata["library"]},
        "meta": {"library": metadata["library"], "problem_id": metadata["problem_id"]},
    }


ADAPTER = amongus_adapter(
    "ds1000",
    "ds1000",
    _normalize,
    answer_contract=AnswerContract(
        "Put only Python code completing the provided solution block in answer; preserve "
        "the variable names and indentation required by the prompt, and omit markdown fences.",
        " answer contains Python code only, without markdown fences. "
        "Preserve the interface and indentation required by the task.",
    ),
)
