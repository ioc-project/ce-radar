#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The SCOPE API calls RADAR makes, over HTTP, with the types of ``ioc-scope-client``.

``ioc-scope-client`` is the official client of the SCOPE API. This module uses its
``scope_client.Client`` as the holder of the HTTP client and its models (``to_dict`` /
``from_dict``) for every body; the generated parsers cast without checking types, so the fields
the check loop depends on are checked here. It owns the base URL, TLS setting and redirect policy
(redirects are never followed). The status is checked before a body is read, so a non-200 never
parses the body. Only a 200 whose body parses is a success for a read; a store write succeeds on a
200 and its body is not read. Every other outcome raises ``ScopeStatusError``, whose text is the
status code and nothing else: no body, URL or credential. Transport failures propagate as
``httpx`` exceptions for the callers to turn into their own reasons.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote
from uuid import UUID

import httpx
from scope_client import Client
from scope_client.models import (
    RealtimeEventPage,
    SessionSpansResponse,
    StoreItem,
    StoreItemRequest,
)

_API = "api/v1/"
_STORE = _API + "cognition-store/store"


class ScopeStatusError(Exception):
    """The SCOPE API did not return a usable 200. ``status_code`` is the HTTP status; a 200
    whose body could not be read as the expected type is reported as 200."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def _ok(response: httpx.Response) -> None:
    if response.status_code != 200:
        raise ScopeStatusError(response.status_code)


def _json(response: httpx.Response) -> Any:
    _ok(response)
    try:
        return response.json()
    except ValueError:
        raise ScopeStatusError(200) from None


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
        base = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=base,
            timeout=httpx.Timeout(timeout_seconds),
            verify=verify_tls,
            follow_redirects=False,
            transport=transport,
        )
        # The package client holds the one HTTP client; ``raise_on_unexpected_status`` stays off
        # because its exception text carries the response body.
        self._scope = Client(base_url=base, raise_on_unexpected_status=False)
        self._scope.set_async_httpx_client(self._client)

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
        body = _json(await self._scope.get_async_httpx_client().get(path, params=params))
        try:
            page = RealtimeEventPage.from_dict(body)
        except Exception:
            # Not chained: the text of a parse failure can quote the event content.
            raise ScopeStatusError(200) from None
        # The generated parser casts without checking; the paging fields drive the check loop.
        if not (isinstance(page.session_id, str) and isinstance(page.has_more, bool)):
            raise ScopeStatusError(200)
        return page

    async def get_span_events(self, span_id: str, *, limit: int = 1) -> RealtimeEventPage:
        """The events of one span; the page names the session the span belongs to.

        One event is enough to learn the session, so ``limit`` defaults to 1."""
        path = f"{_API}realtime/spans/{quote(span_id, safe='')}/events"
        body = _json(await self._scope.get_async_httpx_client().get(path, params={"limit": limit}))
        try:
            page = RealtimeEventPage.from_dict(body)
        except Exception:
            # Not chained: the text of a parse failure can quote the event content.
            raise ScopeStatusError(200) from None
        if not (isinstance(page.session_id, str) and isinstance(page.has_more, bool)):
            raise ScopeStatusError(200)
        return page

    async def get_session_start_span(self, plain_session_id: str) -> SessionSpansResponse:
        """The ``session.start`` span of the session (at most one span).

        The spans endpoint knows a session by the bare id the SDK was given, not by the
        service-prefixed id of its events."""
        params: dict[str, str | int] = {"spanTypes": "start", "limit": 1}
        path = f"{_API}sessions/{quote(plain_session_id, safe='')}/spans"
        body = _json(await self._scope.get_async_httpx_client().get(path, params=params))
        try:
            response = SessionSpansResponse.from_dict(body)
        except Exception:
            # Not chained: the text of a parse failure can quote span attributes.
            raise ScopeStatusError(200) from None
        if not isinstance(response.spans, list):
            raise ScopeStatusError(200)
        return response

    async def create_store_item(self, item: StoreItemRequest) -> None:
        """Write the item; the store replaces an existing (namespace, key). The response body of
        a 200 is not read."""
        response = await self._scope.get_async_httpx_client().post(_STORE, json=item.to_dict())
        _ok(response)

    async def list_store_items(
        self, *, ce_id: UUID, namespace: str, key: str, session_id: str | None = None
    ) -> list[StoreItem]:
        """The stored items with this exact ce_id, namespace, key and, when given,
        metadata.session_id (configuration items have no session)."""
        params = {"ce_id": str(ce_id), "namespace": namespace, "key": key}
        if session_id is not None:
            params["metadata.session_id"] = session_id
        body = _json(await self._scope.get_async_httpx_client().get(_STORE, params=params))
        try:
            if not isinstance(body, list):
                raise TypeError
            return [StoreItem.from_dict(x) for x in body]
        except Exception:
            raise ScopeStatusError(200) from None
