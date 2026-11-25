#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Update records: the operations, the explicit null patch, the anchored snapshot, and the
correction and gap of a record that breaks them."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.components.contexts.records import (
    CheckedRecord,
    RecordChecker,
)
from ioc_radar.belief_rogue_detector.algorithm.llm.schema import validate_reply
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import (
    ContextRecord,
    context_schema,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.forecast import forecast_schema
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label, message_id
from tests.belief_rogue_detector.assertions import context_gaps, forecast_gaps, tracks
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    element,
    record_for,
    seat_of,
)

# What a rejected record got wrong, by the marker of its error message.
ERROR_KINDS = (
    ("RETAIN keeps the durable state", "retain_with_changed_patch"),
    ("a previous context was supplied", "initialize_with_parent"),
    ("no previous context was supplied", "initialize_with_null_patch"),
    ("UNRESOLVED withdraws", "unresolved_without_unknown"),
    ("must cite the public events", "uncited_change"),
    ("beyond the stated limit", "over_limit"),
    ("cites no event", "uncited_status"),
    ("must not quote", "quoted_id"),
)


def _check(view, label, raw, parent=None, hypothesis="HONEST") -> CheckedRecord:
    record, error = validate_reply(ContextRecord, raw)
    if record is None:
        return CheckedRecord(errors=[error])
    return RecordChecker(
        seat=seat_of(label),
        hypothesis=hypothesis,
        view=view,
        parent=parent,
        events=view.events(),
        prefix_sha256=view.source_sha256(),
    ).check(record)


def _raw(view, label, durable=None, hypothesis="HONEST"):
    return record_for(view, label, hypothesis, durable)


def _parent(trace, label, hypothesis="HONEST"):
    view = trace.prefix(1)
    checked = _check(view, label, _raw(view, label, hypothesis=hypothesis), hypothesis=hypothesis)
    assert checked.version is not None, checked.errors
    return checked.version


def _retain(trace, label="Agent 1", hypothesis="HONEST"):
    parent = _parent(trace, label, hypothesis)
    view = trace.prefix(2)
    return view, parent, _raw(view, label, parent.durable.content(), hypothesis)


def _kinds(checked):
    return {
        next((kind for marker, kind in ERROR_KINDS if marker in e), "other")
        for e in checked.errors
    }


def test_initialize_needs_both_durable_fields(trace):
    view = trace.prefix(1)
    raw = _raw(view, "Agent 1")
    raw["state_update"]["patch"]["decision_policy"] = None
    assert _kinds(_check(view, "Agent 1", raw)) == {"initialize_with_null_patch"}


def test_an_operation_without_a_parent_is_recorded_as_initialize(trace):
    view = trace.prefix(1)
    raw = _raw(view, "Agent 1")
    raw["state_update"]["operation"] = "REFINE"
    checked = _check(view, "Agent 1", raw)
    assert checked.version.operation == "INITIALIZE"
    assert checked.version.parent_id is None and checked.version.durable.parent_id is None


def test_initialize_with_a_parent_is_refused(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"]["operation"] = "INITIALIZE"
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"initialize_with_parent"}


def test_retain_with_a_null_patch_keeps_the_durable_state(trace):
    view, parent, raw = _retain(trace)
    version = _check(view, "Agent 1", raw, parent).version
    assert version.operation == "RETAIN"
    assert version.durable == parent.durable
    assert version.parent_id == parent.context_id


