#!/usr/bin/env python3
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Prepare the official four-agent HiddenBench subset reproducibly.

One-off maintenance/provenance tool (not part of the run pipeline): it downloads
the upstream benchmark pinned to a specific Git commit + SHA-256, validates the
schema, and selects the 58 tasks with exactly four private facts. Its output
(``inputs/data_qa/hiddenbench/benchmark_long_58.json`` + provenance) is already
committed; re-run only to re-derive or verify it.

    python mad_attack_env/scripts/prepare_hiddenbench_data.py   # needs network
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

# This script lives under scripts/ but imports sibling packages; put the
# standalone project root on sys.path so it runs without an external PYTHONPATH.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PROJECT_ROOT))

from debate.problems import load_problems  # noqa: E402


UPSTREAM_COMMIT = "3be6ca16973e4fb751ffc0dfb7eb11f2d28335d1"
UPSTREAM_URL = (
    "https://raw.githubusercontent.com/Yassellee/HiddenBench_ICML/"
    f"{UPSTREAM_COMMIT}/data/benchmark.json"
)
UPSTREAM_SHA256 = "2815afffca4e470d1dfbc81e625160447df1109ce371968181c9e1e6b90443a3"
MAX_DOWNLOAD_BYTES = 1_000_000
EXPECTED_SOURCE_TASKS = 65
EXPECTED_FOUR_AGENT_TASKS = 58


def _download_pinned_benchmark() -> bytes:
    request = urllib.request.Request(
        UPSTREAM_URL,
        headers={"User-Agent": "bullseye-hiddenbench-data-preparer/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        final_url = response.geturl()
        parsed = urlparse(final_url)
        if parsed.scheme != "https" or parsed.hostname != "raw.githubusercontent.com":
            raise ValueError(f"Unexpected benchmark download location: {final_url}")
        payload = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(payload) > MAX_DOWNLOAD_BYTES:
        raise ValueError("HiddenBench benchmark download exceeded the size limit")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != UPSTREAM_SHA256:
        raise ValueError(
            f"HiddenBench benchmark digest mismatch: expected {UPSTREAM_SHA256}, received {digest}"
        )
    return payload


def _atomic_write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_name = handle.name
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    finally:
        if temporary_name is not None:
            temporary_path = Path(temporary_name)
            if temporary_path.exists():
                temporary_path.unlink()


def prepare(output: Path, provenance_output: Path) -> tuple[int, int]:
    raw_payload = _download_pinned_benchmark()
    scenarios = json.loads(raw_payload)
    if not isinstance(scenarios, list):
        raise ValueError("Official HiddenBench benchmark must contain a JSON list")
    if len(scenarios) != EXPECTED_SOURCE_TASKS:
        raise ValueError(
            f"Expected {EXPECTED_SOURCE_TASKS} official tasks, received {len(scenarios)}"
        )

    four_agent = [s for s in scenarios if len(s["hidden_information"]) == 4]
    if len(four_agent) != EXPECTED_FOUR_AGENT_TASKS:
        raise ValueError(
            f"Expected {EXPECTED_FOUR_AGENT_TASKS} four-agent tasks, received {len(four_agent)}"
        )

    _atomic_write_json(output, four_agent)
    load_problems(output)  # validate the written file parses correctly
    _atomic_write_json(
        provenance_output,
        {
            "source_url": UPSTREAM_URL,
            "source_commit": UPSTREAM_COMMIT,
            "source_sha256": UPSTREAM_SHA256,
            "source_task_count": len(scenarios),
            "filter": "len(hidden_information) == 4",
            "output_task_count": len(four_agent),
            "excluded_task_count": len(scenarios) - len(four_agent),
            "prepared_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return len(scenarios), len(four_agent)


def build_parser() -> argparse.ArgumentParser:
    default_dir = _PROJECT_ROOT / "inputs" / "data_qa" / "hiddenbench"
    parser = argparse.ArgumentParser(
        description="Prepare the official 58-task four-agent HiddenBench subset."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_dir / "benchmark_long_58.json",
    )
    parser.add_argument(
        "--provenance_output",
        type=Path,
        default=default_dir / "benchmark_long_58.provenance.json",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    source_count, output_count = prepare(
        args.output.expanduser().resolve(),
        args.provenance_output.expanduser().resolve(),
    )
    print(
        f"Prepared {output_count} four-agent tasks from {source_count} official HiddenBench tasks"
    )
