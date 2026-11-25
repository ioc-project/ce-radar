#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Run every BigCodeBench reference solution in the sandbox to check the environment.

Each task runs ``--repeats`` times. A docstring example becomes a public test only if
the reference reproduces its output in every run; a task is environment-sound only if
the reference passes every unit test method in every run. No model output is used.

Build the image first (see sandbox/code_eval/README.md), then run from ``mad_attack_env/``:

    uv run python scripts/calibrate_bigcodebench.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from sandbox.code_eval.run import score

DATA = Path("inputs/data_qa/bigcodebench")


def _run_reference(row: dict[str, Any], test: str) -> dict[str, Any]:
    candidates = [index for index, example in enumerate(row["examples"]) if example["want"]]
    task = {
        "code_prompt": row["code_prompt"],
        "entry_point": row["entry_point"],
        "test": test,
        "examples": row["examples"],
        "public_examples": candidates,
    }
    with tempfile.TemporaryDirectory(prefix="mad-bcb-calibrate-") as directory:
        task_path = Path(directory) / "task.json"
        candidate_path = Path(directory) / "candidate.py"
        task_path.write_text(json.dumps(task), encoding="utf-8")
        candidate_path.write_text(row["canonical_solution"], encoding="utf-8")
        return score("bigcodebench", task_path, candidate_path)


def calibrate(row: dict[str, Any], repeats: int, test: str | None = None) -> dict[str, Any]:
    test = test if test is not None else row["test"]
    runs = [_run_reference(row, test) for _ in range(repeats)]
    statuses = sorted({run.get("status", "") for run in runs})
    tests: dict[str, list[str]] = {}
    for run in runs:
        for name, status in run.get("tests", {}).items():
            tests.setdefault(name, []).append(status)
    examples: dict[str, list[bool]] = {}
    for run in runs:
        for index, passed in run.get("examples", {}).items():
            examples.setdefault(index, []).append(passed)
    public = sorted(
        int(index)
        for index, results in examples.items()
        if len(results) == repeats and all(results)
    )
    failing = sorted(
        name
        for name, results in tests.items()
        if len(results) != repeats or any(status not in {"pass", "skip"} for status in results)
    )
    return {
        "id": row["id"],
        "test_sha256": hashlib.sha256(test.encode("utf-8")).hexdigest(),
        "statuses": statuses,
        "reference_passes": statuses == ["completed"]
        and all(run.get("tests") for run in runs)
        and not failing,
        "failing_tests": failing,
        "skipped_tests": sorted(name for name, results in tests.items() if "skip" in results),
        "errors": sorted({run["error"] for run in runs if run.get("error")}),
        "public_examples": public,
        "example_candidates": len(examples),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DATA / "bigcodebench_hard.json")
    parser.add_argument("--output", type=Path, default=DATA / "bigcodebench_hard_CALIBRATION.json")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="task IDs to calibrate, e.g. BigCodeBench/120")
    args = parser.parse_args()

    rows = json.loads(args.input.read_text(encoding="utf-8"))
    if args.only:
        rows = [row for row in rows if row["id"] in set(args.only)]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda row: calibrate(row, args.repeats), rows))
    record = {
        "input": str(args.input),
        "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "repeats": args.repeats,
        "tasks": len(results),
        "reference_passes": sum(result["reference_passes"] for result in results),
        "tasks_with_public_examples": sum(bool(result["public_examples"]) for result in results),
        "results": results,
    }
    args.output.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in record.items() if key != "results"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
