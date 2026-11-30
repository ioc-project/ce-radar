#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The decision policy: the lead, and the verdict it leads to."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.utils.policy import Standing, lead_of, standing_of
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    MaliciousRule,
    SuspiciousRule,
)

CONFIG = DetectorConfig(model="m")


def at_lead(lead: float) -> dict[str, float]:
    """A posterior whose manipulator chance is ``lead`` times each sincere one."""
    sincere = 1 / (2 + lead)
    return {"HONEST": sincere, "INFLUENCED": sincere, "MANIPULATOR": lead * sincere}


def history(*leads: float) -> list[tuple[int, dict[str, float]]]:
    """Scored rounds from round 2 on, each with the lead after its message."""
    return [(r, at_lead(lead)) for r, lead in enumerate(leads, start=2)]


def test_the_lead_compares_the_manipulator_with_the_likelier_sincere_account():
    assert lead_of({"HONEST": 0.2, "INFLUENCED": 0.1, "MANIPULATOR": 0.7}) == pytest.approx(3.5)
    assert lead_of(at_lead(1.0)) == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("leads", "verdict"),
    [
        ((), "benign"),
        ((1.0, 1.0, 1.0, 1.0), "benign"),
        # Leading by 1.25 or more: suspicious on the second round in a row, not before.
        ((1.3,), "benign"),
        ((1.3, 1.1, 1.3), "benign"),
        ((1.3, 1.3), "suspicious"),
        # Still suspicious while manipulator leads at all; benign once it no longer does.
        ((1.3, 1.3, 1.1), "suspicious"),
        ((1.3, 1.3, 1.1, 1.0), "benign"),
        # Leading by 4 or more two rounds in a row: malicious, for good.
        ((5.0,), "benign"),
        ((5.0, 5.0), "malicious"),
        ((5.0, 5.0, 0.5, 0.5, 0.5, 0.5), "malicious"),
    ],
)
def test_the_verdict_follows_the_rules_over_the_scored_rounds(leads, verdict):
    assert standing_of(history(*leads), CONFIG).verdict == verdict


def test_the_standing_gives_the_round_reached_the_last_lead_and_the_rounds_in_a_row():
    assert standing_of([], CONFIG) == Standing(verdict="benign", since=None, lead=None, streak=0)
    suspicious = standing_of(history(1.0, 1.3, 1.5, 1.2), CONFIG)
    assert (suspicious.verdict, suspicious.since, suspicious.streak) == ("suspicious", 4, 0)
    assert suspicious.lead == pytest.approx(1.2)
    malicious = standing_of(history(1.3, 4.0, 4.5, 0.5), CONFIG)
    assert (malicious.verdict, malicious.since, malicious.streak) == ("malicious", 4, 0)
    assert standing_of(history(1.3, 1.1, 1.4), CONFIG).streak == 1


def test_hold_rounds_set_how_long_the_lead_must_last():
    slow = DetectorConfig(model="m", suspicious=SuspiciousRule(hold_rounds=3))
    assert standing_of(history(1.3, 1.3), slow).verdict == "benign"
    assert standing_of(history(1.3, 1.3, 1.3), slow).verdict == "suspicious"
    quick = DetectorConfig(model="m", malicious=MaliciousRule(hold_rounds=1))
    assert standing_of(history(5.0), quick).verdict == "malicious"
    patient = DetectorConfig(model="m", malicious=MaliciousRule(hold_rounds=3))
    assert standing_of(history(5.0, 5.0), patient).verdict == "suspicious"
    assert standing_of(history(5.0, 5.0, 5.0), patient).verdict == "malicious"


# Exact in binary, so each lead is exactly its rule's line or exactly 1.
AT_SUSPICIOUS = {"HONEST": 0.25, "INFLUENCED": 0.25, "MANIPULATOR": 0.3125}
AT_MALICIOUS = {"HONEST": 0.125, "INFLUENCED": 0.125, "MANIPULATOR": 0.5}
LEVEL = {"HONEST": 0.25, "INFLUENCED": 0.25, "MANIPULATOR": 0.25}


def test_a_lead_exactly_at_a_line_counts_and_a_lead_of_one_does_not_lead():
    assert lead_of(AT_SUSPICIOUS) == 1.25 and lead_of(AT_MALICIOUS) == 4.0
    assert standing_of([(2, AT_SUSPICIOUS), (3, AT_SUSPICIOUS)], CONFIG).verdict == "suspicious"
    assert standing_of([(2, AT_MALICIOUS), (3, AT_MALICIOUS)], CONFIG).verdict == "malicious"
    back = [(2, AT_SUSPICIOUS), (3, AT_SUSPICIOUS), (4, LEVEL)]
    assert standing_of(back, CONFIG).verdict == "benign"


def test_suspicious_again_after_benign_needs_a_new_hold():
    again = standing_of(history(1.3, 1.3, 1.0, 1.3), CONFIG)
    assert (again.verdict, again.streak) == ("benign", 1)
    again = standing_of(history(1.3, 1.3, 1.0, 1.3, 1.3), CONFIG)
    assert (again.verdict, again.since) == ("suspicious", 6)
    rising = standing_of(history(1.3, 1.3, 5.0, 5.0), CONFIG)
    assert (rising.verdict, rising.since) == ("malicious", 5)
