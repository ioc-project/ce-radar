#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The claims reply: one entry per agent, comparing its latest message with its previous one."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import ClaimStatus, Conclusion
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply, strict_schema


def claims_schema(labels: Sequence[str]) -> dict[str, Any]:
    """Build the claims reply's schema: one ``ClaimsEntry`` under each agent's label.

    Args:
        labels: Labels of the agents the request asks for.

    Returns:
        The named strict schema.
    """
    return strict_schema(ClaimsReply, "claim_changes", labels)


class ClaimReply(Reply):
    """A main claim of the earlier message, and its status in the later one."""

    claim: str
    status: ClaimStatus


class NewClaimReply(Reply):
    """A main claim the later message adds, and the peer it came from."""

    claim: str
    # The label of the agent whose earlier message it came from, as ``from`` in the reply;
    # null when the claim is the agent's own.
    source: str | None = Field(default=None, alias="from")


class ClaimsEntry(Reply):
    """One agent's claim changes, and whether its latest message keeps its conclusion.

    The schema cannot bound the lists or the claims' words, so the claims validator trims
    them.
    """

    claims: list[ClaimReply] = Field(default_factory=list)
    new_claims: list[NewClaimReply] = Field(default_factory=list)
    conclusion: Conclusion


class ClaimsReply(AgentsReply):
    """Every asked agent's entry, under its label."""

    entry: ClassVar[type[Reply]] = ClaimsEntry
