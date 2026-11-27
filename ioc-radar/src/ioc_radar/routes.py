#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""HTTP routes. Handlers read stored state only and never trigger a request to SCOPE."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import FastAPI, Response
from pydantic import BaseModel

from ioc_radar.callback import register_callback
from ioc_radar.config import Settings
from ioc_radar.events import EventValidator
from ioc_radar.metrics import CONTENT_TYPE, Metrics
from ioc_radar.notification import register_notification
from ioc_radar.sessions import SessionStore
from ioc_radar.state import HealthState, ScopeStatus


class ScopeHealth(BaseModel):
    status: ScopeStatus
    last_check_at: datetime | None
    reason: str | None


class HealthReport(BaseModel):
    status: Literal["alive"]
    scope: ScopeHealth


def register_routes(
    app: FastAPI,
    state: HealthState,
    metrics: Metrics,
    *,
    settings: Settings | None = None,
    validator: EventValidator | None = None,
    sessions: SessionStore | None = None,
) -> None:
    @app.get("/health", response_model=HealthReport)
    def health() -> HealthReport:
        latest = state.latest
        return HealthReport(
            status="alive",
            scope=ScopeHealth(
                status=state.scope_status,
                last_check_at=latest.checked_at if latest else None,
                reason=latest.reason if latest else None,
            ),
        )

    @app.get("/metrics")
    def prometheus_metrics() -> Response:
        return Response(content=metrics.render(), media_type=CONTENT_TYPE)

    if settings is not None and settings.enable_notifications:
        register_notification(app, settings, metrics)

    if settings is not None and validator is not None:
        register_callback(
            app, settings, validator, metrics, sessions if sessions is not None else SessionStore()
        )
