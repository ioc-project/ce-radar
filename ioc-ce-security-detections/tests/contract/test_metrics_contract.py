import httpx
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from ioc_ce_security_detections.main import create_app


def names(text: str) -> set[str]:
    return {f.name for f in text_string_to_metric_families(text)}


def test_metrics_is_scrapeable_text_before_any_check(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        r = c.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert {"oxp_checks", "oxp_check_duration_seconds"} <= names(r.text)


def test_metrics_exposes_required_series_after_checks(settings, state):
    import time

    from ioc_ce_security_detections.state import HealthState  # noqa: F401

    async def fast_sleep(_):
        import asyncio

        await asyncio.sleep(0.01)

    app = create_app(
        settings,
        state,
        transport=httpx.MockTransport(lambda r: httpx.Response(200)),
        sleep=fast_sleep,
    )
    with TestClient(app) as c:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and "oxp_up" not in c.get("/metrics").text:
            time.sleep(0.01)
        text = c.get("/metrics").text
    assert {
        "oxp_checks",
        "oxp_check_duration_seconds",
        "oxp_up",
        "oxp_last_success_timestamp_seconds",
    } <= names(text)


def test_metrics_makes_no_outbound_call(settings, state, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("outbound call from /metrics")

    monkeypatch.setattr(httpx.AsyncClient, "send", boom)
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        assert c.get("/metrics").status_code == 200


@pytest.mark.parametrize("path", ["/metrics"])
def test_only_get_allowed(settings, state, path):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        assert c.post(path).status_code == 405
