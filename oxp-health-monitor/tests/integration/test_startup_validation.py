import pytest

from oxp_health_monitor import main

ENV = [
    "OXPMON_OXP_API_BASE_URL",
    "OXPMON_OXP_VERIFY_TLS",
    "OXPMON_CHECK_INTERVAL_SECONDS",
    "OXPMON_CHECK_TIMEOUT_SECONDS",
    "OXPMON_HOST",
    "OXPMON_PORT",
]


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no stray .env
    for k in ENV:
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def served(monkeypatch):
    calls = []
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    return calls


def test_invalid_config_exits_2_and_names_setting(monkeypatch, capsys, served):
    monkeypatch.setenv("OXPMON_OXP_API_BASE_URL", "http://user:Sup3rS3cret@oxp.test")
    monkeypatch.setenv("OXPMON_CHECK_INTERVAL_SECONDS", "0")
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    out = capsys.readouterr()
    text = out.out + out.err
    assert "OXPMON_OXP_API_BASE_URL" in text
    assert "OXPMON_CHECK_INTERVAL_SECONDS" in text
    assert "Sup3rS3cret" not in text
    assert served == []


def test_missing_base_url_exits_2(capsys, served):
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    assert "OXPMON_OXP_API_BASE_URL" in capsys.readouterr().err
    assert served == []


def test_valid_config_is_used_by_server_and_checker(monkeypatch, served):
    monkeypatch.setenv("OXPMON_OXP_API_BASE_URL", "http://oxp.internal:9000/")
    monkeypatch.setenv("OXPMON_CHECK_INTERVAL_SECONDS", "12")
    monkeypatch.setenv("OXPMON_CHECK_TIMEOUT_SECONDS", "3")
    monkeypatch.setenv("OXPMON_HOST", "127.0.0.1")
    monkeypatch.setenv("OXPMON_PORT", "9123")

    built = []

    class SpyChecker:
        def __init__(self, settings, state, **kw):
            built.append(settings)

        def start(self):
            pass

        async def stop(self):
            pass

    monkeypatch.setattr(main, "OxpChecker", SpyChecker)
    main.run()
    ((app, kw),) = served
    assert kw == {"host": "127.0.0.1", "port": 9123}

    from fastapi.testclient import TestClient

    with TestClient(app):
        pass
    (s,) = built
    assert s.oxp_api_base_url == "http://oxp.internal:9000"
    assert s.check_interval_seconds == 12 and s.check_timeout_seconds == 3
