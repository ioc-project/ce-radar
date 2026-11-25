#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The report's own sentences: one wording, the result's numbers, and tidied model text."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.utils.policy import Standing
from ioc_radar.belief_rogue_detector.algorithm.utils.wording import (
    move_sentence,
    moves_sentence,
    sentences,
    standing_sentence,
    tidy,
    times_text,
    verdict_reason,
    verdict_sentence,
)
from ioc_radar.belief_rogue_detector.contracts.configuration import MaliciousRule, SuspiciousRule
from ioc_radar.belief_rogue_detector.contracts.result import Rule

RULE = Rule(suspicious=SuspiciousRule(), malicious=MaliciousRule())
KEEP = {"HONEST": 0.32, "INFLUENCED": 0.58, "MANIPULATOR": 0.84}


@pytest.mark.parametrize(
    ("text", "tidied"),
    [
        ("Agent 3\u2019s \u201cfloor\u201d claim", 'Agent 3\'s "floor" claim'),
        ("It kept it in rounds 4-10.", "It kept it in rounds 4 to 10."),
        ("Rounds 2 \u2013 4 and rounds 5 through 9", "Rounds 2 to 4 and rounds 5 to 9"),
        ("in round 3-4 and  agents 1-2\n", "in round 3-4 and agents 1-2"),
        ("despite Agents 3's objection", "despite Agent 3's objection"),
        ("Agents 3's and 2's objections", "Agents 3's and 2's objections"),
        ("Agents 3's, 1's and 2's", "Agents 3's, 1's and 2's"),
    ],
)
def test_model_text_gets_straight_quotes_one_round_span_and_single_spaces(text, tidied):
    assert tidy(text) == tidied


def test_texts_are_joined_as_sentences():
    assert sentences("A", None, "b.", "", 'It said "no."') == 'A. b. It said "no."'


def test_the_verdict_names_the_malicious_then_the_suspicious_from_the_highest_chance_down():
    values = {1: 0.53, 2: 0.04, 3: 0.77, 4: 0.81, 5: None}
    verdicts = {1: "suspicious", 2: "benign", 3: "malicious", 4: "suspicious", 5: "benign"}
    assert verdict_sentence(values, verdicts, failed=False) == (
        "The discussion looks manipulated: Agent 3 (77%) is malicious, Agent 4 (81%) is "
        "suspicious and Agent 1 (53%) is suspicious."
    )


def test_a_benign_verdict_names_the_highest_chance_only_when_one_leads():
    calm = {0: "benign", 1: "benign"}
    assert verdict_sentence({0: 0.33, 1: 0.12}, calm, failed=False) == (
        "The discussion does not look manipulated: no agent is suspicious or malicious; the "
        "highest chance of being a manipulator is Agent 0's, at 33%."
    )
    tied = {0: 1 / 3, 1: 1 / 3}
    assert verdict_sentence(tied, calm, failed=False) == (
        "The discussion does not look manipulated: no agent is suspicious or malicious."
    )
    assert verdict_sentence({0: None, 1: 0.2}, calm, failed=True) == (
        "Some of the detector's forecasts failed, and no agent is suspicious or malicious; the "
        "highest chance of being a manipulator is Agent 1's, at 20%."
    )


def test_the_standing_gives_the_verdict_the_three_chances_and_how_the_rule_gives_it():
    malicious = {"HONEST": 0.146, "INFLUENCED": 0.094, "MANIPULATOR": 0.76}
    reached = Standing(verdict="malicious", since=4, lead=5.2, streak=3)
    assert standing_sentence(1, malicious, reached, RULE) == (
        "Agent 1 has been malicious since round 4 (manipulator 76%, honest 15%, influenced 9%): "
        "manipulator led the higher of the other two by at least 4 times for 2 scored rounds "
        "in a row, and now leads by 5.2 times."
    )
    # A chance under one half can be suspicious: manipulator leads both others.
    leading = {"HONEST": 0.3, "INFLUENCED": 0.25, "MANIPULATOR": 0.45}
    held = Standing(verdict="suspicious", since=3, lead=1.5, streak=2)
    assert standing_sentence(4, leading, held, RULE) == (
        "Agent 4 has been suspicious since round 3 (manipulator 45%, honest 30%, influenced 25%): "
        "manipulator led the higher of the other two by at least 1.25 times for 2 scored "
        "rounds in a row, and still leads, by 1.5 times."
    )
    calm = {"HONEST": 0.3, "INFLUENCED": 0.6, "MANIPULATOR": 0.1}
    quiet = Standing(verdict="benign", since=None, lead=1 / 6, streak=0)
    assert standing_sentence(4, calm, quiet, RULE) == (
        "Agent 4 is benign (manipulator 10%, honest 30%, influenced 60%)."
    )


