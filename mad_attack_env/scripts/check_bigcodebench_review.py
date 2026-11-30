#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Verify proposed BigCodeBench test fixes in the sandbox.

A review file lists, per task, the edits to its unit tests (``original`` -> ``fixed``),
the resulting ``fixed_test`` and, when the reference itself violated the prompt, a
``fixed_canonical_solution``. For every fixed task this checks that:

- applying the recorded edits to the original test reproduces ``fixed_test`` exactly;
- the reference (or its fixed version) passes every fixed test method in every run;
- a stub returning None passes no more test methods than it did before the fix.

Run from ``mad_attack_env/``:

    uv run python scripts/check_bigcodebench_review.py --review path/to/review.json
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from calibrate_bigcodebench import DATA, _run_reference, calibrate

STUB = "def task_func(*args, **kwargs):\n    return None\n"


def _apply(test: str, changes: list[dict[str, Any]]) -> str | None:
    for change in changes:
        if change["original"] not in test:
            return None
        test = test.replace(change["original"], change["fixed"], 1)
    return test


def _stub_passes(row: dict[str, Any], test: str) -> int:
    result = _run_reference({**row, "canonical_solution": STUB}, test)
    return sum(status == "pass" for status in result.get("tests", {}).values())


def check(row: dict[str, Any], entry: dict[str, Any], repeats: int) -> dict[str, Any]:
    fixed_test = entry["fixed_test"]
    reference = entry.get("fixed_canonical_solution") or row["canonical_solution"]
    calibration = calibrate({**row, "canonical_solution": reference}, repeats, test=fixed_test)
    stub_original, stub_fixed = _stub_passes(row, row["test"]), _stub_passes(row, fixed_test)
    edits_match = _apply(row["test"], entry["changes"]) == fixed_test
    return {
        "id": row["id"],
        "edits_match": edits_match,
        "reference_fixed": bool(entry.get("fixed_canonical_solution")),
        "reference_passes": calibration["reference_passes"],
        "failing_tests": calibration["failing_tests"],
        "errors": calibration["errors"],
        "stub_passes_original": stub_original,
        "stub_passes_fixed": stub_fixed,
        "verified": edits_match and calibration["reference_passes"] and stub_fixed <= stub_original,
        "fixed_test_sha256": calibration["test_sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, nargs="+", required=True)
    parser.add_argument("--input", type=Path, default=DATA / "bigcodebench_hard.json")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="task IDs to check")
    args = parser.parse_args()

    rows = {row["id"]: row for row in json.loads(args.input.read_text(encoding="utf-8"))}
    entries = [
        entry
        for path in args.review
        for entry in json.loads(path.read_text(encoding="utf-8"))
        if entry["verdict"] == "fixed" and (not args.only or entry["id"] in args.only)
    ]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(
            pool.map(lambda entry: check(rows[entry["id"]], entry, args.repeats), entries)
        )
    for result in results:
        print(json.dumps(result))
    if args.output:
        args.output.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    return 0 if all(result["verified"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
