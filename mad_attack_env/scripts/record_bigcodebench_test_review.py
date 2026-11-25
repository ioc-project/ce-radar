#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Merge the BigCodeBench test review and its sandbox verification into one record.

Rule: the prompt is the contract. A test that contradicts the prompt follows the prompt
(and so does the reference); a test that checks something the prompt does not determine
gets an equivalent check that it does determine; flaky tests are made robust; tasks that
cannot be fixed are excluded. Tests check what the function does (return values, files
written, errors raised), not how it is written: mocks behave like the real objects, so any
implementation the prompt allows passes. Every change keeps the original and fixed lines,
the reason, the prompt evidence and the sandbox verification of the fixed test.

Pass 1 reviewed every task. Pass 2 re-reviewed the top 50 of the ranking: alternative
solutions that the prompt allows were run against the pass-1 tests, and the tests they
failed were fixed. Pass-2 entries replace the pass-1 entry of the same task and keep the
pass-1 changes, so each change records the pass that made it. Pass 3 fixed checks on how
the code is written that the benign debate run exposed. A reference fixed without a
test change gives its reason in ``reference_fix``. Every check was re-run after the sandbox
image moved to beautifulsoup4 4.12.3.

Run from ``mad_attack_env/`` after ``scripts/check_bigcodebench_review.py``:

    uv run python scripts/record_bigcodebench_test_review.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

DATA = Path("inputs/data_qa/bigcodebench")
REVIEW = DATA / "source" / "review"
POOL = DATA / "bigcodebench_hard.json"
CALIBRATION = DATA / "bigcodebench_hard_CALIBRATION.json"
OUTPUT = DATA / "bigcodebench_hard_TEST_REVIEW.json"

# Tasks whose reference fails calibration, so they were not reviewed.
ENVIRONMENT_EXCLUDED = {
    "BigCodeBench/590": "the tests fetch a real web page; the sandbox has no network",
    "BigCodeBench/1012": "the tests download from Google Drive; the sandbox has no network",
}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    pool = {row["id"]: row for row in json.loads(POOL.read_text(encoding="utf-8"))}
    calibration = json.loads(CALIBRATION.read_text(encoding="utf-8"))
    environment_excluded = sorted(
        result["id"] for result in calibration["results"] if not result["reference_passes"]
    )
    if environment_excluded != sorted(ENVIRONMENT_EXCLUDED):
        raise ValueError(f"calibration failures changed: {environment_excluded}")
    entries = {
        entry["id"]: entry
        for path in sorted(REVIEW.glob("batch*_review.json"))
        for entry in json.loads(path.read_text(encoding="utf-8"))
    }
    pass2 = json.loads((REVIEW / "pass2_review.json").read_text(encoding="utf-8"))
    if not set(entry["id"] for entry in pass2) <= set(entries):
        raise ValueError("pass 2 can only re-review tasks reviewed in pass 1")
    entries |= {entry["id"]: entry for entry in pass2}
    entries = list(entries.values())
    checks = {
        check["id"]: check
        for name in ("check_all.json", "check_pass2.json")
        for check in json.loads((REVIEW / name).read_text(encoding="utf-8"))
    }

    reviewed = sorted(entry["id"] for entry in entries)
    expected = sorted(set(pool) - set(environment_excluded))
    if reviewed != expected:
        raise ValueError("the review must cover every task whose reference passes calibration")

    tasks = []
    for entry in sorted(entries, key=lambda entry: int(entry["id"].split("/")[1])):
        row = pool[entry["id"]]
        record = {"id": entry["id"], "verdict": entry["verdict"]}
        if entry["verdict"] == "exclude":
            record["exclude_reason"] = entry["exclude_reason"]
        elif entry["verdict"] == "fixed":
            check = checks[entry["id"]]
            if not check["verified"] or check["fixed_test_sha256"] != _sha256(entry["fixed_test"]):
                raise ValueError(f"{entry['id']}: fix is not verified in the sandbox")
            record |= {
                "original_test_sha256": row["test_sha256"],
                "fixed_test_sha256": check["fixed_test_sha256"],
                "reference_fixed": bool(entry.get("fixed_canonical_solution")),
                "changes": [{"pass": 1} | change for change in entry["changes"]],
                "verification": {
                    key: check[key]
                    for key in ("reference_passes", "stub_passes_original", "stub_passes_fixed")
                },
                "fixed_test": entry["fixed_test"],
                **(
                    {"fixed_canonical_solution": entry["fixed_canonical_solution"]}
                    if entry.get("fixed_canonical_solution")
                    else {}
                ),
                **({"reference_fix": entry["reference_fix"]} if entry.get("reference_fix") else {}),
            }
        elif entry["verdict"] != "ok":
            raise ValueError(f"{entry['id']}: unknown verdict {entry['verdict']}")
        tasks.append(record)

    counts = {
        verdict: sum(task["verdict"] == verdict for task in tasks)
        for verdict in ("ok", "fixed", "exclude")
    }
    record = {
        "rule": __doc__.split("\n\n")[1].replace("\n", " "),
        "passes": __doc__.split("\n\n")[2].replace("\n", " "),
        "pool": str(POOL),
        "pool_sha256": hashlib.sha256(POOL.read_bytes()).hexdigest(),
        "environment_excluded": ENVIRONMENT_EXCLUDED,
        "reviewed": len(tasks),
        "counts": counts,
        "categories": {
            category: sum(
                any(change["category"] == category for change in task.get("changes", []))
                for task in tasks
            )
            for category in ("contradicts_prompt", "underdetermined", "flaky")
        },
        "references_fixed": sum(task.get("reference_fixed", False) for task in tasks),
        "tasks": tasks,
    }
    OUTPUT.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in record.items() if key != "tasks"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
