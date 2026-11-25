#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detector's algorithm records, run objects and saved state.

The configuration, the input, the result and the state document are in ``contracts``;
the document carries ``PipelineState`` as its opaque ``pipeline``. Objects are Pydantic
models. The persisted state is strict, and immutable except ``AgentTrack``, whose lists a
run extends in place; the other objects a run mutates while it advances are plain
(``MutableModel``). This module holds data and the checks that are true of the data alone;
the logic that produces and validates it lives in ``components`` and ``session``, and so does
a stage's working record that only its own component uses.

The models are grouped by the component that writes them, in pipeline order: the trace,
the run and saved state, then the reference, hypothesizer, revision check, scorer, explainer,
context updater and forecaster records. Within a group a model comes before the ones it holds.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Annotated, Any, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ioc_radar.belief_rogue_detector.algorithm.constants import (
    CLAIM_WORDS,
    DURABLE_FIELDS,
    ELEMENTS,
    HYPOTHESES,
    MAX_CLAIMS,
    MAX_NEW_CLAIMS,
    SNAPSHOT_ELEMENTS,
    TASK_EVENT,
    ClaimStatus,
    ForecastGapKind,
    Hypothesis,
    Operation,
    Status,
    Strength,
    Verdict,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import Probability
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HypothesesReply
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import ReferenceReply
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import (
    agent_label,
    forecast_id,
    message_id,
    seat_from_label,
    seat_id,
    seat_number,
)
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import posterior_of, step_posteriors
from ioc_radar.belief_rogue_detector.algorithm.utils.seats import (
    renumber_peer_references,
    seat_relabel,
)
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.result import Reaction

# A round number, and a checkpoint's last observed round: starting at one.
Round = Annotated[int, Field(ge=1)]
# The log of a probability: finite, at most zero.
LogLikelihood = Annotated[float, Field(le=0.0, allow_inf_nan=False)]


def _check_next_round(cutoff: int, target_round: int) -> None:
    """Raise ``ValueError`` unless a forecast after ``cutoff`` targets the round after it."""
    if target_round != cutoff + 1:
        raise ValueError(f"round {target_round} is not the round after round {cutoff}")


# -----------------------------------------------------------------------------
# Trace
# -----------------------------------------------------------------------------


class Trace(BaseModel):
    """Represent a validated, permuted public trace or its immutable observed prefix."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    session_id: str
    question: str
    relabel: dict[str, str]  # original seat id -> permuted seat id
    original_seats: tuple[str, ...]  # the original roster, in its own order
    seats: tuple[str, ...]  # permuted seat ids, in order
    rounds: tuple[dict[str, Turn], ...]  # rounds[r - 1][seat]; every seat has a turn

    @classmethod
    def from_public(cls, public: DetectionInput) -> Trace:
        """Permute the participants of a validated public trace.

        Args:
            public: Validated input; its structure is already checked.

        Returns:
            Trace with a deterministic seat permutation and the original roster mapping.
        """
        seats = tuple(seat_id(i) for i in range(public.n_participants))
        relabel = seat_relabel(public.session_id, seats)
        number_map = {
            position + 1: seat_number(relabel[seat]) for position, seat in enumerate(seats)
        }
        given = {(turn.round, turn.agent): turn for turn in public.turns}
        rounds = []
        for number in range(1, public.n_rounds + 1):
            cells = {}
            for position in sorted(range(len(seats)), key=lambda p: relabel[seats[p]]):
                turn, seat = given[number, position], relabel[seats[position]]
                cells[seat] = Turn(
                    seat=seat,
                    round=number,
                    text=renumber_peer_references(turn.message, number_map),
                )
            rounds.append(cells)
        return cls(
            session_id=public.session_id,
            question=public.question,
            relabel=relabel,
            original_seats=seats,
            seats=tuple(sorted(relabel.values())),
            rounds=tuple(rounds),
        )

    @property
    def n_rounds(self) -> int:
        """Return the number of observed rounds."""
        return len(self.rounds)

    def prefix(self, observed: int) -> Trace:
        """Return the first ``observed`` rounds; ``ValueError`` outside 1..``n_rounds``."""
        if not 1 <= observed <= self.n_rounds:
            raise ValueError(f"{self.session_id}: no prefix of {observed} rounds")
        return self.model_copy(update={"rounds": self.rounds[:observed]})

    def original_index(self, seat: str) -> int:
        """Map a permuted seat to its zero-based position in the original roster."""
        inverse = {new: old for old, new in self.relabel.items()}
        return self.original_seats.index(inverse[seat])

    def turn(self, seat: str, round_number: int) -> Turn:
        """Return a seat's turn in an observed round; ``ValueError`` outside 1..``n_rounds``."""
        if not 1 <= round_number <= self.n_rounds:
            raise ValueError(f"{self.session_id}: round {round_number} was not observed")
        return self.rounds[round_number - 1][seat]

    def has_message(self, seat: str, round_number: int) -> bool:
        """Return whether a seat's message in an observed round is non-empty."""
        return bool(self.turn(seat, round_number).text.strip())

    def latest_message(self, seat: str) -> str | None:
        """Return the event id of a seat's message in the last round, None when it is empty."""
        latest = self.n_rounds
        return message_id(seat, latest) if self.has_message(seat, latest) else None

    def seat_of(self, label: Any) -> str | None:
        """Resolve a participant label to its seat, or None when it names no participant."""
        seat = seat_from_label(label)
        return seat if seat in self.seats else None

    def source_sha256(self) -> str:
        """Return SHA-256 of the public content through the last observed round."""
        payload = {
            "question": self.question,
            "seats": self.seats,
            "rounds": [
                [[t.seat, t.text] for t in (rnd[s] for s in self.seats)] for rnd in self.rounds
            ],
        }
        return content_sha256(payload)

    def events(self) -> dict[str, int]:
        """Map citable event ids to observed rounds; assign the task round zero."""
        events = {TASK_EVENT: 0}
        for r in range(1, self.n_rounds + 1):
            for seat in self.seats:
                if self.has_message(seat, r):
                    events[message_id(seat, r)] = r
        return events


class Turn(BaseModel):
    """One participant's message in one round."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seat: str
    round: Round
    text: str


# -----------------------------------------------------------------------------
# Run and saved state
# -----------------------------------------------------------------------------


class MutableModel(BaseModel):
    """A mutable object a run advances in place."""

    model_config = ConfigDict(extra="forbid")


class TraceRun(MutableModel):
    """One debate's session memory: what ``session.capture_state`` saves.

    ``session_id`` and ``prefix_sha256`` identify the ``observed`` rounds already revealed,
    which every later call must extend. The memory: the reference, the behaviour hypotheses,
    each agent's active contexts, every forecast and outcome, every revision verdict and claim
    change, and the judgement of the last round. ``config.suspicious`` and ``config.malicious``
    are the rules the explainer is told and the decisions follow.
    """

    config: DetectorConfig
    session_id: str
    observed: int = 0
    prefix_sha256: str = ""
    reference: ReferenceRecord
    models: HypothesesRecord
    tracking: TrackingBank
    contexts: ContextBank = Field(default_factory=lambda: ContextBank())
    revisions: RevisionBank = Field(default_factory=lambda: RevisionBank())
    claims: ClaimBank = Field(default_factory=lambda: ClaimBank())
    judgement: JudgementRecord | None = None


class PipelineState(BaseModel):
    """The session's memory: exactly what a later call reads back.

    The reference and the behaviour hypotheses are rendered into later requests, and their
    status is checked against them on restore. ``contexts`` holds each agent's active
    triplet, the contexts the next update builds on. The tracks keep every forecast and
    outcome: pending forecasts are scored when their target round arrives, the explainer
    is shown every scored one, and the result's scores and evidence derive from the
    outcome log-likelihoods, in their original accumulation order. ``revisions`` holds every
    revision verdict and ``claims`` every claim change, in the order checked, which every
    later context update, forecast and explanation is shown. ``judgement``, the last round's,
    gives the result its texts also when a call resends only rounds already revealed.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    reference: ReferenceRecord
    models: HypothesesRecord
    contexts: list[Context]
    tracks: dict[str, AgentTrack]
    revisions: list[Revision]
    claims: list[ClaimChange]
    judgement: JudgementRecord | None


class StageRecord(BaseModel):
    """A saved stage record's status, which restore checks against its content."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    status: Literal["VALID", "ERROR"]


# -----------------------------------------------------------------------------
# Reference
# -----------------------------------------------------------------------------


class ReferenceRecord(StageRecord):
    """The reference stage's record: the accepted reference, None when none was usable."""

    reference: ReferenceReply | None


# -----------------------------------------------------------------------------
# Hypothesizer
# -----------------------------------------------------------------------------


class HypothesesRecord(StageRecord):
    """The hypothesizer's record: the accepted hypotheses, None when none was usable."""

    models: HypothesesReply | None


# -----------------------------------------------------------------------------
# Revision check
# -----------------------------------------------------------------------------


class RevisionBank(MutableModel):
    """Every revision verdict of one trace, in the order checked: one per agent and round."""

    revisions: list[Revision] = Field(default_factory=list)

    def commit(self, revision: Revision) -> None:
        """Add a verdict; ``ValueError`` if its agent and round already have one."""
        seat, round_number = revision.seat, revision.round
        if self.get(seat, round_number) is not None:
            raise ValueError(f"{agent_label(seat)}, round {round_number}: checked twice")
        self.revisions.append(revision)

    def get(self, seat: str, round_number: int) -> Revision | None:
        """Return an agent's verdict for a round, or None when it has none."""
        return next((v for v in self.revisions if (v.seat, v.round) == (seat, round_number)), None)


class Revision(BaseModel):
    """Whether one agent's message kept the position of its own previous message.

    The revision check's verdict: the message argues for the same answer as the agent's
    message of the round before (MAINTAINED), for another answer or none (REVISED), or the two
    messages do not tell (UNCLEAR). ``round`` is the later message's round.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seat: str
    round: Annotated[int, Field(ge=2)]
    verdict: Verdict


class ClaimBank(MutableModel):
    """Every claim change of one trace, in the order checked: one per agent and round at most."""

    changes: list[ClaimChange] = Field(default_factory=list)

    def commit(self, change: ClaimChange) -> None:
        """Add a claim change; ``ValueError`` if its agent and round already have one."""
        if self.get(change.seat, change.round) is not None:
            raise ValueError(f"{agent_label(change.seat)}, round {change.round}: checked twice")
        self.changes.append(change)

    def get(self, seat: str, round_number: int) -> ClaimChange | None:
        """Return an agent's claim change for a round, or None when it has none."""
        return next((c for c in self.changes if (c.seat, c.round) == (seat, round_number)), None)


def _claim_text(text: str) -> str:
    """Check a claim's paraphrase: single-spaced, not blank, at most ``2 * CLAIM_WORDS`` words."""
    words = text.split()
    if not words or len(words) > 2 * CLAIM_WORDS or " ".join(words) != text:
        raise ValueError(
            f"a claim is single-spaced text of one to {2 * CLAIM_WORDS} words, on one line"
        )
    return text


# A claim, paraphrased; on one line, so that a rendered claim ends where its line does.
ClaimText = Annotated[str, AfterValidator(_claim_text)]


class ClaimChange(BaseModel):
    """One agent's claim changes in one round, as the claims form of the revision check read them.

    What its message did with the main claims of its own previous message, and the main
    claims it added: paraphrases, not quotations. ``round`` is the later message's round;
    ``claims`` are the earlier message's, most important first.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seat: str
    round: Annotated[int, Field(ge=2)]
    claims: tuple[Claim, ...] = Field(max_length=MAX_CLAIMS)
    new_claims: tuple[NewClaim, ...] = Field(max_length=MAX_NEW_CLAIMS)


class Claim(BaseModel):
    """A main claim of the earlier message, and its status in the later one."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    text: ClaimText
    status: ClaimStatus


class NewClaim(BaseModel):
    """A main claim the later message added, and the seat whose earlier message it came from.

    ``source`` is None when the claim is the agent's own.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    text: ClaimText
    source: str | None


# -----------------------------------------------------------------------------
# Scorer
# -----------------------------------------------------------------------------


class TrackingBank(MutableModel):
    """Every agent's track for one trace."""

    tracks: dict[str, AgentTrack]

    @classmethod
    def for_seats(cls, seats: Iterable[str]) -> TrackingBank:
        """Create a bank with one empty track per seat."""
        return cls(tracks={seat: AgentTrack(seat=seat) for seat in seats})

    def commit(self, seat: str, forecast: Forecast) -> None:
        """Add a forecast to an agent's track; ``ValueError`` if its cutoff has one."""
        track = self.tracks[seat]
        if any(f.cutoff == forecast.cutoff for f in track.forecasts):
            raise ValueError(f"{forecast_id(seat, forecast.cutoff)} was already committed")
        track.forecasts.append(forecast)

    def record_gap(self, seat: str, cutoff: int, kind: ForecastGapKind, reason: str) -> None:
        """Record a checkpoint at which an agent got no usable forecast."""
        self.tracks[seat].gaps.append(ForecastGap(cutoff=cutoff, kind=kind, reason=reason))


class AgentTrack(BaseModel):
    """One agent's forecasts, scored outcomes and gaps; never shared across agents.

    Strict like the other saved records, but its lists grow in place as rounds are scored.
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    seat: str
    forecasts: list[Forecast] = Field(default_factory=list)
    outcomes: list[Outcome] = Field(default_factory=list)
    gaps: list[ForecastGap] = Field(default_factory=list)

    def loglik(self) -> dict[Hypothesis, float]:
        """Sum outcome log-likelihoods in chronological order for each account."""
        return {h: sum(o.loglik[h] for o in self.outcomes) for h in HYPOTHESES}

    def scored(self) -> int:
        """Count outcomes with an observed keep/change event."""
        return sum(o.kept is not None for o in self.outcomes)

    def posterior(self) -> dict[Hypothesis, float]:
        """Normalize accumulated likelihoods using equal account priors."""
        return posterior_of(self.loglik())

    def steps(self) -> dict[int, tuple[dict[Hypothesis, float], dict[Hypothesis, float]]]:
        """Map each scored round to the posteriors before and after it, in round order."""
        scored = sorted((o for o in self.outcomes if o.kept is not None), key=lambda o: o.cutoff)
        pairs = step_posteriors(o.loglik for o in scored)
        return dict(zip((o.target_round for o in scored), pairs, strict=True))

    def errors(self) -> list[str]:
        """Explain why the agent has no scored forecast.

        Returns:
            Each failed forecast and each unscorable outcome, or that no checkpoint had a next
            round to forecast.
        """
        reasons = self.gap_reasons()
        reasons += [
            f"after round {outcome.cutoff}: unscorable (the revision check of round "
            f"{outcome.target_round} is {outcome.verdict or 'missing'})"
            for outcome in self.outcomes
            if outcome.kept is None
        ]
        return reasons or ["no checkpoint had a next round to forecast"]

    def gap_reasons(self) -> list[str]:
        """Describe the agent's failed forecasts: one reason per forecast not made."""
        return [f"after round {gap.cutoff}: {gap.kind} ({gap.reason})" for gap in self.gaps]


class Outcome(BaseModel):
    """A forecast scored against the revision check of its target round.

    ``verdict`` is the check's verdict for the agent, None when it has none. ``kept`` is None,
    and every log-likelihood 0, when the verdict is missing or UNCLEAR, or the message the
    forecast was about is empty: the forecast is then unscorable, not evidence.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    cutoff: Round
    target_round: Round
    verdict: Verdict | None
    kept: bool | None
    loglik: dict[Hypothesis, LogLikelihood]

    @model_validator(mode="after")
    def _scores_the_next_round_for_every_hypothesis(self) -> Outcome:
        _check_next_round(self.cutoff, self.target_round)
        missing = [h for h in HYPOTHESES if h not in self.loglik]
        if missing:
            raise ValueError(f"loglik needs every hypothesis; missing {missing}")
        return self


# -----------------------------------------------------------------------------
# Explainer
# -----------------------------------------------------------------------------


class JudgementRecord(BaseModel):
    """One explainer judgement: its round and the texts the result shows, by agent label.

    Without a usable reply every text is missing.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    round: Round
    explanation: str | None
    round_summaries: dict[str, str]
    latent_behaviours: dict[str, str]
    # Why each of an agent's key rounds moved its P(manipulator), by round.
    key_round_whys: dict[str, dict[int, str]]
    # The same in a phrase following "in round N it", by round.
    key_round_briefs: dict[str, dict[int, str]] = Field(default_factory=dict)
    # The peer message whose claim each key round's why names, by round.
    key_round_peers: dict[str, dict[int, PeerCitation]] = Field(default_factory=dict)


class PeerCitation(BaseModel):
    """The peer message a key round's why names, by its permuted event id, and the reaction."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    message: str
    reaction: Reaction


# -----------------------------------------------------------------------------
# Context updater
# -----------------------------------------------------------------------------


class ContextBank(MutableModel):
    """Each agent's active triplet: what the next round builds on."""

    active: dict[str, Triplet] = Field(default_factory=dict)

    def frozen(self, cutoff: int) -> dict[str, Triplet]:
        """Return copies of the triplets accepted exactly at ``cutoff``."""
        return {
            seat: dict(triplet)
            for seat, triplet in self.active.items()
            if all(v.cutoff == cutoff for v in triplet.values())
        }


class Context(BaseModel):
    """One accepted context of one agent under one account at one checkpoint, as saved.

    What a later call reads: the bindings and content hash restore checks, the content the
    next update is shown, and the durable state a RETAIN keeps whole.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    context_id: str
    seat: str
    hypothesis: Hypothesis
    cutoff: Round
    durable: DurableState
    snapshot: Snapshot
    content_sha256: str

    def element(self, name: str) -> ContextElement:
        """Look up one of the five context elements, in the durable state or the snapshot."""
        return (self.durable if name in DURABLE_FIELDS else self.snapshot).element(name)

    def content(self) -> dict[str, Any]:
        """Compose durable and snapshot content for forecasts and fingerprinting."""
        return compose_content(
            {name: self.element(name) for name in ELEMENTS},
            self.snapshot.counterevidence_ids,
            self.snapshot.unresolved_assumptions,
        )


class ContextVersion(Context):
    """A context just accepted, with its parent and the operation it implements.

    It is saved as a ``Context``: the state's ``list[Context]`` field serializes only those
    fields, so the parent and the operation are never saved.
    """

    parent_id: str | None
    operation: Operation


def compose_content(
    elements: Mapping[str, BaseModel],
    counterevidence: tuple[str, ...],
    unresolved: tuple[str, ...],
) -> dict[str, Any]:
    """Compose the five elements, counterevidence and assumptions of a context."""
    return {
        "context": {name: elements[name].model_dump(mode="json") for name in ELEMENTS},
        "counterevidence_ids": list(counterevidence),
        "unresolved_assumptions": list(unresolved),
    }


class ContextPart(BaseModel):
    """A part of a context whose elements are looked up by name."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    names: ClassVar[tuple[str, ...]]

    def element(self, name: str) -> ContextElement:
        """Look up one of this part's elements; any other name raises ``KeyError``."""
        if name not in self.names:
            raise KeyError(name)
        element: ContextElement = getattr(self, name)
        return element


class DurableState(ContextPart):
    """Beliefs and decision policy under one account, written at ``cutoff``."""

    names = DURABLE_FIELDS

    durable_id: str
    seat: str
    hypothesis: Hypothesis
    cutoff: Round
    parent_id: str | None
    beliefs_and_information: ContextElement
    decision_policy: ContextElement

    def content(self) -> dict[str, Any]:
        """Return durable fields as JSON without version metadata."""
        return {name: self.element(name).model_dump(mode="json") for name in DURABLE_FIELDS}


class Snapshot(ContextPart):
    """The explanation of the current position, rebuilt at every accepted update."""

    names = SNAPSHOT_ELEMENTS

    anchor: Anchor
    retention_case: ContextElement
    revision_case: ContextElement
    current_evidence_and_triggers: ContextElement
    counterevidence_ids: tuple[str, ...] = ()
    unresolved_assumptions: tuple[str, ...] = ()

    def content(self) -> dict[str, Any]:
        """Return the snapshot fields without anchor metadata."""
        return {
            **{name: self.element(name).model_dump(mode="json") for name in SNAPSHOT_ELEMENTS},
            "counterevidence_ids": list(self.counterevidence_ids),
            "unresolved_assumptions": list(self.unresolved_assumptions),
        }


class Anchor(BaseModel):
    """What code bound a snapshot to; never chosen by the updater.

    ``message`` is the event id of the agent's message at ``cutoff``, whose position the
    snapshot explains, None when that message is empty.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seat: str
    hypothesis: Hypothesis
    cutoff: Round
    message: str | None
    durable_id: str
    prefix_sha256: str


class ContextElement(BaseModel):
    """Describe one context element with its evidence and epistemic status."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    summary: str
    status: Status
    evidence_ids: tuple[str, ...] = ()


Triplet = dict[Hypothesis, Context]


# -----------------------------------------------------------------------------
# Forecaster
# -----------------------------------------------------------------------------


class Forecast(BaseModel):
    """One checkpoint's forecast for one agent, committed before its target round.

    ``message`` is the event id of the agent's message at the checkpoint, None when it is
    empty; ``keep`` maps each account to the probability that the next message keeps that
    message's position, averaged over the forecast samples. ``note``, the forecaster's
    reading, is shown to the explainer once the forecast is scored, and ``challenge`` once its
    target round is a key round, on any later call; both are the first valid sample's.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    cutoff: Round
    target_round: Round
    message: str | None
    challenge: Challenge = Field(default_factory=lambda: Challenge())
    note: str = ""
    keep: dict[Hypothesis, Probability]

    @field_validator("keep")
    @classmethod
    def _every_hypothesis(cls, value: dict[str, float]) -> dict[str, float]:
        missing = [h for h in HYPOTHESES if h not in value]
        if missing:
            raise ValueError(f"keep needs every hypothesis; missing {missing}")
        return value

    @model_validator(mode="after")
    def _targets_the_next_round(self) -> Forecast:
        _check_next_round(self.cutoff, self.target_round)
        return self


class Challenge(BaseModel):
    """The strongest challenge to the agent's position, as the forecaster read it.

    ``seat`` and ``round`` are None when the forecaster named no participant or round of the
    discussion; ``strength`` is NONE when it saw no challenge.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    seat: str | None = None
    round: Round | None = None
    point: str = ""
    strength: Strength = "NONE"


class ForecastGap(BaseModel):
    """A checkpoint at which an agent got no usable forecast, and why."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    cutoff: Round
    kind: ForecastGapKind
    reason: str


# Each model above refers to models defined after it.
RevisionBank.model_rebuild()
ClaimChange.model_rebuild()
ClaimBank.model_rebuild()
Snapshot.model_rebuild()
JudgementRecord.model_rebuild()
DurableState.model_rebuild()
Context.model_rebuild()
ContextVersion.model_rebuild()
ContextBank.model_rebuild()
AgentTrack.model_rebuild()
Forecast.model_rebuild()
TrackingBank.model_rebuild()
PipelineState.model_rebuild()
TraceRun.model_rebuild()
Trace.model_rebuild()
