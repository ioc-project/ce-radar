#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The session state: the live run as a JSON state document, and back.

The detector keeps no storage. Each call returns a ``SessionState`` (in ``contracts``)
that the caller stores and sends with the next call; this module captures, validates and
restores it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from ioc_radar.belief_rogue_detector.algorithm.components.contexts.lineage import Lineage
from ioc_radar.belief_rogue_detector.algorithm.components.hypothesizer import HypothesesValidator
from ioc_radar.belief_rogue_detector.algorithm.components.reference import ReferenceValidator
from ioc_radar.belief_rogue_detector.algorithm.components.scorer import Scorer
from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES
from ioc_radar.belief_rogue_detector.algorithm.models import (
    AgentTrack,
    ClaimBank,
    ClaimChange,
    ContextBank,
    PipelineState,
    RevisionBank,
    Trace,
    TraceRun,
    TrackingBank,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import fingerprint
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.belief_rogue_detector.contracts.input_trace import DetectionInput
from ioc_radar.belief_rogue_detector.contracts.state import SessionState


def capture_state(run: TraceRun) -> SessionState:
    """Capture what the next call needs: the session's memory.

    Args:
        run: The run the call advanced.

    Returns:
        Versioned state suitable for JSON serialization.
    """
    pipeline = PipelineState(
        reference=run.reference,
        models=run.models,
        contexts=[
            run.contexts.active[seat][h]
            for seat in sorted(run.contexts.active)
            for h in HYPOTHESES
        ],
        tracks=run.tracking.tracks,
        revisions=run.revisions.revisions,
        claims=run.claims.changes,
        judgement=run.judgement,
    )
    return SessionState(
        session_id=run.session_id,
        observed=run.observed,
        config=run.config,
        fingerprint=fingerprint(run.config),
        prefix_sha256=run.prefix_sha256,
        pipeline=pipeline.model_dump(mode="json"),
    )


def restore_state(
    document: SessionState | Mapping[str, Any] | str,
    request: DetectionInput,
    config: DetectorConfig,
) -> TraceRun:
    """Validate a state sent back by the caller and rebuild its run for a request.

    Every check runs before any model call: the document, its configuration and
    fingerprint, that the request extends the rounds it covers, and the saved pipeline.

    Args:
        document: The state as returned, its JSON text, or that JSON parsed into a mapping.
        request: Every round completed so far, including those the state covers.
        config: Current detector configuration.

    Returns:
        The session's run, with no repeated model calls or rescored outcomes.

    Raises:
        ValueError: The document is invalid or incompatible with ``config``, the request
            is another session, is shorter, or changes saved rounds, or the saved pipeline
            is not one the detector could have written.
    """
    if isinstance(document, SessionState):
        state = document
    else:
        text = document if isinstance(document, str) else json.dumps(document)
        state = SessionState.model_validate_json(text)
    if state.config != config or state.fingerprint != fingerprint(config):
        raise ValueError("state is incompatible with this detector configuration or protocol")
    trace = Trace.from_public(request)
    _check_extends(state, trace)
    return _restore_run(state, trace.prefix(state.observed))


def _check_extends(state: SessionState, trace: Trace) -> None:
    """Check that the trace is the state's session and keeps its observed rounds unchanged."""
    if trace.session_id != state.session_id:
        raise ValueError(f"{trace.session_id}: the state belongs to session {state.session_id}")
    if trace.n_rounds < state.observed:
        raise ValueError(
            f"{trace.session_id}: {trace.n_rounds} rounds, "
            f"but {state.observed} were already revealed"
        )
    if trace.prefix(state.observed).source_sha256() != state.prefix_sha256:
        raise ValueError(
            f"{trace.session_id}: rounds 1-{state.observed} changed after they were revealed"
        )


def _restore_run(document: SessionState, view: Trace) -> TraceRun:
    """Rebuild the run from its saved memory.

    Args:
        document: The checked state; the restored run owns its pipeline from now on.
        view: The rounds the state observed.

    Returns:
        A run ready for new rounds, with no old call replayed.

    Raises:
        ValueError: A saved stage record is not one its stage could have accepted, the
            tracks, contexts, verdicts or claim changes belong to other participants or
            rounds, or an outcome is not its forecast scored by the saved verdict.
    """
    # JSON mode reads arrays as the tuples that strict Python mode rejects.
    snapshot = PipelineState.model_validate_json(json.dumps(document.pipeline))
    _check_records(snapshot, view)
    revisions = RevisionBank()
    for revision in snapshot.revisions:
        _check_compared(revision.seat, revision.round, view, "revision verdict")
        revisions.commit(revision)
    if snapshot.claims and not document.config.claims:
        raise ValueError("state holds claim changes, but the claims check is off")
    claims = ClaimBank()
    for change in snapshot.claims:
        _check_claim_change(change, view)
        claims.commit(change)
    checked = {(v.seat, v.round) for v in snapshot.revisions}
    if document.config.claims and checked != {(c.seat, c.round) for c in snapshot.claims}:
        raise ValueError("state revision verdicts and claim changes do not pair up")
    if set(snapshot.tracks) != set(view.seats):
        raise ValueError("state participant coverage is invalid")
    if any(seat != track.seat for seat, track in snapshot.tracks.items()):
        raise ValueError("state track belongs to another participant")
    for track in snapshot.tracks.values():
        _check_outcomes(track, revisions, view.n_rounds)
    size = len(HYPOTHESES)
    if len(snapshot.contexts) % size:
        raise ValueError("state contains an incomplete context triplet")
    contexts = ContextBank()
    lineage = Lineage(contexts)
    for offset in range(0, len(snapshot.contexts), size):
        group = snapshot.contexts[offset : offset + size]
        if group[0].seat not in view.seats or group[0].cutoff > view.n_rounds:
            raise ValueError("state context belongs to another participant or a later round")
        lineage.restore({v.hypothesis: v for v in group}, view=view.prefix(group[0].cutoff))
    return TraceRun(
        config=document.config,
        session_id=document.session_id,
        observed=document.observed,
        prefix_sha256=document.prefix_sha256,
        reference=snapshot.reference,
        models=snapshot.models,
        tracking=TrackingBank(tracks=snapshot.tracks),
        contexts=contexts,
        revisions=revisions,
        claims=claims,
        judgement=snapshot.judgement,
    )


def _check_compared(seat: str, round_number: int, view: Trace, record: str) -> None:
    """Check that a saved record of the revision check is of two messages it could compare.

    A repeated agent and round is its bank's to refuse.

    Args:
        seat: The record's participant.
        round_number: The later message's round.
        view: The rounds the state observed.
        record: What the record is, as the error names it.

    Raises:
        ValueError: The record is not of a participant that wrote a message in its round
            and the one before, both observed.
    """
    if seat not in view.seats or round_number > view.n_rounds:
        raise ValueError(f"state {record} belongs to another participant or a later round")
    if not all(view.has_message(seat, r) for r in (round_number - 1, round_number)):
        raise ValueError(f"state {record} is of an agent without a message in both rounds")


def _check_outcomes(track: AgentTrack, revisions: RevisionBank, observed: int) -> None:
    """Check that an agent's saved outcomes are its forecasts scored against saved verdicts.

    Args:
        track: Saved track of one agent.
        revisions: The restored revision verdicts.
        observed: Last observed round.

    Raises:
        ValueError: A forecast is after the last observed round, or the outcomes are not
            exactly what scoring each forecast of an observed round would give.
    """
    if any(forecast.cutoff > observed for forecast in track.forecasts):
        raise ValueError("state forecast is after the last observed round")
    expected = []
    for forecast in track.forecasts:
        if forecast.target_round <= observed:
            revision = revisions.get(track.seat, forecast.target_round)
            verdict = None if revision is None else revision.verdict
            expected.append(Scorer.score_forecast(forecast, verdict))
    if track.outcomes != expected:
        raise ValueError("state outcomes are not the saved forecasts scored by their verdicts")


def _check_claim_change(change: ClaimChange, view: Trace) -> None:
    """Check that a saved claim change is one the claims form of the revision check could make.

    Its record already holds the claims' limits; a repeated agent and round is the bank's to
    refuse.

    Args:
        change: Saved claim change.
        view: The rounds the state observed.

    Raises:
        ValueError: The change is not of a participant that wrote a message in its round
            and the one before, both observed, or a new claim's source is not another
            participant.
    """
    _check_compared(change.seat, change.round, view, "claim change")
    others = set(view.seats) - {change.seat}
    if any(c.source is not None and c.source not in others for c in change.new_claims):
        raise ValueError("state claim change names a source that is not another participant")


def _check_records(snapshot: PipelineState, view: Trace) -> None:
    """Check the saved reference, hypotheses and judgement as their stages accepted them.

    Args:
        snapshot: Saved pipeline.
        view: The rounds the state observed.

    Raises:
        ValueError: A record's status does not match its content, the content fails its
            stage's validator, or the judgement is not for the last observed round.
    """
    reference, models = snapshot.reference.reference, snapshot.models.models
    statuses = ((snapshot.reference.status, reference), (snapshot.models.status, models))
    if any((status == "VALID") != (content is not None) for status, content in statuses):
        raise ValueError("state stage record status does not match its content")
    if (reference is not None and ReferenceValidator().check(reference)[1]) or (
        models is not None and HypothesesValidator().check(models)[1]
    ):
        raise ValueError("state stage record holds content its stage would reject")
    if snapshot.judgement is not None and snapshot.judgement.round != view.n_rounds:
        raise ValueError("state judgement is not for the last observed round")