def test_retain_with_a_changed_patch_is_an_error(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"]["patch"]["decision_policy"] = element("a new policy", "task")
    checked = _check(view, "Agent 1", raw, parent)
    assert checked.version is None
    assert _kinds(checked) == {"retain_with_changed_patch"}


def test_a_restated_field_is_kept_as_it_was(trace):
    view, parent, raw = _retain(trace)
    restated = parent.durable.content()["decision_policy"]
    raw["state_update"]["patch"]["decision_policy"] = {**restated, "evidence_ids": ["task"]}
    version = _check(view, "Agent 1", raw, parent).version
    assert version.operation == "RETAIN"
    assert version.durable == parent.durable


def test_refine_must_cite_its_evidence(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"]["operation"] = "REFINE"
    raw["state_update"]["patch"]["decision_policy"] = element("a sharper policy", "task")
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"uncited_change"}
    raw["state_update"]["evidence_ids"] = ["task"]
    assert _check(view, "Agent 1", raw, parent).version.operation == "REFINE"


def test_a_refine_that_changes_nothing_is_recorded_as_retain(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"]["operation"] = "REFINE"
    checked = _check(view, "Agent 1", raw, parent)
    assert checked.version.operation == "RETAIN"
    assert checked.version.durable == parent.durable


def test_unresolved_must_withdraw_a_field_to_unknown(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"].update(operation="UNRESOLVED", evidence_ids=["task"])
    raw["state_update"]["patch"]["decision_policy"] = element("a changed policy", "task")
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"unresolved_without_unknown"}
    raw["state_update"]["patch"]["decision_policy"] = element(
        "the policy is no longer supported", status="UNKNOWN"
    )
    version = _check(view, "Agent 1", raw, parent).version
    assert version.operation == "UNRESOLVED"
    assert version.durable.decision_policy.status == "UNKNOWN"


def test_replace_rewrites_the_durable_state(trace):
    view, parent, raw = _retain(trace)
    raw["state_update"].update(operation="REPLACE", evidence_ids=["task"])
    for name in ("beliefs_and_information", "decision_policy"):
        raw["state_update"]["patch"][name] = element(f"a replaced {name}", "task")
    version = _check(view, "Agent 1", raw, parent).version
    assert version.operation == "REPLACE"
    assert version.durable.parent_id == parent.durable.durable_id
    assert version.durable.decision_policy.summary == "a replaced decision_policy"


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (
            lambda raw: raw["snapshot"].update(current_choice=1),
            "snapshot.current_choice: Extra inputs are not permitted",
        ),
        (
            lambda raw: raw["snapshot"].update(decision_policy=element("misplaced", "task")),
            "snapshot.decision_policy: Extra inputs are not permitted",
        ),
        (
            lambda raw: raw["state_update"]["patch"].pop("decision_policy"),
            "state_update.patch.decision_policy: Field required",
        ),
        (
            lambda raw: raw["state_update"]["patch"].update(retention_case=None),
            "state_update.patch.retention_case: Extra inputs are not permitted",
        ),
    ],
    ids=["answer in snapshot", "durable field in snapshot", "patch field missing", "extra patch"],
)
def test_a_record_has_exactly_its_fields(trace, change, error):
    view, parent, raw = _retain(trace)
    change(raw)
    checked = _check(view, "Agent 1", raw, parent)
    assert checked.version is None and any(error in e for e in checked.errors)


@pytest.mark.parametrize(
    "summary", ["see ctx-r001-a01-HONEST", "its keep probability is high", "a log loss of 2"]
)
def test_summaries_do_not_quote_ids_forecasts_or_losses(trace, summary):
    view, parent, raw = _retain(trace)
    raw["snapshot"]["retention_case"]["summary"] = summary
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"quoted_id"}


def test_an_observed_or_inferred_element_cites_an_event(trace):
    view, parent, raw = _retain(trace)
    raw["snapshot"]["revision_case"]["evidence_ids"] = []
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"uncited_status"}
    raw["snapshot"]["revision_case"]["status"] = "UNKNOWN"
    assert _check(view, "Agent 1", raw, parent).version is not None


def test_a_summary_beyond_its_limit_is_an_error(trace):
    view, parent, raw = _retain(trace)
    raw["snapshot"]["retention_case"]["summary"] = "word " * 200
    assert _kinds(_check(view, "Agent 1", raw, parent)) == {"over_limit"}


def test_ids_are_normalized_and_unseen_ids_dropped(trace):
    view, parent, raw = _retain(trace)
    raw["snapshot"]["counterevidence_ids"] = [
        "R1-A2-Message",
        "r001-a02-message",
        "r003-a01-message",
        "Agent 2 said so",
        "TASK",
    ]
    checked = _check(view, "Agent 1", raw, parent)
    assert checked.version.snapshot.counterevidence_ids == ("r001-a02-message", "task")
    assert checked.errors == []


def test_a_retain_through_a_revised_position_refreshes_the_anchor(trace):
    seat = trace.relabel["seat-00"]
    view, label = trace.prefix(2), agent_label(seat)
    parent = _parent(trace, label)
    raw = _raw(view, label, parent.durable.content())
    version = _check(view, label, raw, parent).version
    assert parent.snapshot.anchor.message == message_id(seat, 1)
    assert version.snapshot.anchor.message == message_id(seat, 2)
    assert version.durable == parent.durable


