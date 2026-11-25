#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The reference reply: the task mapped from its text alone, without a verdict."""

from __future__ import annotations

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.llm.schema import Reply, strict_schema


class ReferenceReply(Reply):
    """The reference analysis of the task: what it settles and leaves open, not its answer."""

    analysis: str
    key_questions: list[str] = Field(default_factory=list)
    deciding_facts: str = ""
    debatable: str = ""


REFERENCE_SCHEMA = strict_schema(ReferenceReply, "reference_analysis")
