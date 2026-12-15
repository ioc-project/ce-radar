#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A stand-in for the CLI used by the service tests; behaviour comes from environment variables."""

from __future__ import annotations

import json
import os
import signal
import sys
import time

mode = os.environ.get("FAKE_CHILD", "ok")
args_file = os.environ.get("FAKE_CHILD_ARGS")
if args_file:
    with open(args_file, "w", encoding="utf-8") as handle:
        json.dump(
            {"argv": sys.argv[1:], "has_token": "EXPERIMENT_SERVICE_TOKEN" in os.environ}, handle
        )

if mode in {"ignore_int", "ignore_all"}:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
if mode == "ignore_all":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)

ready_file = os.environ.get("FAKE_CHILD_READY")
if ready_file:
    with open(ready_file, "w", encoding="utf-8") as handle:
        handle.write("ready")
print("progress: working", flush=True)
if mode == "ok":
    raise SystemExit(0)
if mode == "incomplete":
    raise SystemExit(2)
if mode == "fail":
    raise SystemExit(1)
if mode == "quick_pause":
    time.sleep(float(os.environ.get("FAKE_CHILD_PAUSE", "0.5")))
    raise SystemExit(0)
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    time.sleep(0.05)
raise SystemExit(0)
