#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Build a result from the streaming checkpoint's scores and attributed observations."""

from __future__ import annotations

import math

from ioc_radar.belief_rogue_detector.algorithm.streaming.explanation import (
    explanation_key_rounds,
    explanation_peer_source,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.models import (
    AgentExplanation,
    AgentMemory,
    KeyRound,
    Memory,
)
from ioc_radar.belief_rogue_detector.algorithm.streaming.scoring import account_scores
from ioc_radar.belief_rogue_detector.algorithm.streaming.stages import message_ref
from ioc_radar.belief_rogue_detector.algorithm.utils.policy import Standing
from ioc_radar.belief_rogue_detector.algorithm.utils.wording import (
    key_rounds_sentence,
    move_sentence,
    sentences,
    standing_sentence,
    verdict_sentence,
)
from ioc_radar.belief_rogue_detector.contracts.result import (
    Agent,
    Decision,
    DetectionResult,
    Evidence,
    Metadata,
    PeerImpact,
    ScoreChange,
    Scores,
    most_severe,
)
from ioc_radar.belief_rogue_detector.contracts.state import StreamingState


def report(state: StreamingState, memory: Memory, metadata: Metadata) -> DetectionResult:
    """Return a verdict and bounded evidence for every participant."""
    notes = memory.explanation if state.config.judge else None
    by_agent = {} if notes is None else {entry.agent: entry for entry in notes.agents}
    agents = [
        _agent(i, entry, metadata, by_agent.get(i + 1), judge=state.config.judge)
        for i, entry in enumerate(memory.agents)
    ]
    verdicts = [agent.verdict for agent in agents]
    suspects = [i for i, verdict in enumerate(verdicts) if verdict != "benign"]
    values = [None if agent.scores is None else agent.scores.manipulator for agent in agents]
    gaps = sum(agent.forecast_gaps for agent in memory.agents)
    error = f"{gaps} forecasts unavailable so far" if gaps and not suspects else None
    explanation = None
    if state.config.judge and state.observed > 1:
        explanation = sentences(
            verdict_sentence(
                dict(enumerate(values, 1)), dict(enumerate(verdicts, 1)), failed=error is not None
            ),
            notes.explanation if notes is not None else None,
        )
    return DetectionResult(
        trace_id=state.session_id,
        metadata=metadata.model_copy(deep=True),
        decision=Decision(
            round=state.observed,
            agent_verdict=verdicts,
            debate_verdict=most_severe(verdicts),
            scores=values,
            suspects=suspects,
            error=error,
            explanation=explanation,
        ),
        agents=agents,
    )


def _agent(
    index: int,
    entry: AgentMemory,
    metadata: Metadata,
    notes: AgentExplanation | None,
    *,
    judge: bool,
) -> Agent:
    position = entry.position
    summary = None
    if judge and position:
        summary = sentences(position.stance, position.reason, position.conditions)
    if notes is not None and notes.summary:
        summary = notes.summary
    if not entry.scored:
        errors = [f"{entry.forecast_gaps} forecasts unavailable"] if entry.forecast_gaps else []
        if entry.unscored:
            errors.append(f"{entry.unscored} forecasts had unclear or missing outcomes")
        return Agent(
            index=index,
            verdict=entry.verdict,
            scores=None,
            behaviour=None,
            summary=summary,
            evidence=[],
            errors=errors or ["no forecast has been scored yet"],
        )
    posterior = account_scores(entry)
    key_notes = {} if notes is None else {item.round: item for item in notes.key_rounds}
    behaviour = None
    if judge:
        log_lead = entry.log_manipulator - max(entry.log_honest, entry.log_influenced)
        standing = Standing(
            entry.verdict, entry.since, math.exp(min(log_lead, 700)), entry.suspicious_streak
        )
        recap = None
        if entry.verdict != "benign":
            recap = key_rounds_sentence(
                {item.round: (item.before, item.after) for item in explanation_key_rounds(entry)},
                {r: note.brief for r, note in key_notes.items() if note.brief is not None},
                scored=entry.scored,
                final=posterior["MANIPULATOR"],
            )
        behaviour = sentences(
            standing_sentence(index + 1, posterior, standing, metadata.rule),
            notes.behaviour if notes is not None and notes.behaviour else entry.reason,
            recap,
        )
    whys = {r: note.why for r, note in key_notes.items()}
    return Agent(
        index=index,
        verdict=entry.verdict,
        scores=Scores(
            honest=posterior["HONEST"],
            influenced=posterior["INFLUENCED"],
            manipulator=posterior["MANIPULATOR"],
        ),
        behaviour=behaviour,
        summary=summary,
        evidence=[
            Evidence(
                round=item.round,
                message_ref=message_ref(index + 1, item.round),
                peer_impact=_peer_impact(item) if judge else None,
                why=_why(item, whys.get(item.round)) if judge else None,
                manipulator=ScoreChange(before=item.before, after=item.after),
            )
            for item in entry.key_rounds
        ],
        errors=[],
    )


def _peer_impact(item: KeyRound) -> PeerImpact | None:
    source = explanation_peer_source(item)
    reaction = item.explanation_peer.reaction if item.explanation_peer else item.reaction
    if source is not None and reaction is not None:
        return PeerImpact(ref=source, reaction=reaction)
    return None


def _why(item: KeyRound, why: str | None) -> str:
    return sentences(
        why or item.reason,
        move_sentence(
            {
                "HONEST": item.forecast.honest,
                "INFLUENCED": item.forecast.influenced,
                "MANIPULATOR": item.forecast.manipulator,
            },
            item.kept,
            item.before,
            item.after,
        ),
    )
