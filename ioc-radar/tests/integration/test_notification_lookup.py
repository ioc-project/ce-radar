#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import logging
import time

import httpx
from fastapi.testclient import TestClient

from ioc_radar.config import Settings
from ioc_radar.main import create_app
from tests.fake_cfn import FakeCfn, sample_mas
from tests.fake_scope import FakeScope


def make_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "scope_api_base_url": "http://scope.test:8000",
        "cfn_url": "http://cfn.test:9002",
    } | overrides
    return Settings(**values)


def wait_for(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def post(client: TestClient, mas_id="mas-one"):
    return client.post("/notification", json={"event_type": "mas.updated", "mas_id": mas_id})


def make_app(cfn: FakeCfn, **overrides):
    return create_app(make_settings(**overrides), run_checker=False, cfn_transport=cfn.transport)


def test_summary_is_logged_after_a_lookup(caplog):
    cfn = FakeCfn(handler=lambda request: httpx.Response(200, json=sample_mas()))
    with caplog.at_level(logging.INFO), TestClient(make_app(cfn)) as client:
        assert post(client).status_code == 200
        assert wait_for(lambda: "Agents (2):" in caplog.text)
    (request,) = cfn.requests
    assert request.method == "GET"
    assert (
        str(request.url) == "http://cfn.test:9002/api/multi-agentic-systems/mas-one?metadata=true"
    )
    assert "secret-" not in caplog.text
    assert "mas.updated" in caplog.text


def test_mas_id_is_url_encoded():
    cfn = FakeCfn(handler=lambda request: httpx.Response(200, json=sample_mas()))
    with TestClient(make_app(cfn)) as client:
        post(client, "a/b ?c")
        assert wait_for(lambda: cfn.requests)
    assert cfn.requests[0].url.raw_path == b"/api/multi-agentic-systems/a%2Fb%20%3Fc?metadata=true"


def test_failing_lookup_still_answers_200_and_warns(caplog):
    replies = [
        httpx.Response(500, text="s3cr3t"),
        httpx.ConnectError("s3cr3t"),
        httpx.Response(200, text="not json s3cr3t"),
    ]
    for reply in replies:
        cfn = FakeCfn(post=[reply], handler=None)
        cfn._handler = lambda request, reply=reply: (
            (_ for _ in ()).throw(reply) if isinstance(reply, Exception) else reply
        )
        caplog.clear()
        with caplog.at_level(logging.INFO), TestClient(make_app(cfn)) as client:
            assert post(client).status_code == 200
            assert wait_for(lambda: "Notification lookup failed" in caplog.text)
        assert "s3cr3t" not in caplog.text


def test_response_does_not_wait_for_a_slow_lookup():
    async def slow(request):
        await asyncio.sleep(0.6)
        return httpx.Response(200, json=sample_mas())

    cfn = FakeCfn(handler=slow)
    with TestClient(make_app(cfn)) as client:
        started = time.monotonic()
        assert post(client).status_code == 200
        assert time.monotonic() - started < 0.4


def test_no_cfn_url_means_no_lookup():
    cfn = FakeCfn(handler=lambda request: httpx.Response(200, json=sample_mas()))
    with TestClient(make_app(cfn, cfn_url=None)) as client:
        assert post(client).status_code == 200
        time.sleep(0.2)
    assert cfn.requests == []


def test_non_string_mas_id_means_no_lookup():
    cfn = FakeCfn(handler=lambda request: httpx.Response(200, json=sample_mas()))
    with TestClient(make_app(cfn)) as client:
        assert client.post("/notification", json={"mas_id": 7}).status_code == 200
        time.sleep(0.2)
    assert cfn.requests == []


def test_never_requests_scope_and_counts_notifications():
    scope = FakeScope()
    cfn = FakeCfn(handler=lambda request: httpx.Response(200, json=sample_mas()))
    app = create_app(
        make_settings(),
        cfn_transport=cfn.transport,
        transport=httpx.MockTransport(scope),
        sleep=lambda s: asyncio.sleep(0.01),
    )
    with TestClient(app) as client:
        post(client)
        post(client)
        assert b"notifications_total 2.0" in client.get("/metrics").content
    assert scope.requests == [] and scope.stored == []


def test_shutdown_cancels_a_lookup_in_flight():
    async def hang(request):
        await asyncio.sleep(3600)

    cfn = FakeCfn(handler=hang)
    app = make_app(cfn)
    started = time.monotonic()
    with TestClient(app) as client:
        post(client)
        assert wait_for(lambda: len(cfn.requests) == 1)
    assert time.monotonic() - started < 3
    assert app.state.notification_tasks == set()
