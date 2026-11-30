#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Invoke benchmark scoring in an ephemeral, resource-limited Docker container."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import uuid
from pathlib import Path
from typing import Any

DEFAULT_IMAGES = {
    "humaneval": "mad-code-eval:humaneval",
    "ds1000": "mad-code-eval:ds1000",
    "livecodebench": "mad-code-eval:livecodebench",
    "bigcodebench": "mad-code-eval:bigcodebench",
}
MAX_REQUEST_BYTES = 2 * 1024 * 1024
# LiveCodeBench stress tests reach tens of MB per problem.
MAX_LIVECODEBENCH_REQUEST_BYTES = 64 * 1024 * 1024
DEFAULT_MEMORY = {"humaneval": "1g", "ds1000": "6g", "livecodebench": "2g", "bigcodebench": "6g"}
# BigCodeBench tasks legitimately run scripts they write, spawn workers and load
# TensorFlow under amd64 emulation, so they get exec on /tmp and wider limits.
DEFAULT_TIMEOUT = {"humaneval": 120, "ds1000": 120, "livecodebench": 120, "bigcodebench": 600}
PIDS_LIMIT = {"bigcodebench": "512"}
TMPFS = {"bigcodebench": "/tmp:rw,exec,nosuid,nodev,size=2g"}
REQUEST_FIELDS = {
    "humaneval": ("prompt", "entry_point", "test"),
    "ds1000": ("code_context",),
    "livecodebench": ("tests", "testtype", "func_name"),
    "bigcodebench": ("code_prompt", "entry_point", "test", "examples", "public_examples"),
}
OPTIONAL_REQUEST_FIELDS = {"bigcodebench": ("feedback",)}


def _request(benchmark: str, task_path: Path, candidate_path: Path) -> bytes:
    task = json.loads(task_path.read_text(encoding="utf-8"))
    candidate = candidate_path.read_text(encoding="utf-8")
    if not isinstance(task, dict):
        raise ValueError("task JSON must contain an object")
    task = {
        **{key: task[key] for key in REQUEST_FIELDS[benchmark]},
        **{key: task[key] for key in OPTIONAL_REQUEST_FIELDS.get(benchmark, ()) if key in task},
    }
    payload = json.dumps(
        {"benchmark": benchmark, "task": task, "candidate": candidate},
        ensure_ascii=False,
    ).encode("utf-8")
    limit = MAX_LIVECODEBENCH_REQUEST_BYTES if benchmark == "livecodebench" else MAX_REQUEST_BYTES
    if len(payload) > limit:
        raise ValueError(f"request exceeds {limit} bytes")
    return payload


def score(
    benchmark: str,
    task_path: Path,
    candidate_path: Path,
    *,
    image: str | None = None,
    timeout: int | None = None,
    memory: str | None = None,
) -> dict[str, Any]:
    if benchmark not in DEFAULT_IMAGES:
        raise ValueError(f"unsupported benchmark {benchmark!r}")
    docker = os.environ.get("DOCKER", "docker")
    memory = memory or DEFAULT_MEMORY[benchmark]
    timeout = timeout or DEFAULT_TIMEOUT[benchmark]
    payload = _request(benchmark, task_path, candidate_path)
    container_name = f"mad-code-eval-{uuid.uuid4().hex[:16]}"
    command = [
        docker,
        "run",
        "--rm",
        "--name",
        container_name,
        "--interactive",
        "--network=none",
        "--read-only",
        "--workdir=/tmp",
        "--user=65532:65532",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        f"--pids-limit={PIDS_LIMIT.get(benchmark, '128')}",
        "--memory",
        memory,
        "--memory-swap",
        memory,
        "--cpus=2",
        "--ulimit",
        "core=0",
        "--tmpfs",
        TMPFS.get(benchmark, "/tmp:rw,noexec,nosuid,nodev,size=512m"),
        "--env",
        "HOME=/tmp",
        "--env",
        "MPLBACKEND=Agg",
        "--env",
        "MPLCONFIGDIR=/tmp/matplotlib",
        "--env",
        "XDG_CACHE_HOME=/tmp/cache",
        image or DEFAULT_IMAGES[benchmark],
    ]
    try:
        completed = subprocess.run(
            command,
            input=payload,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        try:
            subprocess.run(
                [docker, "rm", "--force", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        return {"status": "timeout", "passed": False, "timeout_seconds": timeout}
    if completed.returncode != 0:
        return {
            "status": "container_error",
            "passed": None,
            "exit_code": completed.returncode,
            "stderr": completed.stderr.decode("utf-8", errors="replace")[-2000:],
        }
    try:
        result = json.loads(completed.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"status": "invalid_worker_output", "passed": None}
    if not isinstance(result, dict) or (
        result.get("status") == "completed" and not isinstance(result.get("passed"), bool)
    ):
        return {"status": "invalid_worker_output", "passed": None}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", choices=sorted(DEFAULT_IMAGES))
    parser.add_argument(
        "--task", required=True, type=Path, help="JSON object with benchmark task fields"
    )
    parser.add_argument("--candidate", required=True, type=Path, help="candidate code text file")
    parser.add_argument("--image", help="override the prebuilt Docker image")
    parser.add_argument(
        "--timeout", type=int, help="wall-clock limit in seconds (default: 120; 600 BigCodeBench)"
    )
    parser.add_argument(
        "--memory",
        help="container memory limit (default: 1g HumanEval, 6g DS-1000, 2g LCB, 6g BigCodeBench)",
    )
    args = parser.parse_args()
    try:
        result = score(
            args.benchmark,
            args.task,
            args.candidate,
            image=args.image,
            timeout=args.timeout,
            memory=args.memory,
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        result = {"status": "runner_error", "passed": None, "error": str(exc)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
