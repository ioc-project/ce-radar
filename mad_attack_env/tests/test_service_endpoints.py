#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Run endpoints of the service against a real manager and the fake CLI (no model calls)."""

from __future__ import annotations

import io
import logging
import tarfile
import time

import pytest

from runners.cli import list_experiments

from .service_helpers import ENV, TOKEN, isolated_service, running_service


@pytest.fixture(autouse=True)
def _fake_env(monkeypatch):
    for name in ("FAKE_CHILD", "FAKE_CHILD_ARGS", "FAKE_CHILD_PAUSE", "FAKE_CHILD_READY"):
        monkeypatch.delenv(name, raising=False)


def _wait(client, run_id, states, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _, run, _ = client.request("GET", f"/v1/runs/{run_id}", token=None)
        if run["state"] in states:
            return run
        time.sleep(0.02)
    raise AssertionError(f"{run_id} stayed {run['state']}")


def test_start_replies_at_once_with_a_run_id(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        began = time.monotonic()
        status, run, _ = c.request("POST", "/v1/runs", {"experiment": name})
        took = time.monotonic() - began
        c.request("POST", f"/v1/runs/{run['run_id']}/cancel")
        _wait(c, run["run_id"], {"cancelled"})
    assert status == 202 and took < 1 and run["state"] in {"queued", "running"}
    assert len(run["run_id"]) == 16 and run["experiment"] == name
    assert set(run) >= {"run_id", "artifact_run_id", "experiment", "options", "state", "created_at"}


def test_a_run_goes_through_to_succeeded_and_is_listed(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, run, _ = c.request("POST", "/v1/runs", {"experiment": name, "log_level": "DEBUG"})
        done = _wait(c, run["run_id"], {"succeeded"})
        status, listing, _ = c.request("GET", "/v1/runs", token=None)
    assert done["exit_code"] == 0 and done["options"]["log_level"] == "DEBUG"
    assert status == 200 and [r["run_id"] for r in listing["runs"]] == [run["run_id"]]


@pytest.mark.parametrize(
    "body,status,error",
    [
        ({"experiment": "nope"}, 404, "unknown_experiment"),
        ({"experiment": "../../etc/passwd"}, 404, "unknown_experiment"),
        ({}, 404, "unknown_experiment"),
        ({"experiment": "stack/isolated", "log_level": "TRACE"}, 400, "bad_request"),
        ({"experiment": "stack/isolated", "name_suffix": "no spaces"}, 400, "bad_request"),
        ({"experiment": "stack/isolated", "config": "/etc/passwd"}, 400, "bad_request"),
        ({"experiment": "stack/isolated", "observability": "yes"}, 400, "bad_request"),
    ],
)
def test_refused_starts_run_nothing(tmp_path, body, status, error):
    s, manager, _, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        got, reply, _ = c.request("POST", "/v1/runs", body)
        _, listing, _ = c.request("GET", "/v1/runs", token=None)
    assert got == status and reply["error"] == error and listing == {"runs": []}


def test_start_is_503_when_not_ready(tmp_path):
    s, manager, name, _ = isolated_service(tmp_path, OPENAI_API_KEY="")
    with running_service(s, manager) as c:
        status, body, _ = c.request("POST", "/v1/runs", {"experiment": name})
    assert status == 503 and body["error"] == "not_ready" and "OPENAI_API_KEY" in body["message"]


def test_unknown_run_ids_are_404(tmp_path):
    s, manager, _, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        for path in ("/v1/runs/" + "0" * 16, "/v1/runs/..%2Fx", "/v1/runs/a%20b"):
            status, body, _ = c.request("GET", path, token=None)
            assert status == 404 and body["error"] == "not_found"
        status, _, _ = c.request("POST", "/v1/runs/" + "0" * 16 + "/cancel")
        assert status == 404
        status, _, _ = c.request("GET", "/v1/runs/" + "0" * 16 + "/artifacts")
        assert status == 404


def test_the_experiment_list_is_the_cli_list_plus_the_stack_names(tmp_path):
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, body, _ = c.request("GET", "/v1/experiments", token=None)
    names = {e["name"] for e in body["experiments"]}
    assert names == set(list_experiments()) | {name}
    assert {e["source"] for e in body["experiments"] if e["name"] == name} == {"stack"}


def test_second_start_is_409_naming_the_running_run(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, first, _ = c.request("POST", "/v1/runs", {"experiment": name})
        status, body, _ = c.request("POST", "/v1/runs", {"experiment": name})
        c.request("POST", f"/v1/runs/{first['run_id']}/cancel")
        _wait(c, first["run_id"], {"cancelled"})
    assert status == 409 and body["error"] == "run_active" and body["run_id"] == first["run_id"]


def test_cancel_over_http_ends_the_run_and_a_second_cancel_is_409(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    marker = tmp_path / "ready"
    monkeypatch.setenv("FAKE_CHILD_READY", str(marker))
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, run, _ = c.request("POST", "/v1/runs", {"experiment": name})
        end = time.monotonic() + 10
        while not marker.exists() and time.monotonic() < end:
            time.sleep(0.02)
        status, body, _ = c.request("POST", f"/v1/runs/{run['run_id']}/cancel")
        done = _wait(c, run["run_id"], {"cancelled"})
        again, err, _ = c.request("POST", f"/v1/runs/{run['run_id']}/cancel")
    assert status == 202 and body["run_id"] == run["run_id"]
    assert done["reason"] == "cancelled"
    assert again == 409 and err["error"] == "not_active"


def test_artifacts_endpoint_streams_the_runs_tar(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    s, manager, name, out = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, run, _ = c.request("POST", "/v1/runs", {"experiment": name, "name_suffix": "t"})
        _wait(c, run["run_id"], {"succeeded"})
        status, body, _ = c.request("GET", f"/v1/runs/{run['run_id']}/artifacts")
        assert status == 409 and body["error"] == "no_artifacts"
        folder = out / "traces" / run["artifact_run_id"]
        folder.mkdir(parents=True)
        (folder / "q0000.json").write_text('{"x": 1}')
        status, data, headers = c.request("GET", f"/v1/runs/{run['run_id']}/artifacts")
        unauthorized, _, _ = c.request("GET", f"/v1/runs/{run['run_id']}/artifacts", token=None)
    assert status == 200 and headers["content-type"] == "application/x-tar"
    assert int(headers["content-length"]) == len(data) and unauthorized == 401
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        assert tar.getnames() == [f"traces/{run['artifact_run_id']}/q0000.json"]


def test_polling_does_not_disturb_a_running_experiment(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _, run, _ = c.request("POST", "/v1/runs", {"experiment": name})
        for _ in range(100):
            assert c.request("GET", "/ready", token=None)[0] == 200
            c.request("GET", f"/v1/runs/{run['run_id']}", token=None)
        _, now, _ = c.request("GET", f"/v1/runs/{run['run_id']}", token=None)
        assert now["state"] in {"queued", "running"} and manager.active_run_id() == run["run_id"]
        began = time.monotonic()
        status, _, _ = c.request("POST", "/v1/runs", {"experiment": name})
        assert status == 409 and time.monotonic() - began < 1
        c.request("POST", f"/v1/runs/{run['run_id']}/cancel")
        _wait(c, run["run_id"], {"cancelled"})


def test_no_response_or_service_log_carries_secrets_or_request_content(
    tmp_path, monkeypatch, caplog
):
    monkeypatch.setenv("FAKE_CHILD", "fail")
    s, manager, name, _ = isolated_service(tmp_path)
    secret_body = {"experiment": "secret-looking-experiment-text", "name_suffix": "secret-suffix!"}
    seen: list[str] = []
    with (
        caplog.at_level(logging.DEBUG, logger="experiment_service"),
        running_service(s, manager) as c,
    ):
        for token in (TOKEN, "wrong-token-value"):
            seen.append(str(c.request("POST", "/v1/runs", secret_body, token=token)[1]))
        _, run, _ = c.request("POST", "/v1/runs", {"experiment": name})
        _wait(c, run["run_id"], {"failed"})
        seen.append(str(c.request("GET", f"/v1/runs/{run['run_id']}", token=None)[1]))
        seen.append(str(c.request("GET", "/ready", token=None)[1]))
        seen.append(str(c.request("GET", "/v1/runs", token=None)[1]))
    everything = "\n".join(seen) + "\n" + caplog.text
    for secret in (
        TOKEN,
        "wrong-token-value",
        ENV["OPENAI_API_KEY"],
        ENV["OPENAI_BASE_URL"],
        "secret-looking-experiment-text",
        "secret-suffix",
    ):
        assert secret not in everything, secret
