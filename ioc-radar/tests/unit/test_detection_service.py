#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import threading

import httpx
import pytest

from ioc_radar.belief_rogue_detector.contracts.configuration import DetectorConfig
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.store import item_namespace
from tests.detection_fakes import CE_ID, SESSION, FakeDetector, FakeStore, debate, state_doc

NO_AGENTS = {"agents": []}


def make(detector=None, store=None, *, ce_id=CE_ID, cache=None):
    detector = detector or FakeDetector()
    store = store or FakeStore()
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    metrics = Metrics()
    cache = cache if cache is not None else StateCache(1_000_000)
    service = DetectionService(detector, settings, metrics, cache, lambda: ce_id)
    return service, detector, store, client, cache, metrics


async def run(service, client, events, *, ended=False, session=SESSION):
    return await service.run(client, session, events, ended=ended)


async def test_the_detector_gets_every_completed_round_and_the_result_goes_to_output():
    service, detector, store, client, *_ = make()
    assert await run(service, client, debate(["a", "b"], 3)) == "ok"
    # One call per round; each carries the state the previous call returned.
    assert [call[0].round for call in detector.calls] == [1, 2, 3]
    assert all(call[0].session_id == SESSION for call in detector.calls)
    assert detector.calls[0][1] is None
    assert [call[1].payload["observed"] for call in detector.calls[1:]] == [1, 2]
    assert detector.calls[0][0].question is not None and detector.calls[1][0].question is None
    assert store.by_kind("output")[0]["value"] == {
        **{"verdict": "ok", "round": 3, "decision": {"round": 3}},
        **NO_AGENTS,
    }


async def test_a_later_run_sends_the_last_observed_round_again_then_only_the_new_ones():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    await run(service, client, debate(["a", "b"], 4))
    # Round 2 is resent (the detector answers it without model calls), rounds 3-4 are new.
    assert [c[0].round for c in detector.calls] == [1, 2, 2, 3, 4]
    assert all(len(c[0].turns) == 2 for c in detector.calls)


async def test_a_state_ahead_of_the_available_rounds_runs_nothing():
    service, detector, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 3))
    calls = len(detector.calls)
    assert await run(service, client, debate(["a", "b"], 2)) == "skipped"
    assert len(detector.calls) == calls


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
    written = store.by_kind("input")[0]["value"]
    assert written["session_id"] == SESSION and written["round"] == 2
    assert len(written["turns"]) == 2


async def test_the_items_carry_session_and_trace_ids():
    service, _, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    for key in ("input", "state", "output"):
        meta = store.by_kind(key)[0]["metadata"]
        assert meta == {
            "session_id": SESSION,
            "trace_id": "0123456789abcdef0123456789abcdef",
            "span_id": f"span-{SESSION}",
        }


async def test_state_is_written_before_output_and_cached():
    service, _, store, client, cache, _ = make()
    await run(service, client, debate(["a", "b"], 2))
    assert store.order == ["read:state", "input", "state", "read:output", "output"]
    assert store.by_kind("state")[0]["value"] == state_doc(2, SESSION)
    assert cache.get(SESSION) is not None


async def test_a_cache_hit_passes_the_cached_state_and_does_not_read_the_store():
    service, detector, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    reads_before = [o for o in store.order if o == "read:state"]
    await run(service, client, debate(["a", "b"], 3))
    assert [o for o in store.order if o == "read:state"] == reads_before
    assert detector.calls[2][1].payload == state_doc(2, SESSION)


async def test_a_cache_miss_reads_the_state_from_the_store_by_session_id():
    first, _, store, client, *_ = make()
    await run(first, client, debate(["a", "b"], 2))
    # A fresh service with an empty cache, on the same store (a restart).
    second, detector, _, client2, *_ = make(store=store)
    await run(second, client2, debate(["a", "b"], 3))
    assert detector.calls[0][1] == state_doc(2, SESSION)
    assert [call[0].round for call in detector.calls] == [2, 3]
    assert store.order.count("read:state") == 2


async def test_an_empty_store_means_the_detector_starts_without_state():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    assert detector.calls[0][1] is None


async def test_the_state_of_one_session_is_not_used_for_another():
    service, detector, _, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2, session="s1"), session="s1")
    await run(service, client, debate(["a", "b"], 2, session="s2"), session="s2")
    assert [call[1] for call in detector.calls if call[0].session_id == "s2"][0] is None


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


