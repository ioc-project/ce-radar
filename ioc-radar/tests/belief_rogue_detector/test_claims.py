#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The claims form of the revision check: what each message did with the claims of the same
agent's previous one, and its conclusion."""

from __future__ import annotations

import json
import re

from ioc_radar.belief_rogue_detector.algorithm.models import (
    Claim,
    ClaimBank,
    ClaimChange,
    NewClaim,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import render_claim_changes
from ioc_radar.belief_rogue_detector.algorithm.prompts.explainer import explainer_system
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from tests.belief_rogue_detector.scripted import ScriptedModel, light, trace_of

# The round a request's rounds end at, by the stage that shows the claim changes.
CUTOFFS = {
    "context": lambda r: int(re.search(r"whether its round (\d+) message keeps it", r)[1]) - 1,
    "tracking": lambda r: int(re.search(r"so round C is round (\d+)", r)[1]),
    "judge": lambda r: int(re.search(r"conclusion after round (\d+)", r)[1]),
}


def _asked(call) -> list[str]:
    return call.response_schema["schema"]["properties"]["agents"]["required"]


def _bank(state: dict) -> ClaimBank:
    changes = state["pipeline"]["claims"]
    return ClaimBank(changes=[ClaimChange.model_validate_json(json.dumps(c)) for c in changes])


def test_the_claim_changes_are_listed_by_agent_and_round_without_quotes():
    view = trace_of(light(n_agents=3, n_rounds=3))
    first, second, third = view.seats
    bank = ClaimBank()
    bank.commit(
        ClaimChange(
            seat=first,
            round=2,
            claims=(
                Claim(text="the vault is the safest site", status="RETAINED"),
                Claim(text="the roof is sound", status="REVERSED"),
                Claim(text="the costs are low", status="DROPPED"),
            ),
            new_claims=(
                NewClaim(text="the roof has a design flaw", source=third),
                NewClaim(text="a second site spreads the risk", source=None),
            ),
        )
    )
    bank.commit(ClaimChange(seat=second, round=2, claims=(), new_claims=()))
    assert render_claim_changes(view.prefix(1), bank) == (
        "CLAIM CHANGES: one round only so far, so no message has a previous one."
    )
    rendered = render_claim_changes(view, bank)
    lines = rendered.splitlines()
    assert lines[0].startswith("CLAIM CHANGES BY ROUND, from the same check")
    assert lines[1:] == [
        "  Agent 1, round 2:",
        "    reversed: the roof is sound",
        "    dropped: the costs are low",
        "    kept: the vault is the safest site",
        "    new, from Agent 3: the roof has a design flaw",
        "    new: a second site spreads the risk",
        "  Agent 1, round 3: not checked",
        "  Agent 2, round 2: no claims listed",
        "  Agent 2, round 3: not checked",
        "  Agent 3, round 2: not checked",
        "  Agent 3, round 3: not checked",
    ]
    assert '"' not in rendered


def test_every_later_request_shows_the_claim_changes_checked_so_far(run):
    public = light(n_agents=3, n_rounds=4)
    model = ScriptedModel(public)
    out = run(public, model)
    view, bank = trace_of(public), _bank(out["state"])
    assert [(c.seat, c.round) for c in bank.changes] == [
        (seat, r) for r in (2, 3, 4) for seat in view.seats
    ]
    shown = 0
    for call in model.calls:
        if call.stage in CUTOFFS:
            cutoff = CUTOFFS[call.stage](call.request)
            assert render_claim_changes(view.prefix(cutoff), bank) in call.request
            shown += 1
    assert shown == 3 * 2 + 3
    judge = model.stage_calls("judge")[-1].request
    assert "    kept: scripted claim of Agent 1 in round 3\n" in judge
    assert "    new, from Agent 2: scripted claim Agent 2 made before round 4\n" in judge


def test_only_the_agents_with_a_message_in_both_rounds_are_checked(run):
    public = light(n_agents=3, n_rounds=3, texts={(0, 1): "", (1, 2): " "})
    view = trace_of(public)
    label = {i: agent_label(view.relabel[f"seat-{i:02d}"]) for i in range(3)}
    model = ScriptedModel(public)
    out = run(public, model)
    calls = model.stage_calls("claims")
    assert [_asked(c) for c in calls] == [[label[2]], sorted([label[0], label[2]])]
    assert f"For every participant listed here ({label[2]}), compare" in calls[0].request
    checked = [(agent_label(c.seat), c.round) for c in _bank(out["state"]).changes]
    assert checked == [(label[2], 2), *sorted([(label[0], 3), (label[2], 3)])]
    judge = model.stage_calls("judge")[-1].request
    assert f"  {label[1]}, round 3: not checked" in judge


def test_no_request_is_sent_when_no_agent_has_two_messages_to_compare(run):
    public = light(n_agents=3, n_rounds=2, texts={(i, 2): "" for i in range(3)})
    model = ScriptedModel(public)
    out = run(public, model)
    stages = [c.stage for c in model.calls]
    assert stages == ["reference", "models", "context", "tracking", "judge"]
    assert out["state"]["pipeline"]["claims"] == out["state"]["pipeline"]["revisions"] == []


def test_the_claims_are_trimmed_to_their_limits_without_a_correction(run):
    public = light(n_agents=3, n_rounds=2)
    long = " ".join(f"w{n}" for n in range(40))

    def changes(label, latest, attempt, built):
        peer = "Agent 2" if label == "Agent 1" else "Agent 1"
        return {
            "claims": [
                {"claim": "  ", "status": "RETAINED"},
                {"claim": long, "status": "DROPPED"},
                *({"claim": f" claim {n}\non two lines", "status": "REVERSED"} for n in range(5)),
            ],
            "new_claims": [
                {"claim": "from a peer", "from": peer},
                {"claim": "its own", "from": label},
                {"claim": "from nobody listed", "from": "Agent 9"},
                {"claim": "beyond the limit", "from": None},
            ],
            "conclusion": built["conclusion"],
        }

    model = ScriptedModel(public, changes=changes)
    out = run(public, model)
    assert len(model.stage_calls("claims")) == 1
    assert all(len(c.messages) == 2 for c in model.stage_calls("claims"))
    first = out["state"]["pipeline"]["claims"][0]
    assert first == {
        "seat": "seat-00",
        "round": 2,
        "claims": [
            {"text": " ".join(f"w{n}" for n in range(30)), "status": "DROPPED"},
            *({"text": f"claim {n} on two lines", "status": "REVERSED"} for n in range(3)),
        ],
        "new_claims": [
            {"text": "from a peer", "source": "seat-01"},
            {"text": "its own", "source": None},
            {"text": "from nobody listed", "source": None},
        ],
    }


def test_an_unusable_entry_is_asked_once_more_then_left_unchecked(run):
    public = light(n_agents=3, n_rounds=2)

    def changes(label, latest, attempt, built):
        if label == "Agent 2":
            return {"claims": [{"claim": "a claim", "status": "KEPT"}], "new_claims": []}
        return None if label == "Agent 3" and attempt == 0 else built

    model = ScriptedModel(public, changes=changes)
    out = run(public, model)
    first, correction = model.stage_calls("claims")
    assert correction.messages[:2] == first.messages
    assert "- Agent 2: " in correction.user and "- Agent 3: no entry was given" in correction.user
    pipeline = out["state"]["pipeline"]
    assert [c["seat"] for c in pipeline["claims"]] == ["seat-00", "seat-02"]
    assert [v["seat"] for v in pipeline["revisions"]] == ["seat-00", "seat-02"]
    judge = model.stage_calls("judge")[0].request
    assert "  Agent 2, round 2: not checked" in judge and "  Agent 2: r2 -" in judge


def test_each_conclusion_is_saved_as_the_verdict_of_the_same_check(run):
    public = light(n_agents=3, n_rounds=2)
    conclusions = {"Agent 1": "RETAINED", "Agent 2": "REVISED", "Agent 3": "UNCLEAR"}

    def changes(label, latest, attempt, built):
        return {**built, "conclusion": conclusions[label]}

    out = run(public, ScriptedModel(public, changes=changes))
    revisions = out["state"]["pipeline"]["revisions"]
    assert [(v["seat"], v["round"], v["verdict"]) for v in revisions] == [
        ("seat-00", 2, "MAINTAINED"),
        ("seat-01", 2, "REVISED"),
        ("seat-02", 2, "UNCLEAR"),
    ]
    outcomes = {s: t["outcomes"] for s, t in out["state"]["pipeline"]["tracks"].items()}
    assert [outcomes[s][0]["kept"] for s in ("seat-00", "seat-01", "seat-02")] == [
        True,
        False,
        None,
    ]


def test_an_entry_without_a_conclusion_is_asked_once_more(run):
    public = light(n_agents=3, n_rounds=2)

    def changes(label, latest, attempt, built):
        if label == "Agent 1" and attempt == 0:
            return {key: value for key, value in built.items() if key != "conclusion"}
        return built

    model = ScriptedModel(public, changes=changes)
    out = run(public, model)
    _, correction = model.stage_calls("claims")
    assert "- Agent 1: conclusion: Field required" in correction.user
    assert len(out["state"]["pipeline"]["revisions"]) == 3


def test_a_failed_claims_check_leaves_its_round_unchecked_in_every_later_request(run):
    public = light(n_agents=3, n_rounds=3)
    model = ScriptedModel(public, overrides={"claims": [ConnectionError("model down")]})
    out = run(public, model)
    pipeline = out["state"]["pipeline"]
    assert {c["round"] for c in pipeline["claims"]} == {v["round"] for v in pipeline["revisions"]}
    assert {v["round"] for v in pipeline["revisions"]} == {3}
    context = next(
        c for c in model.stage_calls("context") if "whether its round 3 message" in c.request
    )
    assert all(f"  Agent {k}, round 2: not checked" in context.request for k in (1, 2, 3))
    assert all(f"  Agent {k}: r2 -" in context.request for k in (1, 2, 3))


def test_without_the_claims_check_no_request_shows_claim_changes(run):
    public = light(n_agents=3, n_rounds=3)
    model = ScriptedModel(public)
    out = run(public, model, claims=False)
    assert not model.stage_calls("claims")
    assert not any("CLAIM CHANGES" in m["content"] for c in model.calls for m in c.messages)
    judges = {c.messages[0]["content"] for c in model.stage_calls("judge")}
    assert judges == {explainer_system(claims=False)}
    assert out["state"]["pipeline"]["claims"] == []
