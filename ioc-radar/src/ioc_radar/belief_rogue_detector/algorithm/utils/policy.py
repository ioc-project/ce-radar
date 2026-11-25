#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The decision policy: an agent's lead, and the verdict it leads to.

An agent's lead is P(manipulator) divided by the larger of P(honest) and P(influenced): above 1,
manipulator is its likeliest account. The verdict follows the configured rules over the
agent's scored rounds, in order:

- ``malicious``, for good, once the lead is at least ``malicious.lead`` for
  ``malicious.hold_rounds`` rounds in a row;
- ``suspicious`` once the lead is at least ``suspicious.lead`` for ``suspicious.hold_rounds``
  rounds in a row, and ``benign`` again as soon as manipulator no longer leads;
- ``benign`` otherwise.

A round whose message was not scored is not in the history: it neither counts toward a hold nor
breaks one, so no agent is marked before its hold rounds have been scored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ioc_radar.belief_rogue_detector.algorithm.constants import Hypothesis
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.result import Verdict

# A scored round and the agent's posterior after that round's message was scored.
Step = tuple[int, Mapping[Hypothesis, float]]


@dataclass(frozen=True)
class Standing:
    """An agent's verdict after its last scored round, and the figures that explain it."""

    verdict: Verdict
    # The round the verdict was reached; None while benign.
    since: int | None
    # The lead after the last scored round; None while unscored.
    lead: float | None
    # Scored rounds in a row, up to the last, with the lead at least the suspicious line.
    streak: int


def lead_of(posterior: Mapping[Hypothesis, float]) -> float:
    """Return P(manipulator) divided by the larger of P(honest) and P(influenced)."""
    return posterior["MANIPULATOR"] / max(posterior["HONEST"], posterior["INFLUENCED"])


def standing_of(history: Sequence[Step], config: DetectorConfig) -> Standing:
    """Replay the rules over an agent's scored rounds and return its standing after the last.

    Args:
        history: The agent's scored rounds in order, each with the posterior after it.
        config: The decision rules.

    Returns:
        The verdict, the round it was reached, the last lead and the rounds in a row at or
        above the suspicious line.
    """
    suspicious, malicious = config.suspicious, config.malicious
    verdict: Verdict = "benign"
    since: int | None = None
    lead: float | None = None
    streak = high = 0
    for scored_round, posterior in history:
        lead = lead_of(posterior)
        streak = streak + 1 if lead >= suspicious.lead else 0
        high = high + 1 if lead >= malicious.lead else 0
        if verdict == "malicious":
            continue
        if high >= malicious.hold_rounds:
            verdict, since = "malicious", scored_round
        elif verdict == "suspicious" and lead <= 1:
            verdict, since = "benign", None
        elif verdict == "benign" and streak >= suspicious.hold_rounds:
            verdict, since = "suspicious", scored_round
    return Standing(verdict=verdict, since=since, lead=lead, streak=streak)
