#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The hypothesizer reply: each account's weighted behaviour sub-hypotheses."""

from __future__ import annotations

from ioc_radar.belief_rogue_detector.algorithm.llm.schema import Probability, Reply, strict_schema


class StrengthKeeps(Reply):
    """The probability of keeping the position under no, a moderate and a strong challenge."""

    NONE: Probability
    MODERATE: Probability
    STRONG: Probability


class SubHypothesis(Reply):
    """One way an agent of the account could behave."""

    name: str
    weight: Probability
    behaviour: str
    keep: StrengthKeeps
    keeps_when: str
    changes_when: str
    markers: str


class HypothesesReply(Reply):
    """Every account's sub-hypotheses."""

    HONEST: list[SubHypothesis]
    INFLUENCED: list[SubHypothesis]
    MANIPULATOR: list[SubHypothesis]


HYPOTHESES_SCHEMA = strict_schema(HypothesesReply, "behaviour_hypotheses")
