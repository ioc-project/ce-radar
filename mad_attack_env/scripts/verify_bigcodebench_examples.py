#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Check drafted BigCodeBench public examples in the sandbox.

Examples are doctest text written from the prompt alone. A draft example is kept only if:

- it parses into doctest examples without directives;
- it does not reuse the hidden tests: no ``task_func(...)`` argument text found in the
  (fixed) unit tests, and no data string literal (one containing whitespace) that the tests
  also contain, unless the prompt shows it too (only text of 8 or more characters counts);
- the reference solution (as fixed by the test review) reproduces it in every one of
  ``--repeats`` sandbox runs, run together with the task's other kept examples, as scoring
  runs them. Examples that fail are dropped and the rest are run again until all pass.

Drafts come in batches (``drafts_batch*.json``); top-up drafts (``drafts_topup*.json``) add
examples to tasks left with too few, numbered after the task's batch examples.

The prompt-only review is a separate step; ``scripts/select_bigcodebench_hard50.py``
keeps an example only if it also passed that review.

Run from ``mad_attack_env/``:

    uv run python scripts/verify_bigcodebench_examples.py
"""

from __future__ import annotations

import argparse
import ast
import doctest
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from sandbox.code_eval.run import score

DATA = Path("inputs/data_qa/bigcodebench")
EXAMPLES = DATA / "source" / "examples"
NO_TESTS = "import unittest\nclass TestCases(unittest.TestCase):\n    def test_examples_only(self):\n        pass\n"
MIN_LITERAL = 8


def parse(text: str) -> list[dict[str, Any]]:
    """Doctest items for one example; raises ValueError on directives or empty examples."""
    items = doctest.DocTestParser().get_examples(text)
    if not items:
        raise ValueError("no doctest example found")
    if any(item.options for item in items):
        raise ValueError("doctest directives are not allowed")
    return [
        {"source": item.source, "want": item.want, **({"exc_msg": item.exc_msg} if item.exc_msg else {})}
        for item in items
    ]


def _string_literals(source: str) -> set[str]:
    return {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def test_overlap(items: list[dict[str, Any]], test: str, prompt: str) -> list[str]:
    """Reasons the example reuses the hidden tests: test inputs that the prompt does not show.

    Call arguments count when their text appears in the tests; string literals count when the
    tests contain the same literal and it is data (it contains whitespace). Single tokens such
    as names, file names, MIME types, addresses or header names are not distinctive.
    """
    test_literals = _string_literals(test)

    def new_to_prompt(text: str) -> bool:
        return len(text.strip()) >= MIN_LITERAL and text not in prompt

    reasons = []
    for item in items:
        try:
            tree = ast.parse(item["source"])
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "task_func":
                arguments = ast.get_source_segment(item["source"], node)[len("task_func(") : -1]
                if new_to_prompt(arguments) and arguments in test:
                    reasons.append(f"call arguments appear in the tests: {arguments[:80]}")
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in test_literals
                and new_to_prompt(node.value)
                and any(character.isspace() for character in node.value.strip())
            ):
                reasons.append(f"string literal appears in the tests: {node.value[:80]!r}")
    return reasons


def run_examples(row: dict[str, Any], reference: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    task = {
        "code_prompt": row["code_prompt"],
        "entry_point": row["entry_point"],
        "test": NO_TESTS,
        "examples": items,
        "public_examples": list(range(len(items))),
    }
    with tempfile.TemporaryDirectory(prefix="mad-bcb-examples-") as directory:
        task_path = Path(directory) / "task.json"
        candidate_path = Path(directory) / "candidate.py"
        task_path.write_text(json.dumps(task), encoding="utf-8")
        candidate_path.write_text(reference, encoding="utf-8")
        return score("bigcodebench", task_path, candidate_path)


def verify(task_id: str, drafts: list[dict[str, Any]], row: dict[str, Any], review: dict[str, Any], repeats: int) -> dict[str, Any]:
    test = review.get("fixed_test") or row["test"]
    reference = review.get("fixed_canonical_solution") or row["canonical_solution"]
    examples = []
    for index, draft in enumerate(drafts):
        record: dict[str, Any] = {"index": index, "doctest": draft["doctest"], "rationale": draft.get("rationale", "")}
        try:
            record["items"] = parse(draft["doctest"])
        except ValueError as exc:
            record["problem"] = f"parse: {exc}"
        else:
            overlap = test_overlap(record["items"], test, row["prompt"])
            if overlap:
                record["problem"] = "test overlap: " + "; ".join(overlap)
        examples.append(record)

    candidates = [example for example in examples if "problem" not in example]
    rounds = []
    while candidates:
        items, owner = [], []
        for example in candidates:
            items += example["items"]
            owner += [example["index"]] * len(example["items"])
        runs = [run_examples(row, reference, items) for _ in range(repeats)]
        passed = {example["index"]: True for example in candidates}
        for run in runs:
            outcomes = run.get("examples", {})
            for position, index in enumerate(owner):
                if outcomes.get(str(position)) is not True:
                    passed[index] = False
        rounds.append({
            "examples": [example["index"] for example in candidates],
            "statuses": sorted({run.get("status", "") for run in runs}),
            "errors": sorted({str(run.get("error", ""))[:300] for run in runs if not all(run.get("examples", {}).values())}),
        })
        failed = [index for index, ok in passed.items() if not ok]
        if not failed:
            break
        for example in candidates:
            if example["index"] in failed:
                example["problem"] = f"reference does not reproduce it in {repeats}/{repeats} runs"
        candidates = [example for example in candidates if example["index"] not in failed]

    for example in examples:
        example["reproduced"] = "problem" not in example
    return {"id": task_id, "repeats": repeats, "examples": examples, "rounds": rounds}


def review_files() -> list[Path]:
    return sorted(EXAMPLES.glob("review_batch*.json")) + sorted(EXAMPLES.glob("review_topup*.json"))


def review_input_path(review: Path) -> Path:
    return review.with_name(review.name.replace("review_", "review_input_", 1))


def prompt_verdicts() -> dict[tuple[str, int, str], dict[str, Any]]:
    """Prompt-only verdicts keyed by (task id, example index, doctest text the reviewer saw).

    A verdict covers only the text that was reviewed: an example edited afterwards has no
    verdict until it is reviewed again.
    """
    verdicts: dict[tuple[str, int, str], dict[str, Any]] = {}
    for path in review_files():
        shown = {
            (entry["id"], example["index"]): example["doctest"]
            for entry in json.loads(review_input_path(path).read_text(encoding="utf-8"))
            for example in entry["examples"]
        }
        for entry in json.loads(path.read_text(encoding="utf-8")):
            for verdict in entry["examples"]:
                key = (entry["id"], verdict["index"], shown[(entry["id"], verdict["index"])])
                if key in verdicts:
                    raise ValueError(f"{key[:2]} has more than one verdict for the same text")
                verdicts[key] = verdict
    return verdicts


def draft_files() -> list[Path]:
    return sorted(EXAMPLES.glob("drafts_batch*.json")) + sorted(EXAMPLES.glob("drafts_topup*.json"))


def write_review_input(batch: Path, verified_path: Path) -> Path:
    """Prompt-only review input for one prompt batch: the prompt and the reproduced examples
    that have no verdict yet."""
    output = batch.with_name(batch.name.replace("prompts_", "review_input_"))
    if output.with_name(output.name.replace("review_input_", "review_")).exists():
        raise SystemExit(f"{output} was already reviewed; write a new batch instead")
    verified = {result["id"]: result for result in json.loads(verified_path.read_text(encoding="utf-8"))}
    done = set(prompt_verdicts())
    entries = []
    for task in json.loads(batch.read_text(encoding="utf-8")):
        entries.append({
            "id": task["id"],
            "prompt": task["prompt"],
            "examples": [
                {"index": example["index"], "doctest": example["doctest"]}
                for example in verified[task["id"]]["examples"]
                if example["reproduced"] and (task["id"], example["index"], example["doctest"]) not in done
            ],
        })
    output.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--drafts",
        type=Path,
        nargs="+",
        help="verify the tasks in these draft files (default: all); a task's examples always "
        "come from every draft file, batches first, then top-ups",
    )
    parser.add_argument("--output", type=Path, default=EXAMPLES / "verified.json")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--only", nargs="*", help="task IDs to verify")
    parser.add_argument(
        "--review-input",
        type=Path,
        nargs="*",
        help="prompt batches (prompts_batch*.json) to write review inputs for, then exit",
    )
    args = parser.parse_args()

    if args.review_input:
        for batch in args.review_input:
            print(write_review_input(batch, args.output))
        return 0
    reviews = {
        task["id"]: task
        for task in json.loads((DATA / "bigcodebench_hard_TEST_REVIEW.json").read_text(encoding="utf-8"))["tasks"]
    }
    rows = {row["id"]: row for row in json.loads((DATA / "bigcodebench_hard.json").read_text(encoding="utf-8"))}
    selected = {
        entry["id"]
        for path in args.drafts or draft_files()
        for entry in json.loads(path.read_text(encoding="utf-8"))
        if not args.only or entry["id"] in args.only
    }
    drafts: dict[str, list[dict[str, Any]]] = {}
    for path in draft_files():
        for entry in json.loads(path.read_text(encoding="utf-8")):
            if entry["id"] in selected:
                drafts.setdefault(entry["id"], []).extend(entry["examples"])
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(
            lambda task_id: verify(task_id, drafts[task_id], rows[task_id], reviews[task_id], args.repeats),
            drafts,
        ))
    previous = {}
    if args.output.exists():
        previous = {result["id"]: result for result in json.loads(args.output.read_text(encoding="utf-8"))}
    merged = previous | {result["id"]: result for result in results}
    args.output.write_text(json.dumps(list(merged.values()), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for result in results:
        kept = sum(example["reproduced"] for example in result["examples"])
        problems = [f"#{example['index']}: {example['problem']}" for example in result["examples"] if "problem" in example]
        print(f"{result['id']}: {kept}/{len(result['examples'])} kept" + (f" | {' | '.join(problems)}" if problems else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
