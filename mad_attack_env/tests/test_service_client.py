#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The in-container client (used by stack.sh) against a running service and the fake CLI."""

from __future__ import annotations

import io
import json
import tarfile
import time

import pytest

from experiment_service import client

from .service_helpers import TOKEN, isolated_service, running_service


@pytest.fixture(autouse=True)
def _fake_env(monkeypatch):
    for name in ("FAKE_CHILD", "FAKE_CHILD_ARGS", "FAKE_CHILD_PAUSE", "FAKE_CHILD_READY"):
        monkeypatch.delenv(name, raising=False)


def _use(monkeypatch, c, token=TOKEN):
    monkeypatch.setenv("EXPERIMENT_SERVICE_URL", f"http://127.0.0.1:{c.port}")
    if token is None:
        monkeypatch.delenv("EXPERIMENT_SERVICE_TOKEN", raising=False)
    else:
        monkeypatch.setenv("EXPERIMENT_SERVICE_TOKEN", token)


def test_list_prints_one_name_per_line(tmp_path, monkeypatch, capsys):
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        assert client.main(["list"]) == 0
    assert name in capsys.readouterr().out.splitlines()


def test_run_follow_exits_0_on_success_and_prints_the_states(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CHILD", "quick_pause")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        code = client.main(["run", "--experiment", name, "--follow", "--poll", "0.05"])
    out = capsys.readouterr().out
    assert code == 0 and "succeeded" in out and "run " in out
    assert TOKEN not in out


@pytest.mark.parametrize("mode,code,word", [("fail", 1, "failed"), ("incomplete", 1, "incomplete")])
def test_run_follow_exits_1_when_the_run_fails(tmp_path, monkeypatch, capsys, mode, code, word):
    monkeypatch.setenv("FAKE_CHILD", mode)
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        got = client.main(["run", "--experiment", name, "--follow", "--poll", "0.05"])
    assert got == code and word in capsys.readouterr().out


def test_run_without_follow_prints_the_id_and_returns_at_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        assert client.main(["run", "--experiment", name]) == 0
        run_id = json.loads(capsys.readouterr().out)["run_id"]
        assert client.main(["cancel", run_id]) == 0
        end = time.monotonic() + 10
        while manager.active_run_id() and time.monotonic() < end:
            time.sleep(0.02)
    assert len(run_id) == 16


def test_refused_or_unreachable_exits_2_without_leaking_the_token(tmp_path, monkeypatch, capsys):
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c, token="wrong-token")
        assert client.main(["run", "--experiment", name]) == 2
        _use(monkeypatch, c, token=None)
        assert client.main(["run", "--experiment", name]) == 2
        _use(monkeypatch, c)
        assert client.main(["run", "--experiment", "nope"]) == 2
        monkeypatch.setenv("EXPERIMENT_SERVICE_URL", "http://127.0.0.1:1")
        assert client.main(["run", "--experiment", name]) == 2
    captured = capsys.readouterr()
    assert (
        "wrong-token" not in captured.out + captured.err
        and TOKEN not in captured.out + captured.err
    )
    assert "unknown_experiment" in captured.err or "unknown experiment" in captured.err


def test_ctrl_c_while_following_cancels_the_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    marker = tmp_path / "ready"
    monkeypatch.setenv("FAKE_CHILD_READY", str(marker))
    s, manager, name, _ = isolated_service(tmp_path)
    real_sleep = time.sleep
    calls = {"n": 0}

    def sleeper(_seconds):
        calls["n"] += 1
        if calls["n"] == 1:
            end = time.monotonic() + 10
            while not marker.exists() and time.monotonic() < end:
                real_sleep(0.02)
            raise KeyboardInterrupt
        real_sleep(0.05)

    monkeypatch.setattr(client, "_sleep", sleeper)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        code = client.main(["run", "--experiment", name, "--follow", "--poll", "0.05"])
        last = manager.list()[0]
    assert code == 1 and last["state"] == "cancelled"
    assert "cancel" in capsys.readouterr().out


def test_status_prints_json_and_unknown_is_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        run = manager.start(name, {})
        assert client.main(["status", run["run_id"]]) == 0
        shown = json.loads(capsys.readouterr().out)
        assert client.main(["status", "0" * 16]) == 2
    assert shown["run_id"] == run["run_id"]


def test_artifacts_writes_only_the_tar_to_stdout(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    s, manager, name, out = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        run = manager.start(name, {})
        end = time.monotonic() + 10
        while manager.active_run_id() and time.monotonic() < end:
            time.sleep(0.02)
        folder = out / "labels" / run["artifact_run_id"]
        folder.mkdir(parents=True)
        (folder / "q0000.json").write_text("{}")
        assert client.main(["artifacts", run["run_id"]]) == 0
    data = capsysbinary.readouterr().out
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        assert tar.getnames() == [f"labels/{run['artifact_run_id']}/q0000.json"]


def test_artifacts_failure_is_2_and_writes_nothing_to_stdout(tmp_path, monkeypatch, capsysbinary):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    s, manager, name, _ = isolated_service(tmp_path)
    with running_service(s, manager) as c:
        _use(monkeypatch, c)
        run = manager.start(name, {})
        end = time.monotonic() + 10
        while manager.active_run_id() and time.monotonic() < end:
            time.sleep(0.02)
        assert client.main(["artifacts", run["run_id"]]) == 2
    assert capsysbinary.readouterr().out == b""