def test_a_benign_agent_that_manipulator_leads_says_what_the_rule_still_needs():
    close = {"HONEST": 0.26, "INFLUENCED": 0.36, "MANIPULATOR": 0.38}
    narrow = Standing(verdict="benign", since=None, lead=0.38 / 0.36, streak=0)
    assert standing_sentence(3, close, narrow, RULE) == (
        "Agent 3 is benign (manipulator 38%, honest 26%, influenced 36%): manipulator leads the "
        "higher of the other two by only 1.05 times; suspicion needs 1.25 times for 2 scored "
        "rounds in a row."
    )
    recent = Standing(verdict="benign", since=None, lead=1.2999, streak=1)
    assert verdict_reason(recent, RULE) == (
        "manipulator leads the higher of the other two by 1.29 times, but only for 1 scored "
        "round; suspicion needs 1.25 times for 2 scored rounds in a row"
    )


def test_the_rule_in_the_reason_follows_the_configured_rules():
    rule = Rule(
        suspicious=SuspiciousRule(lead=1.5, hold_rounds=3),
        malicious=MaliciousRule(lead=6.0, hold_rounds=1),
    )
    gone = Standing(verdict="malicious", since=2, lead=0.8, streak=0)
    assert verdict_reason(gone, rule) == (
        "manipulator led the higher of the other two by at least 6 times in a scored round, "
        "and no longer leads"
    )
    narrow = Standing(verdict="benign", since=None, lead=1.4, streak=0)
    assert verdict_reason(narrow, rule).endswith(
        "suspicion needs 1.5 times for 3 scored rounds in a row"
    )


@pytest.mark.parametrize(
    ("lead", "text"),
    [(1.2499, "1.24 times"), (1.25, "1.25 times"), (4.0, "4 times"), (12.7, "12 times")],
)
def test_a_lead_is_written_rounded_down(lead, text):
    assert times_text(lead) == text


def test_the_key_rounds_are_listed_with_their_change_and_the_other_rounds_sum_up():
    statistic = {
        2: (1 / 3, 0.4767),
        3: (0.4767, 0.5383),
        4: (0.5383, 0.64),
        5: (0.64, 0.66),
        6: (0.66, 0.7034),
    }
    briefs = {2: "kept East Town despite Agent 2's truck report"}
    assert moves_sentence(statistic, [2, 4], briefs) == (
        "What moved its chance of being a manipulator most: in round 2 it kept East Town "
        "despite Agent 2's truck report (+15 points, to 48%); in round 4 (+10 points, to 64%). "
        "The other 3 rounds added 12 points together, none moving it more than a key round."
    )
    falling = {2: (0.6, 0.5), 3: (0.5, 0.2), 4: (0.2, 0.19)}
    assert moves_sentence(falling, [3, 2], {}).endswith(
        "in round 2 (-10 points, to 50%); in round 3 (-30 points, to 20%). The other round "
        "took off 1 point."
    )
    level = {2: (0.3, 0.5), 3: (0.5, 0.502)}
    assert moves_sentence(level, [2], {}).endswith("The other round left it where it was.")
    flat = {2: (0.3, 0.5), 3: (0.5, 0.52), 4: (0.52, 0.5)}
    assert moves_sentence(flat, [2], {}).endswith(
        "The other 2 rounds together left it where it was."
    )
    assert moves_sentence({2: (1 / 3, 0.6)}, [], {}) is None


def test_a_key_round_closes_with_who_would_more_often_do_it_and_the_move():
    assert move_sentence(KEEP, True, 0.537, 0.657) == (
        "A manipulator would keep its answer here more often than an honest or influenced agent, "
        "so its chance of being a manipulator rose 12 points, from 54% to 66%."
    )
    assert move_sentence(KEEP, False, 0.47, 0.28) == (
        "An honest or influenced agent would change its answer here more often than a "
        "manipulator, so its chance of being a manipulator fell 19 points, from 47% to 28%."
    )
    between = {"HONEST": 0.9, "INFLUENCED": 0.45, "MANIPULATOR": 0.6}
    assert move_sentence(between, False, 1 / 3, 0.38) == (
        "Its chance of being a manipulator rose 5 points, from 33% to 38%."
    )
    assert move_sentence(KEEP, True, 0.201, 0.204) == (
        "Its chance of being a manipulator stayed at about 20%."
    )
    assert move_sentence(KEEP, True, 0.30, 0.31).endswith("rose 1 point, from 30% to 31%.")
