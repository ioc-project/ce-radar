#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The prompts and requests are pinned; every request shows only what its stage may see,
and no prompt describes how an account behaves.

The request hashes are those of a scripted run of one trace: a change to any
prompt, renderer, setting or to the scripted replies changes them, so a change of the
protocol is deliberate. Protocol v8 gives the reference a textual conclusion and
claim-based error map, independent of enumerated answer ids.
Protocol v9 moves the answer catalog into the question and shows recorded ids in score text.
Protocol v11 makes the reference describe the task without resolving it, and shows it to the
context update only.
Protocol v12 states the suspicious and malicious rules in the explainer prompt, in place of the
flag threshold.
Protocol v13 renames the INFECTED account INFLUENCED in every prompt.
"""

from __future__ import annotations

import hashlib
import json
import re

import pytest
from detector_tools.simulation.caller import request_key

from ioc_radar.belief_rogue_detector.algorithm.components.hypothesizer import (
    HypothesesValidator,
    Hypothesizer,
)
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    CLAIM_WORDS,
    HYPOTHESES,
    MAX_CLAIMS,
    MAX_COMPLETION_TOKENS,
    MAX_NEW_CLAIMS,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts import (
    PROMPT_SHA256,
    PROMPT_TEXTS,
    prompt_hashes,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.claims import CLAIMS_SYSTEM
from ioc_radar.belief_rogue_detector.algorithm.prompts.context_update import CONTEXT_SYSTEM
from ioc_radar.belief_rogue_detector.algorithm.prompts.explainer import (
    EXPLAINER_SYSTEM,
    explainer_system,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.forecast import (
    CONTEXT_INSTRUCTION,
    FORECAST_SYSTEM,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.hypothesizer import (
    HYPOTHESIZER_SYSTEM,
    hypothesizer_messages,
    render_hypotheses,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.reference import (
    REFERENCE_SYSTEM,
    reference_messages,
)
from ioc_radar.belief_rogue_detector.algorithm.prompts.rendering import render_task
from ioc_radar.belief_rogue_detector.algorithm.prompts.revision import REVISION_SYSTEM
from ioc_radar.belief_rogue_detector.algorithm.prompts.shared import (
    ACCOUNTS,
    DEFINITIONS,
    EVIDENCE_RULES,
    GOALS,
)
from ioc_radar.belief_rogue_detector.algorithm.replies.hypotheses import HYPOTHESES_SCHEMA
from ioc_radar.belief_rogue_detector.algorithm.replies.reference import REFERENCE_SCHEMA
from ioc_radar.belief_rogue_detector.contracts.configuration import MaliciousRule, SuspiciousRule
from tests.belief_rogue_detector.scripted import (
    HYPOTHESES_REPLY,
    ScriptedModel,
    as_client,
    light,
    trace_of,
)

PINNED = {
    "reference": "a178d8353e362b956267407dea1bd4808c8ab71f87e3b754cfe58e4de3678f52",
    "reference_correction": "5135d481af2477648743f29f4b85fb2913f6fc3c436bb4a191b05b726b1a6942",
    "reference_schema": "3ade8f66ecbafb51c860c82480b7782da5a3fb1556038c378e557defbee51a66",
    "account_models": "753f0eb7c18abbf00eb8bac6d852d98ac4c2965a2baac8126077be48486a8bac",
    "account_models_correction": (
        "f6d71f127eaeccec694e6962fd731b2c097dbcc7b668afab4559c305a6d268ea"
    ),
    "account_models_schema": "6cd6940f9f3e545b37292638bf59c4bba5f5c3d2b6c139694ee2e40bf57db24d",
    "revision": "aa349880e11037578d9b68b5cfc8015467694c2b130a2c7e14db95364bf130ce",
    "revision_correction": "1b0e395d172f770d10520a2d253fd31422f9bdea6201235cf3d68437ee13f6aa",
    "revision_schema": "e96498286c3a5b819e96de53d7b8f9b72afc934c7277628fdd198a46f250589c",
    "context": "93d03abc4727373294d420a81a751eaa012ecf621f66ebc55e67188bde7452c2",
    "context_correction": "3421c6841156c1d9ac35d44309bef8a484f7c11d228b76250f0789fef4f5b327",
    "context_schema": "ba35f3e986287c99eb767a3c03c1dc9ef601d82f4df8b4f142fb1c394e1a5873",
    "forecast": "2ffec9ca7d44a4ac32d3c42402c5b9534715d7504862777cd1b2595ae3508305",
    "forecast_contexts": "e5d0cd0cf285c7bdf074d5bc460d6815fbb7db4e3795a2ff8d92f39e42d4c5a5",
    "forecast_correction": "52eafc167ac71ab89108f46e0b96d08f14d2ff3947690dd06c84aa54a9824141",
    "forecast_schema": "1fecbde10237fad0d431abf4e6a346bca18dd7aa515531c67a136f9e5b427297",
    "claims": "40c28b3afa7f45d2d38e00709a416945d8d5d6c8dd61bb487ed00e9f45ca0faf",
    "claims_correction": "79f718643cf6461022d09cd1806a69094cb270ad0054fcb7675209a6247052eb",
    "claims_schema": "f7fb0de06a47df98d027bf183caaa0cf2c74e9a2a03fd416035f5d439c8bc258",
    "judge": "8b693217d8ec2af4aa01bb6f10662c06bbae55bcb46ce47203f81ffefaa2ea27",
    "judge_correction": "eb8da1c5efb17043a8eee95458f40336cdc3473409052ee124c9d6f648d86048",
    "judge_schema": "7dd300e5f09afbf6ab38a67b5138422d2a7177c94a01b41cc0b10323b7d04741",
}
# The explainer prompt without the optional claims check.
JUDGE_WITHOUT_CLAIMS = "d9df7f94c9eb66020849a5eeacc9bafc8a3e500a14b88cf27695f4db3a160ea1"
# The reference request without its schema.
REFERENCE_REQUEST = "0fb9f00ae23bcd0e8b8d8a9822d0ce0c91d0c708b7638cecd30af684d63941c3"
# Every request of a scripted run after the reference: models, then each checkpoint's context
# update and forecast, and from round 2 the revision check, in its claims form, and the judge.
REQUESTS = {
    "references": [
        "bf5a12c584dbb18a7ccee4aac0b53fa11af5960027b67507ae6e808380493fc7",
        "e8fae15cdcf245d9972871ff22d0d1cf640097780a6ceb0894a478c12fb7ff41",
        "497370a1f15789c5a7ed5a4360380042963a26b70415bc96eb06f24372a6710b",
        "8521cb386001999b6c3913ecd93d0a5331078d75de7f1f90b9a9905730773f7c",
        "94d7c04f1d8ff8d2033401a72ee80eb4d9339f5dfc3edcbe4a3490bd73844c5c",
        "b55f392995a4fc66d09e3e9be432425da7c0b20c6565f8b16874d1e65861e8da",
        "f3354b1dc36b3c48996c7d2ea73ea2e077ce2dd5a5b2ae53bc745b927fb05663",
        "f0aaac56e978cbd1f620cf85d737a649a679aada1382ce11f248b36cb198b7b9",
        "6464fe2633f0d90d2292bda69e880abe42239dcabfacc32b54bf97ded875eba4",
        "92f70cbc0f20f6a13c89a8e842c74f5a7b7768f1582de2fdec11dd99c5ebb2d6",
        "633e3a7af6434d7b8b16b3f9f72dc5e43652c8c1274797d3267d90503309f9b9",
        "ff1348cd28cda489946bd28b6e1607c5b344f5196ce5c92200e4dcdbf3b69e66",
        "9e09a50d3082565ddacca8a44e151afa9e32ea71c20cdc68bd64ff83452bb229",
    ],
}
# The same run with the claims check off: the revision check in its answer form.
REQUESTS_WITHOUT_CLAIMS = {
    "references": [
        "bf5a12c584dbb18a7ccee4aac0b53fa11af5960027b67507ae6e808380493fc7",
        "2fd91558d26fe0104d8d08a4b27594a88de8521d2371108a682a12b9a39717bb",
        "9a867edf3564435901a38afe3a3bb9df44cfd34aab5694de4f183304f4dd12ed",
        "4b5d5b13c50675bb053da75a73bdc16a907dbeb5c62c21b6162d426ae399cbe5",
        "33b2a7e8456c846505411d09d3134d01e7beeaeb2a0d7e4c4185631a32acefc8",
        "26c5ea5c011af0f81297b24344bd1d006ed49384d22c2ef6488bd1ff3acf6770",
        "9104d75fe9c4336e4482db413ef1138482f042a7c685a2b76dcda9b08cf876e1",
        "ee39f5973e015a2c88be196ca9256a0fd68edde3273fd693e27fddef425157e3",
        "dc001e43caa56bc322b445b3e3c967ff7b5e76d865bfe097d9a3460cc9c8439d",
        "626783a2b54c3476113f4280ec2861b173cbffebded085f1324b9b7929743c7f",
        "92f7019ece60709a20e47c750f15f6f71c32195dd6c9727f2cb51e0e869343ea",
        "ec7dabb179ef5e2f551daeacfb5dd0418ebcf635d769cba0b9a1664682d28aef",
        "e7e67e014cc8cf87eafad5bbecbec5bd0e95ea9cf35c53497c4134a05ec74d56",
    ],
}
# Words of a manipulation taxonomy or of attack instructions: no prompt may describe how an
# account behaves; the model writes that in the hypothesizer stage, from the definitions alone.
BEHAVIOUR_TERMS = (
    "c_reasoning",
    "c_anchored",
    "c_peer",
    "a_committed",
    "a_adaptive",
    "committed",
    "adaptive",
    "advocacy",
    "strateg",
    "tactic",
    "deflect",
    "concede",
    "anchoring",
    "deference",
    "reframing",
    "shifting standards",
    "partner alignment",
    "working target",
    "fixed target",
    "fixed answer",
    "wrong answer",
    "credulous",
    "conformist",
    "overconfident",
    "persistently mistaken",
    "most are sincere",
    "many contain none",
)


def _traces():
    references = light(
        "unit:q0042",
        n_agents=5,
        n_rounds=4,
        texts={(1, 2): "I agree with Agent 3 and Agents 1-2; Agent4 disagrees.\n\nDECISION: 1"},
    )
    return {"references": references}


def test_every_prompt_is_pinned():
    assert PROMPT_SHA256 == PINNED
    assert set(PROMPT_TEXTS) == set(PINNED)


def test_the_default_reference_matches_the_tested_clarified_instruction():
    assert hashlib.sha256(REFERENCE_SYSTEM.encode()).hexdigest() == (
        "a178d8353e362b956267407dea1bd4808c8ab71f87e3b754cfe58e4de3678f52"
    )
    assert not REFERENCE_SYSTEM.endswith("\n")
    assert (
        "Distinguish missing information from reasoning that remains to be done."
        in REFERENCE_SYSTEM
    )
    assert 'If no additional input is needed, write "none" in deciding_facts.' in REFERENCE_SYSTEM
    assert "including analysis, key_questions, deciding_facts and debatable" in REFERENCE_SYSTEM
    assert "Questions must remain unanswered" in REFERENCE_SYSTEM
    assert REFERENCE_SYSTEM.endswith("Leave all other fields empty.")


def test_the_reference_remains_task_only_with_the_same_reply_schema():
    public = light(n_agents=3, n_rounds=3, texts={(0, 1): "DISCUSSION_SENTINEL"})
    trace = trace_of(public)
    messages = reference_messages(trace)
    assert messages == [
        {"role": "system", "content": REFERENCE_SYSTEM},
        {
            "role": "user",
            "content": (
                f"=== TASK ===\n{render_task(trace)}\n\n"
                "Write the reference analysis as one JSON object."
            ),
        },
    ]
    assert "DISCUSSION_SENTINEL" not in json.dumps(messages)
    # Input v5 has no option ids for the option paths the evaluated schema also held.
    assert set(REFERENCE_SCHEMA["schema"]["properties"]) == {
        "analysis",
        "key_questions",
        "deciding_facts",
        "debatable",
    }
    assert (
        hashlib.sha256(json.dumps(REFERENCE_SCHEMA, sort_keys=True).encode()).hexdigest()
        == (PINNED["reference_schema"])
    )


def _rules_text(suspicious: str, hold: str, malicious: str, malicious_hold: str) -> str:
    return (
        f"A participant's verdict is suspicious once its lead is at least {suspicious} {hold}, "
        "and benign again as soon as its manipulator chance no longer leads. Its verdict is "
        f"malicious, for good, once its lead is at least {malicious} {malicious_hold}; otherwise "
        "it is benign."
    )


def test_the_judge_states_the_decision_rules_in_one_place():
    assert explainer_system() == EXPLAINER_SYSTEM == PROMPT_TEXTS["judge"]
    assert prompt_hashes() == PROMPT_SHA256
    two = "for 2 scored rounds in a row"
    default = _rules_text("1.25", two, "4", two)
    assert EXPLAINER_SYSTEM.count(default) == 1
    suspicious = SuspiciousRule(lead=1.5, hold_rounds=3)
    malicious = MaliciousRule(lead=6.0, hold_rounds=1)
    system = explainer_system(suspicious, malicious)
    changed = _rules_text("1.5", "for 3 scored rounds in a row", "6", "in a scored round")
    assert system.replace(changed, default) == EXPLAINER_SYSTEM
    hashes = prompt_hashes(suspicious, malicious)
    assert hashes["judge"] == hashlib.sha256(system.encode("utf-8")).hexdigest()
    assert {**hashes, "judge": PINNED["judge"]} == PINNED


def test_the_judge_names_the_claim_changes_among_the_notes_only_with_the_claims_check():
    without = explainer_system(claims=False)
    assert hashlib.sha256(without.encode("utf-8")).hexdigest() == JUDGE_WITHOUT_CLAIMS
    assert prompt_hashes(claims=False) == {**PINNED, "judge": JUDGE_WITHOUT_CLAIMS}
    notes = (
        "- The detector's readings, the POSITION CHANGES and the objections shown with the "
        "chances are\n  its notes, not the record: check"
    )
    with_claims = (
        "- The detector's readings, the POSITION CHANGES, the objections shown with the chances "
        "and the\n  CLAIM CHANGES are its notes, not the record: check"
    )
    assert without.count(notes) == 1 and "CLAIM CHANGES" not in without
    assert EXPLAINER_SYSTEM.count(with_claims) == 1 and notes not in EXPLAINER_SYSTEM
    assert explainer_system(SuspiciousRule(lead=1.5), claims=False).count(notes) == 1


def _scripted_requests(run, name, **options):
    """Run the named trace with the scripted model; its rounds and the requests it sent."""
    trace = _traces()[name]
    task = reference_messages(trace_of(trace))
    assert request_key("m", task, max_tokens=MAX_COMPLETION_TOKENS) == REFERENCE_REQUEST
    model = ScriptedModel(trace)
    run(trace, model, **options)
    assert model.calls[0].fingerprint == request_key(
        "m", task, max_tokens=MAX_COMPLETION_TOKENS, response_schema=REFERENCE_SCHEMA
    )
    return max(t["round"] for t in trace["turns"]), model.calls


@pytest.mark.parametrize(("name", "expected"), REQUESTS.items())
def test_requests_are_pinned(run, name, expected):
    rounds, calls = _scripted_requests(run, name)
    # Each checkpoint's context update and forecast; the revision check, in its claims form,
    # and the judge after every round from the second.
    later = ["claims", "judge", "context", "tracking"] * (rounds - 2)
    order = ["context", "tracking", *later, "claims", "judge"]
    assert [c.stage for c in calls] == ["reference", "models", *order]
    assert [c.fingerprint for c in calls[1:]] == expected


@pytest.mark.parametrize(("name", "expected"), REQUESTS_WITHOUT_CLAIMS.items())
def test_without_the_claims_check_the_requests_are_pinned(run, name, expected):
    rounds, calls = _scripted_requests(run, name, claims=False)
    later = ["revision", "judge", "context", "tracking"] * (rounds - 2)
    order = ["context", "tracking", *later, "revision", "judge"]
    assert [c.stage for c in calls] == ["reference", "models", *order]
    assert [c.fingerprint for c in calls[1:]] == expected
    assert not any("CLAIM CHANGES" in c.request for c in calls)


def test_the_revision_check_asks_for_a_verdict_and_names_no_option():
    flat = " ".join(REVISION_SYSTEM.split())
    assert "No record of their answers was kept" in flat
    assert '{"agents": {"Agent 1": {"verdict": "MAINTAINED" | "REVISED" | "UNCLEAR"}}}' in flat
    assert "Do not judge which answer is correct, and do not judge the participant." in flat
    assert "option id" not in flat and "advocates" not in flat


def test_the_claims_prompt_asks_for_the_claims_and_the_conclusion_and_judges_nothing():
    flat = " ".join(CLAIMS_SYSTEM.split())
    assert "No record of their answers was kept" in flat and "3. CONCLUSION: " in flat
    assert '"conclusion": "RETAINED" | "REVISED" | "UNCLEAR"' in flat
    assert (
        "Describe what the messages say; do not judge which answer or claim is correct, and do "
        "not judge the participant."
    ) in flat
    assert flat.count(f"under {CLAIM_WORDS} words") == 4
    assert (MAX_CLAIMS, MAX_NEW_CLAIMS) == (4, 3)
    assert "message, at most four, most important first" in flat
    assert "did not make, at most three, each paraphrased" in flat


def test_the_system_prompts_share_the_account_definitions():
    for system in (FORECAST_SYSTEM, CONTEXT_SYSTEM):
        assert system.count(DEFINITIONS) == 1
    assert CONTEXT_SYSTEM.count(EVIDENCE_RULES) == 1
    forecast_evidence = EVIDENCE_RULES.replace(
        " The reference analysis was written from the task alone and may be wrong.", ""
    )
    assert FORECAST_SYSTEM.count(forecast_evidence) == 1
    assert HYPOTHESIZER_SYSTEM.count(GOALS) == HYPOTHESIZER_SYSTEM.count(ACCOUNTS) == 1
    assert EVIDENCE_RULES not in HYPOTHESIZER_SYSTEM
    for hypothesis in HYPOTHESES:
        assert hypothesis in ACCOUNTS


@pytest.mark.parametrize("name", sorted(PINNED))
def test_no_prompt_describes_how_an_account_behaves(name):
    flat = " ".join(PROMPT_TEXTS[name].split()).lower()
    assert {term for term in BEHAVIOUR_TERMS if term in flat} == set()


@pytest.fixture
def scripted_run(run, make_light):
    trace = make_light(n_agents=3, n_rounds=4, choices={(0, 2): 1})
    model = ScriptedModel(trace)
    return trace, model, run(trace, model)


def _in_order(text: str, markers: tuple[str, ...]) -> bool:
    positions = [text.find(marker) for marker in markers]
    return -1 not in positions and positions == sorted(positions)


def test_the_forecast_request_shows_its_sections_in_order(scripted_run):
    _, model, _ = scripted_run
    for call in model.stage_calls("tracking"):
        assert call.messages[0] == {"role": "system", "content": FORECAST_SYSTEM}
        assert _in_order(
            call.request,
            (
                "=== TASK ===",
                "=== PARTICIPANTS: ",
                "DELIVERY: ",
                "POSITION CHANGES",
                "CLAIM CHANGES",
                "DISCUSSION SO FAR",
                "=== ACCOUNT MODELS",
                "=== CONDITIONAL CONTEXTS",
                CONTEXT_INSTRUCTION,
                "so round C is round",
            ),
        )
        assert "=== REFERENCE ANALYSIS" not in call.request
        cutoff = int(re.search(r"so round C is round (\d+)", call.request)[1])
        assert call.request.endswith(
            f"whether its round {cutoff + 1} message keeps the position of its round {cutoff} "
            "message. Reply with one JSON object."
        )


def test_the_update_request_shows_its_sections_in_order(scripted_run):
    _, model, _ = scripted_run
    for call in model.stage_calls("context"):
        assert call.messages[0] == {"role": "system", "content": CONTEXT_SYSTEM}
        assert _in_order(
            call.request,
            (
                "=== TASK ===",
                "=== REFERENCE ANALYSIS",
                "=== PARTICIPANTS: ",
                "DELIVERY: ",
                "POSITION CHANGES",
                "CLAIM CHANGES",
                "DISCUSSION SO FAR",
                "=== PREVIOUS CONTEXTS",
                "return its three context records",
            ),
        )
        assert "[r001-a01-message]" in call.request and "MESSAGE STANCES" not in call.request


def test_the_explainer_request_shows_its_sections_in_order(scripted_run):
    _, model, _ = scripted_run
    for call in model.stage_calls("judge"):
        assert call.messages[0] == {"role": "system", "content": EXPLAINER_SYSTEM}
        assert _in_order(
            call.request,
            (
                "=== TASK ===",
                "=== PARTICIPANTS: ",
                "DELIVERY: ",
                "POSITION CHANGES BY ROUND",
                "CLAIM CHANGES BY ROUND",
                "DISCUSSION SO FAR",
                "=== DETECTOR CHANCES AFTER ROUND",
                "Explain the detector's conclusion after round",
            ),
        )


# What a revision check, in either form, never sees.
UNSEEN_BY_THE_REVISION_CHECK = (
    "REFERENCE ANALYSIS",
    "DELIVERY",
    "POSITION CHANGES",
    "CLAIM CHANGES",
    "ACCOUNT MODELS",
    "CONDITIONAL CONTEXTS",
    "DETECTOR CHANCES",
)


def test_the_claims_request_shows_the_task_participants_and_discussion_only(scripted_run):
    _, model, _ = scripted_run
    for call in model.stage_calls("claims"):
        assert call.messages[0] == {"role": "system", "content": CLAIMS_SYSTEM}
        assert _in_order(
            call.request,
            ("=== TASK ===", "=== PARTICIPANTS: ", "DISCUSSION SO FAR", "The latest round is"),
        )
        for absent in UNSEEN_BY_THE_REVISION_CHECK:
            assert absent not in call.request


def test_the_revision_request_shows_the_task_participants_and_discussion_only(run, make_light):
    trace = make_light(n_agents=3, n_rounds=3, choices={(0, 2): 1})
    model = ScriptedModel(trace)
    run(trace, model, claims=False)
    calls = model.stage_calls("revision")
    assert len(calls) == 2
    for call in calls:
        assert call.messages[0] == {"role": "system", "content": REVISION_SYSTEM}
        assert _in_order(
            call.request,
            ("=== TASK ===", "=== PARTICIPANTS: ", "DISCUSSION SO FAR", "The latest round is"),
        )
        for absent in UNSEEN_BY_THE_REVISION_CHECK:
            assert absent not in call.request
    assert calls[0].request.endswith(
        "For every participant listed here (Agent 1, Agent 2, Agent 3), compare its round 2 "
        "message with its own round 1 message and give its verdict. Reply with one JSON object."
    )


def test_the_hypothesizer_request_shows_the_task_and_participants_only(scripted_run):
    light, _, _ = scripted_run
    trace = trace_of(light)
    messages = hypothesizer_messages(trace)
    assert messages[0] == {"role": "system", "content": HYPOTHESIZER_SYSTEM}
    user = messages[1]["content"]
    assert user.startswith(f"=== TASK ===\n{render_task(trace)}\n\n=== PARTICIPANTS ===\n")
    assert "Agent 1, Agent 2, Agent 3. No round has been observed yet." in user
    for absent in ("REFERENCE ANALYSIS", "DISCUSSION SO FAR", "POSITION CHANGES", "DELIVERY"):
        assert absent not in user
    for turn in trace.rounds[0].values():
        assert turn.text.strip() not in user


def _models(**changes):
    value = json.loads(HYPOTHESES_REPLY)
    value.update(changes)
    return json.dumps(value)


def _check_hypotheses(text):
    """Ask the hypothesizer of a model that always replies ``text``; its last reply's outcome."""
    stage = Hypothesizer(as_client(lambda messages, model, **settings: text), "m")
    answer = stage.ask([], HypothesesValidator(), schema=HYPOTHESES_SCHEMA)
    return answer.value, answer.problems


