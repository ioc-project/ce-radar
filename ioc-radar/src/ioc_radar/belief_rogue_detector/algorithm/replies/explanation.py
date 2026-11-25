#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The explainer reply: the verdicts explained, and each agent's turn, behaviour and key rounds."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.llm.schema import Reply, strict_schema


def explainer_schema(labels: Sequence[str]) -> dict[str, Any]:
    """Build the explainer reply's schema: the explanation, and each agent's texts.

    Args:
        labels: Labels of the agents the explanation covers.

    Returns:
        The named strict schema.
    """
    return strict_schema(ExplainerReply, "verdict_explanation", labels)


class AgentExplanation(Reply):
    """One agent's texts: its turn, its behaviour, and its key rounds' whys.

    Each why says why one of its key rounds moved its P(manipulator).
    """

    round_summary: str = ""
    latent_behaviour: str = ""
    # A list rather than an object keyed by round: a strict schema names every key.
    key_rounds: list[KeyRoundWhy] = Field(default_factory=list)


class KeyRoundWhy(Reply):
    """Why one key round's turn moved the agent's P(manipulator), and the same in brief."""

    round: int
    why: str
    # A phrase following "in round N it", listed with the round's change in the behaviour.
    brief: str = ""
    # The message whose claim the why names, and how the round's turn reacted to it; empty
    # when the why names none.
    peer_message: str = ""
    reaction: str = ""


class ExplainerReply(Reply):
    """The explanation, and each agent's texts under its label, unparsed."""

    entry: ClassVar[type[Reply]] = AgentExplanation
    explanation: str
    agents: dict[str, Any] = Field(default_factory=dict)


# Each model above refers to models defined after it.
AgentExplanation.model_rebuild()
