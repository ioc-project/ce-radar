#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""HTTP routes. Handlers read stored state only and never trigger a request to OXP."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import FastAPI, Response
from pydantic import BaseModel

from ioc_ce_security_detections.callback import register_callback
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.events import EventValidator
from ioc_ce_security_detections.metrics import CONTENT_TYPE, Metrics
from ioc_ce_security_detections.notification import register_notification
from ioc_ce_security_detections.sessions import SessionStore
from ioc_ce_security_detections.state import HealthState, OxpStatus


class OxpHealth(BaseModel):
    status: OxpStatus
    last_check_at: datetime | None
    reason: str | None


class HealthReport(BaseModel):
    status: Literal["alive"]
    oxp: OxpHealth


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
            oxp=OxpHealth(
                status=state.oxp_status,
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
