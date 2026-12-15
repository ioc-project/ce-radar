#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""End to end with a fake SCOPE: two sessions of one new application and a restart leave exactly
one stored entry (US2; SC-003)."""

import httpx

from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.store_config import ApplicationConfigRegistrar
from tests.detection_fakes import CE_ID, FakeDetector, FakeStore, debate


def build(store: FakeStore):
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    service = DetectionService(
        FakeDetector(),
        settings,
        Metrics(),
        StateCache(1_000_000),
        lambda: CE_ID,
        app_config=ApplicationConfigRegistrar(settings),
    )
    return service, client


async def test_one_entry_per_application_across_sessions_and_restarts():
    store = FakeStore()
    store.application_ids.update({"s1": "mas-1", "s2": "mas-1", "s3": "mas-2"})
    service, client = build(store)
    for session in ("s1", "s2", "s3"):
        await service.run(client, session, debate(["a", "b"], 2, session=session), ended=False)
    restarted, client2 = build(store)
    await restarted.run(client2, "s1", debate(["a", "b"], 2, session="s1"), ended=False)

    entries = store.by_kind("config")
    assert sorted(i["key"] for i in entries) == ["mas-1", "mas-2"]
    assert all(i["metadata"] == {"mas_id": i["key"]} for i in entries)
    assert all(len(store.writes_of("config")) == 2 for _ in [0])


async def test_the_app_gives_its_detection_service_a_registrar():
    from ioc_radar.main import create_app

    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    app = create_app(
        settings,
        run_checker=True,
        detector=FakeDetector(),
        transport=httpx.MockTransport(FakeStore()),
    )
    async with app.router.lifespan_context(app):
        assert isinstance(app.state.checker._detection._app_config, ApplicationConfigRegistrar)
