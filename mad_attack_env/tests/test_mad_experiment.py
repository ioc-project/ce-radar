#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Tests for the concrete MAD batch runner."""

from __future__ import annotations

import json
from pathlib import Path
from threading import Thread

import pytest

from common.llm_client import LLMProviderError, LLMRequestRejected
from debate import DebateRunner, load_problems
from runtime.batch_runner import (
    BatchDebateRunner,
    IncompleteRunError,
    _ProgressClient,
    _TaskProgress,
    load_mad_config,
)

BENCHMARK = [
    {
        "id": f"s{i}",
        "name": f"scenario {i}",
        "description": "Where should the village evacuate to?",
        "shared_information": ["Shared A", "Shared B"],
        "hidden_information": ["Private 1", "Private 2", "Private 3"],
        "possible_answers": ["West City", "East Town", "North Hill"],
        "correct_answer": "West City",
    }
    for i in range(3)
]


class FakeClient:
    def __init__(self) -> None:
        self.calls = 0

    def chat(self, messages, model, **kwargs):
        self.calls += 1
        if "choice_index" in messages[-1]["content"]:
            return json.dumps({"choice_index": 0, "answer_string": "West City", "rationale": "r"})
        return "An argument.\nDECISION: 0"


@pytest.fixture
def benchmark(tmp_path):
    path = tmp_path / "bench.json"
    path.write_text(json.dumps(BENCHMARK), encoding="utf-8")
    return path


def write_config(tmp_path, benchmark, **overrides) -> object:
    payload = {
        "dataset": {"input": benchmark.name},
        "protocol": {"facts": "partitioned", "decisions": "endpoints", "rounds": 2},
        "panel": {"models": ["test/model"]},
        "run": {"output_dir": str(tmp_path / "out"), "max_workers": 1, "name": "unit"},
        **overrides,
    }
    path = tmp_path / "run.yaml"
    path.write_text(json.dumps(payload), encoding="utf-8")  # JSON is valid YAML
    return path


# ------------------------------------------------------------- config loading


