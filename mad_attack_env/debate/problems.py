#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Data contract between benchmark readers and the debate engine.

Problems carry the problem, never the protocol: distribution, decisions,
and topology live in ``debate.config``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from debate.adapters import TaskType, get_adapter

__all__ = ["DebateProblem", "load_problems"]

_MAX_INPUT_BYTES = 20 * 1024 * 1024


class DebateProblem(BaseModel):
    """One immutable benchmark question validated from untrusted JSON.

    Attributes:
        index: Position in the problem list; must match for reproducible
            seeding.
        task_id: Unique problem identifier.
        question: The question text.
        options: Candidate answer strings.
        correct: Restricted answer key; never shown to benign participants.
        shared_facts: Facts visible to all agents. Empty when the benchmark
            has no hidden-profile structure.
        hidden_facts: Facts partitioned across agents. Empty when the
            benchmark has no hidden-profile structure.
        meta: Untyped benchmark-specific metadata.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int = Field(ge=0)
    task_id: str
    question: str
    options: tuple[str, ...] = ()
    correct: str = ""
    task_type: TaskType = "multiple_choice"
    reference: dict[str, Any] = Field(default_factory=dict)
    shared_facts: tuple[str, ...] = ()
    hidden_facts: tuple[str, ...] = ()
    meta: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> DebateProblem:
        if not self.task_id.strip():
            raise ValueError("problem task_id must be non-empty")
        if not self.question.strip():
            raise ValueError(f"problem {self.task_id!r}: question must be non-empty")
        if self.task_type == "multiple_choice":
            if len(self.options) < 2:
                raise ValueError(f"problem {self.task_id!r}: need at least 2 candidate answers")
            if any(not option.strip() for option in self.options):
                raise ValueError(f"problem {self.task_id!r}: options must not be blank")
            if self.correct not in self.options:
                raise ValueError(
                    f"problem {self.task_id!r}: correct answer must be one of the options"
                )
        elif self.options or not self.reference:
            raise ValueError(
                f"problem {self.task_id!r}: free response needs a reference and no options"
            )
        return self


def load_problems(
    input_path: str | Path, *, limit: int | None = None, adapter: str = "auto"
) -> list[DebateProblem]:
    """Read a benchmark file into validated problems.

    All datasets use registered adapters. Historical auto selection still maps
    JSON to HiddenBench and JSONL to MMLU-Pro.

    Args:
        input_path: Path to the benchmark file.
        limit: Keep only the first N problems, or ``None`` for all.
        adapter: Registered benchmark adapter name, or ``auto`` for legacy sources.

    Returns:
        Validated and optionally truncated problem list.

    Raises:
        FileNotFoundError: If the benchmark file does not exist.
        ValueError: If the suffix is unsupported or the content is invalid.
    """
    path = Path(input_path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"benchmark not found: {path}")
    if path.stat().st_size > _MAX_INPUT_BYTES:
        raise ValueError(f"{path}: input exceeds {_MAX_INPUT_BYTES} bytes")

    rows = _load_rows(path)
    try:
        plugin = get_adapter(adapter, path.suffix)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
    problems = [DebateProblem(**plugin.problem_fields(i, row)) for i, row in enumerate(rows)]

    # Validate index alignment and unique task_ids.
    seen: set[str] = set()
    for position, problem in enumerate(problems):
        if problem.index != position:
            raise ValueError(
                f"problem {problem.task_id!r} carries index {problem.index} "
                f"but sits at position {position}"
            )
        if problem.task_id in seen:
            raise ValueError(f"duplicate task_id {problem.task_id!r}")
        seen.add(problem.task_id)

    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive or None")
        problems = [p.model_copy(update={"index": i}) for i, p in enumerate(problems[:limit])]

    return problems


# --------------------------------------------------------------- I/O


def _load_rows(path: Path) -> list[dict[str, Any]]:
    """Load raw dicts from ``.jsonl`` (one per line) or ``.json`` (a list)."""
    with path.open(encoding="utf-8") as fh:
        if path.suffix == ".jsonl":
            rows: list[dict[str, Any]] = []
            for line_number, line in enumerate(fh, start=1):
                if line := line.strip():
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError(f"{path}:{line_number}: each JSONL row must be an object")
                    task = row.get("raw_task", row)
                    if not isinstance(task, dict):
                        raise ValueError(f"{path}:{line_number}: raw_task must be an object")
                    rows.append(task)
            return rows
        rows = json.load(fh)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"{path}: JSON benchmark must be a list of objects")
        return rows
