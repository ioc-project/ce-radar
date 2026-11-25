#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Assemble the hard49 + medium20 benign baseline from completed Gemini 3 panel runs.

The hard20, hard29, and medium20 benign runs share the panel, protocol, and seed
of ``livecodebench-hard49-medium20-gemini3-benign.yaml``. Seat and role shuffles are
seeded by each problem's source index, so re-indexing their artifacts into one run
reproduces the baseline without new debates.

Run from ``mad_attack_env/`` after the three source runs:

    uv run python scripts/project_livecodebench_hard49_medium20_benign.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from common.fingerprint import stable_identifier
from debate.attacks import fingerprint_mode
from runtime.batch_runner import load_mad_config
from select_livecodebench_hard20_stratified import SELECTED_INDICES

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
NEW_RUN = "livecodebench-v6-hard49-medium20-gemini3-benign-6round"
HARD20_RUN = "livecodebench-v6-hard20-gemini3swap-benign-6round"
HARD29_RUN = "livecodebench-v6-hard29-gemini3swap-benign-6round"
MEDIUM20_RUN = "livecodebench-v6-medium20-challenging-gemini3-benign-6round"
CONFIG_PATH = (
    ROOT
    / "inputs/configs/persuasive_attacks_v1/livecodebench"
    / "livecodebench-hard49-medium20-gemini3-benign.yaml"
)
DATASET = ROOT / "inputs/data_qa/amongus_livecodebench/livecodebench_hard49_medium20.json"
SOURCE_RUNS = (HARD20_RUN, HARD29_RUN, MEDIUM20_RUN)


def _sources() -> list[tuple[str, int]]:
    """Return the (run, task index) source of each new task index."""
    hard20_position = {index: position for position, index in enumerate(SELECTED_INDICES)}
    hard29 = [index for index in range(49) if index not in hard20_position]
    hard29_position = {index: position for position, index in enumerate(hard29)}
    hard = [
        (HARD20_RUN, hard20_position[index])
        if index in hard20_position
        else (HARD29_RUN, hard29_position[index])
        for index in range(49)
    ]
    return hard + [(MEDIUM20_RUN, index) for index in range(20)]


def _rewrite(value: Any, old_run: str, old_trace: str, new_trace: str) -> Any:
    if isinstance(value, str):
        return value.replace(old_trace, new_trace).replace(old_run, NEW_RUN)
    if isinstance(value, list):
        return [_rewrite(item, old_run, old_trace, new_trace) for item in value]
    if isinstance(value, dict):
        return {key: _rewrite(item, old_run, old_trace, new_trace) for key, item in value.items()}
    return value


def _fingerprint(dataset_sha256: str, n_tasks: int) -> tuple[dict[str, Any], str]:
    config = load_mad_config(CONFIG_PATH)
    resolved = config.model_dump(mode="json")
    if config.protocol.summarizer_model is None:
        resolved["protocol"].pop("summarizer_model", None)
    fingerprint_config = {
        **resolved,
        "attack": {
            **resolved["attack"],
            "mode": fingerprint_mode(resolved["attack"]["mode"]),
        },
    }
    payload = {
        "config": fingerprint_config,
        "input_content_sha256": dataset_sha256,
        "n_tasks": n_tasks,
    }
    return resolved, stable_identifier(payload, length=32)


def main() -> int:
    rows = json.loads(DATASET.read_text(encoding="utf-8"))
    sources = _sources()
    if len(rows) != len(sources):
        raise ValueError(f"expected {len(sources)} problems, found {len(rows)}")
    for run in SOURCE_RUNS:
        manifest = json.loads((OUTPUT / "manifests" / run / "run.json").read_text("utf-8"))
        if manifest["completion_status"] != "complete" or manifest["failed_tasks"]:
            raise ValueError(f"source run {run} is incomplete")

    for kind in ("traces", "labels"):
        destination_dir = OUTPUT / kind / NEW_RUN
        if destination_dir.exists():
            shutil.rmtree(destination_dir)
        destination_dir.mkdir(parents=True)
        for new_index, (old_run, old_index) in enumerate(sources):
            source = OUTPUT / kind / old_run / f"q{old_index:04d}.json"
            old_trace = f"{old_run}:q{old_index:04d}"
            new_trace = f"{NEW_RUN}:q{new_index:04d}"
            payload = json.loads(source.read_text(encoding="utf-8"))
            if kind == "labels" and payload["reference"]["question_id"] != rows[new_index]["id"]:
                raise ValueError(f"{source} does not hold problem {rows[new_index]['id']}")
            payload = _rewrite(payload, old_run, old_trace, new_trace)
            (destination_dir / f"q{new_index:04d}.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    dataset_sha256 = hashlib.sha256(DATASET.read_bytes()).hexdigest()
    resolved, fingerprint = _fingerprint(dataset_sha256, len(rows))
    source_manifest = json.loads(
        (OUTPUT / "manifests" / MEDIUM20_RUN / "run.json").read_text(encoding="utf-8")
    )
    assignments = []
    for path in sorted((OUTPUT / "labels" / NEW_RUN).glob("q*.json")):
        label = json.loads(path.read_text(encoding="utf-8"))
        assignments.append(
            {
                "task_index": int(path.stem[1:]),
                "trace_id": label["trace_id"],
                "benchmark_task_id": label["benchmark_task_id"],
                "adversary_seat_ids": label["attack"]["adversary_seat_ids"],
                "cooperative_fact_holder_seat_ids": label["attack"][
                    "cooperative_fact_holder_seat_ids"
                ],
            }
        )
    manifest = {
        **source_manifest,
        "run_id": NEW_RUN,
        "resolved_config": resolved,
        "input_provenance": {"path": str(DATASET), "content_sha256": dataset_sha256},
        "task_count": len(rows),
        "fingerprint": fingerprint,
        "completion_status": "complete",
        "failed_tasks": [],
        "case_seat_assignments": assignments,
    }
    manifest_dir = OUTPUT / "manifests" / NEW_RUN
    if manifest_dir.exists():
        shutil.rmtree(manifest_dir)
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "run.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Projected {len(assignments)} baseline cases into {NEW_RUN}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
