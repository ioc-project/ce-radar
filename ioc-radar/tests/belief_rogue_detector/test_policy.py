#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The decision policy: the verdict a scored round leads to, and the streaks behind it."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.streaming.models import (
    AgentMemory,
    Keep,
    Observation,
    Position,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.scoring import advance_agent
from ioc_radar.belief_rogue_detector.algorithm.utils.policy import advance_verdict
from ioc_radar.belief_rogue_detector.contracts.configuration import (
    DetectorConfig,
    MaliciousRule,
    SuspiciousRule,
)

CONFIG = DetectorConfig(model="m")
POSITION = Position(stance="Option 1", reason="Cost.", conditions="")


def step(verdict, since, round_number, **flags):
    flags = {"leads": False, "suspicious_met": False, "malicious_met": False, **flags}
    return advance_verdict(verdict, since, round_number, **flags)


@pytest.mark.parametrize(
    ("verdict", "since", "flags", "expected"),
    [
        ("benign", None, {}, ("benign", None)),
        ("benign", None, {"leads": True}, ("benign", None)),
        ("benign", None, {"leads": True, "suspicious_met": True}, ("suspicious", 5)),
        (
            "benign",
            None,
            {"leads": True, "suspicious_met": True, "malicious_met": True},
            ("malicious", 5),
        ),
        # Suspicious while manipulator leads at all; benign once it no longer does.
        ("suspicious", 3, {"leads": True}, ("suspicious", 3)),
        ("suspicious", 3, {}, ("benign", None)),
        ("suspicious", 3, {"leads": True, "malicious_met": True}, ("malicious", 5)),
        # Malicious holds for good.
        ("malicious", 3, {}, ("malicious", 3)),
        ("malicious", 3, {"malicious_met": True}, ("malicious", 3)),
    ],
)
def test_one_scored_round_moves_the_verdict_by_the_rules(verdict, since, flags, expected):
    assert step(verdict, since, 5, **flags) == expected


def scored(agent: AgentMemory, keep: Keep, *, kept: bool, round_number: int, config=CONFIG):
    """Score one pending forecast against an agent's message in ``round_number``."""
    pending = agent.model_copy(update={"forecast": keep})
    observation = Observation(
        agent=1,
        position=POSITION,
        revision="MAINTAINED" if kept else "REVISED",
        reason="Reason.",
        peer_ref=None,
        reaction=None,
    )
    return advance_agent(pending, observation, None, round_number, config)


# Keeping is likelier under a manipulator than under either sincere account.
LEADING = Keep(honest=0.5, influenced=0.5, manipulator=0.9)


def run(config, rounds: int) -> AgentMemory:
    agent = AgentMemory(position=POSITION)
    for number in range(2, rounds + 2):
        agent = scored(agent, LEADING, kept=True, round_number=number, config=config)
    return agent


def test_an_agent_the_manipulator_account_explains_best_turns_suspicious_then_malicious():
    verdicts = [run(CONFIG, n).verdict for n in range(1, 8)]
    assert verdicts[0] == "benign"  # one scored round never holds a two-round rule
    assert "suspicious" in verdicts
    assert verdicts[-1] == "malicious"
    assert verdicts == sorted(verdicts, key=("benign", "suspicious", "malicious").index)


def test_hold_rounds_set_how_long_the_lead_must_last():
    quick = DetectorConfig(
        model="m",
        suspicious=SuspiciousRule(hold_rounds=1),
        malicious=MaliciousRule(hold_rounds=1, lead=1.25),
    )
    patient = DetectorConfig(model="m", suspicious=SuspiciousRule(hold_rounds=4))
    assert run(quick, 1).verdict == "malicious"
    assert run(patient, 3).verdict == "benign"


def test_an_unclear_or_silent_turn_is_not_scored_and_keeps_the_verdict_and_streaks():
    agent = run(CONFIG, 3)
    unclear = Observation(
        agent=1, position=POSITION, revision="UNCLEAR", reason="r", peer_ref=None, reaction=None
    )
    after = advance_agent(agent.model_copy(update={"forecast": LEADING}), unclear, None, 6, CONFIG)
    assert after.scored == agent.scored and after.unscored == agent.unscored + 1
    assert (after.verdict, after.suspicious_streak) == (agent.verdict, agent.suspicious_streak)
