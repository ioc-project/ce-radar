#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The history item: the superseded detection results of a session, newest last (specs/011).

Runs against ``FakeStore``, which replaces an item on a repeated (namespace, key) like SCOPE.
The fake detector's result is ``{"verdict": "ok", "round": <rounds>}``, so a run over N rounds
produces the result with ``round == N``.
"""

import logging

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from tests.detection_fakes import CE_ID, SESSION, FakeDetector, FakeResult, FakeStore, debate

TRACE = "0123456789abcdef0123456789abcdef"


def build(length=10, store=None, *, detector=None, cache=None, metrics=None):
    store = store or FakeStore()
    detector = detector or FakeDetector()
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(
        _env_file=None, scope_api_base_url="http://scope.test:8000", output_history_length=length
    )
    metrics = metrics or Metrics()
    cache = cache if cache is not None else StateCache(1_000_000)
    service = DetectionService(detector, settings, metrics, cache, lambda: CE_ID)
    return service, store, client, metrics, detector


async def detect(service, client, rounds, session=SESSION):
    return await service.run(
        client, session, debate(["a", "b"], rounds, session=session), ended=False
    )


def result(rounds):
    """The stored output: the fake detector's result."""
    return {"verdict": "ok", "round": rounds, "decision": {"round": rounds}, "agents": []}


def history_of(store, session=SESSION):
    item = store.get("history", session)
    return None if item is None else item["value"]


def output_of(store, session=SESSION):
    return store.get("output", session)["value"]


def counter(metrics, name, **labels):
    for line in metrics.render().decode().splitlines():
        if line.startswith(name + "{") and all(f'{k}="{v}"' in line for k, v in labels.items()):
            return float(line.rsplit(" ", 1)[1])
    raise AssertionError(f"no series {name} {labels}")


# ---- US1: the superseded results are kept ----


async def test_the_first_detection_writes_no_history_and_reads_no_history():
    service, store, client, *_ = build()
    assert await detect(service, client, 2) == "ok"
    assert store.get("history", SESSION) is None
    assert output_of(store) == result(2)
    assert "read:history" not in store.order  # nothing superseded, nothing to read


async def test_a_second_detection_keeps_the_first_result_in_history():
    service, store, client, *_ = build()
    await detect(service, client, 2)
    await detect(service, client, 3)
    assert history_of(store) == [result(2)]
    assert output_of(store) == result(3)


async def test_history_lists_the_superseded_results_in_round_order():
    service, store, client, *_ = build()
    for rounds in (2, 3, 4):
        await detect(service, client, rounds)
    assert history_of(store) == [result(2), result(3)]
    assert output_of(store) == result(4)


async def test_sessions_never_change_each_others_history_or_output():
    service, store, client, *_ = build()
    for session in ("s1", "s2"):
        await detect(service, client, 2, session)
        await detect(service, client, 3, session)
    before = {kind: store.get(kind, "s2") for kind in ("output", "history")}
    await detect(service, client, 4, "s1")
    assert history_of(store, "s1") == [result(2), result(3)]
    assert {kind: store.get(kind, "s2") for kind in ("output", "history")} == before
    assert history_of(store, "s2") == [result(2)]


async def test_the_history_item_has_the_namespace_key_owner_and_metadata():
    service, store, client, *_ = build()
    await detect(service, client, 2)
    await detect(service, client, 3)
    item = store.get("history", SESSION)
    assert item["namespace"] == "ioc.ce.radar.history"
    assert item["key"] == SESSION
    assert item["ce_id"] == CE_ID
    assert item["metadata"] == {
        "session_id": SESSION,
        "trace_id": TRACE,
        "span_id": f"span-{SESSION}",
    }


async def test_each_run_writes_input_state_history_then_output():
    service, store, client, *_ = build()
    await detect(service, client, 2)
    store.order.clear()
    await detect(service, client, 3)
    writes = [o for o in store.order if not o.startswith("read:")]
    assert writes == ["input", "state", "history", "output"]
    assert store.order.index("read:output") < store.order.index("history")


