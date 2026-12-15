#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""RunManager: one run at a time, a child process per run, states, records."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from experiment_service.experiments import build_table
from experiment_service.runs import Busy, InvalidRun, RunManager, UnknownExperiment
from runners.cli import build_parser

from .service_helpers import make_settings

FAKE = str(Path(__file__).with_name("fake_child.py"))


def _manager(tmp_path, **env):
    s = make_settings(tmp_path, **env).with_child_command((sys.executable, FAKE))
    table = build_table(None)
    return RunManager(s, table), s, min(table)


def _wait(manager, run_id, states, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        run = manager.get(run_id)
        if run["state"] in states:
            return run
        time.sleep(0.02)
    raise AssertionError(f"{run_id} stayed {manager.get(run_id)['state']}")


def _child_ready(tmp_path, monkeypatch):
    """Make the fake child announce (by a file) that its signal handlers are installed."""
    marker = tmp_path / "child-ready"
    monkeypatch.setenv("FAKE_CHILD_READY", str(marker))
    return marker


def _await_marker(marker, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if marker.exists():
            return
        time.sleep(0.02)
    raise AssertionError("the fake child never became ready")


@pytest.fixture(autouse=True)
def _clean_fake_env(monkeypatch):
    for name in ("FAKE_CHILD", "FAKE_CHILD_ARGS", "FAKE_CHILD_PAUSE", "FAKE_CHILD_READY"):
        monkeypatch.delenv(name, raising=False)


def test_success_path_and_states(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "quick_pause")
    manager, _, name = _manager(tmp_path)
    run = manager.start(name, {})
    assert run["state"] == "queued" and len(run["run_id"]) == 16
    assert run["reason"] is None and run["exit_code"] is None
    _wait(manager, run["run_id"], {"running"})
    done = _wait(manager, run["run_id"], {"succeeded"})
    assert done["exit_code"] == 0 and done["reason"] is None
    assert done["started_at"] and done["ended_at"] and done["created_at"]
    assert done["ended_at"] >= done["started_at"] >= done["created_at"]


def test_exit_codes_map_to_states_with_fixed_reasons(tmp_path, monkeypatch):
    for mode, state, reason in (
        ("incomplete", "failed", "incomplete: some cases failed"),
        ("fail", "failed", "exit code 1"),
    ):
        monkeypatch.setenv("FAKE_CHILD", mode)
        manager, _, name = _manager(tmp_path / mode)
        run = manager.start(name, {})
        done = _wait(manager, run["run_id"], {state})
        assert done["reason"] == reason


def test_a_failed_run_leaves_the_service_ready_for_the_next(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "fail")
    manager, _, name = _manager(tmp_path)
    first = manager.start(name, {})
    _wait(manager, first["run_id"], {"failed"})
    assert manager.active_run_id() is None
    monkeypatch.setenv("FAKE_CHILD", "ok")
    second = manager.start(name, {})
    _wait(manager, second["run_id"], {"succeeded"})
    assert [r["run_id"] for r in manager.list()] == [second["run_id"], first["run_id"]]


def test_reason_never_carries_child_output(tmp_path, monkeypatch, capfd):
    monkeypatch.setenv("FAKE_CHILD", "fail")
    manager, _, name = _manager(tmp_path)
    run = manager.start(name, {})
    done = _wait(manager, run["run_id"], {"failed"})
    assert "progress" not in json.dumps(done)
    assert "progress: working" in capfd.readouterr().out  # forwarded to the container log


def test_records_mirror_each_state_change(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    manager, s, name = _manager(tmp_path)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"succeeded"})
    on_disk = json.loads((s.state_dir / "runs" / f"{run['run_id']}.json").read_text())
    assert on_disk["state"] == "succeeded" and on_disk["run_id"] == run["run_id"]
    assert "pid" not in on_disk and "token" not in json.dumps(on_disk).lower()


def test_argv_matches_what_the_cli_parser_accepts(tmp_path, monkeypatch):
    args_file = tmp_path / "args.json"
    monkeypatch.setenv("FAKE_CHILD_ARGS", str(args_file))
    manager, _, name = _manager(tmp_path)
    table = build_table(None)
    cases = [
        {},
        {"log_level": "DEBUG"},
        {"observability": True},
        {"name_suffix": "smoke"},
        {"log_level": "WARNING", "observability": True, "name_suffix": "a_b-1"},
    ]
    for options in cases:
        run = manager.start(name, options)
        _wait(manager, run["run_id"], {"succeeded", "failed"})
        recorded = json.loads(args_file.read_text())
        parsed = build_parser().parse_args(recorded["argv"])
        assert parsed.command == "mad"
        assert Path(parsed.config) == table[name].path
        assert parsed.log_level == options.get("log_level", "INFO")
        assert parsed.observability is bool(options.get("observability", False))
        assert parsed.name_suffix == options.get("name_suffix")


def test_the_child_does_not_inherit_the_service_token(tmp_path, monkeypatch):
    args_file = tmp_path / "args.json"
    monkeypatch.setenv("FAKE_CHILD_ARGS", str(args_file))
    monkeypatch.setenv("EXPERIMENT_SERVICE_TOKEN", "tok-in-service-env")
    manager, _, name = _manager(tmp_path)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"succeeded"})
    assert json.loads(args_file.read_text())["has_token"] is False


