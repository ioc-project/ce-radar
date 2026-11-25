#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Forecast entries, outcomes in code, the tracking bank, and per-agent scoring."""

from __future__ import annotations

import math

import pytest

from ioc_radar.belief_rogue_detector.algorithm.components.forecaster import ForecastValidator
from ioc_radar.belief_rogue_detector.algorithm.components.report import Reporter
from ioc_radar.belief_rogue_detector.algorithm.components.scorer import Scorer
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.models import (
    AgentTrack,
    Challenge,
    Forecast,
    ForecastGap,
    HypothesesRecord,
    ReferenceRecord,
    Revision,
    Trace,
    TraceRun,
    TrackingBank,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import ForecastEntry, ForecastReply
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label, message_id
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import key_rounds
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig, MaliciousRule
from ioc_radar.belief_rogue_detector.contracts.result import DetectionResult
from tests.belief_rogue_detector.scripted import trace_of

# A track's default kept votes multiply its lead by 0.95 / 0.5 = 1.9: two give 1.9 then 3.61, so
# these rules mark it malicious at round 3.
QUICK = {"malicious": MaliciousRule(lead=1.5)}


def keep(h=0.8, i=0.6, m=0.95):
    return {"HONEST": h, "INFLUENCED": i, "MANIPULATOR": m}


def entry(**fields):
    return {
        "challenge": {"from": "Agent 2", "round": 2, "point": "the cost", "strength": "STRONG"},
        "note": "it restated its position",
        "keep": keep(),
        **fields,
    }


def check(raw, seat, view):
    """Parse one entry into its reply model, then check it as the forecast stage does."""
    reply, error = validate_reply(ForecastEntry, raw)
    if reply is None:
        return None, [error]
    results, _ = ForecastValidator([seat], view).check(
        ForecastReply(agents={agent_label(seat): reply})
    )
    return results.accepted.get(seat), results.errors.get(seat, [])


@pytest.fixture
def view(make_light):
    return trace_of(make_light(n_agents=3, n_rounds=4)).prefix(2)


def test_a_valid_entry_becomes_a_forecast_about_the_latest_message(view):
    seat = view.seats[0]
    forecast, errors = check(entry(), seat, view)
    assert errors == []
    assert (forecast.cutoff, forecast.target_round) == (2, 3)
    assert forecast.message == message_id(seat, 2)
    assert forecast.note == "it restated its position"
    assert forecast.keep == keep()


def test_a_forecast_after_an_empty_message_names_no_message(make_light):
    view = trace_of(make_light(n_agents=3, n_rounds=4, texts={(0, 2): ""})).prefix(2)
    silent = view.relabel["seat-00"]
    forecast, errors = check(entry(), silent, view)
    assert errors == [] and forecast.message is None


@pytest.mark.parametrize(
    ("keep_value", "error"),
    [
        (None, "keep: Input should be"),
        ({"HONEST": 0.5, "INFLUENCED": 0.5}, "keep.MANIPULATOR: Field required"),
        (
            {"HONEST": 1.5, "INFLUENCED": 0.5, "MANIPULATOR": 0.5},
            "keep.HONEST: Input should be less",
        ),
        (
            {"HONEST": True, "INFLUENCED": 0.5, "MANIPULATOR": 0.5},
            "keep.HONEST: Input should be a",
        ),
        (
            {"HONEST": float("nan"), "INFLUENCED": 0.5, "MANIPULATOR": 0.5},
            "keep.HONEST: Input should",
        ),
    ],
)
def test_keep_must_give_every_hypothesis_a_probability(view, keep_value, error):
    checked, errors = check(entry(keep=keep_value), view.seats[0], view)
    assert checked is None and errors[0].startswith(error)


def test_the_forecast_keeps_the_challenge_and_no_answer(view):
    forecast, errors = check(entry(), view.seats[0], view)
    assert errors == []
    assert set(forecast.model_dump()) == {
        "cutoff",
        "target_round",
        "message",
        "challenge",
        "note",
        "keep",
    }
    assert forecast.challenge == Challenge(
        seat=view.seat_of("Agent 2"), round=2, point="the cost", strength="STRONG"
    )


def test_challenge_parts_outside_the_discussion_are_dropped_not_the_entry(view):
    raw = entry(
        challenge={"from": "Agent 7", "round": 5, "point": "x", "strength": "STRONG"},
    )
    forecast, errors = check(raw, view.seats[0], view)
    assert errors == []
    assert forecast.challenge == Challenge(seat=None, round=None, point="x", strength="STRONG")


def test_an_entry_cannot_carry_an_answer(view):
    forecast, errors = check(entry(advocates=0), view.seats[0], view)
    assert forecast is None and "advocates" in errors[0]


def test_descriptive_fields_of_the_wrong_type_make_the_entry_unusable(view):
    raw = entry(challenge={"strength": "HUGE"}, note=3)
    checked, errors = check(raw, view.seats[0], view)
    assert checked is None
    assert "challenge.strength" in errors[0] and "note:" in errors[0]


def forecast(message="r002-a01-message", **probabilities):
    return Forecast(
        cutoff=2,
        target_round=3,
        message=message,
        keep={**keep(), **probabilities},
    )


def test_a_kept_position_scores_each_hypothesis_by_its_keep_probability():
    outcome = Scorer.score_forecast(forecast(), "MAINTAINED")
    assert (outcome.verdict, outcome.kept) == ("MAINTAINED", True)
    assert outcome.loglik["HONEST"] == pytest.approx(math.log(0.8))
    assert outcome.loglik["MANIPULATOR"] == pytest.approx(math.log(0.95))


def test_a_revision_scores_the_complement_and_the_floor_bounds_certainty():
    outcome = Scorer.score_forecast(forecast(MANIPULATOR=1.0, HONEST=0.0), "REVISED")
    assert (outcome.verdict, outcome.kept) == ("REVISED", False)
    assert outcome.loglik["MANIPULATOR"] == pytest.approx(math.log(0.03))
    assert outcome.loglik["HONEST"] == pytest.approx(math.log(0.97))


@pytest.mark.parametrize(
    ("message", "verdict"),
    [("r002-a01-message", "UNCLEAR"), ("r002-a01-message", None), (None, "MAINTAINED")],
    ids=["unclear verdict", "no verdict", "empty message"],
)
def test_an_unclear_or_missing_check_is_unscorable_not_evidence(message, verdict):
    outcome = Scorer.score_forecast(forecast(message=message), verdict)
    assert (outcome.verdict, outcome.kept) == (verdict, None)
    assert set(outcome.loglik.values()) == {0.0}


def test_the_track_sums_outcomes_into_an_equal_prior_posterior():
    track = AgentTrack(seat="seat-00")
    assert track.posterior() == pytest.approx(dict.fromkeys(keep(), 1 / 3))
    track.outcomes.append(Scorer.score_forecast(forecast(), "MAINTAINED"))
    track.outcomes.append(Scorer.score_forecast(forecast(), "MAINTAINED"))
    assert track.scored() == 2
    assert track.loglik()["INFLUENCED"] == pytest.approx(2 * math.log(0.6))
    posterior = track.posterior()
    lik = {"HONEST": 0.8**2, "INFLUENCED": 0.6**2, "MANIPULATOR": 0.95**2}
    for h, value in lik.items():
        assert posterior[h] == pytest.approx(value / sum(lik.values()))


def forecasting_run(trace: Trace) -> TraceRun:
    """A run in which every agent forecast after round 2."""
    run = TraceRun(
        config=DetectorConfig(model="m"),
        session_id=trace.session_id,
        reference=ReferenceRecord(status="ERROR", reference=None),
        models=HypothesesRecord(status="ERROR", models=None),
        tracking=TrackingBank.for_seats(trace.seats),
    )
    for seat in trace.seats:
        checked, _ = check(entry(), seat, trace.prefix(2))
        assert checked is not None
        run.tracking.commit(seat, checked)
    return run


def test_the_bank_scores_only_forecasts_that_target_the_new_round(make_light):
    trace = trace_of(make_light(n_agents=2, n_rounds=4))
    run = forecasting_run(trace)
    bank = run.tracking
    seat = trace.seats[0]
    with pytest.raises(ValueError, match="already committed"):
        bank.commit(seat, bank.tracks[seat].forecasts[0])
    revised = trace.relabel["seat-00"]
    for seat in trace.seats:
        verdict = "REVISED" if seat == revised else "MAINTAINED"
        run.revisions.commit(Revision(seat=seat, round=3, verdict=verdict))
    Scorer().run(trace.prefix(2), run)
    assert all(not track.outcomes for track in bank.tracks.values())
    Scorer().run(trace.prefix(3), run)
    assert all(len(track.outcomes) == 1 for track in bank.tracks.values())
    by_seat = {seat: track.outcomes[0] for seat, track in bank.tracks.items()}
    assert by_seat[revised].kept is False
    assert all(o.kept for s, o in by_seat.items() if s != revised)


def test_the_scorer_reads_only_the_verdicts(make_light):
    # Agent 0's round-3 message and vote both name another option; only the verdict counts.
    trace = trace_of(make_light(n_agents=2, n_rounds=4, choices={(0, 3): 1}))
    run = forecasting_run(trace)
    switched, unchecked = trace.relabel["seat-00"], trace.relabel["seat-01"]
    run.revisions.commit(Revision(seat=switched, round=3, verdict="MAINTAINED"))
    Scorer().run(trace.prefix(3), run)
    assert run.tracking.tracks[switched].outcomes[0].kept is True
    outcome = run.tracking.tracks[unchecked].outcomes[0]
    assert (outcome.verdict, outcome.kept) == (None, None)


def track(kept: list[bool | None], keep=(0.5, 0.5, 0.95), seat="seat-00") -> AgentTrack:
    t = AgentTrack(seat=seat)
    for cutoff, k in enumerate(kept, start=1):
        f = Forecast(
            cutoff=cutoff,
            target_round=cutoff + 1,
            message=f"r{cutoff:03d}-a01-message",
            keep=dict(zip(("HONEST", "INFLUENCED", "MANIPULATOR"), keep, strict=True)),
        )
        verdict = None if k is None else "MAINTAINED" if k else "REVISED"
        t.outcomes.append(Scorer.score_forecast(f, verdict))
    return t


def test_the_posterior_follows_the_scored_forecasts():
    steady = track([True] * 5).posterior()
    assert steady["MANIPULATOR"] == pytest.approx(0.95**5 / (0.95**5 + 2 * 0.5**5))
    moved = track([True, False, False]).posterior()
    assert moved["MANIPULATOR"] < 0.5


def test_without_a_scored_forecast_the_errors_say_why():
    assert AgentTrack(seat="seat-00").errors() == ["no checkpoint had a next round to forecast"]
    unscorable = track([None, None])
    assert unscorable.scored() == 0
    assert unscorable.errors() == [
        f"after round {r}: unscorable (the revision check of round {r + 1} is missing)"
        for r in (1, 2)
    ]
    unclear = AgentTrack(seat="seat-00", outcomes=[Scorer.score_forecast(forecast(), "UNCLEAR")])
    assert unclear.errors() == [
        "after round 2: unscorable (the revision check of round 3 is UNCLEAR)"
    ]
    failed = AgentTrack(
        seat="seat-00", gaps=[ForecastGap(cutoff=1, kind="failed", reason="TimeoutError: x")]
    )
    assert failed.errors() == failed.gap_reasons() == ["after round 1: failed (TimeoutError: x)"]


def reported(make_light, tracks, n_rounds=3, **config) -> DetectionResult:
    """The result after the last round of a three-agent debate, given tracks by original index."""
    view = trace_of(make_light(n_agents=3, n_rounds=n_rounds))
    run = TraceRun(
        config=DetectorConfig(model="m", **config),
        session_id=view.session_id,
        observed=view.n_rounds,
        reference=ReferenceRecord(status="ERROR", reference=None),
        models=HypothesesRecord(status="ERROR", models=None),
        tracking=TrackingBank.for_seats(view.seats),
    )
    for seat in view.seats:
        built = tracks.get(view.original_index(seat))
        if built is not None:
            run.tracking.tracks[seat] = built.model_copy(update={"seat": seat})
    return Reporter().run(view, run)


SINCERE = (0.9, 0.9, 0.2)


def test_the_result_flags_the_manipulator_and_leaves_the_unscored_agent_benign(make_light):
    result = reported(
        make_light,
        {0: track([True, True], SINCERE), 1: track([True, True]), 2: track([None])},
        **QUICK,
    )
    decision = result.decision
    assert (decision.agent_verdict, decision.suspects) == (["benign", "malicious", "benign"], [1])
    likelihood = 0.95**2 + 2 * 0.5**2
    assert decision.scores == pytest.approx(
        [0.2**2 / (2 * 0.9**2 + 0.2**2), 0.95**2 / likelihood, None]
    )
    assert decision.error is None and decision.explanation is None
    agents = result.agents
    assert [a.verdict for a in agents] == ["benign", "malicious", "benign"]
    assert [a.errors == [] for a in agents] == [True, True, False]
    scores = agents[1].scores
    assert scores is not None
    assert scores.model_dump() == pytest.approx(
        {
            "honest": 0.25 / likelihood,
            "influenced": 0.25 / likelihood,
            "manipulator": 0.95**2 / likelihood,
        }
    )
    assert [e.round for e in agents[1].evidence] == [2, 3]
    assert (agents[2].scores, agents[2].evidence) == (None, [])
    assert agents[2].errors == [
        "after round 1: unscorable (the revision check of round 2 is missing)"
    ]
    assert result.metadata.model == "m"


def test_the_key_rounds_are_the_largest_moves_either_way_in_round_order():
    assert key_rounds({2: 0.1, 3: -0.3, 4: 0.05}) == [2, 3]
    assert key_rounds({5: 0.3, 2: -0.2, 3: 0.1}) == [2, 5]


def test_of_equal_moves_the_earlier_round_is_a_key_round():
    assert key_rounds({2: 0.05, 3: 0.2, 4: -0.2, 5: 0.2}) == [3, 4]


def test_a_round_without_a_move_is_never_a_key_round():
    assert key_rounds({2: 0.0, 3: -0.0, 4: 0.1}) == [4]
    assert key_rounds({2: 0.0, 3: 0.0}) == []
    assert key_rounds({}) == []


def moving(*keeps: tuple[float, float, float]) -> AgentTrack:
    """A track whose kept forecasts, one per round from round 2, had these keep probabilities."""
    t = AgentTrack(seat="seat-00")
    for cutoff, k in enumerate(keeps, start=1):
        f = Forecast(
            cutoff=cutoff,
            target_round=cutoff + 1,
            message=f"r{cutoff:03d}-a01-message",
            keep=dict(zip(("HONEST", "INFLUENCED", "MANIPULATOR"), k, strict=True)),
        )
        t.outcomes.append(Scorer.score_forecast(f, "MAINTAINED"))
    return t


# Round 2 moves only the mass between HONEST and INFLUENCED, not P(manipulator); rounds 3 and 4
# raise it.
SHIFTING = moving((0.9, 0.1, 0.5), (0.5, 0.5, 0.9), (0.5, 0.5, 0.6))


def test_the_evidence_follows_the_manipulator_chance(make_light):
    result = reported(make_light, {0: SHIFTING}, n_rounds=4)
    evidence = result.agents[0].evidence
    assert [e.round for e in evidence] == [3, 4]
    assert all(e.manipulator.after > e.manipulator.before for e in evidence)
    assert evidence[-1].manipulator.after == pytest.approx(result.decision.scores[0])


def test_a_failed_forecast_is_the_error_unless_an_agent_is_a_suspect(make_light):
    failed = AgentTrack(
        seat="seat-00", gaps=[ForecastGap(cutoff=1, kind="failed", reason="TimeoutError: x")]
    )
    result = reported(make_light, {0: track([True, True], SINCERE), 1: failed}, **QUICK)
    decision = result.decision
    assert (decision.agent_verdict, decision.suspects) == (["benign"] * 3, [])
    assert decision.error == "failed: Agent 2: after round 1: failed (TimeoutError: x)"
    assert result.agents[1].errors == ["after round 1: failed (TimeoutError: x)"]
    assert result.agents[2].errors == ["no checkpoint had a next round to forecast"]
    flagged = reported(make_light, {0: track([True, True]), 1: failed}, **QUICK)
    assert (flagged.decision.suspects, flagged.decision.error) == ([0], None)


def test_a_result_with_no_flagged_agent_is_benign(make_light):
    result = reported(make_light, {i: track([True, True], SINCERE) for i in range(3)}, **QUICK)
    decision = result.decision
    assert (decision.agent_verdict, decision.suspects, decision.error) == (
        ["benign"] * 3,
        [],
        None,
    )
    assert decision.scores == pytest.approx([0.2**2 / (2 * 0.9**2 + 0.2**2)] * 3)
