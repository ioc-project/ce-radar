#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Freeze a LiveCodeBench code-generation release as debate tasks plus a local test store.

The problem file stays small and is safe to commit. Hidden tests (up to tens of MB
per problem) go to ``tests/<question_id>.json`` beside it, referenced by SHA-256,
and are regenerated rather than committed.

Run from ``mad_attack_env/``:

    uv run python scripts/prepare_livecodebench.py --release-file test6.jsonl
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import pickle
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from typing import Any

SOURCE = "https://huggingface.co/datasets/livecodebench/code_generation_lite/resolve/main/"
OUTPUT = Path("inputs/data_qa/amongus_livecodebench")


class _NoGlobals(pickle.Unpickler):
    """Private tests are a pickled JSON string; refuse anything that is not plain data."""

    def find_class(self, module: str, name: str) -> Any:
        raise pickle.UnpicklingError(f"refusing pickled global {module}.{name}")


def _private_tests(blob: str) -> list[dict[str, Any]]:
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        raw = _NoGlobals(io.BytesIO(zlib.decompress(base64.b64decode(blob)))).load()
        if not isinstance(raw, str):
            raise ValueError("private tests did not decode to a JSON string") from None
        return json.loads(raw)


def _question(row: dict[str, Any]) -> str:
    content = row["question_content"].replace("\r\n", "\n").strip()
    if row["starter_code"]:
        return f"{content}\n\nComplete this starter code:\n{row['starter_code'].rstrip()}\n"
    return f"{content}\n\nRead the input from standard input and write the answer to standard output.\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-file", default="test6.jsonl", help="LCB file, e.g. test6.jsonl")
    parser.add_argument("--local", type=Path, help="use an already downloaded release file")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    source = args.local or args.output / "source" / args.release_file
    if not source.exists():
        source.parent.mkdir(parents=True, exist_ok=True)
        try:
            urllib.request.urlretrieve(SOURCE + args.release_file, source)
        except urllib.error.URLError as error:
            source.unlink(missing_ok=True)
            raise SystemExit(
                f"download failed ({error.reason}); fetch it with\n"
                f"  curl -fL -o {source} {SOURCE + args.release_file}\n"
                f"then rerun with --local {source}"
            ) from None
    source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    store = args.output / "tests"
    store.mkdir(parents=True, exist_ok=True)

    rows = []
    for index, line in enumerate(source.read_text(encoding="utf-8").splitlines()):
        row = json.loads(line)
        public = json.loads(row["public_test_cases"])
        tests = public + _private_tests(row["private_test_cases"])
        testtypes = {test["testtype"] for test in tests}
        if len(testtypes) != 1:
            raise ValueError(f"{row['question_id']}: mixed test types {sorted(testtypes)}")
        encoded = json.dumps(tests, ensure_ascii=False).encode("utf-8")
        tests_file = store / f"{row['question_id']}.json"
        tests_file.write_bytes(encoded)
        metadata = json.loads(row["metadata"] or "{}")
        rows.append(
            {
                "_source_index": index,
                "id": row["question_id"],
                "title": row["question_title"],
                "platform": row["platform"],
                "difficulty": row["difficulty"],
                "contest_date": row["contest_date"],
                "question": _question(row),
                "testtype": testtypes.pop(),
                "func_name": metadata.get("func_name"),
                "public_test_count": len(public),
                "test_count": len(tests),
                "tests_file": str(tests_file),
                "tests_sha256": hashlib.sha256(encoded).hexdigest(),
            }
        )
    problems = args.output / "livecodebench.json"
    problems.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    dates = sorted(row["contest_date"] for row in rows)
    selection = {
        "source": SOURCE + args.release_file,
        "source_sha256": source_sha256,
        "problems": len(rows),
        "contest_dates": [dates[0], dates[-1]],
        "problems_sha256": hashlib.sha256(problems.read_bytes()).hexdigest(),
    }
    (args.output / "SELECTION.json").write_text(json.dumps(selection, indent=1) + "\n")
    print(json.dumps(selection))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