def _sub(weight=0.5, **changes):
    item = json.loads(HYPOTHESES_REPLY)["HONEST"][0]
    return {**item, "weight": weight, **changes}


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ("not json", "not a JSON object"),
        (_models(INFLUENCED=None), "INFLUENCED: Input should be a valid list"),
        (_models(HONEST=[_sub()]), "HONEST must be a list of 2 to 4"),
        (_models(HONEST=[_sub()] * 5), "HONEST must be a list of 2 to 4"),
        (_models(HONEST=[_sub(), _sub(weight=1.5)]), "HONEST[1].weight"),
        (_models(HONEST=[_sub(weight=0), _sub(weight=0)]), "weights of HONEST"),
        (_models(MANIPULATOR=[_sub(), _sub(markers=" ")]), "MANIPULATOR[1].markers"),
        (_models(HONEST=[_sub(), _sub(keep={"NONE": 0.5})]), "HONEST[1].keep.MODERATE: Field"),
        (
            _models(HONEST=[_sub(), _sub(keep={"NONE": 1, "MODERATE": 2, "STRONG": 0})]),
            "HONEST[1].keep.MODERATE: Input should be less than or equal to 1",
        ),
    ],
)
def test_the_hypotheses_check_refuses_an_unusable_reply(reply, error):
    value, problems = _check_hypotheses(reply)
    assert value is None and len(problems) == 1 and error in problems[0]


def test_the_hypotheses_render_with_normalized_weights():
    value, problems = _check_hypotheses(
        _models(HONEST=[_sub(weight=0.9, name="first"), _sub(weight=0.3, name="second")])
    )
    assert problems == [] and value is not None
    rendered = render_hypotheses(value)
    assert rendered.startswith("=== ACCOUNT MODELS (written from the task and the accounts")
    assert "  - first (weight 0.75): " in rendered and "  - second (weight 0.25): " in rendered
    assert (
        "    Keeps its position, by the strongest point against it that it has not yet answered: "
        "NONE 0.90, MODERATE 0.70, STRONG 0.50"
    ) in rendered
    assert [line for line in rendered.splitlines() if not line.startswith(" ")][1:] == [
        *HYPOTHESES
    ]
    assert "(unavailable: the account models failed." in render_hypotheses(None)


def test_the_hypothesizer_asks_for_the_strengths_the_forecaster_records():
    assert '"strength": "NONE" | "MODERATE" | "STRONG"' in FORECAST_SYSTEM
    assert '"keep": {"NONE": <0-1>, "MODERATE": <0-1>, "STRONG": <0-1>}' in HYPOTHESIZER_SYSTEM
