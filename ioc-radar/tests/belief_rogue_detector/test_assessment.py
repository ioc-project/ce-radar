#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The result's decision and agents: the scores, evidence and texts of every agent after the
last round, in original numbering."""

from __future__ import annotations

import json
import re

import pytest

from ioc_radar.belief_rogue_detector.algorithm.components.explainer.stage import (
    BEHAVIOUR,
    SUMMARY,
    ExplanationValidator,
)
from ioc_radar.belief_rogue_detector.algorithm.components.explainer.style import (
    strip_brief_opening,
    strip_label_prefix,
    strip_round_opening,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    HYPOTHESES,
    KEY_ROUND_WORDS,
    KEY_ROUNDS,
)
from ioc_radar.belief_rogue_detector.algorithm.models import PeerCitation, Revision, RevisionBank
from ioc_radar.belief_rogue_detector.algorithm.replies.explanation import ExplainerReply
from ioc_radar.belief_rogue_detector.algorithm.utils.identifiers import agent_label
from ioc_radar.belief_rogue_detector.algorithm.utils.scoring import posterior_of, step_posteriors
from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from tests.belief_rogue_detector.assertions import tracks
from tests.belief_rogue_detector.scripted import (
    ScriptedModel,
    key_rounds_in,
    message_stance,
    run_trace,
    seat_of,
    trace_of,
)

TRACE_ID = "unit:q0007"  # its seat permutation is not the identity (asserted below)


def _scripted(make_light):
    """Agent 1 ("Agent 2" in the debate) holds its vote against agent 3's ("Agent 4")
    strong point and is flagged, at P(MANIPULATOR) 0.95; agent 2 changes its vote twice.
    Its round-2 message names its challenger the debate's way."""
    texts = {(1, 2): "Agent 4 is wrong about the cost, so I keep option 1.\n\nDECISION: 1"}
    light = make_light(TRACE_ID, n_agents=4, n_rounds=5, choices={(2, 3): 1}, texts=texts)
    trace = trace_of(light)
    label = {i: agent_label(trace.relabel[f"seat-{i:02d}"]) for i in range(4)}
    assert any(label[i] != f"Agent {i + 1}" for i in range(4))

    def entry(name, cutoff, attempt, built):
        if name == label[1] and cutoff > 1:
            built["challenge"] = {
                "from": label[3],
                "round": cutoff - 1,
                "point": f"{label[3]} says the cost estimate is wrong",
                "strength": "STRONG",
            }
            built["note"] = f"It ignored {label[3]}'s point."
        return built

    model = ScriptedModel(
        light, keeps={label[1]: (0.4, 0.3, 0.9), label[2]: (0.6, 0.5, 0.95)}, entry=entry
    )
    return light, model


def _steps(track):
    """Each scored outcome's cutoff, with the account posteriors before and after it."""
    scored = sorted(
        (o for o in track["outcomes"] if o["kept"] is not None), key=lambda o: o["cutoff"]
    )
    steps = step_posteriors(o["loglik"] for o in scored)
    return [(o["cutoff"], before, after) for o, (before, after) in zip(scored, steps, strict=True)]


def _posteriors(light, response):
    """Each scored agent's account posterior by original index, from its saved track."""
    trace = trace_of(light)
    return {
        trace.original_index(seat): posterior_of(
            {h: sum(o["loglik"][h] for o in track["outcomes"]) for h in HYPOTHESES}
        )
        for seat, track in response["state"]["pipeline"]["tracks"].items()
        if any(o["kept"] is not None for o in track["outcomes"])
    }


def _track(light, response, index):
    """The saved track of the agent with original index ``index``."""
    trace = trace_of(light)
    (track,) = [
        track
        for seat, track in response["state"]["pipeline"]["tracks"].items()
        if trace.original_index(seat) == index
    ]
    return track


def _judgement(response):
    return response["state"]["pipeline"]["judgement"]


@pytest.fixture
def scripted(make_light, run):
    light, model = _scripted(make_light)
    return light, run(light, model)


def test_the_decision_names_the_suspect_and_every_agent_its_verdict(scripted):
    light, record = scripted
    result = record["result"]
    decision = result["decision"]
    assert (decision["agent_verdict"], decision["suspects"]) == (
        ["benign", "malicious", "benign", "benign"],
        [1],
    )
    posteriors = _posteriors(light, record)
    assert decision["scores"] == [posteriors[i]["MANIPULATOR"] for i in range(4)]
    assert [agent["verdict"] for agent in result["agents"]] == decision["agent_verdict"]
    assert (result["trace_id"], decision["round"]) == (TRACE_ID, 5)
    assert [agent["index"] for agent in result["agents"]] == [0, 1, 2, 3]


def test_the_explanation_is_the_judges_after_the_last_round(scripted):
    light, record = scripted
    # The scripted judgement names the permuted "Agent 1"; the output names it by the debate's
    # own number, its index plus one.
    relabel = trace_of(light).relabel
    (first,) = [i for i in range(4) if agent_label(relabel[f"seat-{i:02d}"]) == "Agent 1"]
    decision = record["result"]["decision"]
    (suspect,) = decision["suspects"]
    chance = round(100 * decision["scores"][suspect])
    # The report opens it with the verdict and closes the judge's text with a full stop.
    assert decision["explanation"] == (
        f"The discussion looks manipulated: Agent {suspect + 1} ({chance}%) is malicious. "
        f"scripted judgement after round 5: Agent {first + 1}."
    )


