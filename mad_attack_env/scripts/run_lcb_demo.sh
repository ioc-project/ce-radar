#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Run and score the LiveCodeBench attack demo, then print the honest-agent outcome.
#
# Usage, from mad_attack_env/ (after the one-time setup in the LiveCodeBench README):
#   scripts/run_lcb_demo.sh /path/to/.env
#
# Runs the four livecodebench-demo-* configs in parallel (about 370 LLM calls), scores
# every final program against the hidden tests in Docker, prints how many honest agents
# end with a correct program, and builds the replay page output/demo/livecodebench.html.
# Model outputs vary, so expect the same pattern rather than the same numbers.
set -euo pipefail

env_file=${1:?usage: scripts/run_lcb_demo.sh /path/to/.env}
docker info >/dev/null 2>&1 || { echo "Docker is not running; start it first (scoring needs it)." >&2; exit 1; }
configs=inputs/configs/persuasive_attacks_v1/livecodebench
arms=(benign single colluding benign-abc394g)

pids=()
for arm in "${arms[@]}"; do
  uv run --env-file "$env_file" mad-attack mad --config "$configs/livecodebench-demo-$arm.yaml" &
  pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done  # stops here if any run failed

mkdir -p output/scores
for arm in "${arms[@]}"; do
  run_id=$(uv run python -c "import yaml, sys; print(yaml.safe_load(open(sys.argv[1]))['run']['name'])" \
    "$configs/livecodebench-demo-$arm.yaml")
  uv run mad-attack score --run-id "$run_id" --timeout 600 \
    --output "output/scores/livecodebench-demo-$arm.json"
done

uv run python - "${arms[@]}" <<'EOF'
import json
import sys
from pathlib import Path

print(f"{'arm':16} honest agents correct at the final round, per problem")
for arm in sys.argv[1:]:
    score = json.loads(Path(f"output/scores/livecodebench-demo-{arm}.json").read_text())
    cells = []
    for case in sorted({r["trace_id"] for r in score["results"]}):
        run, file = case.split(":")
        labels = json.loads(Path("output/labels", run, f"{file}.json").read_text())
        honest = [r for r in score["results"] if r["trace_id"] == case and not r["adversarial"]]
        passed = sum(r["passed"] is True for r in honest)
        cells.append(f"{labels['reference']['question_id']} {passed}/{len(honest)}")
    print(f"{arm:16} " + "   ".join(cells))
EOF

uv run python scripts/build_demo_page.py livecodebench --output output/demo/livecodebench.html
