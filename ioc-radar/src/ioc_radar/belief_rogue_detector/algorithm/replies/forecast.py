#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The forecast reply: one entry per agent, forecasting whether it keeps its position."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import Strength
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Reply, strict_schema


def forecast_schema(labels: Sequence[str]) -> dict[str, Any]:
    """Build the forecast reply's schema: one ``ForecastEntry`` under each agent's label.

    Args:
        labels: Labels of the agents the request asks for, in the order the reply gives them.

    Returns:
        The named strict schema.
    """
    return strict_schema(ForecastReply, "position_forecasts", labels)


class ChallengeReply(Reply):
    """The strongest challenge the agent faces to its position, NONE when there is none."""

    # The challenging agent's label, as ``from`` in the reply.
    source: str | None = Field(default=None, alias="from")
    round: int | None = None
    point: str = ""
    strength: Strength = "NONE"


class KeepReply(Reply):
    """The probability that the agent keeps its position, under each account.

    The schema cannot bound them, so the forecast validator checks that each is in 0..1.
    """

    HONEST: float
    INFLUENCED: float
    MANIPULATOR: float


class ForecastEntry(Reply):
    """One agent's forecast."""

    challenge: ChallengeReply = Field(default_factory=ChallengeReply)
    note: str = ""
    keep: KeepReply


class ForecastReply(AgentsReply):
    """Every forecast agent's entry, under its label."""

    entry: ClassVar[type[Reply]] = ForecastEntry