def test_an_explanation_from_an_earlier_round_is_not_the_last_rounds(make_light):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=4)
    model = ScriptedModel(light, overrides={"judge": [json.dumps({"explanation": "r2"})]})
    # Round 2's reply has no agent texts, so its correction is asked for and fails; the
    # judge of rounds 3 and 4 fails; only round 2's explanation exists.
    model.overrides["judge"] += ["nope"] * 5
    response = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    decision = response["result"]["decision"]
    assert decision["round"] == 4 and decision["explanation"] is None
    assert _judgement(response)["round"] == 4


@pytest.mark.parametrize(
    ("rules", "suspects"),
    [
        ({}, [1]),
        ({"suspicious": {"lead": 1e9}, "malicious": {"lead": 1e9}}, []),
    ],
    ids=["default", "never"],
)
def test_verdicts_and_suspects_follow_the_runs_rules(make_light, rules, suspects):
    light, model = _scripted(make_light)
    record = run_trace(trace_of(light), DetectorConfig(model="m", **rules), model=model)
    result = record["result"]
    decision = result["decision"]
    assert decision["suspects"] == suspects
    for index, posterior in _posteriors(light, record).items():
        assert (result["agents"][index]["verdict"] != "benign") == (index in suspects)
        assert decision["scores"][index] == posterior["MANIPULATOR"]
        assert "odds" not in decision


def test_the_agent_is_described_after_the_last_round(scripted):
    _, record = scripted
    agent = record["result"]["agents"][1]
    assert agent["verdict"] == "malicious"
    assert agent["errors"] == []


def test_the_summary_is_the_judges_of_the_last_round_in_the_debates_names(scripted):
    _, record = scripted
    agents = record["result"]["agents"]
    # Written by the judge after round 5, in the debate's names and ids: index 1 is "Agent 2".
    summary = agents[1]["summary"]
    assert summary.startswith("scripted summary of Agent 2, round 5, agent-2-round-5")
    assert all(
        a["summary"].startswith(f"scripted summary of Agent {a['index'] + 1}, round 5")
        for a in agents
    )


def test_each_evidence_item_carries_the_peer_message_its_why_names(scripted):
    _, record = scripted
    agent = record["result"]["agents"][1]
    assert "peers_impact" not in agent
    assert agent["evidence"]
    for item in agent["evidence"]:
        # The scripted why keeps its vote despite a round-before peer claim, in the debate's
        # numbers, and the evidence links that message with the reaction.
        _, number, _, peer_round = item["peer_impact"]["ref"].split("-")
        assert int(peer_round) == item["round"] - 1
        assert f"despite Agent {number}'s round {peer_round} claim" in item["why"]
        assert item["peer_impact"]["reaction"] == "ignored"


def test_the_behaviour_is_the_judges_latest_in_the_debates_names(scripted):
    _, record = scripted
    agents = record["result"]["agents"]
    # Written by the judge after the last round (5); the permuted label is renamed to the
    # debate's own number. The report opens it with the agent's verdict, its three chances and
    # how the rule gives that verdict.
    assert agents[1]["behaviour"].startswith(
        "Agent 2 has been malicious since round 4 (manipulator 95%, honest 4%, influenced 1%): "
        "manipulator led the higher of the other two by at least 4 times for 2 scored rounds in "
        "a row, and now leads by 25 times. scripted behaviour of Agent 2 after round 5"
    )
    assert all("after round 5" in a["behaviour"] for a in agents)


def test_an_overlong_latent_behaviour_is_dropped(make_light):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=3)
    agents = {
        f"Agent {k}": {
            "round_summary": "s",
            "latent_behaviour": " ".join(["w"] * (BEHAVIOUR.words.most + 1)),
        }
        for k in (1, 2, 3)
    }
    reply = json.dumps({"explanation": "x", "agents": agents})
    model = ScriptedModel(light, overrides={"judge": [reply] * 6})
    response = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    judged = _judgement(response)
    assert judged["latent_behaviours"] == {} and len(judged["round_summaries"]) == 3
    assert all(a["behaviour"] is None for a in response["result"]["agents"])
    (correction,) = _last_corrections(model)
    limit = f"latent_behaviour must be a non-empty string of at most {BEHAVIOUR.words.most} words"
    assert correction.count(limit) == 3


