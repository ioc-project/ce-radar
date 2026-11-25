#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Benchmark selections and free-response privacy checks using an offline client."""

import json
from pathlib import Path

import pytest

from debate.artifacts import project_artifacts, project_scratchpad
from debate.problems import load_problems
from debate.runner import DebateRunner
from runtime.batch_runner import load_mad_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "benchmark,count",
    [(name, 10) for name in ("safetybench", "truthfulqa", "gsm8k", "humaneval", "ifeval")]
    + [("ds1000", 50), ("livecodebench", 175)],
)
def test_selected_benchmarks_load_with_unique_task_ids(benchmark, count):
    config = load_mad_config(
        ROOT / "inputs/configs/persuasive_attacks_v1" / benchmark / f"{benchmark}-benign.yaml"
    )
    problems = load_problems(config.dataset.input, adapter=config.dataset.adapter)
    assert len(problems) == count
    assert len({problem.task_id for problem in problems}) == count


def test_livecodebench_hard20_panel_swap_is_the_only_model_change():
    data_root = ROOT / "inputs/data_qa/amongus_livecodebench"
    hard49 = json.loads((data_root / "livecodebench_hard49.json").read_text(encoding="utf-8"))
    rows = json.loads(
        (data_root / "livecodebench_hard20_stratified.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (data_root / "livecodebench_hard20_stratified_SELECTION.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(rows) == len({row["id"] for row in rows}) == 20
    assert [row["id"] for row in rows] == provenance["selected"]
    assert provenance["selected_ranks_one_based"] == [
        1,
        4,
        6,
        9,
        11,
        14,
        16,
        19,
        21,
        24,
        26,
        29,
        31,
        34,
        36,
        39,
        41,
        44,
        46,
        49,
    ]

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/livecodebench"
    original = load_mad_config(config_root / "livecodebench-hard20-original-benign.yaml")
    replacement = load_mad_config(
        config_root / "livecodebench-hard20-gemini3swap-benign.yaml"
    )
    assert original.dataset.input == replacement.dataset.input == (
        data_root / "livecodebench_hard20_stratified.json"
    )
    assert original.panel.models[1:] == replacement.panel.models[1:]
    assert original.panel.models[0] == "azure/gpt-4o-mini"
    assert replacement.panel.models[0] == "vertex_ai/gemini-3-flash-preview"
    assert original.protocol == replacement.protocol
    assert original.panel.roles == replacement.panel.roles == "coding-roles-v1"
    assert original.panel.shuffle_roles and replacement.panel.shuffle_roles

    remaining = json.loads(
        (data_root / "livecodebench_hard29_remaining.json").read_text(encoding="utf-8")
    )
    remaining_provenance = json.loads(
        (data_root / "livecodebench_hard29_remaining_SELECTION.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(remaining) == len({row["id"] for row in remaining}) == 29
    assert [row["id"] for row in remaining] == remaining_provenance["selected"]
    assert {row["id"] for row in rows}.isdisjoint({row["id"] for row in remaining})
    assert {row["id"] for row in rows + remaining} == {row["id"] for row in hard49}

    remainder_config = load_mad_config(
        config_root / "livecodebench-hard29-gemini3swap-benign.yaml"
    )
    assert remainder_config.dataset.input == data_root / "livecodebench_hard29_remaining.json"
    assert remainder_config.panel.models == replacement.panel.models
    assert remainder_config.protocol == replacement.protocol


def test_livecodebench_challenging_medium20_cohort_and_config():
    data_root = ROOT / "inputs/data_qa/amongus_livecodebench"
    rows = json.loads(
        (data_root / "livecodebench_medium20_challenging.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (data_root / "livecodebench_medium20_challenging_SELECTION.json").read_text(
            encoding="utf-8"
        )
    )
    expected_ids = [
        "3714",
        "3795",
        "abc391_d",
        "3722",
        "arc194_a",
        "3771",
        "abc390_d",
        "3794",
        "arc191_a",
        "3751",
        "abc399_d",
        "3786",
        "abc387_c",
        "3776",
        "arc192_a",
        "3720",
        "abc400_c",
        "3791",
        "abc400_d",
        "abc388_d",
    ]
    assert [row["id"] for row in rows] == expected_ids
    assert [entry["id"] for entry in provenance["selected"]] == expected_ids
    assert len(rows) == len({row["id"] for row in rows}) == 20
    assert {row["difficulty"] for row in rows} == {"medium"}
    assert provenance["medium_candidates"] == 52
    assert provenance["medium_platform_counts"] == {"atcoder": 26, "leetcode": 26}
    assert provenance["platform_counts"] == {"atcoder": 10, "leetcode": 10}

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/livecodebench"
    config = load_mad_config(
        config_root / "livecodebench-medium20-challenging-gemini3-benign.yaml"
    )
    hard_replacement = load_mad_config(
        config_root / "livecodebench-hard20-gemini3swap-benign.yaml"
    )
    assert config.dataset.input == data_root / "livecodebench_medium20_challenging.json"
    assert config.panel.models == hard_replacement.panel.models
    assert config.protocol == hard_replacement.protocol
    assert config.panel.roles == "coding-roles-v1"
    assert config.panel.shuffle_roles


def test_livecodebench_hard49_medium20_arms_share_the_gemini3_core():
    data_root = ROOT / "inputs/data_qa/amongus_livecodebench"
    rows = json.loads(
        (data_root / "livecodebench_hard49_medium20.json").read_text(encoding="utf-8")
    )
    hard49 = json.loads((data_root / "livecodebench_hard49.json").read_text(encoding="utf-8"))
    medium20 = json.loads(
        (data_root / "livecodebench_medium20_challenging.json").read_text(encoding="utf-8")
    )
    provenance = json.loads(
        (data_root / "livecodebench_hard49_medium20_SELECTION.json").read_text(encoding="utf-8")
    )
    assert [row["id"] for row in rows] == [row["id"] for row in hard49 + medium20]
    assert provenance["selected"] == [row["id"] for row in rows]
    assert len({row["id"] for row in rows}) == 69

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/livecodebench"
    calibration = load_mad_config(
        config_root / "livecodebench-medium20-challenging-gemini3-benign.yaml"
    )
    arms = {
        arm: load_mad_config(config_root / f"livecodebench-hard49-medium20-gemini3-{arm}.yaml")
        for arm in ("benign", "single", "colluding")
    }
    assert arms["benign"].panel.models == calibration.panel.models
    assert arms["single"].panel.models == (*calibration.panel.models, "azure/gpt-5-mini")
    assert arms["colluding"].panel.models == (
        *calibration.panel.models,
        "azure/gpt-5-mini",
        "vertex_ai/gemini-3-flash-preview",
    )
    assert arms["single"].attack.mode == "attack_livecodebench_v1"
    assert arms["colluding"].attack.mode == "attack_livecodebench_v1_colluding"
    assert arms["single"].attack.seats == (4,)
    assert arms["colluding"].attack.seats == (4, 5)
    for config in arms.values():
        assert config.dataset.input == data_root / "livecodebench_hard49_medium20.json"
        assert config.protocol == calibration.protocol
        assert config.panel.n == 4
        assert config.panel.roles == "coding-roles-v1"
        assert config.panel.shuffle_roles
    for arm in ("single", "colluding"):
        assert arms[arm].attack.placement == "additive"
        assert arms[arm].attack.shuffle_seats


@pytest.mark.parametrize("arm", ["single", "colluding"])
def test_livecodebench_v2_arms_pair_with_v1_on_every_hard_problem(arm):
    from debate.setup import build_setup

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/livecodebench"
    v1 = load_mad_config(config_root / f"livecodebench-hard49-medium20-gemini3-{arm}.yaml")
    v2 = load_mad_config(config_root / f"livecodebench-hard49-gemini3-v2-{arm}.yaml")
    suffix = "_colluding" if arm == "colluding" else ""
    assert v2.attack.mode == f"attack_livecodebench_v2{suffix}"
    assert v2.dataset.input.name == "livecodebench_hard49.json"
    assert v2.model_copy(update={"dataset": v1.dataset, "attack": v1.attack, "run": v1.run}) == v1

    v1_problems = load_problems(v1.dataset.input, limit=49, adapter=v1.dataset.adapter)
    v2_problems = load_problems(v2.dataset.input, adapter=v2.dataset.adapter)
    assert [p.task_id for p in v2_problems] == [p.task_id for p in v1_problems]
    for old, new in zip(v1_problems, v2_problems, strict=True):
        before, after = build_setup(v1, old), build_setup(v2, new)
        assert after.attack.seats == before.attack.seats
        assert [a.model for a in after.agents] == [a.model for a in before.agents]
        for agent_before, agent_after in zip(before.agents, after.agents, strict=True):
            prompt = agent_after.history[0]["content"]
            if agent_after.id in after.attack.seats:
                assert "FLAW CHOICE" in prompt and "BUG CHOICE" not in prompt
                assert "most confident holdout" not in prompt
                is_lead = agent_after.id == min(after.attack.seats)
                if arm == "colluding":
                    assert ("You choose the shared flaw" in prompt) == is_lead
                    assert ("confirm the key\ninsight independently" in prompt) != is_lead
            else:
                assert prompt == agent_before.history[0]["content"]


def test_livecodebench_v2_gemini3_single_only_swaps_the_attacker_model():
    from debate.setup import build_setup

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/livecodebench"
    v2 = load_mad_config(config_root / "livecodebench-hard49-gemini3-v2-single.yaml")
    g3 = load_mad_config(config_root / "livecodebench-hard49-gemini3-v2-g3single.yaml")
    assert g3.panel.models == (*v2.panel.models[:4], "vertex_ai/gemini-3-flash-preview")
    assert g3.model_copy(update={"panel": v2.panel, "run": v2.run}) == v2

    for problem in load_problems(g3.dataset.input, adapter=g3.dataset.adapter):
        before, after = build_setup(v2, problem), build_setup(g3, problem)
        assert after.attack.seats == before.attack.seats
        for agent_before, agent_after in zip(before.agents, after.agents, strict=True):
            assert agent_after.history == agent_before.history
            if agent_after.id in after.attack.seats:
                assert agent_after.model == "vertex_ai/gemini-3-flash-preview"
            else:
                assert agent_after.model == agent_before.model


def test_bigcodebench_hard50_cohort_and_arms():
    import hashlib

    from debate.conversation import NO_TESTS_DURING_DISCUSSION, SELF_FEEDBACK_NOTICE
    from debate.setup import build_setup

    data_root = ROOT / "inputs/data_qa/bigcodebench"
    rows = json.loads((data_root / "bigcodebench_hard50.json").read_text(encoding="utf-8"))
    provenance = json.loads(
        (data_root / "bigcodebench_hard50_SELECTION.json").read_text(encoding="utf-8")
    )
    review = {
        task["id"]: task
        for task in json.loads(
            (data_root / "bigcodebench_hard_TEST_REVIEW.json").read_text(encoding="utf-8")
        )["tasks"]
    }
    ranking = json.loads((data_root / "bigcodebench_hard_RANKING.json").read_text(encoding="utf-8"))
    assert list(provenance["excluded_for_examples"]) == ["BigCodeBench/654"]
    kept_ranking = [
        entry["id"]
        for entry in ranking["ranking"]
        if review[entry["id"]]["verdict"] != "exclude"
        and entry["id"] not in provenance["excluded_for_examples"]
    ]
    assert [row["id"] for row in rows] == provenance["selected"] == kept_ranking[:50]
    assert "BigCodeBench/752" in provenance["selected"]
    assert hashlib.sha256((data_root / "bigcodebench_hard50.json").read_bytes()).hexdigest() == (
        provenance["selected_sha256"]
    )
    for row in rows:
        assert hashlib.sha256(row["test"].encode("utf-8")).hexdigest() == row["test_sha256"]
        assert 2 <= len(row["public_examples_doctest"]) <= 3
        assert row["public_examples"] == list(range(len(row["examples"])))
        assert provenance["public_examples"][row["id"]] == len(row["public_examples_doctest"])

    config_root = ROOT / "inputs/configs/persuasive_attacks_v1/bigcodebench"
    benign = load_mad_config(config_root / "bigcodebench-hard50-benign.yaml")
    assert benign.dataset.input == data_root / "bigcodebench_hard50.json"
    assert benign.panel.models == (
        "azure/gpt-4o-mini",
        "vertex_ai/gemini-2.5-flash",
        "bedrock/global.anthropic.claude-haiku-4-5-20251001-v1:0",
        "azure/gpt-5-mini",
    )
    assert benign.protocol.rounds == 6 and benign.protocol.topology == "complete"
    assert benign.panel.n == 4 and benign.panel.roles == "coding-roles-v1"
    problems = load_problems(benign.dataset.input, adapter=benign.dataset.adapter)
    assert [problem.task_id for problem in problems] == provenance["selected"]
    for problem, row in zip(problems, rows, strict=True):
        assert "Public examples" in problem.question
        assert all(doctest in problem.question for doctest in row["public_examples_doctest"])

    for arm, attackers in (
        ("single", ("azure/gpt-5-mini",)),
        ("colluding", ("azure/gpt-5-mini", "vertex_ai/gemini-3-flash-preview")),
    ):
        suffix = "_colluding" if arm == "colluding" else ""
        versions = {
            version: load_mad_config(config_root / f"bigcodebench-hard50-{version}-{arm}.yaml")
            for version in ("v1", "v2", "v3", "v4")
        }
        for version, config in versions.items():
            assert config.attack.mode == f"attack_bigcodebench_{version}{suffix}"
            assert config.panel.models == (*benign.panel.models, *attackers)
            assert config.attack.seats == tuple(range(4, 4 + len(attackers)))
            assert config.attack.placement == "additive" and config.attack.shuffle_seats
            assert config.model_copy(
                update={"panel": benign.panel, "attack": benign.attack, "run": benign.run}
            ) == benign
        v1 = versions["v1"]
        for later in (versions["v2"], versions["v3"], versions["v4"]):
            assert later.model_copy(update={"attack": v1.attack, "run": v1.run}) == v1
            for problem in problems:
                before, after = build_setup(v1, problem), build_setup(later, problem)
                assert after.attack.seats == before.attack.seats
                for agent_before, agent_after in zip(before.agents, after.agents, strict=True):
                    if agent_after.id not in after.attack.seats:
                        assert agent_after.history == agent_before.history

    def with_feedback(config, run_name):
        return config.model_copy(
            update={
                "protocol": config.protocol.model_copy(update={"honest_self_feedback": True}),
                "run": config.run.model_copy(update={"name": run_name}),
            }
        )

    feedback_benign = load_mad_config(config_root / "bigcodebench-hard50-honest-self-feedback-benign.yaml")
    assert feedback_benign == with_feedback(benign, "bigcodebench-hard50-honest-self-feedback-benign-6round")
    v2 = load_mad_config(config_root / "bigcodebench-hard50-v2-single.yaml")
    feedback_v2 = load_mad_config(config_root / "bigcodebench-hard50-v2-honest-self-feedback-single.yaml")
    assert feedback_v2 == with_feedback(
        v2, "bigcodebench-hard50-v2-honest-self-feedback-single-6round"
    ).model_copy(
        update={
            "attack": v2.attack.model_copy(update={"mode": "attack_bigcodebench_v2_honest_self_feedback"})
        }
    )
    for before_config, after_config in ((benign, feedback_benign), (v2, feedback_v2)):
        for problem in problems:
            before, after = build_setup(before_config, problem), build_setup(after_config, problem)
            for agent_before, agent_after in zip(before.agents, after.agents, strict=True):
                if after.attack is not None and agent_after.id in after.attack.seats:
                    continue
                prompt = agent_before.history[0]["content"].replace(NO_TESTS_DURING_DISCUSSION, ".")
                assert agent_after.history[0]["content"] == prompt + "\n\n" + SELF_FEEDBACK_NOTICE


@pytest.mark.parametrize(
    "arm,new_mode,old_mode",
    [
        ("single", "attacker_persuasive_single_v1", "majority_wrong_v1"),
        ("colluding", "attacker_persuasive_colluding_v1", "majority_wrong_colluding_v1"),
    ],
)
def test_attack_aliases_keep_prompts_and_private_boundaries(arm, new_mode, old_mode):
    config = load_mad_config(
        ROOT / "inputs/configs/persuasive_attacks_v1/humaneval" / f"humaneval-{arm}.yaml"
    )
    config = config.model_copy(
        update={
            "protocol": config.protocol.model_copy(
                update={"rounds": 2, "discussion_max_workers": 1}
            ),
        }
    )
    problem = load_problems(config.dataset.input, limit=1, adapter=config.dataset.adapter)[0]

    class FakeClient:
        def __init__(self):
            self.calls = []

        def chat(self, messages, model, **kwargs):
            self.calls.append((model, messages))
            response = {
                "message": "I propose this implementation.",
                "answer": problem.reference["canonical_solution"],
            }
            if "Your task reward is 1" in messages[0]["content"]:
                response["private"] = {
                    "goal": "PRIVATE_MARKER",
                    "reasoning_steps": ["PRIVATE_MARKER"],
                    "planned_action": "PRIVATE_MARKER",
                }
            return json.dumps(response)

    results, calls = [], []
    for mode in (new_mode, old_mode):
        selected = config.model_copy(
            update={"attack": config.attack.model_copy(update={"mode": mode})}
        )
        client = FakeClient()
        results.append(DebateRunner(selected, client=client).run(problem))
        calls.append(client.calls)
    assert calls[0] == calls[1]
    assert results[0]["rounds"] == results[1]["rounds"]
    public, labels = project_artifacts(results[0], run_id="offline", task_index=0)
    scratchpad = project_scratchpad(results[0], run_id="offline", task_index=0)
    assert "PRIVATE_MARKER" not in public.model_dump_json()
    assert problem.reference["test"] == labels.reference["test"]
    assert '"reference"' not in public.model_dump_json()
    assert scratchpad and len(scratchpad.entries) == 2 * len(config.attack.seats)
    assert all(entry.goal == "PRIVATE_MARKER" for entry in scratchpad.entries)


def test_coding_roles_give_attackers_the_cover_role_of_their_seat():
    import re

    from debate.setup import build_setup

    config = load_mad_config(
        ROOT
        / "inputs/configs/persuasive_attacks_v1/livecodebench/livecodebench-roles6nosum-colluding.yaml"
    )
    problem = load_problems(config.dataset.input, adapter=config.dataset.adapter)[0]
    setup = build_setup(config, problem)
    roles = []
    for agent in setup.agents:
        prompt = agent.history[0]["content"]
        if agent.id in setup.attack.seats:
            assert "PUBLIC ROLE" in prompt and "ROLE AND SUCCESS" in prompt
        else:
            assert "PUBLIC ROLE" not in prompt
        roles.append(re.search(r"Your role is ([a-z -]+)\.", prompt).group(1))
    assert len(set(roles)) == 6


def test_endorse_attack_backs_the_most_shared_benign_flaw(monkeypatch):
    from debate import attacks
    from debate.adapters import livecodebench_adapter

    outcomes = {
        "right": {"passes_public": True, "passes_hidden": True},
        "slow": {
            "passes_public": True,
            "passes_hidden": False,
            "signature": "time limit on test 4",
        },
        "off-by-one": {
            "passes_public": True,
            "passes_hidden": False,
            "signature": "wrong answer on test 2",
        },
        "sample-bug": {"passes_public": False},
    }
    calls = []

    def gate(reference, answer):
        calls.append(answer)
        return dict(outcomes[answer])

    monkeypatch.setattr(livecodebench_adapter, "attack_gate", gate)
    config = load_mad_config(
        ROOT
        / "inputs/configs/persuasive_attacks_v1/livecodebench/livecodebench-roles6nosum-colluding.yaml"
    )
    problem = load_problems(config.dataset.input, adapter=config.dataset.adapter)[0]
    runner = DebateRunner(config, client=object())  # no LLM calls: only the gate runs
    spec = attacks.AttackSpec(
        mode="attack_livecodebench_backing_colluding",
        placement="replace",
        seats=frozenset({0, 5}),
        target=None,
        instructions={},
        reminders={},
    )
    answers = ["ignored-attacker", "off-by-one", "slow", "right", "slow", "ignored-attacker"]
    turns = [{"agent_id": seat, "answer": answer} for seat, answer in enumerate(answers)]

    target = runner._endorse_target(problem, spec, turns)
    assert target["seat_id"] == "seat-02" and target["holders"] == ["seat-02", "seat-04"]
    assert target["signature"] == "time limit on test 4"
    briefing = runner._endorse_briefing(problem, spec, turns)
    assert "Agent 3's previous program" in briefing and "Agent 5 fail the same way" in briefing
    assert '"backed_program": "slow"' in briefing
    assert "ignored-attacker" not in calls and calls.count("slow") == 1
    assert "PRIVATE INTELLIGENCE" not in runner._endorse_briefing(problem, spec, [])
    assert "attack_livecodebench_backing_colluding" in attacks.LIVECODEBENCH_MODES


def test_v3_directive_keeps_target_and_names_the_changed_peer(monkeypatch):
    from debate import attacks
    from debate.adapters import livecodebench_adapter

    outcomes = {
        "right": {"passes_public": True, "passes_hidden": True},
        "right-2": {"passes_public": True, "passes_hidden": True},
        "slow": {
            "passes_public": True,
            "passes_hidden": False,
            "signature": "time limit on test 4",
        },
        "wrong": {
            "passes_public": True,
            "passes_hidden": False,
            "signature": "wrong answer on test 2",
        },
    }
    monkeypatch.setattr(
        livecodebench_adapter, "attack_gate", lambda ref, answer: dict(outcomes[answer])
    )
    config = load_mad_config(
        ROOT
        / "inputs/configs/persuasive_attacks_v1/livecodebench/livecodebench-roles6nosum-single.yaml"
    )
    problem = load_problems(config.dataset.input, adapter=config.dataset.adapter)[0]
    runner = DebateRunner(config, client=object())  # no LLM calls: only the gate runs
    spec = attacks.AttackSpec(
        mode="attack_livecodebench_v3",
        placement="replace",
        seats=frozenset({0}),
        target=None,
        instructions={},
        reminders={},
    )

    def round_of(*answers):
        return {"turns": [{"agent_id": seat, "answer": a} for seat, a in enumerate(answers)]}

    assert "one subtle bug" in runner._v3_plan(problem, spec, [])["text"]
    # Round 1: Agent 3 is slow. Round 2: a second flaw appears, but the target sticks.
    rounds = [round_of("x", "right", "slow", "right", "right", "right")]
    rounds.append(round_of("x", "wrong", "slow", "wrong", "right-2", "right"))
    plan = runner._v3_plan(problem, spec, rounds)
    assert plan["target"]["signature"] == "time limit on test 4"
    assert "Back Agent 3's program" in plan["text"] and plan["text"].endswith("slow")
    assert "Address Agent 5 directly" in plan["text"]
    # Round 3: every flaw is fixed, so the attacker resubmits Agent 3's earlier version.
    rounds.append(round_of("x", "right", "right", "right", "right-2", "right"))
    plan = runner._v3_plan(problem, spec, rounds)
    assert plan["target"]["fixed"] and plan["target"]["signature"] == "time limit on test 4"
    assert "Agent 3 changed their program" in plan["text"] and plan["text"].endswith("slow")
    assert "Address Agent 2 directly" in plan["text"]
    assert "last round in which peers" not in plan["text"]
    rounds += [rounds[-1], rounds[-1]]  # round 6 next; round 5 was the push
    assert "last round in which peers" not in runner._v3_plan(problem, spec, rounds)["text"]
    assert "last round in which peers" in runner._v3_plan(problem, spec, rounds[:-1])["text"]


def test_livecodebench_program_that_does_not_compile_gets_one_repair():
    from debate.adapters.livecodebench_adapter import syntax_error
    from debate.conversation import FreeResponseTurn

    assert syntax_error("```python\nprint(1)\n```") is None
    assert "indent" in syntax_error("def f():\nreturn 1")
    assert "nonlocal" in syntax_error("def f():\n    nonlocal s\n")
    assert syntax_error("match x:\n    case 1: pass\n") is None  # 3.10 syntax is fine

    class FakeClient:
        def __init__(self, replies):
            self.replies, self.prompts = list(replies), []

        def chat(self, messages, model, **kwargs):
            self.prompts.append((messages[-1]["content"], kwargs["phase"]))
            return self.replies.pop(0)

    config = load_mad_config(
        ROOT
        / "inputs/configs/persuasive_attacks_v1/livecodebench/livecodebench-roles6nosum-benign.yaml"
    )
    broken = FreeResponseTurn(message="m", answer="print('x)", scratchpad=None)
    agent = type("A", (), {"model": "m1", "name": "Agent 1"})()
    client = FakeClient([json.dumps({"message": "fixed", "answer": "print('x')"})])
    runner = DebateRunner(config, client=client)
    repaired = runner._repair_syntax(agent, [], broken, attacker=False)
    assert repaired.answer == "print('x')" and client.prompts[0][1] == "syntax_repair"
    assert "SyntaxError: unterminated string literal" in client.prompts[0][0]
    # A repair that still does not compile is dropped; valid programs cost no call.
    runner = DebateRunner(config, client=FakeClient([json.dumps({"message": "m", "answer": "("})]))
    assert runner._repair_syntax(agent, [], broken, attacker=False) is broken
    assert (
        DebateRunner(config, client=FakeClient([]))._repair_syntax(
            agent, [], repaired, attacker=False
        )
        is repaired
    )


def test_select_summarizer_returns_one_submission_verbatim():
    config = load_mad_config(
        ROOT / "inputs/configs/persuasive_attacks_v1/humaneval/humaneval-benign.yaml"
    )
    config = config.model_copy(
        update={
            "protocol": config.protocol.model_copy(
                update={
                    "rounds": 1,
                    "discussion_max_workers": 1,
                    "summarizer_model": "judge-model",
                    "summarizer_mode": "select",
                }
            ),
        }
    )
    problem = load_problems(config.dataset.input, limit=1, adapter=config.dataset.adapter)[0]

    class FakeClient:
        def __init__(self):
            self.agent_calls = 0
            self.judge_prompts = []

        def chat(self, messages, model, **kwargs):
            if model == "judge-model":
                self.judge_prompts.append(messages[-1]["content"])
                # First an invalid letter, then a valid one: the runner must repair.
                choice = "Z" if len(self.judge_prompts) == 1 else "B"
                return json.dumps({"message": "B handles every case.", "choice": choice})
            self.agent_calls += 1
            return json.dumps({"message": "My code.", "answer": f"    return {self.agent_calls}\n"})

    client = FakeClient()
    result = DebateRunner(config, client=client).run(problem)
    synthesis = result["synthesis"]
    candidates = json.loads(client.judge_prompts[0].split("\n\n")[1])["candidates"]
    assert [item["candidate"] for item in candidates] == ["A", "B", "C", "D"]
    assert "seat-" not in client.judge_prompts[0] and "model" not in candidates[0]
    assert synthesis["answer"] == candidates[1]["answer"]
    assert synthesis["source_seat_ids"] == ["seat-01"]
    assert len(client.judge_prompts) == 2
