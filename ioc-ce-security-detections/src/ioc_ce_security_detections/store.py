#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Writes the CE's output for a session to the OXP cognition store.

The request goes through ``oxp-client`` (``create_store_item``), which owns the base URL, TLS
settings and redirect policy. Failure reasons are status codes or class names only; payloads are
never logged.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID

import httpx
from oxp_client import Client
from oxp_client.api.v1 import (
    create_store_item_api_v1_cognition_store_store_post as create_store_item,
)
from oxp_client.models import StoreItemRequest, StoreMetadata
from oxp_client.types import UNSET

from ioc_ce_security_detections.config import Settings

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


def build_request(ce_id: str, session_id: str, events: Any) -> StoreItemRequest:
    """Raises ``ValueError`` when ``ce_id`` is not a UUID, as the store requires."""
    # The event schema has no MAS id, so metadata.mas_id is never set.
    trace_id = trace_id_from(events)
    return StoreItemRequest(
        ce_id=UUID(ce_id),
        namespace=STORE_NAMESPACE,
        key=STORE_KEY,
        value=example_output_value(),
        metadata=StoreMetadata(session_id=session_id, trace_id=trace_id or UNSET),
    )


async def store_output(client: Client, settings: Settings, body: StoreItemRequest) -> str | None:
    """Write the item. Returns None on success, else a short reason without URLs or payloads."""
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            response = await create_store_item.asyncio_detailed(client=client, body=body)
    except (TimeoutError, httpx.TimeoutException):
        return f"timeout after {settings.check_timeout_seconds:g}s"
    except httpx.HTTPError as exc:
        return f"connection error: {type(exc).__name__}"
    except Exception as exc:
        return f"unexpected error: {type(exc).__name__}"
    return None if response.status_code == 200 else f"HTTP {response.status_code}"
