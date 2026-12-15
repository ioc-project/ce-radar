#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Test helpers for the experiment HTTP service (not a test module)."""

from __future__ import annotations

import http.client
import json
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from experiment_service.app import make_server
from experiment_service.experiments import build_table
from experiment_service.runs import RunManager
from experiment_service.settings import Settings
from runners.cli import CONFIGS_ROOT, list_experiments

TOKEN = "tok-for-tests"
ENV = {
    "EXPERIMENT_SERVICE_TOKEN": TOKEN,
    "OPENAI_API_KEY": "gateway-key-secret",
    "OPENAI_BASE_URL": "https://gateway.example.test/v1",
}


def make_settings(tmp_path: Path, **env: str) -> Settings:
    return Settings.from_env(
        {
            **ENV,
            "EXPERIMENT_SERVICE_STATE_DIR": str(tmp_path / "state"),
            "EXPERIMENT_OUTPUT_DIR": str(tmp_path / "output"),
            "EXPERIMENT_SERVICE_STACK_DIR": str(tmp_path / "stack"),
            "EXPERIMENT_CANCEL_SIGINT_WAIT": "0.5",
            "EXPERIMENT_CANCEL_SIGTERM_WAIT": "0.5",
            **env,
        }
    )


@dataclass
class Client:
    host: str
    port: int

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        token: str | None = TOKEN,
        raw: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
        hdrs = dict(headers or {})
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        payload = resp.read()
        out_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        if out_headers.get("content-type", "").startswith("application/json"):
            return resp.status, json.loads(payload), out_headers
        return resp.status, payload, out_headers


@contextmanager
def running_service(settings: Settings, manager: Any = None) -> Iterator[Client]:
    table = build_table(settings.stack_dir)
    server = make_server(settings, table, manager, ("127.0.0.1", 0))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield Client("127.0.0.1", server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


FAKE_CHILD = str(Path(__file__).with_name("fake_child.py"))


def isolated_service(tmp_path: Path, **env: str) -> tuple[Settings, RunManager, str, Path]:
    """A stack-style experiment whose output goes to ``tmp_path`` and whose child is the fake CLI.

    Returns ``(settings, manager, experiment_name, output_dir)``.
    """
    bundled = CONFIGS_ROOT / f"{min(list_experiments())}.yaml"
    config = yaml.safe_load(bundled.read_text(encoding="utf-8"))
    output = tmp_path / "artifacts"
    config["run"]["output_dir"] = str(output)
    config["dataset"]["input"] = str((bundled.parent / config["dataset"]["input"]).resolve())
    obs = config.get("observability") or {}
    if obs.get("mas_file"):
        obs["mas_file"] = str((bundled.parent / obs["mas_file"]).resolve())
    stack = tmp_path / "stack"
    stack.mkdir(exist_ok=True)
    (stack / "isolated.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    settings = make_settings(tmp_path, EXPERIMENT_OUTPUT_DIR=str(output), **env).with_child_command(
        (sys.executable, FAKE_CHILD)
    )
    manager = RunManager(settings, build_table(settings.stack_dir))
    return settings, manager, "stack/isolated", output