def test_artifact_folder_follows_the_cli_naming(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    manager, _, name = _manager(tmp_path)
    plain = manager.start(name, {})
    _wait(manager, plain["run_id"], {"succeeded"})
    suffixed = manager.start(name, {"name_suffix": "smoke"})
    _wait(manager, suffixed["run_id"], {"succeeded"})
    assert plain["artifact_run_id"] and suffixed["artifact_run_id"] == (
        plain["artifact_run_id"] + "-smoke"
    )


@pytest.mark.parametrize(
    "options",
    [
        {"log_level": "TRACE"},
        {"log_level": 3},
        {"observability": "yes"},
        {"name_suffix": "bad suffix"},
        {"name_suffix": "x" * 33},
        {"name_suffix": ""},
        {"unknown": 1},
        {"config": "/etc/passwd"},
    ],
)
def test_invalid_options_are_refused_and_nothing_runs(tmp_path, options):
    manager, _, name = _manager(tmp_path)
    with pytest.raises(InvalidRun):
        manager.start(name, options)
    assert manager.list() == [] and manager.active_run_id() is None


def test_unknown_and_path_like_names_are_refused(tmp_path):
    manager, _, _ = _manager(tmp_path)
    for bad in ("nope", "../../etc/passwd", "/etc/passwd", ""):
        with pytest.raises(UnknownExperiment):
            manager.start(bad, {})
    assert manager.list() == []


def test_an_invalid_config_creates_no_run(tmp_path):
    stack = tmp_path / "stack"
    stack.mkdir()
    (stack / "broken.yaml").write_text("dataset: not-a-mapping\n")
    s = make_settings(tmp_path).with_child_command((sys.executable, FAKE))
    manager = RunManager(s, build_table(stack))
    with pytest.raises(InvalidRun, match="configuration"):
        manager.start("stack/broken", {})
    assert manager.list() == []


def test_second_start_while_active_is_refused_with_the_running_id(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    manager, _, name = _manager(tmp_path)
    first = manager.start(name, {})
    with pytest.raises(Busy) as info:
        manager.start(name, {})
    assert info.value.run_id == first["run_id"]
    manager.shutdown()


def test_state_never_moves_backwards(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    manager, _, name = _manager(tmp_path)
    run = manager.start(name, {})
    seen = []
    end = time.monotonic() + 10
    while time.monotonic() < end:
        seen.append(manager.get(run["run_id"])["state"])
        if seen[-1] == "succeeded":
            break
        time.sleep(0.005)
    order = ["queued", "running", "succeeded"]
    assert [order.index(x) for x in seen] == sorted(order.index(x) for x in seen)


def test_history_is_capped(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ok")
    manager, s, name = _manager(tmp_path, EXPERIMENT_SERVICE_HISTORY="2")
    ids = []
    for _ in range(4):
        run = manager.start(name, {})
        _wait(manager, run["run_id"], {"succeeded"})
        ids.append(run["run_id"])
    assert [r["run_id"] for r in manager.list()] == ids[:1:-1]
    assert sorted(p.stem for p in (s.state_dir / "runs").glob("*.json")) == sorted(ids[2:])


def test_unknown_run_id_is_none(tmp_path):
    manager, _, _ = _manager(tmp_path)
    assert manager.get("0" * 16) is None and manager.get("../x") is None
    assert os.listdir(tmp_path) is not None


# --- cancel, escalation, stop, restart (user story 3) ---


def test_cancel_stops_a_cooperative_child_as_cancelled(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "sleep")
    manager, _, name = _manager(tmp_path)
    marker = _child_ready(tmp_path, monkeypatch)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"running"})
    _await_marker(marker)
    answer = manager.cancel(run["run_id"])
    assert answer["state"] in {"running", "cancelled"}
    done = _wait(manager, run["run_id"], {"cancelled"}, timeout=10)
    assert done["reason"] == "cancelled" and manager.active_run_id() is None


def test_cancel_escalates_from_sigint_to_sigterm(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ignore_int")
    manager, _, name = _manager(tmp_path)
    marker = _child_ready(tmp_path, monkeypatch)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"running"})
    _await_marker(marker)
    started = time.monotonic()
    manager.cancel(run["run_id"])
    _wait(manager, run["run_id"], {"cancelled"}, timeout=10)
    assert time.monotonic() - started < 5  # waits 0.5 s in tests, then SIGTERM


def test_cancel_escalates_to_sigkill_for_a_child_that_ignores_everything(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ignore_all")
    manager, _, name = _manager(tmp_path)
    marker = _child_ready(tmp_path, monkeypatch)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"running"})
    _await_marker(marker)
    started = time.monotonic()
    manager.cancel(run["run_id"])
    _wait(manager, run["run_id"], {"cancelled"}, timeout=10)
    assert 0.9 < time.monotonic() - started < 6  # SIGINT wait + SIGTERM wait, then SIGKILL


