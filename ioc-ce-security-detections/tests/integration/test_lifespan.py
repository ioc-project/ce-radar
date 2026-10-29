import asyncio
import time

import httpx
from fastapi.testclient import TestClient

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.state import HealthState


def settings(timeout=0.3):
    return Settings(
        _env_file=None,
        oxp_api_base_url="http://oxp.test",
        check_interval_seconds=30,
        check_timeout_seconds=timeout,
    )


async def fast_sleep(_delay):
    await asyncio.sleep(0.01)


def poll(client, predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get("/health").json()
        if predicate(body):
            return body
        time.sleep(0.01)
    raise AssertionError(f"condition not met, last body: {body}")


def test_outage_then_recovery_reflected_in_health():
    mode = {"up": True}

    def handler(request):
        return httpx.Response(200 if mode["up"] else 503)

    app = create_app(
        settings(), HealthState(), transport=httpx.MockTransport(handler), sleep=fast_sleep
    )
    with TestClient(app) as client:
        poll(client, lambda b: b["oxp"]["status"] == "reachable")
        mode["up"] = False
        body = poll(client, lambda b: b["oxp"]["status"] == "unreachable")
        assert body["status"] == "alive" and body["oxp"]["reason"] == "HTTP 503"
        mode["up"] = True
        poll(client, lambda b: b["oxp"]["status"] == "reachable")


def test_health_is_fast_while_a_check_hangs():
    async def handler(request):
        await asyncio.sleep(60)
        return httpx.Response(200)

    app = create_app(
        settings(timeout=30),
        HealthState(),
        transport=httpx.MockTransport(handler),
        sleep=fast_sleep,
    )
    with TestClient(app) as client:
        for _ in range(5):
            start = time.monotonic()
            r = client.get("/health")
            assert time.monotonic() - start < 1.0
            assert r.json()["oxp"]["status"] == "unknown"


def test_hung_check_is_recorded_as_timeout_failure():
    async def handler(request):
        await asyncio.sleep(60)
        return httpx.Response(200)

    app = create_app(
        settings(timeout=0.1),
        HealthState(),
        transport=httpx.MockTransport(handler),
        sleep=fast_sleep,
    )
    with TestClient(app) as client:
        body = poll(client, lambda b: b["oxp"]["status"] == "unreachable")
        assert body["oxp"]["reason"] == "timeout after 0.1s"


def test_shutdown_mid_check_cancels_and_releases_client():
    started = []

    async def handler(request):
        started.append(1)
        await asyncio.sleep(60)
        return httpx.Response(200)

    app = create_app(
        settings(timeout=30),
        HealthState(),
        transport=httpx.MockTransport(handler),
        sleep=fast_sleep,
    )
    with TestClient(app):
        deadline = time.monotonic() + 3
        while not started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert started
        checker = app.state.checker
    assert checker.client.get_async_httpx_client().is_closed


def test_service_starts_when_oxp_is_unreachable_at_startup():
    def handler(request):
        raise httpx.ConnectError("refused")

    app = create_app(
        settings(), HealthState(), transport=httpx.MockTransport(handler), sleep=fast_sleep
    )
    with TestClient(app) as client:
        body = poll(client, lambda b: b["oxp"]["status"] == "unreachable")
        assert body["status"] == "alive"
