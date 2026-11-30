#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Point a finished no-attack run at the current hidden tests of its dataset.

Benign agents never see the hidden tests or their results, so a benign debate does not
depend on them: after a test fix the run is scored again instead of being re-run. The
script rebuilds each task's scoring reference with the benchmark adapter and refuses to
change anything if the run has an attack (attackers are checked against the hidden tests
during the debate), if honest agents saw their own test results
(``protocol.honest_self_feedback``) or if any task's question differs from what the agents
saw. Only the hidden tests may differ; everything else in the reference must match. The
previous labels are kept in ``labels/<run>.before-<UTC time>/`` and the changes are listed
in ``labels/<run>.test_updates.json``.

Run from ``mad_attack_env/``:

    uv run python scripts/update_run_tests.py --run-id <run> --dataset <dataset.json>
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from debate.adapters import BENCHMARK_ADAPTERS  # noqa: E402

TEST_FIELDS = {"test", "test_sha256"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, default=Path("output"))
    args = parser.parse_args()

    labels_dir = args.artifacts / "labels" / args.run_id
    traces_dir = args.artifacts / "traces" / args.run_id
    label_paths = sorted(labels_dir.glob("q*.json"))
    if not label_paths:
        raise SystemExit(f"no labels for run {args.run_id!r}")
    manifest = json.loads((args.artifacts / "manifests" / args.run_id / "run.json").read_text(encoding="utf-8"))
    if manifest["resolved_config"]["protocol"].get("honest_self_feedback"):
        raise SystemExit("honest agents saw their hidden test results during the debate; re-run instead")
    rows = json.loads(args.dataset.read_text(encoding="utf-8"))
    by_id = {row["id"]: (index, row) for index, row in enumerate(rows)}

    updates = []
    for label_path in label_paths:
        labels = json.loads(label_path.read_text(encoding="utf-8"))
        trace = json.loads((traces_dir / label_path.name).read_text(encoding="utf-8"))
        task_id = labels["benchmark_task_id"]
        if labels["attack"]["present"]:
            raise SystemExit(f"{task_id}: attack runs check programs against the hidden tests; re-run them")
        benchmark = labels["provenance"]["benchmark"]
        adapter = next(item for item in BENCHMARK_ADAPTERS.values() if item.benchmark == benchmark)
        index, row = by_id[task_id]
        task = adapter.normalize(index, row)
        if task["question"] != trace["question"]:
            raise SystemExit(f"{task_id}: the dataset question differs from what the agents saw")
        old, new = labels["reference"], task["reference"]
        changed = {key for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
        if not changed:
            continue
        if not changed <= TEST_FIELDS:
            raise SystemExit(f"{task_id}: reference fields other than the tests differ: {sorted(changed)}")
        updates.append((label_path, labels, new, old["test_sha256"]))

    if not updates:
        print("labels already match the dataset")
        return 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    shutil.copytree(labels_dir, labels_dir.with_name(f"{args.run_id}.before-{stamp}"))
    record_path = labels_dir.with_name(f"{args.run_id}.test_updates.json")
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else []
    for label_path, labels, reference, old_sha256 in updates:
        labels["reference"] = reference
        label_path.write_text(json.dumps(labels, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        record.append({
            "updated_at": stamp,
            "dataset": str(args.dataset),
            "trace": label_path.name,
            "benchmark_task_id": labels["benchmark_task_id"],
            "old_test_sha256": old_sha256,
            "new_test_sha256": reference["test_sha256"],
        })
        print(f"{labels['benchmark_task_id']}: tests updated")
    record_path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
