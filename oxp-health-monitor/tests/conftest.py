from datetime import UTC, datetime

import pytest

from oxp_health_monitor.config import Settings
from oxp_health_monitor.state import CheckResult, HealthState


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
