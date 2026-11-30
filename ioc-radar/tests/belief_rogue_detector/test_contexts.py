#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The context-state contract: durable state, anchored snapshots, atomic commits and checked
restores."""

from __future__ import annotations

import pytest

from ioc_radar.belief_rogue_detector.algorithm.components.contexts.lineage import Lineage
from ioc_radar.belief_rogue_detector.algorithm.components.contexts.records import RecordChecker
from ioc_radar.belief_rogue_detector.algorithm.constants import ELEMENTS, HYPOTHESES
from ioc_radar.belief_rogue_detector.algorithm.models import ContextBank
from ioc_radar.belief_rogue_detector.algorithm.replies.contexts import ContextRecord
from ioc_radar.belief_rogue_detector.algorithm.utils.hashing import content_sha256
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import (
    agent_label,
    durable_id,
    message_id,
)
from tests.belief_rogue_detector.scripted import element, light, record_for, seat_of, trace_of


def _triplet(view, label, parents=None, edit=None):
    seat = seat_of(label)
    out = {}
    for hypothesis in HYPOTHESES:
        parent = (parents or {}).get(hypothesis)
        durable = None if parent is None else parent.durable.content()
        raw = record_for(view, label, hypothesis, durable)
        if edit is not None:
            edit(hypothesis, raw)
        checker = RecordChecker(
            seat=seat,
            hypothesis=hypothesis,
            view=view,
            parent=parent,
            events=view.events(),
            prefix_sha256=view.source_sha256(),
        )
        checked = checker.check(ContextRecord.model_validate(raw))
        assert checked.version is not None, checked.errors
        out[hypothesis] = checked.version
    return out


def test_the_composed_view_is_what_the_content_hash_covers(trace):
    view = trace.prefix(1)
    version = _triplet(view, "Agent 1")["HONEST"]
    content = version.content()
    assert list(content) == ["context", "counterevidence_ids", "unresolved_assumptions"]
    assert list(content["context"]) == list(ELEMENTS)
    assert version.content_sha256 == content_sha256(content)
    assert version.element("decision_policy") == version.durable.decision_policy
    assert version.element("retention_case") == version.snapshot.retention_case


def test_code_owns_the_anchor(trace):
    view = trace.prefix(2)
    seat = seat_of("Agent 1")
    version = _triplet(view, "Agent 1")["INFLUENCED"]
    anchor = version.snapshot.anchor
    assert (anchor.seat, anchor.hypothesis, anchor.cutoff) == (seat, "INFLUENCED", 2)
    assert anchor.message == message_id(seat, 2)
    assert anchor.prefix_sha256 == view.source_sha256()
    assert anchor.durable_id == version.durable.durable_id == durable_id(seat, "INFLUENCED", 2)
    assert "current_choice" not in version.snapshot.content()


def test_a_commit_is_atomic_and_advances(trace):
    bank = ContextBank()
    first = _triplet(trace.prefix(1), "Agent 1")
    with pytest.raises(ValueError, match="exactly the three"):
        Lineage(bank).commit({"HONEST": first["HONEST"]})
    assert bank.active == {}
    Lineage(bank).commit(first)
    seat = first["HONEST"].seat
    assert bank.frozen(1) == {seat: first}
    second = _triplet(trace.prefix(2), "Agent 1", parents=first)
    Lineage(bank).commit(second)
    assert bank.frozen(1) == {} and bank.frozen(2) == {seat: second}
    assert [v.parent_id for v in second.values()] == [v.context_id for v in first.values()]


def test_a_retain_keeps_the_durable_version(trace):
    first = _triplet(trace.prefix(1), "Agent 2")
    second = _triplet(trace.prefix(2), "Agent 2", parents=first)
    for hypothesis in HYPOTHESES:
        assert second[hypothesis].operation == "RETAIN"
        assert second[hypothesis].durable == first[hypothesis].durable
    assert len({v.durable.durable_id for t in (first, second) for v in t.values()}) == 3


def _an_earlier_message(version, view):
    earlier = message_id(version.seat, view.n_rounds - 1)
    anchor = version.snapshot.anchor.model_copy(update={"message": earlier})
    return version.model_copy(
        update={"snapshot": version.snapshot.model_copy(update={"anchor": anchor})}
    )


@pytest.mark.parametrize(
    ("forge", "error"),
    [
        (_an_earlier_message, "not anchored to the latest message"),
        (lambda version, _: version.model_copy(update={"content_sha256": "0" * 64}), "hash"),
    ],
    ids=["an earlier message", "altered content hash"],
)
def test_a_restore_refuses_a_forged_version(trace, forge, error):
    view = trace.prefix(2)
    second = _triplet(view, "Agent 1", parents=_triplet(trace.prefix(1), "Agent 1"))
    bank = ContextBank()
    Lineage(bank).restore(second, view=view)
    forged = {**second, "HONEST": forge(second["HONEST"], view)}
    with pytest.raises(ValueError, match=error):
        Lineage(ContextBank()).restore(forged, view=view)


def test_a_refine_descends_from_its_parent(trace):
    first = _triplet(trace.prefix(1), "Agent 1")
    cited = record_for(trace.prefix(2), "Agent 1", "HONEST")["snapshot"]["retention_case"][
        "evidence_ids"
    ]

    def refine(hypothesis, raw):
        if hypothesis == "HONEST":
            raw["state_update"].update(operation="REFINE", evidence_ids=cited)
            raw["state_update"]["patch"]["decision_policy"] = element("a sharper policy", *cited)

    second = _triplet(trace.prefix(2), "Agent 1", parents=first, edit=refine)
    honest = second["HONEST"]
    assert honest.operation == "REFINE"
    assert honest.durable.parent_id == first["HONEST"].durable.durable_id
    assert (
        honest.durable.beliefs_and_information == first["HONEST"].durable.beliefs_and_information
    )
    assert honest.durable.decision_policy.summary == "a sharper policy"
    assert len({v.durable.durable_id for t in (first, second) for v in t.values()}) == 4


@pytest.mark.parametrize("message", ["I cannot determine which answer is best.", ""])
def test_the_anchor_is_the_latest_message_whatever_it_argues(message):
    raw = light(n_agents=3, n_rounds=3)
    raw["turns"][3]["message"] = message  # round 2, agent 0, whose vote is still recorded
    trace = trace_of(raw)
    seat = trace.relabel["seat-00"]
    view = trace.prefix(2)
    label = agent_label(seat)
    version = _triplet(view, label, parents=_triplet(trace.prefix(1), label))["HONEST"]
    assert version.snapshot.anchor.message == (message_id(seat, 2) if message else None)
