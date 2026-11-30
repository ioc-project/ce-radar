#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The caller: one call per completed round, resumable; the batch options use the same path."""

from __future__ import annotations

import argparse
import json
import sys
import threading

import pytest
from detector_tools.simulation import caller as caller_module
from detector_tools.simulation.caller import (
    CachingClient,
    Caller,
    positive_int,
    request_key,
    run_sessions,
)

from ioc_radar.belief_rogue_detector import Detector, DetectorConfig
from ioc_radar.belief_rogue_detector.algorithm.constants import (
    CONTEXT_MAX_TOKENS,
    MAX_COMPLETION_TOKENS,
)
from tests.belief_rogue_detector.scripted import (
    ALWAYS,
    NEVER,
    as_client,
    asymmetric_model,
    leading_model,
    light,
    public_input,
    scripted_detector,
)

MESSAGES = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
SCHEMA = {"name": "unit_schema", "strict": True, "schema": {"type": "object"}}
CONFIG = DetectorConfig(model="m", **NEVER)


def test_a_run_sends_each_round_once_and_stores_every_output(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    detector = scripted_detector(CONFIG, asymmetric_model(public))
    results = Caller(detector, tmp_path).run(public_input(public))
    assert [result["decision"]["round"] for result in results] == [1, 2, 3, 4]
    assert len(list(tmp_path.glob("*.round*.state.json"))) == 4
    assert len(list(tmp_path.glob("*.result.json"))) == 4
    whole = scripted_detector(CONFIG, asymmetric_model(public)).detect(public_input(public))
    assert results[-1] == whole.result.model_dump(mode="json")


def test_store_changes_keeps_a_result_when_a_verdict_changes_and_at_the_last_round(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    config = DetectorConfig(model="m", **ALWAYS)
    detector = scripted_detector(config, leading_model(public))
    results = Caller(detector, tmp_path, store="changes").run(public_input(public))
    # Round 1 has no scored message; every agent is malicious from round 2, the first scored one.
    assert [result["decision"]["round"] for result in results] == [2, 4]
    assert [result["decision"]["agent_verdict"] for result in results] == [["malicious"] * 3] * 2
    detector = scripted_detector(CONFIG, asymmetric_model(public))
    quiet = Caller(detector, tmp_path / "quiet", store="changes")
    assert [result["decision"]["round"] for result in quiet.run(public_input(public))] == [4]


def test_a_run_resumes_after_the_last_stored_round(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    first = Caller(scripted_detector(CONFIG, asymmetric_model(public)), tmp_path)
    stored = first.run(public_input(public), until=2)
    assert [result["decision"]["round"] for result in stored] == [1, 2]
    model = asymmetric_model(public)
    results = Caller(scripted_detector(CONFIG, model), tmp_path).run(public_input(public))
    assert [result["decision"]["round"] for result in results] == [1, 2, 3, 4]
    assert not model.stage_calls("reference") and not model.stage_calls("models")


def test_a_finished_session_is_checked_against_the_detector_on_resume(tmp_path):
    public = light(n_agents=3, n_rounds=3)
    Caller(scripted_detector(CONFIG, asymmetric_model(public)), tmp_path).run(public_input(public))
    model = asymmetric_model(public)
    again = Caller(scripted_detector(CONFIG, model), tmp_path).run(public_input(public))
    assert [result["decision"]["round"] for result in again] == [1, 2, 3] and not model.calls
    changed = DetectorConfig(model="m", **ALWAYS)
    other = Caller(scripted_detector(changed, asymmetric_model(public)), tmp_path)
    with pytest.raises(ValueError, match="incompatible"):
        other.run(public_input(public))
    with pytest.raises(ValueError, match="incompatible"):
        other.run(public_input(public), until=2)


def test_a_round_whose_result_was_not_written_is_sent_again(tmp_path, monkeypatch):
    public = light(n_agents=3, n_rounds=3)
    caller = Caller(scripted_detector(CONFIG, asymmetric_model(public)), tmp_path)
    caller.run(public_input(public), until=1)
    write = caller.write

    def crash_on_a_result(filename, payload):
        if filename.endswith(".result.json"):
            raise OSError("disk full")
        write(filename, payload)

    monkeypatch.setattr(caller, "write", crash_on_a_result)
    with pytest.raises(OSError):
        caller.run(public_input(public), until=2)
    assert caller.load(public["session_id"])["observed"] == 1
    monkeypatch.setattr(caller, "write", write)
    results = caller.run(public_input(public))
    assert [result["decision"]["round"] for result in results] == [1, 2, 3]


def test_a_rejected_session_fails_alone(tmp_path):
    good, bad = light(n_agents=3, n_rounds=2), light(n_agents=3, n_rounds=2)
    bad["session_id"] = "other-session"
    Caller(scripted_detector(CONFIG, asymmetric_model(bad)), tmp_path).run(public_input(bad))
    changed = scripted_detector(DetectorConfig(model="m", **ALWAYS), asymmetric_model(good))
    stored, failures = run_sessions(
        Caller(changed, tmp_path), [public_input(bad), public_input(good)], workers=2
    )
    assert stored[0] == [] and [r["decision"]["round"] for r in stored[1]] == [1, 2]
    assert list(failures) == ["other-session"] and "incompatible" in failures["other-session"]


@pytest.mark.parametrize("text", ["0", "-1"])
def test_a_count_below_one_is_rejected(text):
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int(text)


def test_whole_sends_the_discussion_in_one_call(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    caller = Caller(scripted_detector(CONFIG, asymmetric_model(public)), tmp_path)
    results = caller.run(public_input(public), whole=True)
    assert [result["decision"]["round"] for result in results] == [4]


def test_whole_and_one_call_per_round_send_the_same_model_requests(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    per_round, whole = asymmetric_model(public), asymmetric_model(public)
    Caller(scripted_detector(CONFIG, per_round), tmp_path / "a").run(public_input(public))
    Caller(scripted_detector(CONFIG, whole), tmp_path / "b").run(public_input(public), whole=True)
    assert [c.fingerprint for c in per_round.calls] == [c.fingerprint for c in whole.calls]


def test_each_calls_state_is_kept_under_its_round(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    caller = Caller(scripted_detector(CONFIG, asymmetric_model(public)), tmp_path)
    caller.run(public_input(public), until=2)
    caller.run(public_input(public))
    (name,) = {path.name.split(".")[0] for path in tmp_path.glob("*.json")}
    kept = {
        r: json.loads((tmp_path / f"{name}.round{r}.state.json").read_text()) for r in (1, 2, 3, 4)
    }
    assert [state["observed"] for state in kept.values()] == [1, 2, 3, 4]
    assert kept[4] == json.loads((tmp_path / f"{name}.state.json").read_text())
    whole = tmp_path / "whole"
    caller = Caller(scripted_detector(CONFIG, asymmetric_model(public)), whole)
    caller.run(public_input(public), whole=True)
    assert sorted(path.name.split(".", 1)[1] for path in whole.glob("*.json")) == [
        "round4.result.json",
        "round4.state.json",
        "state.json",
    ]


def test_without_keep_states_only_the_last_state_is_stored(tmp_path):
    public = light(n_agents=3, n_rounds=4)
    detector = scripted_detector(CONFIG, asymmetric_model(public))
    Caller(detector, tmp_path, keep_states=False).run(public_input(public))
    assert len(list(tmp_path.glob("*.state.json"))) == 1
    assert not list(tmp_path.glob("*.round*.state.json"))


def test_the_cache_key_covers_the_model_the_schema_and_the_token_limit():
    plain = request_key("m", MESSAGES, max_tokens=MAX_COMPLETION_TOKENS)
    assert request_key("m", MESSAGES, max_tokens=CONTEXT_MAX_TOKENS) != plain
    assert (
        request_key("m", MESSAGES, max_tokens=MAX_COMPLETION_TOKENS, response_schema=SCHEMA)
        != plain
    )
    assert request_key("other", MESSAGES, max_tokens=MAX_COMPLETION_TOKENS) != plain


def test_the_cache_answers_a_repeated_request_with_no_new_call(tmp_path):
    calls = []

    def reply(messages, model, **settings):
        calls.append(messages)
        return "reply"

    cache = tmp_path / "cache"
    cached = CachingClient(as_client(reply), cache)
    assert cached.send(MESSAGES, "m", max_tokens=5) == "reply"
    assert cached.send(MESSAGES, "m", max_tokens=5) == "reply"
    assert len(calls) == 1
    rerun = CachingClient(as_client(reply), cache)
    assert rerun.send(MESSAGES, "m", max_tokens=5) == "reply" and len(calls) == 1
    assert cached.send(MESSAGES, "m", max_tokens=6) == "reply" and len(calls) == 2
    assert cache.stat().st_mode & 0o077 == 0


def test_identical_requests_in_flight_make_one_call(tmp_path):
    started, release, calls, replies = threading.Event(), threading.Event(), [], []

    def reply(messages, model, **settings):
        calls.append(messages)
        started.set()
        release.wait(5)
        return "reply"

    cached = CachingClient(as_client(reply), tmp_path)
    threads = [
        threading.Thread(target=lambda: replies.append(cached.send(MESSAGES, "m", max_tokens=5)))
        for _ in range(3)
    ]
    for thread in threads:
        thread.start()
    started.wait(5)
    release.set()
    for thread in threads:
        thread.join(5)
    assert replies == ["reply"] * 3 and len(calls) == 1


def test_a_failed_request_is_not_cached(tmp_path):
    replies = [ConnectionError("down"), "reply"]

    def reply(messages, model, **settings):
        answer = replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    cached = CachingClient(as_client(reply), tmp_path)
    with pytest.raises(ConnectionError):
        cached.send(MESSAGES, "m", max_tokens=5)
    assert cached.send(MESSAGES, "m", max_tokens=5) == "reply"


def test_a_rerun_of_a_session_with_the_cache_makes_no_request(tmp_path):
    public = light(n_agents=3, n_rounds=3)
    first, again = asymmetric_model(public), asymmetric_model(public)
    for model, out in ((first, "a"), (again, "b")):
        client = CachingClient(as_client(model), tmp_path / "cache")
        Caller(Detector(CONFIG, client=client), tmp_path / out).run(public_input(public))
    assert first.calls and not again.calls
    a, b = (sorted(p.read_text() for p in (tmp_path / out).glob("*.result.json")) for out in "ab")
    assert a and a == b


def test_the_command_line_runs_with_a_config_and_writes_the_summary(tmp_path, monkeypatch):
    public = light(n_agents=3, n_rounds=3)
    inputs = tmp_path / "q0001.json"
    inputs.write_text(public_input(public).model_dump_json(), encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(
        '{"model": "m", "suspicious": {"lead": 1e9}, "malicious": {"lead": 1e9}}',
        encoding="utf-8",
    )
    model = asymmetric_model(public)
    monkeypatch.setattr(
        Detector, "default_client", staticmethod(lambda settings: as_client(model))
    )
    out = tmp_path / "runs"
    argv = [str(inputs), "--config", str(config), "--out", str(out), "--workers", "2"]
    monkeypatch.setattr(sys, "argv", ["caller.py", *argv, "--cache-dir", str(tmp_path / "c")])
    caller_module.main()
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text().splitlines()]
    assert [row["round"] for row in rows] == [1, 2, 3]
    assert set(rows[0]) == set(caller_module.SUMMARY_FIELDS)
    assert {row["trace_id"] for row in rows} == {public["session_id"]}
