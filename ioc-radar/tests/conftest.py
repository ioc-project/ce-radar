#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ioc_radar.config import Settings
from ioc_radar.events import EventValidator
from ioc_radar.main import create_app
from ioc_radar.state import CheckResult, HealthState

APP_DIR = Path(__file__).resolve().parents[1]
SCHEMA_PATH = APP_DIR / "schema" / "realtime-client-event.schema.json"
FIXTURES = Path(__file__).parent / "fixtures" / "events"


def fixture_files(kind: str) -> list[Path]:
    return sorted((FIXTURES / kind).glob("*.json"))


@pytest.fixture(autouse=True)
def _detector_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """IOCCE_DETECTOR_MODEL is required; tests that build Settings get a fixed one."""
    monkeypatch.setenv("IOCCE_DETECTOR_MODEL", "test-model")


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")


@pytest.fixture
def state() -> HealthState:
    return HealthState()


def make_result(success: bool, reason: str | None = None, duration: float = 0.05) -> CheckResult:
    return CheckResult(
        checked_at=datetime(2026, 10, 14, 12, 0, 30, tzinfo=UTC),
        success=success,
        duration_seconds=duration,
        reason=reason,
    )


@pytest.fixture(scope="session")
def validator() -> EventValidator:
    return EventValidator.load(SCHEMA_PATH)


@pytest.fixture
def callback_app(settings: Settings, state: HealthState, validator: EventValidator):  # type: ignore[no-untyped-def]
    return create_app(settings, state, run_checker=False, validator=validator)


@pytest.fixture
def client(callback_app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    with TestClient(callback_app) as c:
        yield c


@pytest.fixture(autouse=True)
def _no_stored_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """``main.run()`` reads the stored ``default`` at start; tests of it never reach a network.
    The store behaviour itself is tested through ``ioc_radar.store_config`` directly."""
    from ioc_radar import main
    from ioc_radar.store_config import LoadResult

    async def unchanged(settings, ce_id, **_kw):  # type: ignore[no-untyped-def]
        return LoadResult(settings, "stored")

    monkeypatch.setattr(main, "resolve_startup_settings", unchanged)