def seed_state(store, document, session=SESSION):
    store.items.append(
        {
            "ce_id": CE_ID,
            "namespace": item_namespace("state"),
            "key": session,
            "value": document,
            "metadata": {"session_id": session},
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )


def discards(metrics, reason):
    return f'detector_state_discards_total{{reason="{reason}"}} 1.0' in metrics.render().decode()


async def test_a_stored_state_of_an_earlier_protocol_is_discarded_and_the_session_restarts(caplog):
    store = FakeStore()
    old = {**state_doc(2, SESSION), "schema_version": "belief-rogue-detector-state/v13"}
    seed_state(store, old)
    service, detector, _, client, cache, metrics = make(store=store)
    with caplog.at_level("INFO"):
        assert await run(service, client, debate(["a", "b"], 3)) == "ok"
    assert detector.calls[0][1] is None
    assert store.by_kind("state")[-1]["value"]["schema_version"].endswith("-state/v1")
    assert store.by_kind("output")
    assert discards(metrics, "protocol")
    assert f"State discarded: session='{SESSION}' reason=protocol" in caplog.text
    assert "SECRET" not in caplog.text


async def test_a_cached_state_saved_under_another_configuration_is_discarded():
    detector = FakeDetector()
    service, detector, store, client, cache, metrics = make(detector)
    await run(service, client, debate(["a", "b"], 2))
    detector.config = DetectorConfig(model="test-model", claims=False)  # a setting changed
    await run(service, client, debate(["a", "b"], 3))
    assert detector.calls[2][1] is None  # round 1 again, from the whole trace
    assert [call[0].round for call in detector.calls[2:]] == [1, 2, 3]
    assert discards(metrics, "config")


@pytest.mark.parametrize("bad", ["not a document", {"observed": 2}, 7])
async def test_a_state_that_is_not_a_versioned_document_is_discarded_as_protocol(bad):
    store = FakeStore()
    seed_state(store, bad)
    service, detector, _, client, _, metrics = make(store=store)
    assert await run(service, client, debate(["a", "b"], 3)) == "ok"
    assert detector.calls[0][1] is None
    assert discards(metrics, "protocol")


async def test_a_cached_state_object_and_a_stored_mapping_with_an_equal_config_are_kept():
    service, detector, store, client, *_ = make()
    await run(service, client, debate(["a", "b"], 2))
    await run(service, client, debate(["a", "b"], 3))  # cache hit: a state object
    assert detector.calls[2][1] is not None
    second, detector2, _, client2, _, metrics = make(store=store)  # miss: a stored mapping
    await run(second, client2, debate(["a", "b"], 4))
    assert detector2.calls[0][1] is not None
    assert 'detector_state_discards_total{reason="config"} 0.0' in metrics.render().decode()


async def test_a_detect_error_with_a_compatible_state_stays_a_failure_and_keeps_the_state():
    service, detector, store, client, cache, metrics = make()
    await run(service, client, debate(["a", "b"], 2))
    written = len(store.writes_of("state"))
    detector.error = ValueError("rounds 1-2 changed after they were revealed")
    assert await run(service, client, debate(["a", "b"], 3)) == "failed"
    assert len(store.writes_of("state")) == written
    assert cache.get(SESSION) is not None
    assert not discards(metrics, "protocol") and not discards(metrics, "config")


async def test_a_successful_run_counts_the_debate_verdict_once_and_stores_the_result_as_is():
    detector = FakeDetector(verdict="malicious")
    service, detector, store, client, _, metrics = make(detector)
    await run(service, client, debate(["a", "b"], 2))
    assert 'detector_verdicts_total{verdict="malicious"} 1.0' in metrics.render().decode()
    assert store.by_kind("output")[0]["value"] == {
        **{"verdict": "ok", "round": 2, "decision": {"round": 2}},
        **NO_AGENTS,
    }


class _Registrar:
    """Records ``ensure`` calls; ``error`` makes it raise."""

    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, str | None]] = []
        self.error = error

    async def ensure(self, client, ce_id, mas_id):
        self.calls.append((ce_id, mas_id))
        if self.error:
            raise self.error
        return True


def make_with_registrar(registrar, store=None):
    store = store or FakeStore()
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    service = DetectionService(
        FakeDetector(),
        settings,
        Metrics(),
        StateCache(1_000_000),
        lambda: CE_ID,
        app_config=registrar,
    )
    return service, store, client


async def test_the_application_entry_is_ensured_after_the_mas_id_is_resolved():
    registrar = _Registrar()
    service, store, client = make_with_registrar(registrar)
    store.application_ids[SESSION] = "mas-9"
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    assert registrar.calls == [(CE_ID, "mas-9")]


async def test_no_mas_id_means_no_application_entry():
    registrar = _Registrar()
    service, _, client = make_with_registrar(registrar)
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    assert registrar.calls == []


async def test_a_failing_registrar_never_fails_the_detection_run(caplog):
    registrar = _Registrar(RuntimeError("secret detail"))
    service, store, client = make_with_registrar(registrar)
    store.application_ids[SESSION] = "mas-9"
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    assert store.by_kind("output")
    assert "secret detail" not in caplog.text


async def test_a_run_with_the_config_store_down_gives_the_same_output():
    from ioc_radar.store_config import ApplicationConfigRegistrar

    store = FakeStore()
    store.fail_read = {"config": httpx.Response(503)}
    store.fail_write = {"config": httpx.Response(503)}
    store.application_ids[SESSION] = "mas-9"
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    service, _, client = make_with_registrar(ApplicationConfigRegistrar(settings), store)
    assert await run(service, client, debate(["a", "b"], 2)) == "ok"
    assert store.by_kind("output")[0]["value"] == {
        **{"verdict": "ok", "round": 2, "decision": {"round": 2}},
        **NO_AGENTS,
    }