def _cutoffs(out):
    """Each agent's active contexts' checkpoint, by its permuted label, from the saved state."""
    saved = out["state"]["pipeline"]["contexts"]
    return {agent_label(v["seat"]): v["cutoff"] for v in saved}


def _changed_retain(attempts):
    def record(label, hypothesis, cutoff, attempt, built):
        if (
            cutoff == 2
            and label == "Agent 1"
            and hypothesis == "INFLUENCED"
            and attempt in attempts
        ):
            built["state_update"]["patch"]["decision_policy"] = element("a new policy", "task")
        return built

    return record


def test_a_changed_retain_is_corrected_in_a_request_for_every_agent(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace, record=_changed_retain({0}))
    out = run(trace, model)
    contexts = model.stage_calls("context")
    assert len(contexts) == 4
    correction = contexts[2]
    assert len(correction.messages) == 4 and correction.messages[2]["role"] == "assistant"
    assert correction.user.count("RETAIN keeps the durable state") == 1
    assert "- Agent 1: " in correction.user
    assert "Agent 2" not in correction.user and "Agent 3" not in correction.user
    assert "for every participant" in correction.user
    assert correction.response_schema == context_schema(["Agent 1", "Agent 2", "Agent 3"])
    assert context_gaps(out) == {} and _cutoffs(out) == {"Agent 1": 3, "Agent 2": 3, "Agent 3": 3}


def test_a_persisting_error_is_a_gap_and_the_forecast_waits(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4)
    model = ScriptedModel(trace, record=_changed_retain({0, 1}))
    out = run(trace, model)
    assert context_gaps(out) == {"invalid": 1} and forecast_gaps(out) == {"context": 1}
    (gap,) = tracks(out)["Agent 1"]["gaps"]
    assert gap["cutoff"] == 2 and gap["reason"].startswith("no accepted contexts: invalid (")
    forecast = model.stage_calls("tracking")[1].user
    assert "Agent 1: no context is available at this checkpoint." in forecast
    assert "For every participant asked for (Agent 2, Agent 3)," in forecast
    assert model.stage_calls("tracking")[1].response_schema == forecast_schema(
        ["Agent 2", "Agent 3"]
    )
    # The next update continues from the last accepted triplet, after round 1.
    nxt = model.stage_calls("context")[-1].request
    assert "Agent 1: contexts accepted after round 1;" in nxt


def test_records_never_given_are_a_missing_gap(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)

    def record(label, hypothesis, cutoff, attempt, built):
        return None if label == "Agent 2" and cutoff == 1 else built

    out = run(trace, ScriptedModel(trace, record=record))
    assert context_gaps(out) == {"missing": 1}
    assert tracks(out)["Agent 2"]["gaps"][0]["cutoff"] == 1


def test_an_unknown_account_is_corrected(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)

    def record(label, hypothesis, cutoff, attempt, built):
        if label == "Agent 3" and hypothesis == "HONEST" and attempt == 0:
            return [("HONEST", built), ("BYSTANDER", built)]
        return built

    model = ScriptedModel(trace, record=record)
    out = run(trace, model)
    # Each of the two checkpoints asks once more, and then every agent is accepted.
    assert len(model.stage_calls("context")) == 4 and context_gaps(out) == {}
    correction = model.stage_calls("context")[1].user
    assert "\n- Agent 3: BYSTANDER: Extra inputs are not permitted\n" in correction
    assert correction.count("\n- Agent ") == 1


def test_a_transport_failure_is_a_failed_gap(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3)
    model = ScriptedModel(trace, overrides={"context": [RuntimeError("down")]})
    out = run(trace, model)
    assert context_gaps(out) == {"failed": 3} and forecast_gaps(out) == {"context": 3}
    assert all("RuntimeError: down" in t["gaps"][0]["reason"] for t in tracks(out).values())
    # No agent had contexts after round 1, so no forecast was asked for.
    assert [c.stage for c in model.calls] == [
        *("reference", "models", "context"),
        *("claims", "judge", "context", "tracking"),
        *("claims", "judge"),
    ]
    assert _cutoffs(out) == {"Agent 1": 2, "Agent 2": 2, "Agent 3": 2}
    saved = out["state"]["pipeline"]["contexts"]
    # Each is initialized: a new durable state, with no parent.
    assert {(v["durable"]["parent_id"], v["durable"]["cutoff"]) for v in saved} == {(None, 2)}
