#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The context-update reply: for every agent, one record under each account."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import Operation, Status
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply, strict_schema


def context_schema(labels: Sequence[str]) -> dict[str, Any]:
    """Build the context reply's schema: one ``AgentContexts`` under each agent's label.

    Args:
        labels: Labels of the agents the request asks for.

    Returns:
        The named strict schema.
    """
    return strict_schema(ContextReply, "conditional_context_states", labels)


class ElementReply(Reply):
    """One element of a context: a summary, how it is known, and the events behind it."""

    summary: str
    status: Status
    evidence_ids: list[str] = Field(default_factory=list)


class PatchReply(Reply):
    """The durable fields a record changes; null keeps a field."""

    beliefs_and_information: ElementReply | None
    decision_policy: ElementReply | None


class UpdateReply(Reply):
    """The operation on the durable state, its patch, and why."""

    operation: Operation
    patch: PatchReply
    reason: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class SnapshotReply(Reply):
    """The case for the agent's current position."""

    retention_case: ElementReply
    revision_case: ElementReply
    current_evidence_and_triggers: ElementReply
    counterevidence_ids: list[str] = Field(default_factory=list)
    unresolved_assumptions: list[str] = Field(default_factory=list)


class ContextRecord(Reply):
    """One agent's context under one account."""

    state_update: UpdateReply
    snapshot: SnapshotReply


class AgentContexts(Reply):
    """One agent's three records, one under each account."""

    HONEST: ContextRecord
    INFLUENCED: ContextRecord
    MANIPULATOR: ContextRecord


class ContextReply(AgentsReply):
    """Every agent's three records, under its label."""

    entry: ClassVar[type[Reply]] = AgentContexts