async def test_the_history_is_read_from_the_store_so_it_survives_a_restart():
    service, store, client, *_ = build()
    await detect(service, client, 2)
    await detect(service, client, 3)
    fresh, _, client2, *_ = build(store=store, cache=StateCache(1_000_000))  # an empty cache
    await detect(fresh, client2, 4)
    assert history_of(store) == [result(2), result(3)]
    assert output_of(store) == result(4)


async def test_an_item_written_before_the_feature_starts_the_history_on_the_next_run():
    old, store, client, *_ = build(length=0)  # the previous behaviour: output only
    await detect(old, client, 2)
    assert store.get("history", SESSION) is None
    service, _, client2, *_ = build(store=store)
    await detect(service, client2, 3)
    assert history_of(store) == [result(2)]


async def test_a_run_with_no_new_round_writes_nothing_and_adds_no_history():
    service, store, client, _, detector = build()
    await detect(service, client, 2)
    store.order.clear()
    calls = len(detector.calls)
    assert await detect(service, client, 2) == "ok"
    assert store.order == ["read:output"]
    assert history_of(store) is None
    assert len(detector.calls) == calls


@pytest.mark.parametrize("session", ["a:b", "a/b", "a b", "history", "x" * 256])
async def test_any_session_id_is_the_history_key_unchanged(session):
    service, store, client, *_ = build()
    await detect(service, client, 2, session)
    await detect(service, client, 3, session)
    assert store.get("history", session)["key"] == session
    assert history_of(store, session) == [result(2)]


# ---- US2: the history stays bounded ----


async def test_length_three_over_six_runs_keeps_the_three_newest_superseded_results():
    service, store, client, *_ = build(length=3)
    for rounds in range(2, 8):
        await detect(service, client, rounds)
        assert len(history_of(store) or []) <= 3
    assert history_of(store) == [result(4), result(5), result(6)]
    assert output_of(store) == result(7)


async def test_length_one_keeps_only_the_last_superseded_result():
    service, store, client, *_ = build(length=1)
    for rounds in (2, 3, 4):
        await detect(service, client, rounds)
    assert history_of(store) == [result(3)]


async def test_the_default_length_is_ten():
    service, store, client, *_ = build(
        length=Settings(
            _env_file=None, scope_api_base_url="http://scope.test:8000"
        ).output_history_length
    )
    for rounds in range(2, 16):
        await detect(service, client, rounds)
    assert len(history_of(store)) == 10
    assert history_of(store)[-1] == result(14)


async def test_a_stored_history_longer_than_a_lowered_limit_is_cut_in_that_write():
    wide, store, client, *_ = build(length=5)
    for rounds in range(2, 8):
        await detect(wide, client, rounds)
    assert len(history_of(store)) == 5
    narrow, _, client2, *_ = build(length=2, store=store)
    await detect(narrow, client2, 8)
    assert history_of(store) == [result(6), result(7)]


async def test_length_zero_reads_and_writes_no_history_at_all():
    service, store, client, *_ = build(length=0)
    await detect(service, client, 2)
    await detect(service, client, 3)
    assert store.get("history", SESSION) is None
    assert store.order.count("read:output") == 0
    assert store.order.count("read:history") == 0
    assert [o for o in store.order if not o.startswith("read:")] == [
        "input", "state", "output", "input", "state", "output",
    ]  # fmt: skip


# ---- US3: a failing history never costs the result ----


async def two_rounds_stored(length=10):
    service, store, client, metrics, _ = build(length=length)
    await detect(service, client, 2)
    await detect(service, client, 3)
    return service, store, client, metrics


