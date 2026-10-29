import asyncio
import logging

import httpx
import oxp_client
import pytest
from oxp_client.api.health import health_check_healthz_get

from ioc_ce_security_detections.checker import OxpChecker
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.state import HealthState


def make_checker(handler, base_url="http://oxp.test:8000", timeout=0.2):
    settings = Settings(
        _env_file=None,
        oxp_api_base_url=base_url,
        check_timeout_seconds=timeout,
        check_interval_seconds=1,
    )
    state = HealthState()
    checker = OxpChecker(settings, state, transport=httpx.MockTransport(handler))
    return checker, state


@pytest.fixture
async def closer():
    checkers = []
    yield checkers.append
    for c in checkers:
        await c.aclose()


async def test_200_is_success(closer):
    checker, state = make_checker(lambda r: httpx.Response(200, json={"status": "ok"}))
    closer(checker)
    result = await checker.run_once()
    assert result.success is True and result.reason is None
    assert state.oxp_status == "reachable"
    assert result.duration_seconds >= 0


@pytest.mark.parametrize("status", [500, 503, 404, 204, 302])
async def test_non_200_is_failure_with_status_reason(closer, status):
    headers = {"location": "http://login.test/"} if status == 302 else {}
    checker, state = make_checker(lambda r: httpx.Response(status, headers=headers))
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == f"HTTP {status}"
    assert state.oxp_status == "unreachable"


async def test_redirect_is_not_followed(closer):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.host == "oxp.test":
            return httpx.Response(302, headers={"location": "http://other.test/healthz"})
        return httpx.Response(200)

    checker, _ = make_checker(handler)
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert seen == ["http://oxp.test:8000/healthz"]


async def test_connect_error_reason_is_class_name_only(closer):
    def handler(request):
        raise httpx.ConnectError("secret-looking detail http://user:pw@host")

    checker, state = make_checker(handler)
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == "connection error: ConnectError"
    assert "pw" not in result.reason
    assert state.oxp_status == "unreachable"


async def test_slow_response_hits_total_deadline(closer):
    async def handler(request):
        await asyncio.sleep(5)
        return httpx.Response(200)

    checker, _ = make_checker(handler, timeout=0.05)
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == "timeout after 0.05s"
    assert result.duration_seconds < 1


async def test_httpx_timeout_is_failure(closer):
    def handler(request):
        raise httpx.ReadTimeout("slow")

    checker, _ = make_checker(handler, timeout=10)
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == "timeout after 10s"


async def test_unexpected_exception_is_failure_not_raised(closer):
    def handler(request):
        raise RuntimeError("boom")

    checker, _ = make_checker(handler)
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == "unexpected error: RuntimeError"


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("http://oxp.test:8000", "http://oxp.test:8000/healthz"),
        ("http://oxp.test:8000/", "http://oxp.test:8000/healthz"),
        ("https://gw.test/oxp", "https://gw.test/oxp/healthz"),
        ("https://gw.test/oxp/", "https://gw.test/oxp/healthz"),
    ],
)
async def test_request_goes_to_healthz(closer, base_url, expected):
    seen = []

    def handler(request):
        seen.append((request.method, str(request.url)))
        return httpx.Response(200)

    checker, _ = make_checker(handler, base_url=base_url)
    closer(checker)
    await checker.run_once()
    assert seen == [("GET", expected)]


async def test_failure_logs_one_warning_with_reason(closer, caplog):
    checker, _ = make_checker(lambda r: httpx.Response(500))
    closer(checker)
    with caplog.at_level(logging.DEBUG, logger="ioc_ce_security_detections"):
        await checker.run_once()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "HTTP 500" in warnings[0].getMessage()


async def test_success_logs_no_warning(closer, caplog):
    checker, _ = make_checker(lambda r: httpx.Response(200))
    closer(checker)
    with caplog.at_level(logging.DEBUG, logger="ioc_ce_security_detections"):
        await checker.run_once()
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


async def test_tls_verify_flag_is_passed_to_client(closer):
    settings = Settings(_env_file=None, oxp_api_base_url="https://oxp.test", oxp_verify_tls=False)
    checker = OxpChecker(
        settings, HealthState(), transport=httpx.MockTransport(lambda r: httpx.Response(200))
    )
    closer(checker)
    assert checker.verify_tls is False
    assert checker.client._verify_ssl is False


async def test_check_goes_through_oxp_client(closer, monkeypatch):
    calls = []
    original = health_check_healthz_get.asyncio_detailed

    async def spy(*, client):
        calls.append(client)
        return await original(client=client)

    monkeypatch.setattr(health_check_healthz_get, "asyncio_detailed", spy)
    checker, _ = make_checker(lambda r: httpx.Response(200))
    closer(checker)
    assert isinstance(checker.client, oxp_client.Client)
    await checker.run_once()
    assert calls == [checker.client]


async def test_library_error_reason_is_class_name_only(closer, monkeypatch):
    async def boom(*, client):
        raise oxp_client.errors.UnexpectedStatus(500, b"secret body http://user:pw@host")

    monkeypatch.setattr(health_check_healthz_get, "asyncio_detailed", boom)
    checker, _ = make_checker(lambda r: httpx.Response(200))
    closer(checker)
    result = await checker.run_once()
    assert result.success is False
    assert result.reason == "unexpected error: UnexpectedStatus"
    assert "secret" not in result.reason and "pw" not in result.reason


async def test_slow_response_returns_within_one_deadline(closer):
    async def handler(request):
        await asyncio.sleep(5)
        return httpx.Response(200)

    checker, _ = make_checker(handler, timeout=0.1)
    closer(checker)
    result = await checker.run_once()
    assert result.reason == "timeout after 0.1s"
    assert result.duration_seconds < 0.5
