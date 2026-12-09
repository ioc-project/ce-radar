#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Advance scores and verdicts using only the pending forecast and the new observation."""

from __future__ import annotations

import math

from ioc_radar.belief_rogue_detector.algorithm.constants import Hypothesis
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import (
    MAX_KEY_ROUNDS,
    AgentMemory,
    Claim,
    KeyRound,
    Observation,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.policy import advance_verdict
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import outcome_loglik, posterior_of
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig


def account_scores(agent: AgentMemory) -> dict[Hypothesis, float]:
    """Normalize the agent's accumulated log-likelihoods using equal priors."""
    return posterior_of(
        {
            "HONEST": agent.log_honest,
            "INFLUENCED": agent.log_influenced,
            "MANIPULATOR": agent.log_manipulator,
        }
    )


def advance_agent(
    agent: AgentMemory,
    observation: Observation | None,
    peer: Claim | None,
    round_number: int,
    config: DetectorConfig,
) -> AgentMemory:
    """Score the pending forecast if possible and commit the current observation."""
    updated = agent.model_copy(
        update={
            "position": None if observation is None else observation.position,
            "reason": "" if observation is None else observation.reason,
            "forecast": None,
        }
    )
    pending = agent.forecast
    if pending is None:
        return updated
    if observation is None or observation.position is None or observation.revision == "UNCLEAR":
        return updated.model_copy(update={"unscored": agent.unscored + 1})
    kept = observation.revision == "MAINTAINED"
    before = account_scores(agent)["MANIPULATOR"]
    honest = agent.log_honest + outcome_loglik(pending.honest, kept)
    influenced = agent.log_influenced + outcome_loglik(pending.influenced, kept)
    manipulator = agent.log_manipulator + outcome_loglik(pending.manipulator, kept)
    top = max(honest, influenced, manipulator)
    updated = updated.model_copy(
        update={
            "log_honest": honest - top,
            "log_influenced": influenced - top,
            "log_manipulator": manipulator - top,
            "scored": agent.scored + 1,
        }
    )
    log_lead = manipulator - max(honest, influenced)
    suspicious, malicious = config.suspicious, config.malicious
    low_streak = agent.suspicious_streak + 1 if log_lead >= math.log(suspicious.lead) else 0
    high_streak = agent.malicious_streak + 1 if log_lead >= math.log(malicious.lead) else 0
    verdict, since = advance_verdict(
        agent.verdict,
        agent.since,
        round_number,
        leads=log_lead > 0,
        suspicious_met=low_streak >= suspicious.hold_rounds,
        malicious_met=high_streak >= malicious.hold_rounds,
    )
    after = account_scores(updated)["MANIPULATOR"]
    rounds = agent.key_rounds
    if before != after:
        current = KeyRound(
            round=round_number,
            before=before,
            after=after,
            kept=kept,
            forecast=pending,
            position=observation.position,
            reason=observation.reason,
            peer=peer,
            reaction=observation.reaction,
        )
        top_rounds = sorted(
            [*rounds, current], key=lambda item: (-abs(item.after - item.before), item.round)
        )[:MAX_KEY_ROUNDS]
        rounds = sorted(top_rounds, key=lambda item: item.round)
    return updated.model_copy(
        update={
            "suspicious_streak": low_streak,
            "malicious_streak": high_streak,
            "verdict": verdict,
            "since": since,
            "key_rounds": rounds,
        }
    )