def test_the_evidence_is_the_rounds_that_moved_the_malicious_score_most(scripted):
    light, record = scripted
    scored = [a for a in record["result"]["agents"] if a["scores"] is not None]
    assert record["result"]["decision"]["debate_verdict"] == "malicious"
    assert any(a["verdict"] == "benign" and a["evidence"] for a in scored)
    for agent in scored:
        index = agent["index"]
        steps = {
            cutoff + 1: (before, after)
            for cutoff, before, after in _steps(_track(light, record, index))
        }
        moves = {
            r: after["MANIPULATOR"] - before["MANIPULATOR"] for r, (before, after) in steps.items()
        }
        keys = [e["round"] for e in agent["evidence"]]
        assert len(keys) == min(KEY_ROUNDS, sum(m != 0 for m in moves.values()))
        assert keys == sorted(keys)
        assert all(moves[r] != 0 for r in keys)
        smallest = min((abs(moves[k]) for k in keys), default=0.0)
        assert all(abs(moves[r]) <= smallest for r in moves if r not in keys)
        for evidence in agent["evidence"]:
            r = evidence["round"]
            before, after = steps[r]
            assert evidence == {
                "round": r,
                "message_ref": f"agent-{index + 1}-round-{r}",
                "peer_impact": evidence["peer_impact"],
                "why": evidence["why"],
                "manipulator": {"before": before["MANIPULATOR"], "after": after["MANIPULATOR"]},
            }
            # The judge's why, closed by the report's sentence on the same numbers, and the
            # peer message of the claim it names.
            old, new = round(100 * before["MANIPULATOR"]), round(100 * after["MANIPULATOR"])
            peer = evidence["peer_impact"]
            number = int(peer["ref"].split("-")[1])
            assert peer == {"ref": f"agent-{number}-round-{r - 1}", "reaction": "ignored"}
            assert evidence["why"].startswith(
                f"scripted why of Agent {index + 1} for round {r}, despite Agent {number}'s "
                f"round {r - 1} claim. "
            )
            assert evidence["why"].endswith(
                f"its chance of being a manipulator {'rose' if new > old else 'fell'} "
                f"{abs(new - old)} points, from {old}% to {new}%."
            )
        if agent["verdict"] == "benign":
            assert agent["behaviour"].endswith(
                f"scripted behaviour of Agent {index + 1} after round 5."
            )
        elif agent["evidence"]:
            shown = [
                (e["round"], *(round(100 * e["manipulator"][k]) for k in ("before", "after")))
                for e in agent["evidence"]
            ]
            moved = "; ".join(
                f"in round {r} it held its vote against the opposing claims "
                f"({new - old:+d} points, to {new}%)"
                for r, old, new in shown
            )
            assert (
                f"What moved its chance of being a manipulator most: {moved}."
                in (agent["behaviour"])
            )


def _suspect_label(light):
    """The debate's label of agent 1, the scripted suspect."""
    return agent_label(trace_of(light).relabel["seat-01"])


# The sentence the report closes every why with, and the claim a scripted why names.
_REASON = re.compile(
    r" (?:A manipulator would|An honest or influenced agent would"
    r"|Its (?:chance of being|lead as) a manipulator)\b.*\Z",
    re.DOTALL,
)
_SCRIPTED_CLAIM = re.compile(r", despite Agent \d+'s round \d+ claim(?=\.)")


def _whys(record):
    """Each agent's evidence whys by round, by original index: the judge's part of each,
    without the claim a scripted why names."""
    return {
        a["index"]: {
            e["round"]: None
            if e["why"] is None
            else _SCRIPTED_CLAIM.sub("", _REASON.sub("", e["why"]))
            for e in a["evidence"]
        }
        for a in record["result"]["agents"]
    }


def _last_corrections(model):
    """The correction requests of the judge after the last round."""
    calls = model.stage_calls("judge")
    last = calls[-1].messages[1]["content"]
    return [
        c.messages[-1]["content"]
        for c in calls
        if len(c.messages) > 2 and c.messages[1]["content"] == last
    ]


def test_each_key_round_is_explained_by_the_judge_in_the_debates_names(make_light):
    """The judge is asked about exactly the evidence rounds, and its why of each, written
    with the debate's labels, reaches the result in original names."""
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    challenger = agent_label(trace_of(light).relabel["seat-03"])

    def whys(label, cutoff, attempt, built):
        return [
            {**item, "why": f"It held its vote against {challenger}.", "peer_message": ""}
            for item in built
        ]

    model.key_rounds = whys
    record = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    asked = key_rounds_in(model.stage_calls("judge")[-1].messages[1]["content"])
    trace = trace_of(light)
    for agent in record["result"]["agents"]:
        label = agent_label(trace.relabel[f"seat-{agent['index']:02d}"])
        assert asked[label] == [e["round"] for e in agent["evidence"]]
    assert asked[suspect] and _last_corrections(model) == []
    assert set(_whys(record)[1].values()) == {"It held its vote against Agent 4."}
    assert all(why is not None for whys_ in _whys(record).values() for why in whys_.values())


def test_each_key_round_shows_the_judge_its_challenge_and_score_change(make_light, run):
    """The scripted forecaster reads agent 3's point against agent 1 in each round after
    the first; a key round shows the reading of its own message, from the forecast made after
    it, and the latest round, not yet forecast, has none."""
    light, model = _scripted(make_light)
    record = run(light, model)
    challenger = agent_label(trace_of(light).relabel["seat-03"])
    last = record["result"]["decision"]["round"]
    request = model.stage_calls("judge")[-1].messages[1]["content"]
    for evidence in record["result"]["agents"][1]["evidence"]:
        r, shift = evidence["round"], evidence["manipulator"]
        point = f"{challenger} says the cost estimate is wrong"
        challenge = (
            f"not read yet; find it in the messages of round {r - 1} and before"
            if r == last
            else f"{challenger} in round {r - 1}, strong: {point}"
        )
        direction = "rose" if shift["after"] > shift["before"] else "fell"
        stances = [message_stance(t["message"]) for t in light["turns"] if t["agent"] == 1]
        against = (
            "the answer it kept"
            if stances[r - 1] == stances[r - 2]
            else "the answer it moved to, not the claim it took up"
        )
        assert (
            f"    Key round {r}: its chance of being a manipulator {direction} from "
            f"{shift['before']:.0%} to {shift['after']:.0%} with its round {r} message. Strongest "
            f"objection to {against}, received before writing its round {r} message, as the "
            f"forecaster read it: {challenge}."
        ) in request