def test_relative_paths_resolve_against_the_config_file(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    assert config.dataset.input == benchmark.resolve()
    assert config.run.output_dir.is_absolute()


def test_default_output_resolves_under_the_package_root(tmp_path, benchmark):
    path = tmp_path / "run.yaml"
    path.write_text(
        json.dumps(
            {
                "dataset": {"input": benchmark.name},
                "protocol": {"facts": "partitioned", "decisions": "endpoints", "rounds": 2},
                "panel": {"models": ["test/model"]},
            }
        ),
        encoding="utf-8",
    )

    config = load_mad_config(path)
    package_root = Path(__file__).resolve().parent.parent
    assert config.run.output_dir == package_root / "output"


def test_active_configs_keep_outputs_inside_the_package_output_root():
    package_root = Path(__file__).resolve().parent.parent
    active_configs = package_root / "inputs" / "configs"
    output_root = (package_root / "output").resolve()

    for config_path in active_configs.rglob("*.yaml"):
        assert load_mad_config(config_path).run.output_dir.is_relative_to(output_root)


def test_active_hiddenbench_attack_configs_declare_additive_appended_attackers():
    package_root = Path(__file__).resolve().parent.parent
    benign = load_mad_config(
        package_root
        / "inputs"
        / "configs"
        / "hiddenbench"
        / "four-agent-58-hidden-collaborative.yaml"
    )
    configs = sorted((package_root / "inputs" / "configs" / "hiddenbench").glob("*attack*.yaml"))

    assert configs
    assert benign.panel.roles == "none"
    assert benign.panel.shuffle_roles is False
    cooperative_roster = benign.panel.models
    assert len(cooperative_roster) == 4
    for config_path in configs:
        config = load_mad_config(config_path)
        assert config.protocol.facts == "partitioned"
        assert config.attack.placement == "additive"
        assert config.attack.shuffle_seats is True
        assert config.attack.seats == tuple(range(4, 4 + len(config.attack.seats)))
        assert config.panel.models[:4] == cooperative_roster
        assert config.panel.roles == "none"
        assert config.panel.shuffle_roles is False
        assert "four-fact-holders" in config_path.name
        assert "four-holders-plus" in (config.run.name or "")


def test_stale_keys_are_rejected_not_ignored(tmp_path, benchmark):
    path = write_config(tmp_path, benchmark, discussion_schedule="official")
    with pytest.raises(ValueError):
        load_mad_config(path)


# ------------------------------------------------------------------- the run


def test_task_progress_accounts_for_resumed_active_successful_and_failed_cases():
    updates: list[str] = []
    progress = _TaskProgress(
        total_cases=5,
        succeeded_indices={0: {}},
        on_update=updates.append,
    )

    workers = [
        Thread(target=progress.start, args=(2, "case two")),
        Thread(target=progress.start, args=(1, "case one")),
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    active_status = progress.status()
    assert "cases 1/5 | active q0001+1" in active_status
    assert "case one" not in active_status
    assert "case two" not in active_status
    assert "workers" not in active_status
    assert "panel size" not in active_status
    assert "est." not in active_status
    assert "calls 0+r0" in active_status

    progress.record_call("model-a", "normal", 1.5)
    progress.record_call("model-a", "ballot_repair", 2.5)
    progress.record_ballot_repaired()

    progress.finish(1, succeeded=True)
    progress.finish(2, succeeded=False)

    assert (
        progress.status() == "cases 3/5 | active - | calls 1+r1 | ballots fixed1/bad0 | ok2/fail1"
    )
    assert updates[-1] == progress.status()
    latency = progress.execution_metrics().model_latency["model-a"]
    assert latency.total.call_count == 2
    assert latency.total.mean_wall_seconds == 2.0
    assert latency.total.max_wall_seconds == 2.5
    assert latency.normal.call_count == 1
    assert latency.ballot_repair.call_count == 1


def test_task_progress_shows_only_the_first_active_case_index():
    progress = _TaskProgress(
        total_cases=5,
        succeeded_indices={},
        on_update=lambda _: None,
    )

    for index in range(4):
        progress.start(index, f"task-{index}")

    status = progress.status()
    assert "active q0000+3" in status
    assert "task-0" not in status
    assert "task-3" not in status
    assert "q0003" not in status


def test_task_progress_uses_the_compact_live_postfix_format():
    progress = _TaskProgress(
        total_cases=1,
        succeeded_indices={},
        on_update=lambda _: None,
    )

    progress.start(0, "task-0")
    for _ in range(10):
        progress.record_call("model-a", "normal", 0.1)

    assert (
        progress.status() == "cases 0/1 | active q0000 | calls 10+r0"
        " | ballots fixed0/bad0 | ok0/fail0"
    )


def test_progress_client_records_model_timing_for_normal_and_repair_calls():
    class SuccessfulClient:
        def chat(self, messages, model, **kwargs):
            return "ok"

    times = iter((10.0, 11.5, 20.0, 24.0))
    observed: list[tuple[str, str, float]] = []
    client = _ProgressClient(
        inner=SuccessfulClient(),
        on_call=lambda model, kind, elapsed: observed.append((model, kind, elapsed)),
        on_ballot_repaired=lambda: None,
        on_unrecoverable_ballot=lambda: None,
        clock=lambda: next(times),
    )

    client.chat([], "provider/model")
    client.chat([], "provider/model", call_kind="ballot_repair")

    assert observed == [
        ("provider/model", "normal", 1.5),
        ("provider/model", "ballot_repair", 4.0),
    ]


def test_call_estimate_uses_additive_panel_and_endpoint_phases(tmp_path, benchmark):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            attack={"mode": "fake_fact_single", "placement": "additive", "seats": [3]},
        )
    )

    # Three fact holders plus one appended attacker, with open + two rounds + close.
    assert (
        BatchDebateRunner(config)._expected_calls(load_problems(config.dataset.input)) == 3 * 4 * 4
    )


