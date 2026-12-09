#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import httpx

from ioc_radar.detection import service as service_module
from ioc_radar.detection.mapping import MappingError
from ioc_radar.store import item_namespace
from tests.detection_fakes import FakeDetector, FakeStore, debate
from tests.unit.test_detection_service import make, run


def counted(metrics, stage: str) -> bool:
    return f'detection_failures_total{{stage="{stage}"}} 1.0' in metrics.render().decode()


async def test_a_mapping_error_skips_the_session_counts_mapping_and_writes_nothing(monkeypatch):
    def boom(*args, **kwargs):
        raise MappingError("R3")

    monkeypatch.setattr(service_module, "build_input", boom)
    service, detector, store, client, cache, metrics = make()
    assert await run(service, client, debate(["a", "b"], 2)) == "failed"
    assert detector.calls == [] and store.requests == [] and cache.entries == 0
    assert counted(metrics, "mapping")


async def test_a_detector_error_writes_no_state_or_output_and_keeps_the_old_ones():
    service, detector, store, client, cache, metrics = make()
    await run(service, client, debate(["a", "b"], 2))
    old_state = store.by_kind("state")[0]
    old_output = store.by_kind("output")[0]
    detector.error = RuntimeError("model unavailable")
    assert await run(service, client, debate(["a", "b"], 3)) == "failed"
    assert store.by_kind("state") == [old_state] and store.by_kind("output") == [old_output]
    assert cache.get("debate-1").payload["observed"] == 2
    assert counted(metrics, "detect")
    assert 'detector_runs_total{outcome="failure"} 1.0' in metrics.render().decode()


async def test_a_refusal_of_the_stored_state_counts_and_overwrites_nothing(caplog):
    first, _, store, client, *_ = make()
    await run(first, client, debate(["a", "b"], 2))
    detector = FakeDetector()
    detector.error = ValueError("state covers rounds the request revises: SECRET-QUESTION")
    second, _, _, client2, _, metrics = make(detector, store)  # empty cache: reads the store
    before = list(store.items)
    with caplog.at_level("DEBUG"):
        assert await run(second, client2, debate(["a", "b"], 3)) == "failed"
    for kind in ("state", "output"):
        assert store.by_kind(kind) == [i for i in before if i["namespace"] == item_namespace(kind)]
    assert counted(metrics, "detect")
    assert "SECRET" not in caplog.text and "ValueError" in caplog.text


async def test_a_failed_state_read_skips_the_session_rather_than_starting_empty():
    store = FakeStore()
    store.fail_read = httpx.Response(503)
    service, detector, _, client, cache, metrics = make(store=store)
    assert await run(service, client, debate(["a", "b"], 2)) == "failed"
    assert detector.calls == [] and store.by_kind("input") == [] and cache.entries == 0
    assert counted(metrics, "state_read")


async def test_a_state_write_failure_still_writes_output_and_keeps_the_state_cached():
    store = FakeStore()
    store.fail_write["state"] = httpx.Response(500)
    service, _, _, client, cache, metrics = make(store=store)
    assert await run(service, client, debate(["a", "b"], 2)) == "failed"
    assert store.by_kind("state") == [] and len(store.by_kind("output")) == 1
    assert cache.get("debate-1").payload["observed"] == 2
    assert counted(metrics, "store_state")


async def test_an_input_write_failure_does_not_stop_the_run():
    store = FakeStore()
    store.fail_write["input"] = httpx.ConnectError("secret-host")
    service, detector, _, client, _, metrics = make(store=store)
    assert await run(service, client, debate(["a", "b"], 2)) == "failed"
    assert len(detector.calls) == 2  # rounds 1 and 2
    assert len(store.by_kind("state")) == 1 and len(store.by_kind("output")) == 1
    assert counted(metrics, "store_input")


async def test_an_output_write_failure_is_counted_and_the_state_is_kept():
    store = FakeStore()
    store.fail_write["output"] = httpx.Response(500)
    service, _, _, client, cache, metrics = make(store=store)
    assert await run(service, client, debate(["a", "b"], 2)) == "failed"
    assert len(store.by_kind("state")) == 1 and store.by_kind("output") == []
    assert counted(metrics, "store_output") and cache.entries == 1


async def test_a_retry_after_a_failed_write_reuses_the_cached_state():
    store = FakeStore()
    store.fail_write["output"] = httpx.Response(500)
    service, detector, _, client, *_ = make(store=store)
    await run(service, client, debate(["a", "b"], 2))
    del store.fail_write["output"]
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    # Same rounds: round 2 is sent again with the cached state, and no round is repeated before it.
    assert [c[0].round for c in detector.calls] == [1, 2, 2]
    assert detector.calls[2][1].payload["observed"] == 2
    assert len(store.by_kind("output")) == 1


async def test_failure_logs_carry_stage_and_reason_but_never_content(caplog):
    store = FakeStore()
    store.fail_write["state"] = httpx.Response(500)
    service, detector, _, client, *_ = make(store=store)
    with caplog.at_level("DEBUG"):
        await run(service, client, debate(["a", "b"], 2))
    assert "stage=store_state reason=HTTP 500" in caplog.text
    assert "SECRET" not in caplog.text
