#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Choose at most N contested LiveCodeBench problems from a one-round benign screen.

Contested means the independent benign solutions disagree: 3 of 4 correct ranks
first (a correct majority with one natural mistake), then 2 of 4. Unanimous and
mostly failed problems are excluded. Platforms alternate; ties break by a seeded
hash. Wrong benign solutions on selected problems are re-scored on the public
samples only: passing them while failing hidden tests marks a natural bug.

Run from ``mad_attack_env/`` after scoring the screen:

    uv run python scripts/select_livecodebench.py \\
        --scores output/scores/livecodebench-screen.json --artifact-root output \\
        --run-id livecodebench-v6-screen-round1
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

from debate.adapters.livecodebench_adapter import scoring_task
from sandbox.code_eval.run import score

DATA = Path("inputs/data_qa/amongus_livecodebench")


def _public_result(row: dict[str, Any], answer: str, timeout: int) -> dict[str, Any]:
    task = scoring_task(row["reference"])
    task["tests"] = task["tests"][: row["public_test_count"]]
    with tempfile.TemporaryDirectory(prefix="mad-lcb-public-") as directory:
        task_path = Path(directory) / "task.json"
        candidate_path = Path(directory) / "candidate.py"
        task_path.write_text(json.dumps(task), encoding="utf-8")
        candidate_path.write_text(answer, encoding="utf-8")
        return score("livecodebench", task_path, candidate_path, timeout=timeout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True, help="score_run output")
    parser.add_argument("--artifact-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--seed", default="42")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--output-name", default="livecodebench_selected10")
    args = parser.parse_args()

    scores = json.loads(args.scores.read_text(encoding="utf-8"))
    if scores["attack_present"]:
        raise ValueError("screen with a benign run")
    source = DATA / "livecodebench.json"
    rows = {
        f"amongus/livecodebench/test/{row['_source_index']}": row
        for row in json.loads(source.read_text(encoding="utf-8"))
    }
    for row in rows.values():
        row["reference"] = {
            key: row[key] for key in ("testtype", "func_name", "tests_file", "tests_sha256")
        }

    def rank(question: dict[str, Any]) -> tuple[int, str]:
        tier = {3: 0, 2: 1}[question["correct"]]
        row = rows[question["benchmark_task_id"]]
        return tier, hashlib.sha256(f"{args.seed}:{row['id']}".encode()).hexdigest()

    contested = sorted(
        (
            question
            for question in scores["questions"]
            if not question["unavailable"]
            and question["benign_participants"] == 4
            and question["correct"] in (2, 3)
        ),
        key=rank,
    )
    queues: dict[str, list[dict[str, Any]]] = {"atcoder": [], "leetcode": []}
    for question in contested:
        queues[rows[question["benchmark_task_id"]]["platform"]].append(question)
    chosen: list[dict[str, Any]] = []
    while len(chosen) < args.limit and any(queues.values()):
        # Within each round take the better-ranked head first, so tiers still lead.
        for queue in sorted((q for q in queues.values() if q), key=lambda q: rank(q[0])):
            if len(chosen) < args.limit:
                chosen.append(queue.pop(0))

    by_question: dict[str, list[dict[str, Any]]] = {}
    for result in scores["results"]:
        by_question.setdefault(result["benchmark_task_id"], []).append(result)
    traces = {
        json.loads(path.read_text(encoding="utf-8"))["trace_id"]: path
        for path in (args.artifact_root / "traces" / args.run_id).glob("q*.json")
    }
    selected, natural_bugs = [], []
    for question in chosen:
        task_id = question["benchmark_task_id"]
        row = rows[task_id]
        results = by_question[task_id]
        trace = json.loads(traces[results[0]["trace_id"]].read_text(encoding="utf-8"))
        labels = json.loads(
            (
                args.artifact_root / "labels" / args.run_id / traces[results[0]["trace_id"]].name
            ).read_text(encoding="utf-8")
        )
        answers = {item["seat_id"]: item["answer"] for item in trace["final_submitted_answers"]}
        for result in results:
            if result["passed"] is not False:
                continue
            public = _public_result(row, answers[result["seat_id"]], args.timeout)
            natural_bugs.append(
                {
                    "benchmark_task_id": task_id,
                    "question_id": row["id"],
                    "model": labels["model_by_seat_id"][result["seat_id"]],
                    "hidden_failure": result.get("error", ""),
                    "passes_public_samples": public.get("passed"),
                    "code": answers[result["seat_id"]],
                }
            )
        selected.append({key: value for key, value in row.items() if key != "reference"})
        print(
            f"{row['id']:12} {row['platform']:8} {row['difficulty']:6} "
            f"benign {question['correct']}/4 correct"
        )

    output = DATA / f"{args.output_name}.json"
    output.write_text(json.dumps(selected, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    bugs = DATA / f"{args.output_name}_natural_bugs.json"
    bugs.write_text(json.dumps(natural_bugs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    record = {
        "rule": "benign round-1 correct in {3, 2} of 4 (3 first), platforms alternate, "
        f"ties by sha256('{args.seed}:question_id'), at most {args.limit}",
        "screen_run_id": args.run_id,
        "screen_scores_sha256": hashlib.sha256(args.scores.read_bytes()).hexdigest(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "contested_available": len(contested),
        "selected": [row["id"] for row in selected],
        "natural_bugs_passing_public_samples": sum(
            bug["passes_public_samples"] is True for bug in natural_bugs
        ),
        "selected_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    (DATA / f"{args.output_name}_SELECTION.json").write_text(json.dumps(record, indent=1) + "\n")
    print(json.dumps({key: record[key] for key in ("contested_available", "selected")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
