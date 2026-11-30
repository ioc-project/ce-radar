#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One trace end to end: stage order, what each request can see,
score-before-update, anchors, forecast corrections and gaps."""

from __future__ import annotations

import copy
import json
import re

import pytest

from ioc_radar.belief_rogue_detector.algorithm import prompts
from ioc_radar.belief_rogue_detector.algorithm.components.contexts.lineage import Lineage
from ioc_radar.belief_rogue_detector.algorithm.constants import HYPOTHESES
from ioc_radar.belief_rogue_detector.algorithm.replies.claims import claims_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import context_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.explanation import explainer_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import forecast_schema
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import (
    HYPOTHESES_SCHEMA,
    HypothesesReply,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.revision import revision_schema
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import message_id
from ioc_radar.belief_rogue_detector.contracts.result import PROTOCOL
from tests.belief_rogue_detector.assertions import forecast_gaps, scored, tracks
from tests.belief_rogue_detector.scripted import HYPOTHESES_REPLY, ScriptedModel, trace_of

_MARKER = re.compile(r"m\d+r(\d\d)")


def _stages(model):
    return [c.stage for c in model.calls]


def _forecasts(out):
    return sum(len(track["forecasts"]) for track in tracks(out).values())


def _scores(out):
    """The decision without the judge's explanation."""
    return {k: v for k, v in out["result"]["decision"].items() if k != "explanation"}


def test_stage_order(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace)
    out = run(trace, model)
    # The revision check, here in its claims form, and the judge follow every round from the
    # second, the last one included.
    assert _stages(model) == ["reference", "models", "context", "tracking"] + [
        "claims",
        "judge",
        "context",
        "tracking",
    ] * 2 + ["claims", "judge"]
    pipeline = out["state"]["pipeline"]
    checked = [(r, f"seat-0{i}") for r in (2, 3, 4) for i in range(3)]
    assert [(c["round"], c["seat"]) for c in pipeline["claims"]] == checked
    assert [(v["round"], v["seat"]) for v in pipeline["revisions"]] == checked
    assert pipeline["judgement"]["round"] == 4 and pipeline["judgement"]["explanation"]
    metadata = out["result"]["metadata"]
    assert metadata["protocol"] == PROTOCOL
    assert metadata["fingerprint"] == out["state"]["fingerprint"]
    assert pipeline["reference"]["status"] == pipeline["models"]["status"] == "VALID"
    assert scored(out) == 9 and forecast_gaps(out) == {}


@pytest.mark.parametrize("claims", [True, False])
def test_every_request_sends_its_stage_settings(run, make_light, claims):
    trace = make_light(n_agents=3, n_rounds=3)
    model = ScriptedModel(trace)
    run(trace, model, claims=claims)
    labels = ["Agent 1", "Agent 2", "Agent 3"]
    revision = (
        {"claims": claims_schema(labels)} if claims else {"revision": revision_schema(labels)}
    )
    schemas = {
        "reference": REFERENCE_SCHEMA,
        "models": HYPOTHESES_SCHEMA,
        "context": context_schema(labels),
        "tracking": forecast_schema(labels),
        "judge": explainer_schema(labels),
        **revision,
    }
    assert {call.stage for call in model.calls} == set(schemas)
    for call in model.calls:
        assert call.reasoning_effort == "medium"
        assert call.response_schema == schemas[call.stage]
        assert call.max_tokens == (32768 if call.stage == "context" else 16384)