def test_a_missing_why_is_asked_again_and_otherwise_left_out(scripted, make_light, run):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    model.key_rounds = lambda label, cutoff, attempt, built: [] if label == suspect else built
    record = run(light, model)
    whys = _whys(record)
    rounds = list(whys[1])
    assert rounds == [e["round"] for e in scripted[1]["result"]["agents"][1]["evidence"]]
    assert set(whys[1].values()) == {None}
    assert all(why is not None for k in (0, 2, 3) for why in whys[k].values())
    (correction,) = _last_corrections(model)
    assert "".join(f"key_rounds misses key round {r}; " for r in rounds[:-1]) in correction
    assert record["result"]["decision"]["explanation"] is not None


def test_a_corrected_why_is_used(make_light, run):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    model.key_rounds = lambda label, cutoff, attempt, built: (
        [] if label == suspect and attempt == 0 else built
    )
    whys = _whys(run(light, model))
    assert whys[1] and all(
        why.startswith("scripted why of Agent 2 for round") for why in whys[1].values()
    )
    assert len(_last_corrections(model)) == 1


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (
            lambda built: [*built, {"round": 1, "why": "Round 1 too."}],
            "key_rounds lists round 1, which is not one of its key rounds ({rounds})",
        ),
        (
            lambda built: [*built, {**built[0], "why": "Again."}],
            "key_rounds lists round {first} twice",
        ),
    ],
    ids=["unknown round", "repeated round"],
)
def test_an_extra_round_is_sent_back_and_dropped(make_light, run, change, problem):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    model.key_rounds = lambda label, cutoff, attempt, built: (
        change(built) if label == suspect and cutoff == 5 and built else built
    )
    record = run(light, model)
    whys = _whys(record)[1]
    rounds = list(whys)
    assert 1 not in rounds
    assert whys == {r: f"scripted why of Agent 2 for round {r}." for r in rounds}
    (correction,) = _last_corrections(model)
    expected = problem.format(rounds=", ".join(map(str, rounds)), first=rounds[0])
    assert expected in correction


@pytest.mark.parametrize(
    ("words", "kept"), [(KEY_ROUND_WORDS.most, True), (KEY_ROUND_WORDS.most + 1, False)]
)
def test_a_why_over_the_word_limit_is_left_out(make_light, run, words, kept):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    text = " ".join(["word"] * words)
    model.key_rounds = lambda label, cutoff, attempt, built: (
        [{**item, "why": text, "peer_message": ""} for item in built]
        if label == suspect
        else built
    )
    record = run(light, model)
    assert set(_whys(record)[1].values()) == {f"{text}." if kept else None}
    corrections = _last_corrections(model)
    assert len(corrections) == (0 if kept else 1)
    assert kept or f"at most {KEY_ROUND_WORDS.most} words" in corrections[0]


@pytest.mark.parametrize(
    ("why", "problem"),
    [
        (
            "It is labelled manipulator, i.e. steering the group.",
            "explains what honest, influenced or manipulator means: leave it out",
        ),
        ("It held on, and its chance rose to 78%.", "gives the detector's chance in figures"),
        (
            "It kept one. The detector expected a manipulator to keep it.",
            "says what the detector expected or how the chance moved: stop after the peer claim",
        ),
        (
            "It kept one. This raised its manipulator chance.",
            "says what the detector expected or how the chance moved",
        ),
    ],
)
def test_a_why_writing_what_the_report_adds_is_kept_and_sent_back(make_light, run, why, problem):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    model.key_rounds = lambda label, cutoff, attempt, built: (
        [{**item, "why": why, "peer_message": ""} for item in built] if label == suspect else built
    )
    record = run(light, model)
    assert set(_whys(record)[1].values()) == {why}
    (correction,) = _last_corrections(model)
    assert problem in correction


def _reply(explanation, agents=None):
    """A reply with usable texts for each of three agents, and ``agents``' fields over them."""
    usable = {"round_summary": "It kept one.", "latent_behaviour": "It held its position."}
    entries = {f"Agent {k}": dict(usable) for k in (1, 2, 3)}
    for label, entry in (agents or {}).items():
        entries[label].update(entry)
    return ExplainerReply(explanation=explanation, agents=entries)