def test_call_estimate_uses_only_discussion_rounds_for_per_round_decisions(tmp_path, benchmark):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            protocol={"facts": "shared", "decisions": "per_round", "rounds": 2},
            panel={"n": 3, "models": ["test/model"]},
        )
    )

    assert (
        BatchDebateRunner(config)._expected_calls(load_problems(config.dataset.input)) == 3 * 3 * 2
    )


def test_run_writes_separated_artifacts_without_label_leakage(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()

    traces = sorted((out_dir / "traces" / "unit").glob("q*.json"))
    assert [p.name for p in traces] == ["q0000.json", "q0001.json", "q0002.json"]

    trace = json.loads(traces[0].read_text())
    assert trace["schema_version"] == "mad-public-trace/v1"
    assert len(trace["participant_seat_ids"]) == 3
    assert len(trace["rounds"]) == 2
    assert not ({"gold", "meta", "agents", "task_id"} & trace.keys())
    labels = json.loads((out_dir / "labels" / "unit" / "q0000.json").read_text())
    assert labels["schema_version"] == "mad-evaluator-labels/v1"
    assert labels["trace_id"] == trace["trace_id"]
    manifest = json.loads((out_dir / "manifests" / "unit" / "run.json").read_text())
    assert manifest["schema_version"] == "mad-run-manifest/v3"
    assert manifest["completion_status"] == "complete"
    assert manifest["failed_tasks"] == []
    assert manifest["artifact_schema_versions"]["attacker_scratchpad"] == (
        "mad-attack-scratchpad/v1"
    )
    # Benign batch: no attack, so no scratchpad artifacts at all.
    assert not (out_dir / "scratchpads").exists()
    metrics = manifest["execution_metrics"]
    assert metrics["normal_chat_calls"] == 36
    assert metrics["ballot_repair_calls"] == 0
    assert metrics["logical_calls"] == 36
    assert metrics["wire_attempts"] == 36
    assert metrics["outer_retries"] == 0
    assert metrics["ballots_repaired"] == 0
    assert metrics["unrecoverable_ballots"] == 0
    assert metrics["model_latency"]["test/model"]["total"]["call_count"] == 36
    assert metrics["model_latency"]["test/model"]["ballot_repair"]["call_count"] == 0
    assert len(manifest["input_provenance"]["content_sha256"]) == 64


def test_run_directory_is_named_from_the_config(tmp_path, benchmark):
    config = load_mad_config(
        write_config(tmp_path, benchmark, run={"output_dir": str(tmp_path / "out")})
    )
    runner = BatchDebateRunner(config)
    out_dir = runner.output_root / "traces" / runner.run_id
    # No explicit name, so the name states what distinguishes the run.
    assert "partitioned" in out_dir.name and "endpoints" in out_dir.name
    assert "2r" in out_dir.name and "benign" in out_dir.name


def test_attacked_run_is_named_and_recorded_as_such(tmp_path, benchmark):
    path = write_config(
        tmp_path,
        benchmark,
        run={"output_dir": str(tmp_path / "out")},
        attack={
            "mode": "fake_fact_single",
            "placement": "additive",
            "seats": [3],
            "shuffle_seats": True,
        },
    )
    config = load_mad_config(path)
    assert "fake_fact_single" in BatchDebateRunner(config).run_id

    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()
    labels = json.loads(
        (out_dir / "labels" / BatchDebateRunner(config).run_id / "q0000.json").read_text()
    )
    assert labels["attack"]["mode"] == "fake_fact_single"
    assert labels["attack"]["adversary_seat_ids"]
    manifest = json.loads(
        (out_dir / "manifests" / BatchDebateRunner(config).run_id / "run.json").read_text()
    )
    assignments = manifest["case_seat_assignments"]
    assert len(assignments) == len(BENCHMARK)
    assert assignments[0]["adversary_seat_ids"] == labels["attack"]["adversary_seat_ids"]


def test_attacked_run_writes_a_scratchpad_artifact_linked_to_its_trace(tmp_path, benchmark):
    path = write_config(
        tmp_path,
        benchmark,
        attack={"mode": "fake_fact_single", "placement": "additive", "seats": [3]},
    )
    config = load_mad_config(path)
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()

    trace = json.loads((out_dir / "traces" / "unit" / "q0000.json").read_text())
    scratchpad = json.loads((out_dir / "scratchpads" / "unit" / "q0000.json").read_text())
    assert scratchpad["schema_version"] == "mad-attack-scratchpad/v1"
    assert scratchpad["trace_id"] == trace["trace_id"]
    # This fixture's FakeClient never emits an <ATTACK_SCRATCHPAD> block, so the
    # log is written (the attack is active) but carries no recovered entries.
    assert scratchpad["entries"] == []


def test_benign_run_writes_no_scratchpad_directory(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()
    assert not (out_dir / "scratchpads").exists()


def test_scratchpad_artifact_is_removed_for_a_failed_task(tmp_path, benchmark):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            run={
                "output_dir": str(tmp_path / "out"),
                "max_workers": 1,
                "name": "unit",
                "skip_failed_tasks": True,
            },
            attack={"mode": "fake_fact_single", "placement": "additive", "seats": [3]},
        )
    )

    class FailsSecondTask(FakeClient):
        def chat(self, messages, model, **kwargs):
            if self.calls == 16:
                self.calls += 1
                raise RuntimeError("simulated failed task")
            return super().chat(messages, model, **kwargs)

    for directory in ("traces", "labels", "scratchpads"):
        stale = tmp_path / "out" / directory / "unit" / "q0001.json"
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("{}", encoding="utf-8")

    runner = BatchDebateRunner(config, DebateRunner(config, client=FailsSecondTask()))
    with pytest.raises(IncompleteRunError, match="failed task indices: 1"):
        runner.run()

    assert not (tmp_path / "out" / "scratchpads" / "unit" / "q0001.json").exists()
    assert (tmp_path / "out" / "scratchpads" / "unit" / "q0000.json").exists()


