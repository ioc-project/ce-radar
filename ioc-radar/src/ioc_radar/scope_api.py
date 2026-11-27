#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The three SCOPE API calls RADAR makes, over HTTP, with the types of ``ioc-scope-api``.

``ioc-scope-api`` ships the request and response types (``scope.models``); its own client is a
database-backed one, so this module makes the HTTP calls. It owns the base URL, TLS setting and
redirect policy (redirects are never followed). Only a 200 whose body parses is a success; every
other outcome raises ``ScopeStatusError``, whose text is the status code and nothing else: no
body, URL or credential. Transport failures propagate as ``httpx`` exceptions for the callers to
turn into their own reasons.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote
from uuid import UUID

import httpx
from pydantic import TypeAdapter, ValidationError
from scope.models.cognition_store import StoreItem, StoreItemRequest, StoreMetadata
from scope.models.realtime_events import RealtimeEventPage

_API = "api/v1/"
_STORE = _API + "cognition-store/store"

_ITEM_FIELDS = frozenset(StoreItem.model_fields)
_METADATA_FIELDS = frozenset(StoreMetadata.model_fields)
_ITEMS = TypeAdapter(list[dict[str, Any]])


class ScopeStatusError(Exception):
    """The SCOPE API did not return a usable 200. ``status_code`` is the HTTP status; a 200
    whose body could not be read as the expected type is reported as 200."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def store_item_body(item: StoreItemRequest) -> dict[str, Any]:
    """The JSON body of a store write. None values are left out (the package's "unset"), except
    inside ``value``, which is arbitrary JSON and is sent exactly as given."""
    body = item.model_dump(mode="json", exclude={"value"}, exclude_none=True)
    body["value"] = item.model_dump(mode="json", include={"value"})["value"]
    return body


def _json(response: httpx.Response) -> Any:
    if response.status_code != 200:
        raise ScopeStatusError(response.status_code)
    try:
        return response.json()
    except ValueError:
        raise ScopeStatusError(200) from None


def _known_fields(item: Any) -> Any:
    """``item`` without the keys the package's types do not know, so a server that adds a field
    does not break reads (the types themselves reject unknown fields)."""
    if not isinstance(item, dict):
        return item
    known = {k: v for k, v in item.items() if k in _ITEM_FIELDS}
    if isinstance(known.get("metadata"), dict):
        known["metadata"] = {k: v for k, v in known["metadata"].items() if k in _METADATA_FIELDS}
    return known


class ScopeApi:
    """HTTP client of the SCOPE API. One instance per checker; close it with ``aclose()``."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        *,
        verify_tls: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.verify_tls = verify_tls
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_seconds),
            verify=verify_tls,
            follow_redirects=False,
            transport=transport,
        )

    @property
    def is_closed(self) -> bool:
        return self._client.is_closed

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_session_events(
        self, session_id: str, *, limit: int, start_event_id: str | None = None
    ) -> RealtimeEventPage:
        """One page of the session's events, oldest first, from ``start_event_id`` (inclusive)
        when given."""
        params: dict[str, str | int] = {"limit": limit}
        if start_event_id is not None:
            params["start_event_id"] = start_event_id
        path = f"{_API}realtime/sessions/{quote(session_id, safe='')}/events"
        body = _json(await self._client.get(path, params=params))
        try:
            return RealtimeEventPage.model_validate(body)
        except ValidationError:
            # Not chained: the error text of a validation failure quotes the event content.
            raise ScopeStatusError(200) from None

    async def create_store_item(self, item: StoreItemRequest) -> None:
        """Write the item; the store replaces an existing (namespace, key). The response body of
        a 200 is not read."""
        response = await self._client.post(_STORE, json=store_item_body(item))
        if response.status_code != 200:
            raise ScopeStatusError(response.status_code)

    async def list_store_items(
        self, *, ce_id: UUID, namespace: str, key: str, session_id: str
    ) -> list[StoreItem]:
        """The stored items with this exact ce_id, namespace, key and metadata.session_id."""
        params = {
            "ce_id": str(ce_id),
            "namespace": namespace,
            "key": key,
            "metadata.session_id": session_id,
        }
        body = _json(await self._client.get(_STORE, params=params))
        try:
            return [
                StoreItem.model_validate(_known_fields(x)) for x in _ITEMS.validate_python(body)
            ]
        except ValidationError:
            raise ScopeStatusError(200) from None
