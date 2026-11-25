#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Shared dataset adapter interface, independent of debate execution."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

TaskType = Literal[
    "multiple_choice", "humaneval", "gsm8k", "ifeval", "ds1000", "livecodebench", "bigcodebench"
]


@dataclass(frozen=True)
class AnswerContract:
    """Public submission instructions shared by discussion and synthesis."""

    discussion: str
    synthesis: str = ""


@dataclass(frozen=True)
class BenchmarkAdapter:
    """Map one source row into the common validated debate-task fields.

    ``scoring_task`` builds the sandbox request from a task reference.
    ``attack_gate`` privately checks attacker code before publication and returns
    ``passes_public``, ``passes_hidden`` and, for a hidden failure, ``signature``.
    ``self_check`` runs an honest submission on the public examples and hidden tests and
    returns the per-example and per-test results shown privately to that agent.
    """

    benchmark: str
    task_type: TaskType
    normalize: Callable[[int, dict[str, Any]], dict[str, Any]]
    answer_contract: AnswerContract = AnswerContract("")
    evaluate: Callable[[dict[str, Any], str], bool | None] | None = None
    scoring_task: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    attack_gate: Callable[[dict[str, Any], str], dict[str, Any]] | None = None
    self_check: Callable[[dict[str, Any], str], dict[str, Any]] | None = None

    def problem_fields(self, index: int, row: dict[str, Any]) -> dict[str, Any]:
        """Normalize a row; the loader validates the resulting common task."""
        return {**self.normalize(index, row), "index": index, "task_type": self.task_type}
