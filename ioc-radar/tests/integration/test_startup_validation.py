#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import pytest

from ioc_radar import main
from tests.conftest import SCHEMA_PATH

ENV = [
    "IOCCE_SCOPE_API_BASE_URL",
    "IOCCE_SCOPE_VERIFY_TLS",
    "IOCCE_CHECK_INTERVAL_SECONDS",
    "IOCCE_CHECK_TIMEOUT_SECONDS",
    "IOCCE_HOST",
    "IOCCE_PORT",
    "IOCCE_LOG_LEVEL",
    "IOCCE_EVENT_SCHEMA_PATH",
    "IOCCE_CALLBACK_PATH",
    "IOCCE_MAX_BODY_BYTES",
    "IOCCE_OUTPUT_HISTORY_LENGTH",
]


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no stray .env
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("IOCCE_EVENT_SCHEMA_PATH", str(SCHEMA_PATH))  # cwd is a tmp dir


@pytest.fixture
def served(monkeypatch):
    calls = []
    monkeypatch.setattr(main.uvicorn, "run", lambda app, **kw: calls.append((app, kw)))
    return calls


def test_invalid_config_exits_2_and_names_setting(monkeypatch, capsys, served):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://user:Sup3rS3cret@scope.test")
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "0")
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    out = capsys.readouterr()
    text = out.out + out.err
    assert "IOCCE_SCOPE_API_BASE_URL" in text
    assert "IOCCE_CHECK_INTERVAL_SECONDS" in text
    assert "Sup3rS3cret" not in text
    assert served == []


def test_missing_base_url_exits_2(capsys, served):
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    assert "IOCCE_SCOPE_API_BASE_URL" in capsys.readouterr().err
    assert served == []


def test_valid_config_is_used_by_server_and_checker(monkeypatch, served):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope.internal:9000/")
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "12")
    monkeypatch.setenv("IOCCE_CHECK_TIMEOUT_SECONDS", "3")
    monkeypatch.setenv("IOCCE_HOST", "127.0.0.1")
    monkeypatch.setenv("IOCCE_PORT", "9123")

    built = []

    class SpyChecker:
        client = None  # the SCOPE client the disposition service shares

        def __init__(self, settings, state, **kw):
            built.append(settings)

        def start(self):
            pass

        async def stop(self):
            pass

    monkeypatch.setattr(main, "ScopeChecker", SpyChecker)
    main.run()
    ((app, kw),) = served
    assert kw == {"host": "127.0.0.1", "port": 9123, "log_level": "info"}

    from fastapi.testclient import TestClient

    with TestClient(app):
        pass
    (s,) = built
    assert s.scope_api_base_url == "http://scope.internal:9000"
    assert s.check_interval_seconds == 12 and s.check_timeout_seconds == 3


def test_log_level_setting_reaches_root_logger_and_uvicorn(monkeypatch, served):
    import logging

    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope.internal:9000")
    monkeypatch.setenv("IOCCE_LOG_LEVEL", "WARNING")
    root = logging.getLogger()
    saved_level, saved_handlers = root.level, root.handlers[:]
    root.handlers.clear()  # basicConfig is a no-op when handlers exist (pytest adds some)
    try:
        main.run()
        assert root.level == logging.WARNING
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
    ((_, kw),) = served
    assert kw["log_level"] == "warning"


def test_invalid_log_level_exits_2(monkeypatch, capsys, served):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope.internal:9000")
    monkeypatch.setenv("IOCCE_LOG_LEVEL", "loud")
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    assert "IOCCE_LOG_LEVEL" in capsys.readouterr().err
    assert served == []


def test_invalid_output_history_length_exits_2_and_names_the_setting(monkeypatch, capsys, served):
    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope.test")
    monkeypatch.setenv("IOCCE_OUTPUT_HISTORY_LENGTH", "-1")
    with pytest.raises(SystemExit) as exc:
        main.run()
    assert exc.value.code == 2
    assert "IOCCE_OUTPUT_HISTORY_LENGTH" in capsys.readouterr().err
    assert served == []


def test_the_stored_default_outranks_the_environment_in_run(monkeypatch, served):
    from ioc_radar.store_config import LoadResult

    monkeypatch.setenv("IOCCE_SCOPE_API_BASE_URL", "http://scope.internal:9000")
    monkeypatch.setenv("IOCCE_CHECK_INTERVAL_SECONDS", "12")
    monkeypatch.setenv("IOCCE_GRPC_PORT", "50999")
    seen = {}

    async def stored(settings, ce_id, **_kw):
        seen["ce_id"] = ce_id
        return LoadResult(settings.model_copy(update={"check_interval_seconds": 2}), "stored")

    monkeypatch.setattr(main, "resolve_startup_settings", stored)
    built = []

    class SpyChecker:
        client = None  # the SCOPE client the disposition service shares

        def __init__(self, settings, state, **kw):
            built.append(settings)

        def start(self):
            pass

        async def stop(self):
            pass

    monkeypatch.setattr(main, "ScopeChecker", SpyChecker)
    main.run()
    ((app, _),) = served
    from fastapi.testclient import TestClient

    with TestClient(app):
        pass
    assert built[0].check_interval_seconds == 2  # not the environment's 12
    assert seen["ce_id"]  # the configured test id: registration is off