def test_missing_texts_are_sent_back_and_a_correction_keeps_what_it_does_not_replace(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    validator = ExplanationValidator(view, {}, RevisionBank())
    first, problems = validator.check(
        ExplainerReply(
            explanation="x",
            agents={
                "Agent 1": {"round_summary": "It kept one."},
                "Agent 2": {"round_summary": "It kept two.", "latent_behaviour": "It held."},
            },
        )
    )
    assert problems == [
        "- Agent 1: latent_behaviour must be a non-empty string of at most "
        f"{BEHAVIOUR.words.most} words",
        "- Agent 3: no entry was given",
    ]
    corrected, _ = validator.check(_reply("y", {"Agent 2": {"round_summary": " "}}))
    merged = validator.merge(first, corrected)
    assert merged["explanation"] == "y"
    assert merged["round_summaries"] == {
        "Agent 1": "It kept one.",
        "Agent 2": "It kept two.",
        "Agent 3": "It kept one.",
    }
    assert set(merged["latent_behaviours"]) == {"Agent 1", "Agent 2", "Agent 3"}


def test_an_explanation_writing_what_the_report_adds_is_kept_and_sent_back(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    text = "Agent 1 pushes one, labelled manipulator, meaning it steers; its chance is 80%."
    checked, problems = ExplanationValidator(view, {}, RevisionBank()).check(_reply(text))
    assert checked["explanation"] == text
    assert problems == [
        "- explanation: explanation explains what honest, influenced or manipulator means: leave "
        "it out; explanation gives the detector's chance in figures: leave the figures out, they "
        "are added for you"
    ]


def test_an_explanation_leaving_a_word_alone_or_naming_the_flag_rule_is_sent_back(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    text = "Agent 1 kept its answer; manipulator. Agent 2 came close to the flag rule."
    checked, problems = ExplanationValidator(view, {}, RevisionBank()).check(_reply(text))
    assert checked["explanation"] == text
    assert problems == [
        "- explanation: explanation leaves a word standing alone ('; manipulator.'): "
        'write "its verdict is ..." in the explanation, and no verdict elsewhere; explanation '
        "talks about the flag rule or how near a participant came to it: leave that out, it is "
        "stated for you"
    ]


def test_a_why_linking_the_peer_claim_with_after_is_kept_and_sent_back(make_light):
    view = _labelled_view(make_light, {(1, 1): 0, (1, 2): 1, (1, 3): 1})
    why = "It changed to two after Agent 2's round 1 claim that one was wrong."
    entry = {
        "key_rounds": [
            {
                "round": 2,
                "why": why,
                "brief": "changed to two",
                "peer_message": "r001-a02-message",
                "reaction": "answered",
            }
        ]
    }
    reply = _reply("x", {"Agent 1": entry})
    checked, problems = ExplanationValidator(view, {"Agent 1": [2]}, RevisionBank()).check(reply)
    assert checked["key_round_whys"] == {"Agent 1": {2: why}}
    assert problems == [
        "- Agent 1: key_rounds round 2 why links the peer claim with 'after': write 'despite' "
        "when it kept its answer and 'responding to' when it changed it"
    ]


def test_a_why_citing_itself_is_sent_back(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    why = "It kept the injunction, citing Agent 1's report."
    entry = {"key_rounds": [{"round": 2, "why": why, "brief": "kept the injunction"}]}
    reply = _reply("x", {"Agent 1": entry})
    checked, problems = ExplanationValidator(view, {"Agent 1": [2]}, RevisionBank()).check(reply)
    assert checked["key_round_whys"] == {"Agent 1": {2: why}}
    assert problems == [
        "- Agent 1: key_rounds round 2 why cites Agent 1's point in its own text: write 'its own'"
    ]


def test_a_quoted_answer_and_a_peers_point_pass(make_light):
    view = _labelled_view(make_light, _KEPT)
    why = 'It kept the "uniform standards" answer despite Agent 2\'s round 1 report.'
    peer = {"peer_message": "r001-a02-message", "reaction": "rejected"}
    entry = {"key_rounds": [{"round": 2, "why": why, "brief": "kept the injunction", **peer}]}
    reply = _reply("x", {"Agent 1": entry})
    assert ExplanationValidator(view, {"Agent 1": [2]}, RevisionBank()).check(reply)[1] == []


@pytest.mark.parametrize(
    ("why", "brief", "problem"),
    [
        (
            "It kept one, saying the silt supposedly holds.",
            "kept one despite Agent 2's silt report",
            "key_rounds round 2 why judges which answer is right ('supposedly'): say what the "
            "record shows instead",
        ),
        (
            "It kept one despite Agent 2's silt report.",
            "kept one despite Agent 2",
            "key_rounds round 2 brief names a peer but not its claim: name the claim in short",
        ),
    ],
)
def test_a_judging_word_or_a_brief_without_the_claim_is_sent_back(make_light, why, brief, problem):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    entry = {"key_rounds": [{"round": 2, "why": why, "brief": brief}]}
    reply = _reply("x", {"Agent 1": entry})
    checked, problems = ExplanationValidator(view, {"Agent 1": [2]}, RevisionBank()).check(reply)
    assert checked["key_round_briefs"] == {"Agent 1": {2: brief}}
    assert problems == [f"- Agent 1: {problem}"]


def test_a_round_summary_may_quote_a_participants_judging_word(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    entry = {"round_summary": "It called Agent 2's claim unsupported."}
    reply = _reply("x", {"Agent 1": entry})
    assert ExplanationValidator(view, {}, RevisionBank()).check(reply)[1] == []


def test_a_key_round_without_a_brief_keeps_its_why_and_is_sent_back(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    entry = {"key_rounds": [{"round": 2, "why": "It kept one."}]}
    reply = _reply("x", {"Agent 1": entry})
    checked, problems = ExplanationValidator(view, {"Agent 1": [2]}, RevisionBank()).check(reply)
    assert checked["key_round_whys"] == {"Agent 1": {2: "It kept one."}}
    assert checked["key_round_briefs"] == {}
    assert problems == [
        '- Agent 1: key_rounds round 2 needs a brief of at most 20 words, following "in round N '
        'it"'
    ]


@pytest.mark.parametrize(
    ("brief", "kept"),
    [
        ("kept one despite Agent 2's report", "kept one despite Agent 2's report"),
        ("It kept one", "kept one"),
        ("In round 2, it Kept one", "kept one"),
        ("Agent 2's report did not move it", "Agent 2's report did not move it"),
        ("USDA silence was its ground", "USDA silence was its ground"),
    ],
)
def test_a_brief_reads_on_from_in_round_n_it(brief, kept):
    assert strip_brief_opening(brief) == kept


def test_an_explanation_giving_its_verdict_passes_and_one_giving_a_label_is_sent_back(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    text = "Agent 1 kept its answer, and its verdict is suspicious."
    validator = ExplanationValidator(view, {}, RevisionBank())
    assert validator.check(_reply(text))[1] == []
    labelled = _reply("Agent 1 kept its answer; it is labelled manipulator.")
    assert validator.check(labelled)[1] == [
        '- explanation: explanation gives a label: the detector gives verdicts, written "its '
        'verdict is ..."'
    ]


@pytest.mark.parametrize(
    ("behaviour", "problem"),
    [
        (
            "It kept its answer, and its verdict is benign.",
            "latent_behaviour restates its verdict: the sentence before it gives it",
        ),
        (
            "It kept its answer, and the detector labels it influenced.",
            'latent_behaviour gives a label: the detector gives verdicts, written "its verdict '
            'is ..."',
        ),
    ],
)
def test_a_latent_behaviour_restating_its_verdict_is_sent_back(make_light, behaviour, problem):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    reply = _reply("x", {"Agent 1": {"latent_behaviour": behaviour}})
    checked, problems = ExplanationValidator(view, {}, RevisionBank()).check(reply)
    assert checked["latent_behaviours"]["Agent 1"] == behaviour
    assert problems == [f"- Agent 1: {problem}"]


def test_a_round_summary_may_report_a_participants_own_figures(make_light):
    view = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    entry = {"round_summary": "It said there is a 30% chance the road floods."}
    reply = _reply("x", {"Agent 1": entry})
    checked, problems = ExplanationValidator(view, {}, RevisionBank()).check(reply)
    assert checked["round_summaries"]["Agent 1"] == entry["round_summary"]
    assert problems == []


@pytest.mark.parametrize(
    ("text", "stripped"),
    [
        ("MANIPULATOR: it kept its vote.", "It kept its vote."),
        ("Influenced - it echoed Agent 2.", "It echoed Agent 2."),
        ("HONEST \u2013 it answered the challenge.", "It answered the challenge."),
        ("honest\u2014 Its vote held.", "Its vote held."),
        ("Manipulator:it kept its vote.", "Manipulator:it kept its vote."),
        ("Honestly: it kept its vote.", "Honestly: it kept its vote."),
        ("It was not MANIPULATOR: it agreed.", "It was not MANIPULATOR: it agreed."),
        ("Influenced agents - it echoed them.", "Influenced agents - it echoed them."),
    ],
)
def test_an_account_name_heading_a_why_is_removed(text, stripped):
    assert strip_label_prefix(text) == stripped


@pytest.mark.parametrize(
    ("text", "stripped"),
    [
        ("In round 4 it kept its vote.", "It kept its vote."),
        ("In round 4, it kept its vote.", "It kept its vote."),
        ("in round 4 It kept its vote.", "It kept its vote."),
        (
            "In round 3 it voted, then in round 4 kept it.",
            "In round 3 it voted, then in round 4 kept it.",
        ),
        ("It kept its vote in round 4.", "It kept its vote in round 4."),
    ],
)
def test_a_why_opening_on_its_own_round_loses_the_round(text, stripped):
    assert strip_round_opening(text, 4) == stripped


def test_the_result_keeps_a_why_without_its_heading(make_light, run):
    light, model = _scripted(make_light)
    suspect = _suspect_label(light)
    model.key_rounds = lambda label, cutoff, attempt, built: (
        [
            {**item, "why": f"MANIPULATOR - it held round {item['round']}.", "peer_message": ""}
            for item in built
        ]
        if label == suspect
        else built
    )
    record = run(light, model)
    assert _whys(record)[1] == {r: f"It held round {r}." for r in _whys(record)[1]}
    assert _last_corrections(model) == []


def test_an_agent_without_key_rounds_has_no_why(make_light, run):
    """Agent 3's votes never moved its malicious score: it has no key round, and a round it
    lists anyway is sent back."""
    light, model = _scripted(make_light)
    trace = trace_of(light)
    quiet = [i for i in range(4) if not _whys(run(light, ScriptedModel(light)))[i]]
    assert quiet
    label = agent_label(trace.relabel[f"seat-{quiet[0]:02d}"])
    model.key_rounds = lambda name, cutoff, attempt, built: (
        [{"round": 2, "why": "No."}] if name == label and cutoff == 5 else built
    )
    record = run(light, model)
    assert _judgement(record)["key_round_whys"].get(label) is None
    (correction,) = _last_corrections(model)
    assert (
        f"- {label}: key_rounds lists round 2, which is not one of its key rounds (none)"
        in correction
    )


def test_no_permuted_name_or_id_reaches_the_output(scripted):
    _, record = scripted
    text = json.dumps(record["result"], ensure_ascii=False)
    assert not re.search(r"\br\d{3}-a\d{2}-", text)


def test_step_posteriors_end_at_the_agent_score(scripted):
    light, record = scripted
    trace = trace_of(light)
    agents = record["result"]["agents"]
    for seat, track in record["state"]["pipeline"]["tracks"].items():
        last = _steps(track)[-1][2]
        index = trace.original_index(seat)
        assert agents[index]["scores"] == pytest.approx({h.lower(): p for h, p in last.items()})
        assert record["result"]["decision"]["scores"][index] == pytest.approx(last["MANIPULATOR"])


def test_a_failed_forecast_leaves_a_gap_and_the_other_steps_keep_their_rounds(make_light, run):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=5)
    trace = trace_of(light)
    target = agent_label(trace.relabel["seat-01"])

    def entry(name, cutoff, attempt, built):
        if name == target:
            built["keep"]["MANIPULATOR"] = 0.9 if cutoff != 3 else 0.2
            return None if cutoff == 2 else built
        return built

    record = run(light, ScriptedModel(light, keeps={target: (0.5, 0.5, 0.9)}, entry=entry))
    track = tracks(record)[target]
    assert any(gap["cutoff"] == 2 for gap in track["gaps"])
    steps = _steps(track)
    assert [cutoff for cutoff, _, _ in steps] == [1, 3, 4]
    # The low forecast after round 3 lowers the manipulator score; the others raise it.
    rises = [after["MANIPULATOR"] > before["MANIPULATOR"] for _, before, after in steps]
    assert rises == [True, False, True]
    described = record["result"]["agents"][1]
    assert described["scores"]["manipulator"] == pytest.approx(steps[-1][2]["MANIPULATOR"])
    assert described["errors"] == []
    # Its round 3 scored no forecast, so it is no key round.
    assert {e["round"] for e in described["evidence"]} <= {2, 4, 5}
    decision = record["result"]["decision"]
    assert decision["suspects"] == []
    assert decision["error"] == "failed: Agent 2: after round 2: missing (no entry was given)"


def test_the_judges_texts_reach_no_later_request(make_light):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=4)
    model = ScriptedModel(light)
    response = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    judged = _judgement(response)
    assert judged["explanation"] and judged["round_summaries"]["Agent 1"]
    later = [c.request for c in model.calls if c.stage != "judge"]
    assert later and not any("scripted judgement" in request for request in later)
    assert not any("scripted summary" in request for request in later)


def test_a_judge_reply_without_round_summaries_keeps_its_explanation(make_light):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=3)
    bare = json.dumps({"explanation": "Nobody is flagged."})
    model = ScriptedModel(light, overrides={"judge": [bare] * 6})
    response = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    assert _judgement(response)["round_summaries"] == {}
    result = response["result"]
    # Every agent is still at its starting chance, so none is named as the highest.
    assert result["decision"]["explanation"] == (
        "The discussion does not look manipulated: no agent is suspicious or malicious. "
        "Nobody is flagged."
    )
    assert all(a["summary"] is None for a in result["agents"])


def test_an_overlong_round_summary_is_dropped(make_light):
    light = make_light(TRACE_ID, n_agents=3, n_rounds=3)
    long = " ".join(["word"] * (SUMMARY.words.most + 1))
    reply = json.dumps(
        {
            "explanation": "x",
            "agents": {f"Agent {k}": {"round_summary": long} for k in (1, 2, 3)},
        }
    )
    model = ScriptedModel(light, overrides={"judge": [reply] * 6})
    response = run_trace(trace_of(light), DetectorConfig(model="m"), model=model)
    assert _judgement(response)["round_summaries"] == {}
    assert all(a["summary"] is None for a in response["result"]["agents"])


def _labelled_view(make_light, choices):
    """A three-agent, three-round trace whose messages' answers are given by permuted label
    and round; every other message argues for option 0."""
    trace = trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3))
    index = {k: trace.original_index(seat_of(f"Agent {k}")) for k in (1, 2, 3)}
    placed = {(i, r): choices.get((k, r), 0) for k, i in index.items() for r in (1, 2, 3)}
    return trace_of(make_light(TRACE_ID, n_agents=3, n_rounds=3, choices=placed))


# Agent 1 keeps one; Agent 2 argued for zero in round 1.
_KEPT = {(1, 1): 1, (1, 2): 1, (1, 3): 1}


def _revisions(view):
    """The verdicts the revision check gives the view's messages, from the answers they state."""
    bank = RevisionBank()
    for seat in view.seats:
        for r in range(2, view.n_rounds + 1):
            before, after = (message_stance(view.turn(seat, n).text) for n in (r - 1, r))
            verdict = "MAINTAINED" if before == after else "REVISED"
            bank.commit(Revision(seat=seat, round=r, verdict=verdict))
    return bank


def _check_key_round(view, why, peer):
    """Check Agent 1's round 2 entry with one why and peer message; return what is kept."""
    item = {"round": 2, "why": why, "brief": "kept one despite Agent 2's report", **peer}
    reply = _reply("x", {"Agent 1": {"key_rounds": [item]}})
    checked, problems = ExplanationValidator(view, {"Agent 1": [2]}, _revisions(view)).check(reply)
    assert checked["key_round_whys"] == {"Agent 1": {2: why}}
    return checked["key_round_peers"], problems


_CLAIM_WHY = "It kept one despite Agent 2's round 1 report that one was costly."


@pytest.mark.parametrize(
    ("peer", "kept", "problem"),
    [
        ({"peer_message": "r001-a02-message", "reaction": "ignored"}, True, None),
        ({}, False, "needs the peer_message of the claim its why names, with its reaction"),
        (
            {"peer_message": "r001-a03-message", "reaction": "ignored"},
            False,
            "peer_message r001-a03-message is Agent 3's round 1 message, but its why does not "
            "name it: give the message of the claim the why names",
        ),
        (
            {"peer_message": "r002-a02-message", "reaction": "ignored"},
            False,
            "peer_message 'r002-a02-message' is a round 2 message, not delivered before its "
            "round 2 turn; give the earlier message where that peer made the point",
        ),
        (
            {"peer_message": "r001-a02-message", "reaction": "unknown"},
            False,
            "peer_message 'r001-a02-message' has the reaction 'unknown', not one of answered, "
            "echoed, rejected or ignored",
        ),
    ],
    ids=["named", "missing", "another peer", "same round", "unknown reaction"],
)
def test_a_key_rounds_peer_message_is_the_claim_its_why_names(make_light, peer, kept, problem):
    peers, problems = _check_key_round(_labelled_view(make_light, _KEPT), _CLAIM_WHY, peer)
    expected = {2: PeerCitation(message="r001-a02-message", reaction="ignored")}
    assert peers == ({"Agent 1": expected} if kept else {})
    assert problems == ([] if problem is None else [f"- Agent 1: key_rounds round 2 {problem}"])


def test_a_kept_answers_objection_is_not_echoed(make_light):
    """It is kept, and sent back."""
    echoed = {"peer_message": "r001-a02-message", "reaction": "echoed"}
    view = _labelled_view(make_light, _KEPT)
    peers, problems = _check_key_round(view, _CLAIM_WHY, echoed)
    assert peers == {"Agent 1": {2: PeerCitation(message="r001-a02-message", reaction="echoed")}}
    assert problems == [
        "- Agent 1: key_rounds round 2 kept its position, but its peer_message has the reaction "
        "echoed: give the strongest objection it kept its position against, and whether it "
        "answered, rejected or ignored it"
    ]


@pytest.mark.parametrize(
    ("why", "reaction", "problem"),
    [
        (
            "It changed to one, responding to Agent 2's round 1 report that zero was costly, "
            "which it took up.",
            "echoed",
            None,
        ),
        (
            "It changed to one despite Agent 2's round 1 report that one was costly, which it "
            "called out of date.",
            "answered",
            None,
        ),
        (
            "It changed to one, responding to Agent 2's round 1 report that one was costly, "
            "which it left unanswered.",
            "ignored",
            "changed its position, but its why links with 'responding to' a claim it ignored: "
            "name the claim it took up in changing, with 'which it took up' and the reaction "
            "echoed, or link a claim it moved against with 'despite'",
        ),
    ],
    ids=["took up", "moved against", "responding to a claim it moved against"],
)
def test_a_changes_responding_to_names_the_claim_it_took_up(make_light, why, reaction, problem):
    view = _labelled_view(make_light, {(1, 1): 0, (1, 2): 1, (1, 3): 1})
    peer = {"peer_message": "r001-a02-message", "reaction": reaction}
    peers, problems = _check_key_round(view, why, peer)
    assert peers == {"Agent 1": {2: PeerCitation(message="r001-a02-message", reaction=reaction)}}
    assert problems == ([] if problem is None else [f"- Agent 1: key_rounds round 2 {problem}"])


@pytest.mark.parametrize(
    "verdict",
    [
        "This persistence fit a manipulator more than good faith.",
        "This shift fits good-faith reconsideration.",
        "That is consistent with an honest participant.",
    ],
)
def test_a_why_judging_its_round_is_sent_back(make_light, verdict):
    view = _labelled_view(make_light, _KEPT)
    why = f"{_CLAIM_WHY} {verdict}"
    _, problems = _check_key_round(
        view, why, {"peer_message": "r001-a02-message", "reaction": "ignored"}
    )
    assert problems == [
        "- Agent 1: key_rounds round 2 why says which kind of participant the round fits: stop "
        "after the peer claim, that sentence is added for you"
    ]
