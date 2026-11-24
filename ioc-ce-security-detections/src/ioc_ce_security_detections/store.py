#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Writes and reads the CE's items (``input``, ``state``, ``output``, ``history``) in the OXP
cognition store.

The request goes through ``oxp-client`` (``create_store_item``), which owns the base URL, TLS
settings and redirect policy. Failure reasons are status codes or class names only; payloads are
never logged.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
from oxp_client import Client
from oxp_client.api.v1 import (
    create_store_item_api_v1_cognition_store_store_post as create_store_item,
)
from oxp_client.api.v1 import (
    list_store_items_api_v1_cognition_store_store_get as list_store_items,
)
from oxp_client.models import StoreItem, StoreItemRequest, StoreMetadata
from oxp_client.types import UNSET

from ioc_ce_security_detections.config import Settings

# The OXP cognition store identifies an item by (namespace, key) alone and replaces an existing
# item on a repeated pair, whatever its ce_id or metadata. The identity therefore carries the kind
# of item (in the namespace) and the session (as the key): one item per kind and session.
STORE_NAMESPACE = "ioc.ce.security-detections"
STORE_KEY = "output"
INPUT_KEY = "input"
STATE_KEY = "state"
HISTORY_KEY = "history"
ITEM_KINDS = (INPUT_KEY, STATE_KEY, STORE_KEY, HISTORY_KEY)


def item_namespace(kind: str) -> str:
    """The namespace of one kind of item: ``ioc.ce.security-detections.<kind>``.

    Raises ``ValueError`` for a kind other than ``input``, ``state``, ``output`` and ``history``,
    so a typo
    can never write to a namespace of its own.
    """
    if kind not in ITEM_KINDS:
        raise ValueError(f"unknown store item kind: {kind!r}")
    return f"{STORE_NAMESPACE}.{kind}"


def trace_id_from(events: Any) -> str | None:
    """The trace id of the newest event that carries one."""
    for event in reversed(list(events)):
        correlation = event.get("correlation")
        trace_id = correlation.get("trace_id") if isinstance(correlation, dict) else None
        if isinstance(trace_id, str) and trace_id:
            return trace_id
    return None


def build_item(
    ce_id: str, session_id: str, kind: str, value: Any, trace_id: str | None
) -> StoreItemRequest:
    """One store item of ``kind`` (``input``, ``state``, ``output`` or ``history``) for the session.

    The namespace names the kind and the key is the session id, unchanged, so the item's
    identity in the store is per kind and session. Raises ``ValueError`` when ``ce_id`` is not a
    UUID or ``kind`` is unknown. The event schema has no MAS id, so ``metadata.mas_id`` is never
    set.
    """
    return StoreItemRequest(
        ce_id=UUID(ce_id),
        namespace=item_namespace(kind),
        key=session_id,
        value=value,
        metadata=StoreMetadata(session_id=session_id, trace_id=trace_id or UNSET),
    )


@dataclass(frozen=True)
class ItemRead:
    """``found`` is False for "nothing stored"; a non-None ``reason`` means the read failed."""

    value: Any | None = None
    found: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class StateRead:
    """``value`` is None for "no state stored"; a non-None ``reason`` means the read failed."""

    value: Any | None = None
    reason: str | None = None


def _newest(items: list[StoreItem]) -> StoreItem:
    # The store returns items in insertion order, so on a tie the later one wins.
    newest = items[0]
    for candidate in items[1:]:
        if candidate.timestamp >= newest.timestamp:
            newest = candidate
    return newest


async def read_item(
    client: Client, settings: Settings, ce_id: str, session_id: str, kind: str
) -> ItemRead:
    """The session's item of ``kind``: namespace of that kind, key = the session id.

    Reasons are status codes or class names only.
    """
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            response = await list_store_items.asyncio_detailed(
                client=client,
                ce_id=UUID(ce_id),
                namespace=item_namespace(kind),
                key=session_id,
                metadata_session_id=session_id,
            )
    except (TimeoutError, httpx.TimeoutException):
        return ItemRead(reason=f"timeout after {settings.check_timeout_seconds:g}s")
    except httpx.HTTPError as exc:
        return ItemRead(reason=f"connection error: {type(exc).__name__}")
    except Exception as exc:
        return ItemRead(reason=f"unexpected error: {type(exc).__name__}")
    items = response.parsed
    if response.status_code != 200 or not isinstance(items, list):
        return ItemRead(reason=f"HTTP {response.status_code}")
    if not items:
        return ItemRead()
    return ItemRead(value=_newest(items).value, found=True)


async def read_state_item(
    client: Client, settings: Settings, ce_id: str, session_id: str
) -> StateRead:
    """The session's ``state`` item (see ``read_item``)."""
    read = await read_item(client, settings, ce_id, session_id, STATE_KEY)
    return StateRead(value=read.value, reason=read.reason)


def append_history(history: Any, superseded: Any, limit: int) -> list[Any]:
    """``history`` plus ``superseded`` as the last entry, cut to the newest ``limit`` entries.

    A ``history`` that is not a list counts as empty. The input is never changed.
    """
    entries = list(history) if isinstance(history, list) else []
    entries.append(superseded)
    return entries[-limit:] if limit > 0 else []


async def write_item(client: Client, settings: Settings, body: StoreItemRequest) -> str | None:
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
