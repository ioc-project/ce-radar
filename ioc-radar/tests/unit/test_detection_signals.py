#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The detection service tells ``OutputSignals`` when a session's output is stored
(specs/2026-12-18-evaluate-agent-verdict)."""

import httpx

from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.disposition import OutputSignals
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from tests.detection_fakes import CE_ID, SESSION, FakeDetector, FakeStore, debate


class Recording(OutputSignals):
    def __init__(self) -> None:
        super().__init__()
        self.notified: list[str] = []

    def notify(self, session_id: str) -> None:
        self.notified.append(session_id)
        super().notify(session_id)


def make(signals, store=None):
    store = store or FakeStore()
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    service = DetectionService(
        FakeDetector(),
        settings,
        Metrics(),
        StateCache(1_000_000),
        lambda: CE_ID,
        signals=signals,
    )
    return service, store, client


async def test_the_session_is_signalled_after_its_output_is_stored():
    signals = Recording()
    service, store, client = make(signals)
    assert await service.run(client, SESSION, debate(["a", "b"], 2), ended=False) == "ok"
    assert signals.notified == [SESSION]
    assert len(store.by_kind("output")) == 1


async def test_a_failed_output_write_does_not_signal():
    signals = Recording()
    store = FakeStore()
    store.fail_write["output"] = httpx.Response(500, text="boom")
    service, _, client = make(signals, store)
    assert await service.run(client, SESSION, debate(["a", "b"], 2), ended=False) == "failed"
    assert signals.notified == []


async def test_a_run_with_nothing_to_do_does_not_signal():
    signals = Recording()
    service, _, client = make(signals)
    assert await service.run(client, SESSION, debate(["a", "b"], 1), ended=False) == "skipped"
    assert signals.notified == []


async def test_a_service_without_signals_still_works():
    service, store, client = make(None)
    assert await service.run(client, SESSION, debate(["a", "b"], 2), ended=False) == "ok"
    assert len(store.by_kind("output")) == 1