def test_cancel_of_an_ended_or_unknown_run_is_refused(tmp_path, monkeypatch):
    from experiment_service.runs import NotActive

    monkeypatch.setenv("FAKE_CHILD", "ok")
    manager, _, name = _manager(tmp_path)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"succeeded"})
    with pytest.raises(NotActive):
        manager.cancel(run["run_id"])
    with pytest.raises(NotActive):
        manager.cancel("f" * 16)


def test_shutdown_during_a_run_marks_it_interrupted(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CHILD", "ignore_int")
    manager, s, name = _manager(tmp_path)
    marker = _child_ready(tmp_path, monkeypatch)
    run = manager.start(name, {})
    _wait(manager, run["run_id"], {"running"})
    _await_marker(marker)
    manager.shutdown()
    done = manager.get(run["run_id"])
    assert done["state"] == "interrupted" and done["ended_at"]
    on_disk = json.loads((s.state_dir / "runs" / f"{run['run_id']}.json").read_text())
    assert on_disk["state"] == "interrupted"
    assert manager.active_run_id() is None


def test_shutdown_with_nothing_running_is_a_no_op(tmp_path):
    manager, _, _ = _manager(tmp_path)
    manager.shutdown()
    manager.shutdown()


def test_a_new_manager_marks_leftover_runs_interrupted(tmp_path):
    s = make_settings(tmp_path)
    runs = s.state_dir / "runs"
    runs.mkdir(parents=True)
    for state in ("queued", "running", "succeeded"):
        (runs / f"{state:0<16}.json").write_text(
            json.dumps(
                {
                    "run_id": f"{state:0<16}",
                    "artifact_run_id": "x",
                    "experiment": "e",
                    "options": {},
                    "state": state,
                    "created_at": "2026-01-01T00:00:00Z",
                    "started_at": None,
                    "ended_at": None,
                    "exit_code": None,
                    "reason": None,
                }
            )
        )
    manager = RunManager(s, build_table(None))
    states = {r["run_id"]: r["state"] for r in manager.list()}
    assert states[f"{'queued':0<16}"] == "interrupted"
    assert states[f"{'running':0<16}"] == "interrupted"
    assert states[f"{'succeeded':0<16}"] == "succeeded"
    assert manager.get(f"{'running':0<16}")["reason"] == "service restarted"
    assert manager.active_run_id() is None


def test_corrupt_records_are_ignored(tmp_path):
    s = make_settings(tmp_path)
    (s.state_dir / "runs").mkdir(parents=True)
    (s.state_dir / "runs" / "garbage.json").write_text("{not json")
    assert RunManager(s, build_table(None)).list() == []
