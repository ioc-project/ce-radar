#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Writes and reads the CE's items (``input``, ``state``, ``output``, ``history``, ``config``) in
the SCOPE cognition store.

The requests go through ``scope_api``, which owns the base URL, TLS settings and redirect
policy. Failure reasons are status codes or class names only; payloads are never logged.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
from scope_client.models import StoreItem, StoreItemRequest, StoreMetadata
from scope_client.types import UNSET

from ioc_radar.config import Settings
from ioc_radar.scope_api import ScopeApi, ScopeStatusError

# The SCOPE cognition store identifies an item by (namespace, key) alone and replaces an existing
# item on a repeated pair, whatever its ce_id or metadata. The identity therefore carries the kind
# of item (in the namespace) and the session (as the key): one item per kind and session.
STORE_NAMESPACE = "ioc.ce.radar"
STORE_KEY = "output"
INPUT_KEY = "input"
STATE_KEY = "state"
HISTORY_KEY = "history"
CONFIG_KEY = "config"
ITEM_KINDS = (INPUT_KEY, STATE_KEY, STORE_KEY, HISTORY_KEY, CONFIG_KEY)


def item_namespace(kind: str) -> str:
    """The namespace of one kind of item: ``ioc.ce.radar.<kind>``.

    Raises ``ValueError`` for a kind other than ``input``, ``state``, ``output``, ``history`` and
    ``config``, so a typo can never write to a namespace of its own.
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
    ce_id: str,
    session_id: str,
    kind: str,
    value: Any,
    trace_id: str | None,
    mas_id: str | None = None,
    span_id: str | None = None,
) -> StoreItemRequest:
    """One store item of ``kind`` (``input``, ``state``, ``output`` or ``history``) for the session.

    The namespace names the kind and the key is the session id, unchanged, so the item's
    identity in the store is per kind and session. Raises ``ValueError`` when ``ce_id`` is not a
    UUID or ``kind`` is unknown. The event schema has no MAS id; ``mas_id`` and ``span_id`` are
    those of the session's ``session.start`` span (``ioc_radar.mas_id``); each is left out of the
    metadata when there is none.
    """
    return StoreItemRequest(
        ce_id=UUID(ce_id),
        namespace=item_namespace(kind),
        key=session_id,
        value=value,
        metadata=StoreMetadata(
            session_id=session_id,
            trace_id=trace_id or UNSET,
            mas_id=mas_id or UNSET,
            span_id=span_id or UNSET,
        ),
    )


def build_config_item(
    ce_id: str, key: str, value: Any, mas_id: str | None = None
) -> StoreItemRequest:
    """One ``config`` item: key ``default`` or a MAS id; no session, so no ``session_id`` metadata.

    ``mas_id`` is set on a per-application item only. Raises ``ValueError`` when ``ce_id`` is not
    a UUID.
    """
    return StoreItemRequest(
        ce_id=UUID(ce_id),
        namespace=item_namespace(CONFIG_KEY),
        key=key,
        value=value,
        metadata=StoreMetadata(mas_id=mas_id) if mas_id else UNSET,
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
    client: ScopeApi, settings: Settings, ce_id: str, session_id: str, kind: str
) -> ItemRead:
    """The session's item of ``kind``: namespace of that kind, key = the session id.

    Reasons are status codes or class names only.
    """
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            items = await client.list_store_items(
                ce_id=UUID(ce_id),
                namespace=item_namespace(kind),
                key=session_id,
                session_id=session_id,
            )
    except ScopeStatusError as exc:
        return ItemRead(reason=f"HTTP {exc.status_code}")
    except (TimeoutError, httpx.TimeoutException):
        return ItemRead(reason=f"timeout after {settings.check_timeout_seconds:g}s")
    except httpx.HTTPError as exc:
        return ItemRead(reason=f"connection error: {type(exc).__name__}")
    except Exception as exc:
        return ItemRead(reason=f"unexpected error: {type(exc).__name__}")
    if not items:
        return ItemRead()
    return ItemRead(value=_newest(items).value, found=True)


async def read_config_item(client: ScopeApi, settings: Settings, ce_id: str, key: str) -> ItemRead:
    """The ``config`` item with this key (``default`` or a MAS id).

    Reasons are status codes or class names only.
    """
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            items = await client.list_store_items(
                ce_id=UUID(ce_id), namespace=item_namespace(CONFIG_KEY), key=key
            )
    except ScopeStatusError as exc:
        return ItemRead(reason=f"HTTP {exc.status_code}")
    except (TimeoutError, httpx.TimeoutException):
        return ItemRead(reason=f"timeout after {settings.check_timeout_seconds:g}s")
    except httpx.HTTPError as exc:
        return ItemRead(reason=f"connection error: {type(exc).__name__}")
    except Exception as exc:
        return ItemRead(reason=f"unexpected error: {type(exc).__name__}")
    if not items:
        return ItemRead()
    return ItemRead(value=_newest(items).value, found=True)


async def read_state_item(
    client: ScopeApi, settings: Settings, ce_id: str, session_id: str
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


async def write_item(client: ScopeApi, settings: Settings, body: StoreItemRequest) -> str | None:
    """Write the item. Returns None on success, else a short reason without URLs or payloads."""
    try:
        async with asyncio.timeout(settings.check_timeout_seconds):
            await client.create_store_item(body)
    except ScopeStatusError as exc:
        return f"HTTP {exc.status_code}"
    except (TimeoutError, httpx.TimeoutException):
        return f"timeout after {settings.check_timeout_seconds:g}s"
    except httpx.HTTPError as exc:
        return f"connection error: {type(exc).__name__}"
    except Exception as exc:
        return f"unexpected error: {type(exc).__name__}"
    return None
