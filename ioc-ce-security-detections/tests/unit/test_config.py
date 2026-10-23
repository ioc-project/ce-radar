import pytest

from ioc_ce_security_detections.config import Settings

ENV_KEYS = [
    "IOCCE_OXP_API_BASE_URL",
    "IOCCE_OXP_VERIFY_TLS",
    "IOCCE_CHECK_INTERVAL_SECONDS",
    "IOCCE_CHECK_TIMEOUT_SECONDS",
    "IOCCE_HOST",
    "IOCCE_PORT",
]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def test_defaults(monkeypatch):
    monkeypatch.setenv("IOCCE_OXP_API_BASE_URL", "http://oxp:8000")
    s = Settings(_env_file=None)
    assert s.oxp_api_base_url == "http://oxp:8000"
    assert s.oxp_verify_tls is True
    assert s.check_interval_seconds == 30
    assert s.check_timeout_seconds == 10
    assert s.host == "0.0.0.0"
    assert s.port == 8080


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("IOCCE_OXP_API_BASE_URL", "https://oxp.example")
    monkeypatch.setenv("IOCCE_OXP_VERIFY_TLS", "false")
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "5")
    monkeypatch.setenv("IOCCE_CHECK_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("IOCCE_HOST", "127.0.0.1")
    monkeypatch.setenv("IOCCE_PORT", "9000")
    s = Settings(_env_file=None)
    assert s.oxp_verify_tls is False
    assert s.check_interval_seconds == 5
    assert s.check_timeout_seconds == 2.5
    assert s.host == "127.0.0.1"
    assert s.port == 9000


def test_base_url_has_no_default():
    with pytest.raises(Exception) as exc:
        Settings(_env_file=None)
    assert "oxp_api_base_url" in str(exc.value).lower()
