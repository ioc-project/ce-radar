#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import threading

import httpx
import pytest
from oxp_client import Client

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.detection.cache import StateCache
from ioc_ce_security_detections.detection.service import DetectionService
from ioc_ce_security_detections.metrics import Metrics
from tests.detection_fakes import CE_ID, SESSION, FakeDetector, FakeStore, debate


def make(detector=None, store=None, *, ce_id=CE_ID, cache=None):
    detector = detector or FakeDetector()
    store = store or FakeStore()
    client = Client(
        base_url="http://oxp.test:8000",
        raise_on_unexpected_status=False,
        httpx_args={"transport": httpx.MockTransport(store)},
    )
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000")
    metrics = Metrics()
    cache = cache if cache is not None else StateCache(1_000_000)
    service = DetectionService(detector, settings, metrics, cache, lambda: ce_id)
    return service, detector, store, client, cache, metrics


async def run(service, client, events, *, ended=False, session=SESSION):
    return await service.run(client, session, events, ended=ended)


async def test_the_detector_gets_every_completed_round_and_the_result_goes_to_output():
    service, detector, store, client, *_ = make()
    assert await run(service, client, debate(["a", "b"], 3)) == "ok"
    request, state = detector.calls[0]
    assert request.n_rounds == 3 and request.session_id == SESSION and state is None
    assert store.by_key("output")[0]["value"] == {"verdict": "ok", "round": 3}


async def test_a_later_run_gets_all_rounds_again_not_only_the_new_ones():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    await run(service, client, debate(["a", "b"], 4))
    assert [c[0].n_rounds for c in detector.calls] == [2, 4]
    assert len(detector.calls[1][0].turns) == 8


async def test_no_complete_round_means_no_run_and_nothing_written():
    service, detector, store, client, *_ = make()
    assert await run(service, client, debate(["a", "b"], 1)) == "skipped"
    assert detector.calls == [] and store.items == [] and store.requests == []


async def test_the_input_is_written_before_the_detector_runs():
    store = FakeStore()
    detector = FakeDetector()
    original = detector.detect

    def spy(request, state=None):
        detector.seen_before = list(store.order)
        return original(request, state)

    detector.detect = spy
    service, _, _, client, *_ = make(detector, store)
    await run(service, client, debate(["a", "b"], 2))
    assert detector.seen_before == ["read:state", "input"]
    written = store.by_key("input")[0]["value"]
    assert written["session_id"] == SESSION and len(written["turns"]) == 4


async def test_the_items_carry_session_and_trace_ids():
    service, _, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    for key in ("input", "state", "output"):
        meta = store.by_key(key)[0]["metadata"]
        assert meta == {"session_id": SESSION, "trace_id": "0123456789abcdef0123456789abcdef"}


async def test_state_is_written_before_output_and_cached():
    service, _, store, client, cache, _ = make()
    await run(service, client, debate(["a", "b"], 2))
    assert store.order == ["read:state", "input", "state", "output"]
    assert store.by_key("state")[0]["value"] == {"observed": 2, "session_id": SESSION}
    assert cache.get(SESSION) is not None


async def test_a_cache_hit_passes_the_cached_state_and_does_not_read_the_store():
    service, detector, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    reads_before = [o for o in store.order if o.startswith("read:")]
    await run(service, client, debate(["a", "b"], 3))
    assert [o for o in store.order if o.startswith("read:")] == reads_before
    assert detector.calls[1][1].payload == {"observed": 2, "session_id": SESSION}


async def test_a_cache_miss_reads_the_state_from_the_store_by_session_id():
    first, _, store, client, *_ = make()
    await run(first, client, debate(["a", "b"], 2))
    # A fresh service with an empty cache, on the same store (a restart).
    second, detector, _, client2, *_ = make(store=store)
    await run(second, client2, debate(["a", "b"], 3))
    assert detector.calls[0][1] == {"observed": 2, "session_id": SESSION}
    assert store.order.count("read:state") == 2


async def test_an_empty_store_means_the_detector_starts_without_state():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    assert detector.calls[0][1] is None


async def test_the_state_of_one_session_is_not_used_for_another():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2, session="s1"), session="s1")
    await run(service, client, debate(["a", "b"], 2, session="s2"), session="s2")
    assert detector.calls[1][1] is None


async def test_detect_runs_in_a_worker_thread_and_does_not_block_the_event_loop():
    detector = FakeDetector()
    detector.block = threading.Event()
    service, _, _, client, *_ = make(detector)
    task = asyncio.create_task(run(service, client, debate(["a", "b"], 2)))
    for _ in range(100):  # the loop stays responsive while detect blocks
        await asyncio.sleep(0.01)
        if detector.calls:
            break
    ticks = 0
    for _ in range(5):
        await asyncio.sleep(0.01)
        ticks += 1
    assert ticks == 5 and not task.done()
    assert detector.thread_ids[0] != threading.get_ident()
    detector.block.set()
    assert await task == "ok"


async def test_with_no_ce_id_nothing_runs_is_stored_or_cached(caplog):
    service, detector, store, client, cache, _ = make(ce_id=None)
    with caplog.at_level("WARNING"):
        assert await run(service, client, debate(["a", "b"], 2)) == "skipped"
        assert await run(service, client, debate(["a", "b"], 3)) == "skipped"
    assert detector.calls == [] and store.requests == [] and cache.entries == 0
    assert sum("no CFN-issued CE id" in r.message for r in caplog.records) == 1


@pytest.mark.parametrize("key", ["input", "state", "output"])
async def test_the_run_records_a_success_metric(key):
    service, _, _, client, _, metrics = make()
    await run(service, client, debate(["a", "b"], 2))
    text = metrics.render().decode()
    assert 'detector_runs_total{outcome="success"} 1.0' in text
    assert f'cognition_store_writes_total{{key="{key}",outcome="success"}} 1.0' in text