@pytest.mark.parametrize("kind", ["output", "history"])
@pytest.mark.parametrize(
    "failure",
    [httpx.Response(500), httpx.ReadTimeout("slow"), httpx.ConnectError("secret-host")],
    ids=["http-500", "timeout", "connection-error"],
)
async def test_a_failed_history_read_leaves_the_history_and_still_stores_output(kind, failure):
    service, store, client, metrics = await two_rounds_stored()
    before = store.get("history", SESSION)
    store.fail_read = {kind: failure}
    assert await detect(service, client, 4) == "ok"  # the outcome is not changed
    assert store.get("history", SESSION) == before  # not replaced, not shortened
    assert output_of(store) == result(4)  # the new output and state are stored
    assert store.get("state", SESSION)["value"]["observed"] == 4
    assert counter(metrics, "cognition_store_writes_total", key="history", outcome="failure") == 1
    assert counter(metrics, "detection_failures_total", stage="history_read") == 1


async def test_a_failed_history_write_still_stores_output_and_does_not_fail_the_run():
    service, store, client, metrics = await two_rounds_stored()
    store.fail_write["history"] = httpx.Response(500)
    assert await detect(service, client, 4) == "ok"
    assert output_of(store) == result(4)
    assert history_of(store) == [result(2)]  # as it was
    assert counter(metrics, "detection_failures_total", stage="store_history") == 1
    assert counter(metrics, "cognition_store_writes_total", key="history", outcome="failure") == 1


async def test_a_stored_history_that_is_not_an_array_is_replaced_by_a_valid_one(caplog):
    service, store, client, *_ = build()
    await detect(service, client, 2)
    store.put(
        {
            "ce_id": CE_ID,
            "namespace": "ioc.ce.radar.history",
            "key": SESSION,
            "value": {"not": "an array"},
            "metadata": {"session_id": SESSION},
        }
    )
    with caplog.at_level(logging.INFO):
        await detect(service, client, 3)
    assert history_of(store) == [result(2)]
    assert "History discarded" in caplog.text
    assert "an array" in caplog.text and "{" not in caplog.text  # the reason, not the value


async def test_a_failed_output_write_after_the_history_fails_the_run_and_the_retry_appends_again():
    service, store, client, *_ = await two_rounds_stored()
    store.fail_write["output"] = httpx.Response(500)
    assert await detect(service, client, 4) == "failed"  # history was written, output was not
    assert history_of(store) == [result(2), result(3)]
    assert output_of(store) == result(3)
    del store.fail_write["output"]
    assert await detect(service, client, 4) == "ok"  # the checker re-runs the failed session
    assert history_of(store) == [result(2), result(3), result(3)]  # the one accepted duplicate
    assert output_of(store) == result(4)


async def test_runs_that_replace_no_output_touch_no_history():
    service, store, client, _, detector = build()
    await detect(service, client, 2)
    await detect(service, client, 3)
    before = store.get("history", SESSION)
    detector.error = ValueError("boom")
    assert await detect(service, client, 4) == "failed"
    assert store.get("history", SESSION) == before
    assert output_of(store) == result(3)
    assert await service.run(client, SESSION, debate(["a", "b"], 1), ended=False) == "skipped"
    assert store.get("history", SESSION) == before


async def test_no_result_text_reaches_logs_or_metrics(caplog):
    class Secret(FakeDetector):
        def detect(self, request, state=None):
            response = super().detect(request, state)
            response.result = FakeResult(
                {"verdict": "ok", "explanation": f"SECRET-RESULT-{request.n_rounds}"}
            )
            return response

    service, store, client, metrics, _ = build(detector=Secret())
    store.fail_write["history"] = httpx.Response(500)
    with caplog.at_level(logging.DEBUG):
        for rounds in (2, 3, 4):
            await detect(service, client, rounds)
        store.fail_write.clear()
        store.fail_read = {"history": httpx.Response(500)}
        await detect(service, client, 5)
    assert "SECRET-RESULT" not in caplog.text
    assert "SECRET-RESULT" not in metrics.render().decode()
    labels = {
        line.split('key="')[1].split('"')[0]
        for line in metrics.render().decode().splitlines()
        if line.startswith("cognition_store_writes_total{")
    }
    assert labels == {"input", "state", "output", "history"}
    assert SESSION not in metrics.render().decode()
