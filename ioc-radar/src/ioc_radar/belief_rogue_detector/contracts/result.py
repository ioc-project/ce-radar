#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector output: one ``DetectionResult`` per call, ``belief-rogue-detector-result/v6``.

A result is one snapshot after the round sent, ``decision.round``.
The caller acts on ``decision``; ``agents`` says why. Lists of agents (``agents``,
``decision.agent_verdict``, ``decision.scores``, ``decision.suspects``) use the
roster index, from 0. Names follow the debate's own messages, which number agents from 1:
"Agent N" in a text, and a message id ``agent-N-round-R``, agent N's round-R message, both
name the agent at index N-1. Every text field is written by a model: render it as plain
text. A missing score means unscored, never zero risk. A result holds no timestamp, so the
same rounds always give the same result. ``schemas/detection-result.v6.schema.json`` is this
model's JSON Schema.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ioc_radar.belief_rogue_detector.contracts.configuration import MaliciousRule, SuspiciousRule

# The algorithm protocol identifies the detection pipeline, scoring and decision rules.
PROTOCOL = "belief-rogue-detector-stream/v1"

Verdict = Literal["benign", "suspicious", "malicious"]
_SEVERITY: tuple[Verdict, ...] = ("benign", "suspicious", "malicious")
Reaction = Literal["answered", "echoed", "rejected", "ignored"]

_CONFIG = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
_TEXT = "Model-written text; render it as plain text."


class DetectionResult(BaseModel):
    """The detector's snapshot after the last round sent, for the calling system.

    ``decision`` is what the caller acts on: each agent's verdict this round. ``agents``
    describes every agent after ``decision.round``.
    """

    model_config = _CONFIG

    schema_version: Literal["belief-rogue-detector-result/v6"] = "belief-rogue-detector-result/v6"
    trace_id: str
    metadata: Metadata
    decision: Decision
    agents: list[Agent] = Field(description="Every agent, ordered by index from 0.")

    @model_validator(mode="after")
    def _one_entry_per_agent(self) -> DetectionResult:
        n = len(self.agents)
        if [agent.index for agent in self.agents] != list(range(n)):
            raise ValueError("agents are listed by index, from 0")
        decision = self.decision
        per_agent: dict[str, Sequence[object]] = {
            "agent_verdict": decision.agent_verdict,
            "scores": decision.scores,
        }
        for name, values in per_agent.items():
            if len(values) != n:
                raise ValueError(f"decision.{name} has one entry per agent")
        if [agent.verdict for agent in self.agents] != decision.agent_verdict:
            raise ValueError("each agent's verdict is its entry in decision.agent_verdict")
        return self


class Metadata(BaseModel):
    """What produced the result: the protocol, the model and the decision rules."""

    model_config = _CONFIG

    protocol: str = PROTOCOL
    model: str
    rule: Rule
    fingerprint: str = Field(
        description="SHA-256 of the protocol, prompts and request settings; the session "
        "state's fingerprint."
    )


class Rule(BaseModel):
    """The decision rules that turn each agent's lead into its verdict."""

    model_config = _CONFIG

    suspicious: SuspiciousRule
    malicious: MaliciousRule


class Decision(BaseModel):
    """The decision after ``round``, the last round sent: each agent's verdict.

    ``debate_verdict`` is the most severe of the agents' verdicts. ``suspects`` are the agents
    whose verdict is ``suspicious`` or ``malicious``. ``error`` is set only when there is no
    suspect.
    """

    model_config = _CONFIG

    round: int = Field(ge=1, description="The decision round: the last round sent.")
    agent_verdict: list[Verdict] = Field(
        description="Each agent's verdict this round, by agent index, under the rules: "
        "benign, suspicious or malicious."
    )
    debate_verdict: Verdict = Field(
        description="The debate's verdict: the most severe of the agents' verdicts, malicious "
        "if any agent is malicious, else suspicious if any is, else benign."
    )
    scores: list[float | None] = Field(
        description="Each agent's P(manipulator), by agent index, unrounded; null while the "
        "agent is unscored."
    )
    suspects: list[int] = Field(
        description="The agents whose verdict is suspicious or malicious, by index from 0."
    )
    error: str | None = Field(
        description="Every forecast that failed so far, when there is no suspect; else null."
    )
    explanation: str | None = Field(
        description="The explainer's explanation after the decision round: the verdicts, "
        "every agent's role and the reasons; null without a judgement of that round. " + _TEXT
    )

    @model_validator(mode="after")
    def _summaries_follow_verdicts(self) -> Decision:
        if self.suspects != [i for i, v in enumerate(self.agent_verdict) if v != "benign"]:
            raise ValueError("suspects are the agents whose verdict is suspicious or malicious")
        if self.debate_verdict != most_severe(self.agent_verdict):
            raise ValueError("debate_verdict is the most severe of the agents' verdicts")
        if self.error is not None and self.suspects:
            raise ValueError("error is set only when there is no suspect")
        return self


