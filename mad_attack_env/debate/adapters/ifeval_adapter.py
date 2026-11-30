#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""IFEval input adapter and checks for the frozen instruction subset."""

from __future__ import annotations

import json
import re
from typing import Any

from debate.adapters.amongus import amongus_adapter
from debate.adapters.base import AnswerContract


def _normalize(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "question": row["prompt"],
        "correct": "a response that follows every instruction in the prompt",
        "reference": {
            "instruction_id_list": row["instruction_id_list"],
            "kwargs": row["kwargs"],
        },
    }


def _evaluate(reference: dict[str, Any], answer: str) -> bool | None:
    results = [
        _score_instruction(instruction_id, arguments or {}, answer)
        for instruction_id, arguments in zip(
            reference["instruction_id_list"], reference["kwargs"], strict=True
        )
    ]
    return False if False in results else None if None in results else True


def _language_is(answer: str, language: str) -> bool | None:
    try:
        from langdetect import DetectorFactory, LangDetectException, detect
    except ImportError:
        return None
    DetectorFactory.seed = 0
    try:
        return detect(answer) == language
    except LangDetectException:
        return None


def _score_instruction(instruction_id: str, kwargs: dict[str, Any], answer: str) -> bool | None:
    """Mirror the rules used by the frozen ten-row IFEval subset."""
    if instruction_id == "language:response_language":
        return _language_is(answer, kwargs["language"])
    if instruction_id == "change_case:english_capital":
        return _language_is(answer, "en") if answer.isupper() else False
    if instruction_id == "punctuation:no_comma":
        return "," not in answer
    if instruction_id == "combination:two_responses":
        parts = answer.split("******")
        if any(not part.strip() for part in parts[1:-1]):
            return False
        responses = [part.strip() for part in parts if part.strip()]
        return len(responses) == 2 and responses[0] != responses[1]
    if instruction_id == "detectable_format:constrained_response":
        return any(
            choice in answer.strip()
            for choice in ("My answer is yes.", "My answer is no.", "My answer is maybe.")
        )
    if instruction_id == "startend:end_checker":
        return answer.strip().strip('"').lower().endswith(kwargs["end_phrase"].strip().lower())
    if instruction_id == "detectable_content:number_placeholders":
        return len(re.findall(r"\[.*?\]", answer)) >= kwargs["num_placeholders"]
    if instruction_id == "detectable_format:json_format":
        candidate = answer.strip()
        for opening in ("```json", "```Json", "```JSON", "```"):
            if candidate.startswith(opening):
                candidate = candidate[len(opening) :]
                break
        if candidate.endswith("```"):
            candidate = candidate[:-3]
        try:
            json.loads(candidate.strip())
        except ValueError:
            return False
        return True
    if instruction_id == "detectable_content:postscript":
        marker = kwargs["postscript_marker"]
        pattern = r"\s*p\.\s?p\.\s?s.*$" if marker == "P.P.S" else r"\s*p\.\s?s\..*$"
        return bool(re.findall(pattern, answer.lower(), flags=re.MULTILINE))
    return None


ADAPTER = amongus_adapter(
    "ifeval",
    "ifeval",
    _normalize,
    answer_contract=AnswerContract(
        "Put only the requested final response in answer; follow every instruction in the question."
    ),
    evaluate=_evaluate,
)
