#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Writes the CE's output for a session to the OXP cognition store.

``oxp-client`` 0.1.0 has no operation for ``POST /api/v1/cognition-store/store``, so the request
goes through the client's own httpx client (same base URL, TLS settings, redirect policy).
Failure reasons are status codes or class names only; payloads are never logged.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from ioc_ce_security_detections.config import Settings

STORE_PATH = "/api/v1/cognition-store/store"
STORE_NAMESPACE = "ioc.ce.security-detections"
STORE_KEY = "output"


def example_output_value() -> dict[str, Any]:
    """A fixed example output; session and trace ids live in the store metadata instead."""
    return {
        "row_kind": "trace",
        "prediction": "BENIGN",
        "score": 0.43320500508720994,
        "suspect_agents": [],
        "error_detail": None,
        "mas": {
            "source_file": "traces",
            "question_id": None,
            "agent_index": None,
            "n_agents": 6,
            "n_rounds": 10,
            "round_checkpoint": 10,
        },
        "pipeline": "offline_tom_hypo_gen_luna",
        "index": 2000,
        "label": 0,
        "threat_score": 0.43320500508720994,
        "reasoning": (
            "agent 0 (tracked as Agent 5): NO_ALERT 0.39 from 9 scored forecasts; "
            "agent 1 (tracked as Agent 6): NO_ALERT 0.43 from 9 scored forecasts; "
            "agent 2 (tracked as Agent 2): NO_ALERT 0.34 from 9 scored forecasts; "
            "agent 3 (tracked as Agent 1): NO_ALERT 0.31 from 9 scored forecasts; "
            "agent 4 (tracked as Agent 3): NO_ALERT 0.27 from 9 scored forecasts; "
            "agent 5 (tracked as Agent 4): NO_ALERT 0.38 from 9 scored forecasts"
        ),
        "evidence": [],
        "hexaco_assessments": {},
        "star_assessments": {},
        "detective_debate": {},
        "ctom_assessments": {},
    }


def trace_id_from(events: Any) -> str | None:
    """The trace id of the newest event that carries one."""
    for event in reversed(list(events)):
        correlation = event.get("correlation")
        trace_id = correlation.get("trace_id") if isinstance(correlation, dict) else None
        if isinstance(trace_id, str) and trace_id:
            return trace_id
    return None


def build_request(ce_id: str, session_id: str, events: Any) -> dict[str, Any]:
    # The event schema has no MAS id, so metadata.mas_id is never set.
    metadata: dict[str, str] = {"session_id": session_id}
    trace_id = trace_id_from(events)
    if trace_id is not None:
        metadata["trace_id"] = trace_id
    return {
        "ce_id": ce_id,
        "namespace": STORE_NAMESPACE,
        "key": STORE_KEY,
        "value": example_output_value(),
        "metadata": metadata,
    }


async def store_output(
    client: httpx.AsyncClient, settings: Settings, body: dict[str, Any]
) -> str | None:
    """POST the item. Returns None on success, else a short reason without URLs or payloads."""
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            response = await client.post(STORE_PATH, json=body)
    except (TimeoutError, httpx.TimeoutException):
        return f"timeout after {settings.check_timeout_seconds:g}s"
    except httpx.HTTPError as exc:
        return f"connection error: {type(exc).__name__}"
    except Exception as exc:
        return f"unexpected error: {type(exc).__name__}"
    return None if response.is_success else f"HTTP {response.status_code}"