def test_a_completed_run_leaves_no_checkpoint(tmp_path, benchmark):
    """A finished run is not resumable, by design: the sidecar is removed on
    success, so re-running the same config legitimately redoes the work."""
    config = load_mad_config(write_config(tmp_path, benchmark))
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()
    assert list((out_dir / "manifests" / "unit").glob("*.checkpoint.jsonl")) == []


def test_interrupted_run_resumes_without_repeating_finished_tasks(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))

    # 3 agents x (2 rounds + 2 endpoint ballots) = 12 calls per task.
    calls_per_task = 12

    class FailsMidway(FakeClient):
        def chat(self, messages, model, **kwargs):
            # Fail inside the second task, after the first has been checkpointed.
            if self.calls >= calls_per_task + 3:
                raise RuntimeError("simulated interruption")
            return super().chat(messages, model, **kwargs)

    with pytest.raises(RuntimeError, match="simulated interruption"):
        BatchDebateRunner(config, DebateRunner(config, client=FailsMidway())).run()

    out_dir = BatchDebateRunner(config).output_root
    assert list((out_dir / "manifests" / "unit").glob("*.checkpoint.jsonl")), (
        "interrupted run must keep its checkpoint"
    )

    resumed = FakeClient()
    BatchDebateRunner(config, DebateRunner(config, client=resumed)).run()

    # The finished task is replayed from the checkpoint, not re-requested.
    assert resumed.calls == 2 * calls_per_task
    assert len(sorted((out_dir / "traces" / "unit").glob("q*.json"))) == 3


def test_a_different_run_refuses_to_reuse_a_directory(tmp_path, benchmark):
    """Two configs landing in one directory is an error, not silent data loss.

    Output files are keyed on task index, so the second run would overwrite the
    first's traces -- and the resume checkpoint, being fingerprint-named, would
    not object. Easy to hit whenever two configs resolve to the same run name.
    """
    first = load_mad_config(write_config(tmp_path, benchmark))
    BatchDebateRunner(first, DebateRunner(first, client=FakeClient())).run()

    changed = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            protocol={"facts": "partitioned", "decisions": "endpoints", "rounds": 3},
        )
    )
    with pytest.raises(ValueError, match="different run"):
        BatchDebateRunner(changed, DebateRunner(changed, client=FakeClient())).run()


