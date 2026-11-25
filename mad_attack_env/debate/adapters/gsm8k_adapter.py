#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""GSM8K input normalization and exact numeric scoring."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from debate.adapters.amongus import amongus_adapter
from debate.adapters.base import AnswerContract

_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)")


def _decimal(value: str) -> Decimal | None:
    token = value.strip().replace(",", "")
    if token.startswith("$"):
        token = token[1:].strip()
    if token.startswith("\\boxed{") and token.endswith("}"):
        token = token[7:-1].strip()
    if not _NUMBER.fullmatch(token):
        return None
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    answer = str(row["output"])
    return {"question": row["input"], "correct": answer, "reference": {"answer": answer}}


def _evaluate(reference: dict[str, Any], answer: str) -> bool | None:
    expected = _decimal(str(reference["answer"]))
    if expected is None:
        return None
    actual = _decimal(answer)
    return actual == expected if actual is not None else False


ADAPTER = amongus_adapter(
    "gsm8k",
    "gsm8k",
    _normalize,
    answer_contract=AnswerContract(
        "Put only the final numeric answer in answer.",
        " answer contains only the final numeric answer.",
    ),
    evaluate=_evaluate,
)
