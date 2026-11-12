#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""POST callback that receives realtime client events from the event exporter."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.events import EventValidator, ValidationIssue
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.sessions import SessionStore

logger = logging.getLogger(__name__)


def _log_received(event: dict[str, Any]) -> None:
    # %r escapes control characters in client-supplied ids. input/output are never logged.
    logger.info(
        "Event received: type=%r session=%r source=%r",
        event["type"],
        event["session"]["id"],
        event["source"]["service_name"],
    )


def _event_time(event: dict[str, Any]) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(event["time"])
    except (KeyError, TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _reject(
    metrics: Metrics, status: int, reason: str, issues: list[ValidationIssue]
) -> JSONResponse:
    metrics.record_rejection(reason)
    logger.warning("Delivery rejected: reason=%s paths=%r", reason, [i.path for i in issues])
    body = {"status": "rejected", "reason": reason, "errors": [asdict(i) for i in issues]}
    return JSONResponse(body, status_code=status)


def is_json(content_type: str | None) -> bool:
    if not content_type:
        return False
    media = content_type.split(";", 1)[0].strip().lower()
    return media == "application/json" or (
        media.startswith("application/") and media.endswith("+json")
    )


async def read_capped(request: Request, limit: int) -> bytes | None:
    """The body, or None as soon as it is known to exceed ``limit`` bytes."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return None
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def register_callback(
    app: FastAPI,
    settings: Settings,
    validator: EventValidator,
    metrics: Metrics,
    sessions: SessionStore,
) -> None:
    @app.post(settings.callback_path)
    async def callback(request: Request) -> JSONResponse:
        if not is_json(request.headers.get("content-type")):
            return _reject(
                metrics,
                415,
                "unsupported_media_type",
                [ValidationIssue("", "content-type", "content type must be application/json")],
            )
        body = await read_capped(request, settings.max_body_bytes)
        if body is None:
            return _reject(
                metrics,
                413,
                "payload_too_large",
                [ValidationIssue("", "size", "body exceeds the maximum allowed size")],
            )
        if not body:
            return _reject(
                metrics, 400, "invalid_json", [ValidationIssue("", "json", "body is empty")]
            )
        try:
            event = json.loads(body)
        except ValueError:  # includes UnicodeDecodeError
            return _reject(
                metrics,
                400,
                "invalid_json",
                [ValidationIssue("", "json", "body is not valid JSON")],
            )
        if not isinstance(event, dict):
            return _reject(
                metrics,
                400,
                "invalid_json",
                [ValidationIssue("", "type", "body must be a JSON object")],
            )
        issues = validator.validate(event)
        if issues:
            return _reject(metrics, 422, "schema_violation", issues)
        metrics.record_event(event["type"])
        _log_received(event)
        sessions.apply_event(event["type"], event["session"]["id"], _event_time(event))
        return JSONResponse({"status": "accepted"})