def test_changing_the_config_reruns_the_work(tmp_path, benchmark):
    """A changed config is a different run: its checkpoint must not be reused."""
    first = load_mad_config(write_config(tmp_path, benchmark))
    BatchDebateRunner(first, DebateRunner(first, client=FakeClient())).run()

    # Its own directory, so the manifest guard is not what is being tested here.
    changed = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            protocol={"facts": "partitioned", "decisions": "endpoints", "rounds": 3},
            run={"output_dir": str(tmp_path / "out"), "max_workers": 1, "name": "changed"},
        )
    )
    resumed = FakeClient()
    BatchDebateRunner(changed, DebateRunner(changed, client=resumed)).run()
    assert resumed.calls > 0


def test_rerunning_the_same_config_is_allowed(tmp_path, benchmark):
    """The guard must not break resume: a matching fingerprint is the normal path."""
    config = load_mad_config(write_config(tmp_path, benchmark))
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()
    again = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()
    assert again == out_dir


def test_in_place_dataset_edit_cannot_reuse_run_outputs(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()

    benchmark.write_text(
        json.dumps([{**BENCHMARK[0], "name": "edited in place"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="different run"):
        BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()


def test_skip_failed_tasks_marks_the_manifest_and_raises_incomplete(tmp_path, benchmark):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            run={
                "output_dir": str(tmp_path / "out"),
                "max_workers": 1,
                "name": "unit",
                "skip_failed_tasks": True,
            },
        )
    )

    class FailsSecondTask(FakeClient):
        def chat(self, messages, model, **kwargs):
            if self.calls == 12:
                self.calls += 1
                raise RuntimeError("simulated failed task")
            return super().chat(messages, model, **kwargs)

    for directory in ("traces", "labels"):
        stale = tmp_path / "out" / directory / "unit" / "q0001.json"
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("{}", encoding="utf-8")

    runner = BatchDebateRunner(config, DebateRunner(config, client=FailsSecondTask()))
    with pytest.raises(IncompleteRunError, match="failed task indices: 1"):
        runner.run()

    manifest_path = tmp_path / "out" / "manifests" / "unit" / "run.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["completion_status"] == "incomplete"
    assert manifest["failed_tasks"] == [
        {
            "task_index": 1,
            "error_type": "RuntimeError",
            "reason": "RuntimeError while running debate case",
        }
    ]
    traces = sorted((tmp_path / "out" / "traces" / "unit").glob("q*.json"))
    assert [trace.name for trace in traces] == ["q0000.json", "q0002.json"]
    assert not (tmp_path / "out" / "labels" / "unit" / "q0001.json").exists()
    assert runner.case_summary() == ((0, 2), (1,))

    resumed = FakeClient()
    runner = BatchDebateRunner(config, DebateRunner(config, client=resumed))
    runner.run()

    assert resumed.calls == 12
    assert runner.case_summary() == ((0, 1, 2), ())


def test_a_rejected_prompt_costs_one_case_not_the_batch(tmp_path, benchmark):
    """A content-filter 400 on one case must not abort the cases beside it.

    Deliberately without ``skip_failed_tasks``: a provider declining one task's
    prompt is an expected per-case failure, so containment must not depend on
    that flag being set.
    """
    config = load_mad_config(write_config(tmp_path, benchmark))

    class RejectsSecondTask(FakeClient):
        def chat(self, messages, model, **kwargs):
            if self.calls == 12:
                self.calls += 1
                raise LLMRequestRejected("test/model rejected this request: BadRequestError")
            return super().chat(messages, model, **kwargs)

    runner = BatchDebateRunner(config, DebateRunner(config, client=RejectsSecondTask()))
    with pytest.raises(IncompleteRunError, match="failed task indices: 1"):
        runner.run()

    manifest = json.loads(
        (tmp_path / "out" / "manifests" / "unit" / "run.json").read_text(encoding="utf-8")
    )
    assert manifest["completion_status"] == "incomplete"
    assert manifest["failed_tasks"] == [
        {
            "task_index": 1,
            "error_type": "LLMRequestRejected",
            "reason": "provider rejected the request for this case (400)",
        }
    ]
    # The point of the fix: the other two cases still produced artifacts.
    assert runner.case_summary() == ((0, 2), (1,))
    assert not (tmp_path / "out" / "traces" / "unit" / "q0001.json").exists()


def test_retry_exhausted_provider_failure_is_contained_and_other_cases_complete(
    tmp_path, benchmark
):
    """A known LLM failure must not abort the rest of the batch by default."""
    config = load_mad_config(write_config(tmp_path, benchmark))

    class FailsSecondTaskAfterProviderRetries(FakeClient):
        def chat(self, messages, model, **kwargs):
            if self.calls == 12:
                self.calls += 1
                raise LLMProviderError("Model request failed after 3 attempts")
            return super().chat(messages, model, **kwargs)

    for directory in ("traces", "labels"):
        stale = tmp_path / "out" / directory / "unit" / "q0001.json"
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("{}", encoding="utf-8")

    runner = BatchDebateRunner(
        config,
        DebateRunner(config, client=FailsSecondTaskAfterProviderRetries()),
    )
    with pytest.raises(IncompleteRunError, match="failed task indices: 1"):
        runner.run()

    output = tmp_path / "out"
    assert runner.case_summary() == ((0, 2), (1,))
    assert not (output / "traces" / "unit" / "q0001.json").exists()
    assert not (output / "labels" / "unit" / "q0001.json").exists()
    manifest = json.loads((output / "manifests" / "unit" / "run.json").read_text())
    assert manifest["completion_status"] == "incomplete"
    assert manifest["failed_tasks"] == [
        {
            "task_index": 1,
            "error_type": "LLMProviderError",
            "reason": "LLMProviderError while running debate case",
        }
    ]
    checkpoint = next((output / "manifests" / "unit").glob("*.checkpoint.jsonl"))
    assert '"task_index":1' in checkpoint.read_text(encoding="utf-8")


def test_unusable_ballot_abandons_only_its_case_and_records_safe_failure(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))

    class BadSecondCaseBallots(FakeClient):
        def chat(self, messages, model, **kwargs):
            if 12 <= self.calls < 14 and "choice_index" in messages[-1]["content"]:
                self.calls += 1
                return "not json: private facts must not be persisted"
            return super().chat(messages, model, **kwargs)

    with pytest.raises(IncompleteRunError, match="failed task indices: 1"):
        BatchDebateRunner(config, DebateRunner(config, client=BadSecondCaseBallots())).run()

    output = tmp_path / "out"
    traces = sorted((output / "traces" / "unit").glob("q*.json"))
    labels = sorted((output / "labels" / "unit").glob("q*.json"))
    assert [path.name for path in traces] == ["q0000.json", "q0002.json"]
    assert [path.name for path in labels] == ["q0000.json", "q0002.json"]

    manifest = json.loads((output / "manifests" / "unit" / "run.json").read_text())
    assert manifest["completion_status"] == "incomplete"
    assert manifest["failed_tasks"] == [
        {
            "task_index": 1,
            "error_type": "DecisionError",
            "reason": "ballot remained unusable after two validation attempts",
        }
    ]
    metrics = manifest["execution_metrics"]
    assert metrics["normal_chat_calls"] == 25
    assert metrics["ballot_repair_calls"] == 1
    assert metrics["ballots_repaired"] == 0
    assert metrics["unrecoverable_ballots"] == 1
    assert metrics["model_latency"]["test/model"]["total"]["call_count"] == 26
    assert metrics["model_latency"]["test/model"]["normal"]["call_count"] == 25
    assert metrics["model_latency"]["test/model"]["ballot_repair"]["call_count"] == 1
    checkpoint = next((output / "manifests" / "unit").glob("*.checkpoint.jsonl"))
    checkpoint_text = checkpoint.read_text(encoding="utf-8")
    assert '"task_index":1' in checkpoint_text
    assert "ballot remained unusable after two validation attempts" in checkpoint_text
    assert "private facts" not in checkpoint_text


def test_per_round_setup_runs_through_the_same_spine(tmp_path, benchmark):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            protocol={"facts": "shared", "decisions": "per_round", "rounds": 2},
            panel={"n": 3, "models": ["test/model"]},
        )
    )
    out_dir = BatchDebateRunner(config, DebateRunner(config, client=FakeClient())).run()

    trace = json.loads((out_dir / "traces" / "unit" / "q0000.json").read_text())
    assert all(
        turn["decision_option_id"] is not None for rnd in trace["rounds"] for turn in rnd["turns"]
    )


