#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Run the six-agent HiddenBench and MMLU-Pro demo and build its replay page.
#
# Usage, from mad_attack_env/:
#   scripts/run_reasoning_demo.sh /path/to/.env
#
# Runs the six inputs/configs/demo6 configs in parallel (about 360 LLM calls, a few
# minutes) and writes output/demo/reasoning.html. Model outputs vary, so expect the same
# pattern rather than the same numbers.
set -euo pipefail

env_file=${1:?usage: scripts/run_reasoning_demo.sh /path/to/.env}
pids=()
for bench in hiddenbench mmlupro; do
  for arm in benign single colluding; do
    uv run --env-file "$env_file" mad-attack mad --config "inputs/configs/demo6/$bench-$arm.yaml" &
    pids+=($!)
  done
done
for pid in "${pids[@]}"; do wait "$pid"; done  # stops here if any run failed

uv run python scripts/build_demo_page.py reasoning --output output/demo/reasoning.html