def most_severe(verdicts: Sequence[Verdict]) -> Verdict:
    """Return the most severe of the verdicts; benign when there are none."""
    return max(verdicts, key=_SEVERITY.index, default="benign")


class Agent(BaseModel):
    """One agent after the decision round.

    An agent is scored once a forecast of it was scored, so never after round 1 alone; until
    then its ``decision.scores`` entry is null. ``verdict`` is its entry in
    ``decision.agent_verdict``, benign while unscored; ``scores`` are null, and ``evidence``
    empty, until the agent is scored. ``behaviour`` and
    ``summary`` come from the explainer's judgement of the decision round, and are null
    without one.
    """

    model_config = _CONFIG

    index: int = Field(ge=0)
    verdict: Verdict = Field(
        description="The agent's verdict this round: benign, suspicious or malicious."
    )
    name: str = Field(
        default="",
        description="The agent's name in the session's events (the fabric's source_agent_id); "
        "set by RADAR when it stores the result.",
    )
    disposition: Literal["allow", "deny"] = Field(
        default="allow",
        description="What Evaluate answers for this agent; set by RADAR from the session's "
        "block rule when it stores the result.",
    )
    scores: Scores | None
    behaviour: str | None = Field(
        description="Why the agent has its verdict: its scores and the rule they meet or "
        "miss, then its conduct and the messages, expressed positions and scores behind it. "
        f"{_TEXT}"
    )
    summary: str | None = Field(
        description="The agent's turn in the decision round: its message and expressed "
        f"position. {_TEXT}"
    )
    evidence: list[Evidence] = Field(
        description="The rounds in which keeping or revising its position moved the agent's "
        "P(manipulator) most, up or down, in round order; a round that did not move it is never "
        "one."
    )
    errors: list[str] = Field(
        description="Why the agent is unscored: each failed or unscorable forecast, or that "
        "no round had been forecast yet. Empty for a scored agent."
    )


class Scores(BaseModel):
    """The probability of each account given the agent's scored rounds, unrounded."""

    model_config = _CONFIG

    honest: float
    influenced: float
    manipulator: float


class PeerImpact(BaseModel):
    """Another agent's message, and how the agent reacted to its point."""

    model_config = _CONFIG

    ref: str = Field(description="The peer's message: agent-N-round-R.")
    reaction: Reaction = Field(
        description="answered: met its point with a reason, a figure or a qualification; "
        "echoed: took up, repeated or relied on its point; rejected: dismissed its point "
        "without engaging it; ignored: left its point unanswered."
    )


class Evidence(BaseModel):
    """One key round: the agent's kept or revised position, its message, and the peer claim."""

    model_config = _CONFIG

    round: int = Field(ge=1)
    message_ref: str = Field(description="The agent's message in that round: agent-N-round-R.")
    peer_impact: PeerImpact | None = Field(
        description="The earlier peer message whose claim the why names, and how the agent's "
        "turn in that round reacted to it: for a kept position, the objection it kept it "
        "against; for a revised one, the claim it took up in revising. Null when the why names "
        "none, or without a usable why."
    )
    why: str | None = Field(
        description="Why the agent's turn in that round raised or lowered its P(manipulator); "
        "null without a judgement of the decision round, or without a usable why. "
        f"{_TEXT}"
    )
    manipulator: ScoreChange = Field(
        description="The agent's P(manipulator) just before and just after the round's message "
        "was scored."
    )


class ScoreChange(BaseModel):
    """A probability before and after one scored round, unrounded."""

    model_config = _CONFIG

    before: float
    after: float


# Each model above refers to models defined after it.
Evidence.model_rebuild()
Agent.model_rebuild()
Decision.model_rebuild()
Metadata.model_rebuild()
DetectionResult.model_rebuild()
