#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.events import EventValidator
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.state import CheckResult, HealthState

APP_DIR = Path(__file__).resolve().parents[1]
SCHEMA_PATH = (
    APP_DIR.parent
    / "ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json"
)
FIXTURES = Path(__file__).parent / "fixtures" / "events"


def fixture_files(kind: str) -> list[Path]:
    return sorted((FIXTURES / kind).glob("*.json"))


@pytest.fixture(autouse=True)
def _detector_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """IOCCE_DETECTOR_MODEL is required; tests that build Settings get a fixed one."""
    monkeypatch.setenv("IOCCE_DETECTOR_MODEL", "test-model")


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000")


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
