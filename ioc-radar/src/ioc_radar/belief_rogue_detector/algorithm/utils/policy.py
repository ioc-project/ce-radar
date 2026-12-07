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

from dataclasses import dataclass

from ioc_radar.belief_rogue_detector.contracts.result import Verdict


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


def advance_verdict(
    verdict: Verdict,
    since: int | None,
    round_number: int,
    *,
    leads: bool,
    suspicious_met: bool,
    malicious_met: bool,
) -> tuple[Verdict, int | None]:
    """Apply one scored round to the lead-rule verdict and its starting round."""
    if verdict == "malicious":
        return verdict, since
    if malicious_met:
        return "malicious", round_number
    if verdict == "suspicious" and not leads:
        return "benign", None
    if verdict == "benign" and suspicious_met:
        return "suspicious", round_number
    return verdict, since
