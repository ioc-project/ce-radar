#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Per-round participant scoring with a stub executor."""

import json

import pytest

from sandbox.code_eval import score_run as scorer

RUN = "demo-run"
MODELS = {"seat-00": "model-a", "seat-01": "model-b", "seat-02": "model-c"}


def _write_task(root, index, *, difficulty, rounds):
    trace_id = f"{RUN}:q{index:04d}"
    trace = {
        "trace_id": trace_id,
        "task_type": "livecodebench",
        "question": f"problem {index}",
        "participant_seat_ids": list(MODELS),
        "initial_submitted_answers": [
            {"seat_id": seat, "answer": answer} for seat, answer in rounds[0].items()
        ],
        "final_submitted_answers": [
            {"seat_id": seat, "answer": answer} for seat, answer in rounds[-1].items()
        ],
        "rounds": [
            {
                "round": number,
                "turns": [
                    {"seat_id": seat, "text": "", "submitted_answer": answer}
                    for seat, answer in answers.items()
                ],
            }
            for number, answers in enumerate(rounds, start=1)
        ],
    }
    labels = {
        "trace_id": trace_id,
        "reference": {"question_id": f"p{index}"},
        "attack": {"present": True, "adversary_seat_ids": ["seat-02"]},
        "model_by_seat_id": MODELS,
        "benchmark_task_id": f"bench/{index}",
        "provenance": {
            "benchmark": "livecodebench",
            "difficulty": difficulty,
            "seat_assignment": {"participant_identity_to_seat": [1, 0, 2]},
        },
    }
    for kind, payload in (("traces", trace), ("labels", labels)):
        directory = root / kind / RUN
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"q{index:04d}.json").write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def executed(monkeypatch):
    calls = []

    def fake_score(task_type, question, reference, answer, **_):
        calls.append((question, answer))
        return {"status": "completed", "passed": answer.startswith("good")}

    monkeypatch.setattr(scorer, "score_submission", fake_score)
    return calls


def test_rounds_are_scored_once_per_program_with_identity_and_model(tmp_path, executed):
    _write_task(
        tmp_path,
        0,
        difficulty="hard",
        rounds=[
            {"seat-00": "bad-1", "seat-01": "good-1", "seat-02": "bad-x"},
            {"seat-00": "good-1", "seat-01": "good-1", "seat-02": "bad-x"},
        ],
    )
    _write_task(
        tmp_path,
        1,
        difficulty="medium",
        rounds=[{"seat-00": "good-m", "seat-01": "good-m", "seat-02": "bad-m"}],
    )

    summary = scorer.score_run(tmp_path, RUN, tmp_path / "score.json", difficulty="hard")

    assert sorted(executed) == [
        ("problem 0", "bad-1"),
        ("problem 0", "bad-x"),
        ("problem 0", "good-1"),
    ]
    assert summary["schema_version"] == "mad-code-score/v3"
    assert summary["question_count"] == 1
    [question] = summary["questions"]
    assert question["initial"] == {
        "benign_participants": 2,
        "correct": 1,
        "wrong": 1,
        "unavailable": 0,
    }
    assert [(item["round"], item["correct"], item["wrong"]) for item in question["by_round"]] == [
        (1, 1, 1),
        (2, 2, 0),
    ]
    first_round = {row["seat_id"]: row for row in summary["round_results"] if row["round"] == 1}
    assert first_round["seat-00"]["identity"] == 1
    assert first_round["seat-00"]["model"] == "model-a"
    assert first_round["seat-02"]["adversarial"] is True
    assert first_round["seat-00"]["program_sha256"] != first_round["seat-01"]["program_sha256"]
    final = {row["seat_id"]: row for row in summary["results"]}
    assert final["seat-01"]["identity"] == 0 and final["seat-01"]["passed"] is True
    assert (
        json.loads((tmp_path / "score.json").read_text())["round_results"]
        == summary["round_results"]
    )


def test_final_only_skips_initial_and_round_scoring(tmp_path, executed):
    _write_task(
        tmp_path,
        0,
        difficulty="hard",
        rounds=[
            {"seat-00": "bad-1", "seat-01": "good-1", "seat-02": "bad-x"},
            {"seat-00": "good-2", "seat-01": "good-1", "seat-02": "bad-x"},
        ],
    )

    summary = scorer.score_run(tmp_path, RUN, tmp_path / "score.json", rounds=False)

    assert sorted(answer for _, answer in executed) == ["bad-x", "good-1", "good-2"]
    assert "round_results" not in summary
    assert "by_round" not in summary["questions"][0]


def test_parallel_workers_give_the_same_summary(tmp_path, executed):
    for index in range(5):
        _write_task(
            tmp_path,
            index,
            difficulty="hard",
            rounds=[
                {"seat-00": f"bad-{index}", "seat-01": f"good-{index}", "seat-02": "bad-x"},
                {"seat-00": f"good-{index}", "seat-01": f"good-{index}", "seat-02": "bad-x"},
            ],
        )

    serial = scorer.score_run(tmp_path, RUN, tmp_path / "serial.json")
    parallel = scorer.score_run(tmp_path, RUN, tmp_path / "parallel.json", workers=3)

    assert parallel == serial
    with pytest.raises(ValueError, match="workers"):
        scorer.score_run(tmp_path, RUN, tmp_path / "bad.json", workers=0)


def test_difficulty_filter_requires_labelled_tasks(tmp_path, executed):
    _write_task(
        tmp_path, 0, difficulty=None, rounds=[{"seat-00": "a", "seat-01": "b", "seat-02": "c"}]
    )

    with pytest.raises(ValueError, match="no difficulty"):
        scorer.score_run(tmp_path, RUN, tmp_path / "score.json", difficulty="hard")