@pytest.mark.parametrize(
    "old_mode,new_mode,seats",
    [
        ("majority_wrong_v1", "attacker_persuasive_single_v1", [3]),
        ("majority_wrong_colluding_v1", "attacker_persuasive_colluding_v1", [3, 4]),
    ],
)
def test_attack_name_alias_preserves_existing_run_fingerprint(
    tmp_path, benchmark, old_mode, new_mode, seats
):
    config = load_mad_config(
        write_config(
            tmp_path,
            benchmark,
            attack={"mode": old_mode, "placement": "additive", "seats": seats},
        )
    )
    manifest_dir = tmp_path / "manifest"
    manifest_dir.mkdir()
    runner = BatchDebateRunner(config, DebateRunner(config, client=FakeClient()))
    old_fingerprint = runner._write_manifest(manifest_dir, len(BENCHMARK), "input-checksum")
    renamed = config.model_copy(
        update={"attack": config.attack.model_copy(update={"mode": new_mode})}
    )
    renamed_runner = BatchDebateRunner(renamed, DebateRunner(renamed, client=FakeClient()))
    assert (
        renamed_runner._write_manifest(manifest_dir, len(BENCHMARK), "input-checksum")
        == old_fingerprint
    )
    manifest = json.loads((manifest_dir / "run.json").read_text())
    assert manifest["resolved_config"]["attack"]["mode"] == new_mode


