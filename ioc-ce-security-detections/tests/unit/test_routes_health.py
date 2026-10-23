import httpx
import pytest
from fastapi.testclient import TestClient

from ioc_ce_security_detections.main import create_app
from tests.conftest import make_result


@pytest.fixture
def client(settings, state):
    app = create_app(settings, state, run_checker=False)
    with TestClient(app) as c:
        yield c


def test_alive_and_unknown_before_first_check(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "alive",
        "oxp": {"status": "unknown", "last_check_at": None, "reason": None},
    }


def test_reachable_reports_time(client, state):
    state.update(make_result(True))
    body = client.get("/health").json()
    assert body["status"] == "alive"
    assert body["oxp"]["status"] == "reachable"
    assert body["oxp"]["last_check_at"].startswith("2026-10-14T12:00:30")
    assert body["oxp"]["reason"] is None


def test_unreachable_still_alive_with_reason(client, state):
    state.update(make_result(False, "HTTP 500"))
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "alive"
    assert body["oxp"]["status"] == "unreachable"
    assert body["oxp"]["reason"] == "HTTP 500"
    assert body["oxp"]["last_check_at"] is not None


def test_health_makes_no_outbound_call(settings, state, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("outbound call from /health")

    monkeypatch.setattr(httpx.AsyncClient, "send", boom)
    app = create_app(settings, state, run_checker=False)
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200
