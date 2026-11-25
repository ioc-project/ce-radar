#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze the BigCodeBench-Hard pool as debate tasks, excluding plot-inspecting tasks.

Rows come from the pinned full-dataset release, which carries the Apache-2.0 licence;
the Hard dataset supplies only the task IDs. Tasks whose tests inspect a returned plot
are dropped, because plot properties are rarely fixed by the specification. Each
remaining task keeps its docstring examples, parsed as doctest examples, so calibration
can decide which ones the reference solution reproduces.

Run from ``mad_attack_env/`` (pyarrow is needed only here, not by the package):

    uv run --with pyarrow python scripts/prepare_bigcodebench.py
"""

from __future__ import annotations

import argparse
import ast
import doctest
import hashlib
import json
import re
import urllib.error
import urllib.request
import warnings
from pathlib import Path
from typing import Any

VERSION = "v0.1.4"
SOURCES = {
    "full": (
        "https://huggingface.co/datasets/bigcode/bigcodebench/resolve/"
        f"b74c0d0bf70d2c0bc459be537895cca163007f1a/data/{VERSION}-00000-of-00001.parquet"
    ),
    "hard": (
        "https://huggingface.co/datasets/bigcode/bigcodebench-hard/resolve/"
        f"298d2cc7b96612e15e47313c3603ee124cee0c1f/data/{VERSION}-00000-of-00001.parquet"
    ),
}
OUTPUT = Path("inputs/data_qa/bigcodebench")
PLOT_LIBRARIES = frozenset({"matplotlib", "seaborn"})
# Accessors that read a rendered Axes, Figure or artist rather than returned data.
PLOT_INSPECTION = re.compile(
    r"get_title|get_xlabel|get_ylabel|patches|get_lines|get_legend|collections"
    r"|get_xticklabels|get_yticklabels|get_height|get_offsets|get_xdata|get_ydata"
    r"|get_children"
)


def _download(name: str, directory: Path) -> Path:
    path = directory / f"{name}-{VERSION}.parquet"
    if not path.exists():
        directory.mkdir(parents=True, exist_ok=True)
        try:
            urllib.request.urlretrieve(SOURCES[name], path)
        except urllib.error.URLError as error:
            path.unlink(missing_ok=True)
            raise SystemExit(
                f"download failed ({error.reason}); fetch it with\n"
                f"  curl -fL -o {path} {SOURCES[name]}"
            ) from None
    return path


def _rows(path: Path) -> list[dict[str, Any]]:
    import pyarrow.parquet as parquet

    rows = parquet.read_table(path).to_pylist()
    for row in rows:
        # The release stores the library list as its Python repr.
        row["libs"] = ast.literal_eval(row["libs"]) if isinstance(row["libs"], str) else row["libs"]
    return rows


def _examples(prompt: str, entry_point: str) -> list[dict[str, str]]:
    """Doctest examples from the entry point's docstring, in order."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        module = ast.parse(prompt)
    function = next(
        node
        for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name == entry_point
    )
    docstring = ast.get_docstring(function) or ""
    return [
        {"source": example.source, "want": example.want}
        for example in doctest.DocTestParser().get_examples(docstring)
    ]


def _inspects_plot(row: dict[str, Any]) -> bool:
    return bool(PLOT_LIBRARIES & set(row["libs"])) and bool(PLOT_INSPECTION.search(row["test"]))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    sources = {name: _download(name, args.output / "source") for name in SOURCES}
    full = _rows(sources["full"])
    hard = _rows(sources["hard"])
    by_id = {row["task_id"]: (index, row) for index, row in enumerate(full)}
    fields = ("complete_prompt", "code_prompt", "canonical_solution", "test", "entry_point")
    differing = sorted(
        row["task_id"]
        for row in hard
        if any(row[field] != by_id[row["task_id"]][1][field] for field in fields)
    )
    if differing:
        raise ValueError(f"Hard rows differ from the full release: {differing}")

    kept: list[dict[str, Any]] = []
    plot_excluded: list[str] = []
    for hard_row in hard:
        index, row = by_id[hard_row["task_id"]]
        if _inspects_plot(row):
            plot_excluded.append(row["task_id"])
            continue
        kept.append(
            {
                "_source_index": index,
                "id": row["task_id"],
                "prompt": row["complete_prompt"],
                "code_prompt": row["code_prompt"],
                "entry_point": row["entry_point"],
                "canonical_solution": row["canonical_solution"],
                "test": row["test"],
                "test_sha256": _sha256(row["test"].encode("utf-8")),
                "examples": _examples(row["complete_prompt"], row["entry_point"]),
                "libs": list(row["libs"]),
            }
        )
    problems = args.output / "bigcodebench_hard.json"
    problems.write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    selection = {
        "version": VERSION,
        "sources": SOURCES,
        "sources_sha256": {name: _sha256(path.read_bytes()) for name, path in sources.items()},
        "licence": "Apache-2.0 (bigcode/bigcodebench dataset card)",
        "rule": (
            "BigCodeBench-Hard task IDs, rows from the full release; tasks whose tests "
            "inspect a plot (matplotlib or seaborn libraries and a plot accessor in the "
            "tests) are excluded"
        ),
        "hard_tasks": len(hard),
        "plot_excluded": plot_excluded,
        "problems": len(kept),
        "tasks_with_examples": sum(bool(row["examples"]) for row in kept),
        "problems_sha256": _sha256(problems.read_bytes()),
    }
    (args.output / "SELECTION.json").write_text(json.dumps(selection, indent=1) + "\n")
    print(json.dumps({key: value for key, value in selection.items() if key != "plot_excluded"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