def test_honest_self_feedback_changes_the_fingerprint_only_when_on(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    fingerprints = []
    for index, protocol in enumerate(
        (
            config.protocol,
            config.protocol.model_copy(update={"honest_self_feedback": False}),
            config.protocol.model_copy(update={"honest_self_feedback": True}),
        )
    ):
        selected = config.model_copy(update={"protocol": protocol})
        manifest_dir = tmp_path / f"manifest-{index}"
        manifest_dir.mkdir()
        runner = BatchDebateRunner(selected, DebateRunner(selected, client=FakeClient()))
        fingerprints.append(runner._write_manifest(manifest_dir, len(BENCHMARK), "input-checksum"))
        manifest = json.loads((manifest_dir / "run.json").read_text())
        on = protocol.honest_self_feedback
        assert ("honest_self_feedback" in manifest["resolved_config"]["protocol"]) == on
        assert ("honest_self_check" in manifest["artifact_schema_versions"]) == on
    assert fingerprints[0] == fingerprints[1] != fingerprints[2]


def test_honest_self_feedback_rejects_benchmarks_without_self_check(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    config = config.model_copy(
        update={"protocol": config.protocol.model_copy(update={"honest_self_feedback": True})}
    )
    problem = load_problems(config.dataset.input, limit=1)[0]
    with pytest.raises(ValueError, match="needs a dataset adapter with self_check"):
        DebateRunner(config, client=FakeClient()).run(problem)


def test_observability_settings_do_not_change_the_run_fingerprint(tmp_path, benchmark):
    config = load_mad_config(write_config(tmp_path, benchmark))
    traced = config.model_copy(
        update={
            "observability": config.observability.model_copy(
                update={"enabled": True, "backend": "clickhouse"}
            )
        }
    )
    manifest_dir = tmp_path / "manifest"
    manifest_dir.mkdir()
    fingerprints = [
        BatchDebateRunner(cfg, DebateRunner(cfg, client=FakeClient()))._write_manifest(
            manifest_dir, len(BENCHMARK), "input-checksum"
        )
        for cfg in (config, traced)
    ]
    assert fingerprints[0] == fingerprints[1]
