#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""HTTP layer of the experiment service: routing, auth, limits, readiness."""

from __future__ import annotations

import subprocess
import sys

from experiment_service.runs import RunManager

from .service_helpers import ENV, TOKEN, make_settings, running_service


def test_ready_is_open_and_ready_when_complete(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        status, body, _ = c.request("GET", "/ready", token=None)
    assert status == 200 and body == {"status": "ready"}


def test_not_ready_names_the_missing_items_and_never_values(tmp_path):
    s = make_settings(tmp_path, OPENAI_API_KEY="")
    with running_service(s) as c:
        status, body, _ = c.request("GET", "/ready", token=None)
    assert status == 503 and body["status"] == "not_ready"
    assert "OPENAI_API_KEY" in body["reason"]
    assert ENV["OPENAI_BASE_URL"] not in body["reason"] and TOKEN not in body["reason"]


def test_experiments_are_open_and_listed(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        status, body, _ = c.request("GET", "/v1/experiments", token=None)
    assert status == 200
    names = {e["name"] for e in body["experiments"]}
    assert names and all({"name", "source"} == set(e) for e in body["experiments"])


def test_unknown_path_is_404_json(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        status, body, _ = c.request("GET", "/nope", token=None)
    assert status == 404 and body["error"] == "not_found"


def test_wrong_method_is_405(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        status, body, _ = c.request("DELETE", "/ready", token=None)
        status2, _, _ = c.request("GET", "/v1/runs/abc/cancel")
    assert status == 405 and body["error"] == "method_not_allowed"
    assert status2 == 405


def test_protected_routes_need_the_exact_token(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        for token in (None, "", "wrong", TOKEN + "x", TOKEN[:-1]):
            status, body, _ = c.request("POST", "/v1/runs", {"experiment": "x"}, token=token)
            assert status == 401 and body == {"error": "unauthorized", "message": "unauthorized"}
        status, _, _ = c.request("POST", "/v1/runs/abc/cancel", token="wrong")
        assert status == 401
        status, _, _ = c.request("GET", "/v1/runs/abc/artifacts", token="wrong")
        assert status == 401


def test_a_service_without_a_token_refuses_protected_calls(tmp_path):
    s = make_settings(tmp_path, EXPERIMENT_SERVICE_TOKEN="")
    with running_service(s) as c:
        status, body, _ = c.request("POST", "/v1/runs", {"experiment": "x"}, token="anything")
        ready, _, _ = c.request("GET", "/ready", token=None)
    assert status == 503 and body["error"] == "not_ready" and ready == 503


def test_oversized_body_is_413(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        status, body, _ = c.request("POST", "/v1/runs", raw=b"{" + b" " * (17 * 1024) + b"}")
    assert status == 413 and body["error"] == "too_large"


def test_malformed_json_is_400(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        for raw in (b"{not json", b"[]", b'"text"', b""):
            status, body, _ = c.request("POST", "/v1/runs", raw=raw)
            assert status == 400 and body["error"] == "bad_request", raw


def test_error_bodies_never_echo_the_request(tmp_path):
    with running_service(make_settings(tmp_path)) as c:
        _, body, _ = c.request("POST", "/v1/runs", raw=b'{"experiment": "secret-looking-value"')
    assert "secret-looking-value" not in str(body)


def test_idle_service_starts_no_child_process(tmp_path):
    s = make_settings(tmp_path).with_child_command((sys.executable, "-c", "raise SystemExit(9)"))
    manager = RunManager(s, {})
    with running_service(s, manager) as c:
        c.request("GET", "/ready", token=None)
        c.request("GET", "/v1/experiments", token=None)
        _, body, _ = c.request("GET", "/v1/runs", token=None)
    assert body == {"runs": []} and manager.active_run_id() is None


def test_probe_command_reflects_readiness(tmp_path):
    def probe(port: int) -> int:
        env = {"EXPERIMENT_SERVICE_URL": f"http://127.0.0.1:{port}", "PATH": ""}
        return subprocess.run(
            [sys.executable, "-m", "experiment_service.client", "ready"],
            env=env,
            check=False,
            capture_output=True,
            timeout=20,
        ).returncode

    with running_service(make_settings(tmp_path)) as c:
        assert probe(c.port) == 0
    with running_service(make_settings(tmp_path, OPENAI_API_KEY="")) as c:
        assert probe(c.port) == 1
    assert probe(1) == 1
