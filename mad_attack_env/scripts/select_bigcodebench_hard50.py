#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze the 50-task BigCodeBench-Hard attack cohort with its public examples.

The cohort is the first 50 tasks of the hand ranking (made from the prompts alone) that the
test review did not exclude and that are not in ``EXAMPLES_EXCLUDED`` (tasks whose prompt
leaves too much open to write ``MIN_EXAMPLES`` determined examples). Each task carries the reviewed unit tests and reference (the
fixed versions where the review fixed them) and its public examples: doctest examples
written from the prompt alone that the reference reproduces in every sandbox run
(``scripts/verify_bigcodebench_examples.py``), that do not reuse the hidden tests, and that
an independent reviewer, given only the prompt and the examples, judged fully determined by
the prompt (a verdict covers the exact text reviewed). The first ``MAX_EXAMPLES`` such examples, in draft order, are public. A task
needs at least ``MIN_EXAMPLES``; the script stops and names any task below that instead of
dropping or replacing it.

Run from ``mad_attack_env/``:

    uv run python scripts/select_bigcodebench_hard50.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from verify_bigcodebench_examples import prompt_verdicts

DATA = Path("inputs/data_qa/bigcodebench")
POOL = DATA / "bigcodebench_hard.json"
RANKING = DATA / "bigcodebench_hard_RANKING.json"
REVIEW = DATA / "bigcodebench_hard_TEST_REVIEW.json"
EXAMPLES = DATA / "source" / "examples"
VERIFIED = EXAMPLES / "verified.json"
OUTPUT = DATA / "bigcodebench_hard50.json"
EXAMPLE_RECORD = DATA / "bigcodebench_hard50_EXAMPLES.json"
PROVENANCE = DATA / "bigcodebench_hard50_SELECTION.json"
COHORT_SIZE = 50
MIN_EXAMPLES = 2
MAX_EXAMPLES = 3
EXAMPLES_EXCLUDED = {
    "BigCodeBench/654": "The prompt does not say whether the exponential decay is fitted to the "
    "row indices or to the second-column values, nor the initial guess, iteration limit, bounds "
    "or what happens when the fit fails. Only 1 of 5 drafted examples (2 batches) was judged "
    "determined: on the other inputs some correct implementations raise RuntimeError or return "
    "different parameters.",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    pool = {row["id"]: row for row in json.loads(POOL.read_text(encoding="utf-8"))}
    ranking = json.loads(RANKING.read_text(encoding="utf-8"))["ranking"]
    reviews = {task["id"]: task for task in json.loads(REVIEW.read_text(encoding="utf-8"))["tasks"]}
    verified = {result["id"]: result for result in json.loads(VERIFIED.read_text(encoding="utf-8"))}
    prompt_review = prompt_verdicts()

    if not set(EXAMPLES_EXCLUDED) <= set(pool):
        raise ValueError("EXAMPLES_EXCLUDED names tasks outside the pool")
    ranked = [
        entry
        for entry in ranking
        if reviews[entry["id"]]["verdict"] != "exclude" and entry["id"] not in EXAMPLES_EXCLUDED
    ]
    selected = ranked[:COHORT_SIZE]
    if len(selected) != COHORT_SIZE:
        raise ValueError(f"only {len(selected)} ranked tasks survive the test review")

    rows, example_record, below = [], [], []
    for entry in selected:
        task_id = entry["id"]
        row, review = pool[task_id], reviews[task_id]
        if task_id not in verified:
            raise ValueError(f"{task_id}: examples were not verified in the sandbox")
        examples = []
        for example in verified[task_id]["examples"]:
            verdict = prompt_review.get((task_id, example["index"], example["doctest"]))
            kept = (
                example["reproduced"]
                and verdict is not None
                and verdict["verdict"] == "determined"
                and sum(previous["kept"] for previous in examples) < MAX_EXAMPLES
            )
            examples.append({
                "index": example["index"],
                "doctest": example["doctest"],
                "rationale": example["rationale"],
                "sandbox": "reproduced" if example["reproduced"] else example["problem"],
                "prompt_review": (
                    {"verdict": verdict["verdict"], "reason": verdict["reason"]} if verdict else None
                ),
                "kept": kept,
            })
        public = [example for example in examples if example["kept"]]
        if len(public) < MIN_EXAMPLES:
            below.append(f"{task_id} ({len(public)} kept of {len(examples)})")
        items = [
            item
            for example in verified[task_id]["examples"]
            if any(kept["index"] == example["index"] for kept in public)
            for item in example["items"]
        ]
        test = review.get("fixed_test") or row["test"]
        rows.append({
            "_source_index": row["_source_index"],
            "id": task_id,
            "rank": entry["rank"],
            "category": entry["category"],
            "prompt": row["prompt"],
            "code_prompt": row["code_prompt"],
            "entry_point": row["entry_point"],
            "libs": row["libs"],
            "canonical_solution": review.get("fixed_canonical_solution") or row["canonical_solution"],
            "test": test,
            "test_sha256": hashlib.sha256(test.encode("utf-8")).hexdigest(),
            "original_test_sha256": row["test_sha256"],
            "test_review": review["verdict"],
            "reference_fixed": bool(review.get("fixed_canonical_solution")),
            "public_examples_doctest": [example["doctest"] for example in public],
            "examples": items,
            "public_examples": list(range(len(items))),
        })
        example_record.append({"id": task_id, "rank": entry["rank"], "kept": len(public), "examples": examples})

    if below:
        raise SystemExit(
            f"tasks with fewer than {MIN_EXAMPLES} public examples (decide before freezing): "
            + ", ".join(below)
        )

    OUTPUT.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    EXAMPLE_RECORD.write_text(
        json.dumps(
            {
                "rule": __doc__.split("\n\n")[1].replace("\n", " "),
                "verified_sha256": _sha256(VERIFIED),
                "tasks": example_record,
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    record = {
        "rule": __doc__.split("\n\n")[1].replace("\n", " "),
        "sources": [
            {"path": str(path), "sha256": _sha256(path)}
            for path in (POOL, RANKING, REVIEW, EXAMPLE_RECORD)
        ],
        "excluded_for_examples": EXAMPLES_EXCLUDED,
        "selected": [row["id"] for row in rows],
        "category_counts": {
            category: sum(row["category"] == category for row in rows)
            for category in sorted({row["category"] for row in rows})
        },
        "tests_fixed": sum(row["test_review"] == "fixed" for row in rows),
        "references_fixed": sum(row["reference_fixed"] for row in rows),
        "public_examples": {row["id"]: len(row["public_examples_doctest"]) for row in rows},
        "selected_sha256": _sha256(OUTPUT),
    }
    PROVENANCE.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in record.items() if key != "public_examples"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
