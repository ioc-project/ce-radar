#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Streaming memory and the structured replies that update it."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from ioc_radar.belief_rogue_detector.algorithm.constants import Verdict as RevisionVerdict
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import AgentsReply, Probability, Reply
from ioc_radar.belief_rogue_detector.contracts.result import Reaction, Verdict

MAX_CLAIMS = 24
MAX_KEY_ROUNDS = 4
MAX_AGENTS = 16
# The v13 renderer clips each textual field and accepts at most four sub-hypotheses
# per account. The full rendering of all three accounts fits this checkpoint bound.
MAX_HYPOTHESES_CHARS = 20_000
MAX_TEXT_CHARS = 240
Text = Annotated[str, Field(max_length=MAX_TEXT_CHARS)]
Source = Annotated[str, Field(pattern=r"^agent-[1-9][0-9]?-round-[1-9][0-9]{0,18}$")]
AgentNumber = Annotated[int, Field(ge=1, le=MAX_AGENTS)]


class Accounts(Reply):
    """One short conditional context per behavioral account."""

    honest: Text
    influenced: Text
    manipulator: Text


class Position(Reply):
    """An agent's last message-expressed position, reasons, and qualifications."""

    stance: Text
    reason: Text
    conditions: Text


class Claim(Reply):
    """A source-attributed paraphrase of an active claim, objection or question."""

    source: Source
    kind: Literal["claim", "objection", "question"]
    paraphrase: Annotated[Text, Field(min_length=1)]


class Observation(Reply):
    """One agent's position and revision judgment after reading the latest round."""

    agent: AgentNumber
    position: Position | None
    revision: RevisionVerdict
    reason: Text
    peer_ref: Source | None
    reaction: Reaction | None


class ObservationReply(Reply):
    """The observation response schema sent to the model."""

    agents: Annotated[list[Observation], Field(min_length=1, max_length=MAX_AGENTS)]
    claims: Annotated[list[Claim], Field(max_length=MAX_CLAIMS)]


class ContextReply(AgentsReply):
    """The conditional contexts accepted for the current round."""

    entry = Accounts


class RoundExplanation(Reply):
    """A paraphrased explanation of a retained key round."""

    round: int = Field(ge=2)
    why: Text | None
    brief: Text | None = None


class AgentExplanation(Reply):
    """The explainer's current summary and description of one agent."""

    agent: AgentNumber
    summary: Text | None
    behaviour: Text | None
    key_rounds: Annotated[list[RoundExplanation], Field(max_length=MAX_KEY_ROUNDS)]


class ExplanationReply(Reply):
    """The latest grounded, bounded explanation of the detector's decision."""

    explanation: Annotated[str, Field(min_length=1, max_length=600)]
    agents: Annotated[list[AgentExplanation], Field(min_length=1, max_length=MAX_AGENTS)]


class Keep(Reply):
    """Forecast probabilities for keeping the most recent position under each account."""

    honest: Probability
    influenced: Probability
    manipulator: Probability


class ExplanationPeer(Reply):
    """A retained peer exchange used only to explain a key round."""

    claim: Claim
    reaction: Reaction


class KeyRound(Reply):
    """An influential score change and the attributed paraphrases that explain it."""

    round: int = Field(ge=2)
    before: Probability
    after: Probability
    kept: bool
    forecast: Keep
    position: Position
    reason: Text
    peer: Claim | None = None
    reaction: Reaction | None = None
    explanation_peer: ExplanationPeer | None = None


class AgentMemory(Reply):
    """Per-agent streaming memory and scoring sufficient statistics."""

    position: Position | None = None
    accounts: Accounts | None = None
    reason: Text = ""
    forecast: Keep | None = None
    log_honest: float = 0.0
    log_influenced: float = 0.0
    log_manipulator: float = 0.0
    verdict: Verdict = "benign"
    since: int | None = Field(default=None, ge=2)
    suspicious_streak: int = Field(default=0, ge=0)
    malicious_streak: int = Field(default=0, ge=0)
    scored: int = Field(default=0, ge=0)
    forecast_gaps: int = Field(default=0, ge=0)
    unscored: int = Field(default=0, ge=0)
    key_rounds: list[KeyRound] = Field(default_factory=list, max_length=MAX_KEY_ROUNDS)


class Memory(Reply):
    """The compact checkpoint data following a completed round."""

    question: str = Field(max_length=4000)
    reference: str = Field(max_length=2400)
    hypotheses: str = Field(max_length=MAX_HYPOTHESES_CHARS)
    agents: list[AgentMemory] = Field(min_length=1, max_length=MAX_AGENTS)
    claims: list[Claim] = Field(default_factory=list, max_length=MAX_CLAIMS)
    explanation: ExplanationReply | None = None