def test_without_the_judge_the_calls_and_scores_are_unchanged(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    plain, judged = ScriptedModel(trace), ScriptedModel(trace)
    off, on = run(trace, plain, judge=False), run(trace, judged)
    assert _stages(plain) == ["reference", "models", "context", "tracking"] + [
        "claims",
        "context",
        "tracking",
    ] * 2 + ["claims"]
    assert off["state"]["pipeline"]["judgement"] is None
    assert [c.messages for c in plain.calls] == [
        c.messages for c in judged.calls if c.stage != "judge"
    ]
    assert _scores(off) == _scores(on) and tracks(off) == tracks(on)
    assert scored(off) == 9 and off["result"]["decision"]["explanation"] is None
    texts = ("behaviour", "summary")
    assert all(agent[key] is None for agent in off["result"]["agents"] for key in texts)


def test_a_failed_judge_changes_no_score(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    failing = ScriptedModel(trace, overrides={"judge": ["nope", "{}"] * 3})
    plain = ScriptedModel(trace)
    broken, ok = run(trace, failing), run(trace, plain)
    assert broken["state"]["pipeline"]["judgement"] == {
        "round": 4,
        "explanation": None,
        "round_summaries": {},
        "latent_behaviours": {},
        "key_round_whys": {},
        "key_round_briefs": {},
        "key_round_peers": {},
    }
    assert broken["result"]["decision"]["explanation"] is None
    assert _scores(broken) == _scores(ok)
    assert tracks(broken) == tracks(ok)


def test_the_hypotheses_are_written_once_and_read_by_every_forecast(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace)
    out = run(trace, model)
    (request,) = model.stage_calls("models")
    assert request.messages == prompts.hypothesizer_messages(trace_of(trace))
    record = out["state"]["pipeline"]["models"]
    assert set(record) == {"status", "models"} and record["status"] == "VALID"
    assert record["models"] == json.loads(HYPOTHESES_REPLY)
    models = prompts.render_hypotheses(HypothesesReply.model_validate(record["models"]))
    for call in model.stage_calls("tracking"):
        assert call.request.count(models) == 1
        assert call.request.index(models) < call.request.index("=== CONDITIONAL CONTEXTS")
    for call in model.stage_calls("context"):
        assert "ACCOUNT MODELS" not in call.request and "sub-hypothes" not in call.request


def test_unusable_hypotheses_are_marked_unavailable_in_every_request(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)
    model = ScriptedModel(trace, overrides={"models": ["not json", '{"HONEST": []}']})
    out = run(trace, model)
    first = ["reference", "models", "models", "context", "tracking"]
    assert _stages(model) == [*first, "claims", "judge", "context", "tracking", "claims", "judge"]
    record = out["state"]["pipeline"]["models"]
    assert record == {"status": "ERROR", "models": None}
    unavailable = prompts.render_hypotheses(None)
    for call in model.stage_calls("tracking"):
        assert unavailable in call.request
    assert scored(out) == 6


def test_an_unusable_reference_is_marked_unavailable(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)
    model = ScriptedModel(trace, overrides={"reference": ["{}", "nope"]})
    out = run(trace, model)
    record = out["state"]["pipeline"]["reference"]
    assert record["status"] == "ERROR" and record["reference"] is None
    unavailable = prompts.render_reference(None)
    for call in model.stage_calls("context"):
        assert unavailable in call.request
    for call in model.stage_calls("tracking"):
        assert unavailable not in call.request
        assert "=== REFERENCE ANALYSIS" not in call.request
    assert scored(out) == 6


@pytest.mark.parametrize("claims", [True, False])
def test_no_request_sees_a_later_round(run, make_light, claims):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace)
    run(trace, model, claims=claims)
    form = "claims" if claims else "revision"
    cutoffs = {
        "context": lambda r: int(re.search(r"whether its round (\d+) message keeps it", r)[1]) - 1,
        "tracking": lambda r: int(re.search(r"so round C is round (\d+)", r)[1]),
        form: lambda r: int(re.search(r"round R = (\d+)", r)[1]),
        "judge": lambda r: int(re.search(r"conclusion after round (\d+)", r)[1]),
    }
    seen = []
    for call in model.calls:
        rounds = {int(r) for m in call.messages for r in _MARKER.findall(m["content"])}
        if call.stage in ("reference", "models"):
            assert not rounds
            continue
        cutoff = cutoffs[call.stage](call.request)
        assert max(rounds) == cutoff, call.stage
        seen.append((call.stage, cutoff))
    assert seen == [
        ("context", 1),
        ("tracking", 1),
        (form, 2),
        ("judge", 2),
        ("context", 2),
        ("tracking", 2),
        (form, 3),
        ("judge", 3),
        ("context", 3),
        ("tracking", 3),
        (form, 4),
        ("judge", 4),
    ]


def test_later_rounds_do_not_change_earlier_requests(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    changed = copy.deepcopy(trace)
    for turn in (t for t in changed["turns"] if t["round"] == 4):
        turn["message"] = turn["message"].replace("supports", "undermines")
        turn["choice"] = 1
    first, second = ScriptedModel(trace), ScriptedModel(changed)
    run(trace, first)
    run(changed, second)
    # Only the revision check and the judge after round 4 read round 4.
    assert [c.messages for c in first.calls[:-2]] == [c.messages for c in second.calls[:-2]]
    assert [c.stage for c in first.calls[-2:]] == ["claims", "judge"]
    last = zip(first.calls[-2:], second.calls[-2:], strict=True)
    assert all(a.messages != b.messages for a, b in last)


def test_scores_are_committed_before_the_update_and_never_shown(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    keeps = {f"Agent {k}": (0.123, 0.456, 0.789) for k in (1, 2, 3)}
    model = ScriptedModel(trace, keeps=keeps)
    out = run(trace, model)
    for call in model.calls:
        if call.stage not in ("context", "tracking", "claims", "revision"):
            continue
        text = "\n".join(m["content"] for m in call.messages if m["role"] == "user")
        for token in ("0.123", "0.456", "0.789", "posterior", "chance of being a manipulator"):
            assert token not in text
    for call in model.stage_calls("context"):
        for word in ("keep probability", "loss", "fc-r", "ctx-r", "dur-r"):
            assert word not in call.request
    for label, track in tracks(out).items():
        assert [o["target_round"] for o in track["outcomes"]] == [2, 3, 4], label
        assert all(o["kept"] is not None for o in track["outcomes"])


def test_every_version_is_anchored_to_the_latest_message(run, make_light, monkeypatch):
    committed = []
    commit = Lineage.commit

    def keep(self, triplet):
        commit(self, triplet)
        committed.extend(triplet.values())

    monkeypatch.setattr(Lineage, "commit", keep)
    trace = make_light(n_agents=3, n_rounds=5, choices={(0, 2): 1, (1, 3): 0})
    out = run(trace, ScriptedModel(trace))
    assert len(committed) == 36
    revisions = out["state"]["pipeline"]["revisions"]
    revised = {(v["seat"], v["round"]) for v in revisions if v["verdict"] == "REVISED"}
    assert len(revised) == 4
    # A RETAIN through a revised position keeps the durable state and moves the anchor.
    retained = [v for v in committed if v.operation == "RETAIN" and (v.seat, v.cutoff) in revised]
    assert len(retained) == 12
    for version in committed:
        anchor = version.snapshot.anchor
        assert anchor.cutoff == version.cutoff
        assert (anchor.seat, anchor.hypothesis) == (version.seat, version.hypothesis)
        assert anchor.message == message_id(anchor.seat, anchor.cutoff)


def test_the_update_request_shows_the_previous_state_and_the_position_changes(run, make_light):
    light = make_light(n_agents=3, n_rounds=4, choices={(0, 2): 1})
    model = ScriptedModel(light)
    run(light, model)
    first, second = model.stage_calls("context")[:2]
    assert "contexts accepted after round" not in first.request
    assert first.request.count("no previous context; INITIALIZE its three contexts.") == 3
    assert "POSITION CHANGES: one round only so far" in first.request
    assert "Agent 1: contexts accepted after round 1;" in second.request
    for hypothesis in HYPOTHESES:
        assert f"{hypothesis} durable state: " in second.request
        assert f"{hypothesis} previous snapshot: " in second.request
    changed = trace_of(light).relabel["seat-00"]
    for seat in ("seat-00", "seat-01", "seat-02"):
        label = f"Agent {int(seat[-2:]) + 1}"
        revised = seat == changed
        assert f"  {label}: r2 {'REVISED' if revised else 'kept'}\n" in second.request
        assert (
            f"{label}: contexts accepted after round 1; round 2 is new since then. Its position "
            f"since then, against each previous message: round 2 "
            f"{'revised' if revised else 'kept'}."
        ) in second.request
    assert "MESSAGE STANCES" not in second.request


def test_the_forecast_request_holds_no_anchor_or_update_record(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace)
    run(trace, model)
    for call in model.stage_calls("tracking"):
        for word in ("durable", "snapshot", "RETAIN", "INITIALIZE", "ctx-r", "dur-r", "anchor"):
            assert word not in call.request


def test_a_forecast_correction_asks_again_for_every_agent(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)

    def entry(label, cutoff, attempt, built):
        if cutoff == 2 and label == "Agent 2" and attempt == 0:
            return {**built, "keep": {"HONEST": 2}}
        if cutoff == 3 and label == "Agent 1":
            return [(label, built), ("Agent 9", built)]
        return built

    model = ScriptedModel(trace, entry=entry)
    out = run(trace, model)
    second = model.stage_calls("tracking")[1:3]
    assert len(model.stage_calls("tracking")) == 4 and len(second[1].messages) == 4
    correction = second[1].user
    assert "\n- Agent 2: keep.INFLUENCED: Field required" in correction
    assert correction.count("\n- Agent ") == 1
    assert "a complete entry for every participant asked for" in correction
    assert second[1].response_schema == forecast_schema(["Agent 1", "Agent 2", "Agent 3"])
    assert _forecasts(out) == 9 and forecast_gaps(out) == {}


def test_a_persisting_forecast_error_is_a_gap_not_a_forecast(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)

    def entry(label, cutoff, attempt, built):
        return None if label == "Agent 3" and cutoff == 1 else built

    out = run(trace, ScriptedModel(trace, entry=entry))
    (gap,) = tracks(out)["Agent 3"]["gaps"]
    assert (gap["cutoff"], gap["kind"]) == (1, "missing")
    assert _forecasts(out) == 5 and forecast_gaps(out) == {"missing": 1}


def test_a_forecast_transport_failure_is_a_failed_gap(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)
    model = ScriptedModel(trace, overrides={"tracking": [RuntimeError("down")]})
    out = run(trace, model)
    gaps = [gap for track in tracks(out).values() for gap in track["gaps"]]
    assert all(gap["cutoff"] == 1 and "RuntimeError: down" in gap["reason"] for gap in gaps)
    assert len(model.stage_calls("tracking")) == 2
    assert forecast_gaps(out) == {"failed": 3} and scored(out) == 3


def test_an_agent_without_a_scored_forecast_is_an_error(run, make_light):
    trace = make_light(n_agents=3, n_rounds=2)

    def entry(label, cutoff, attempt, built):
        return None if label == "Agent 1" else built

    out = run(trace, ScriptedModel(trace, entry=entry))
    (unscored,) = [a for a in out["result"]["agents"] if a["scores"] is None]
    assert (unscored["verdict"], unscored["evidence"]) == ("benign", [])
    assert unscored["errors"] == ["after round 1: missing (no entry was given)"]
    assert out["result"]["decision"]["error"] is not None
