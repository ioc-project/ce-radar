#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The service process: start it, see it ready, stop it with SIGTERM, check it ends cleanly."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from .service_helpers import ENV


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_ready(port: int, timeout: float = 20.0) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready", timeout=1) as r:
                if r.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("the service never became ready")


def test_process_becomes_ready_stays_idle_and_stops_on_sigterm(tmp_path):
    port = _free_port()
    env = {
        **os.environ,
        **ENV,
        "EXPERIMENT_SERVICE_HOST": "127.0.0.1",
        "EXPERIMENT_SERVICE_PORT": str(port),
        "EXPERIMENT_SERVICE_STATE_DIR": str(tmp_path / "state"),
        "EXPERIMENT_OUTPUT_DIR": str(tmp_path / "output"),
        "EXPERIMENT_SERVICE_STACK_DIR": str(tmp_path / "none"),
    }
    started = time.monotonic()
    proc = subprocess.Popen(
        [sys.executable, "-m", "experiment_service"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_ready(port)
        assert time.monotonic() - started < 15
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/runs", timeout=5) as r:
            assert json.loads(r.read()) == {"runs": []}
        assert proc.poll() is None
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=15) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
    log = (proc.stdout.read() if proc.stdout else b"").decode()
    assert "listening on" in log and "stopped" in log
    for secret in (ENV["OPENAI_API_KEY"], ENV["EXPERIMENT_SERVICE_TOKEN"]):
        assert secret not in log


def test_the_process_reports_not_ready_without_a_token(tmp_path):
    port = _free_port()
    env = {
        **os.environ,
        **ENV,
        "EXPERIMENT_SERVICE_TOKEN": "",
        "EXPERIMENT_SERVICE_HOST": "127.0.0.1",
        "EXPERIMENT_SERVICE_PORT": str(port),
        "EXPERIMENT_SERVICE_STATE_DIR": str(tmp_path / "state"),
        "EXPERIMENT_OUTPUT_DIR": str(tmp_path / "output"),
    }
    proc = subprocess.Popen([sys.executable, "-m", "experiment_service"], env=env)
    try:
        end = time.monotonic() + 20
        status = None
        while time.monotonic() < end and status is None:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/ready", timeout=1)
            except urllib.error.HTTPError as exc:
                status = exc.code
            except OSError:
                time.sleep(0.1)
        assert status == 503
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=15)
