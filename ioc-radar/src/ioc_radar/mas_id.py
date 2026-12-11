#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The MAS (application) id of a session, read from its ``session.start`` span.

The events carry no MAS id, but the Observe SDK stamps ``application_id`` on the session's
``session.start`` span. ``MasIdCache`` looks it up through the SCOPE API and remembers the answer
in a fixed-size least-recently-used cache, so a session checked recently is not looked up again.
Both an id and "this session has none" are remembered; a failed lookup is not, so it is tried
again. Everything runs on one asyncio loop and the cache is only touched between awaits, so each
call to ``get`` and ``put`` is atomic. Failure reasons are status codes or class names only.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from ioc_radar.scope_api import ScopeApi, ScopeStatusError

logger = logging.getLogger(__name__)

ATTRIBUTE = "application_id"


def plain_session_id(session_id: str, events: Sequence[Mapping[str, Any]]) -> str:
    """The session id without the ``<service_name>_`` prefix the events put in front of it.

    The prefix is the ``source.service_name`` of the session's events; an id without it is
    returned unchanged."""
    for event in events:
        source = event.get("source")
        name = source.get("service_name") if isinstance(source, Mapping) else None
        if isinstance(name, str) and name and session_id.startswith(f"{name}_"):
            return session_id[len(name) + 1 :]
    return session_id


def _application_id(spans: Sequence[Any]) -> str | None:
    for span in spans:
        attributes = span.span_attributes
        value = getattr(attributes, "additional_properties", {}).get(ATTRIBUTE)
        if isinstance(value, str) and value:
            return value
    return None


class MasIdCache:
    """Remembers up to ``max_entries`` sessions' MAS ids (``None`` for "no id")."""

    def __init__(self, max_entries: int, timeout_seconds: float) -> None:
        self._max_entries = max_entries
        self._timeout = timeout_seconds
        self._items: OrderedDict[str, str | None] = OrderedDict()
        self.lookups = 0

    @property
    def entries(self) -> int:
        return len(self._items)

    def _remember(self, session_id: str, mas_id: str | None) -> None:
        self._items[session_id] = mas_id
        self._items.move_to_end(session_id)
        while len(self._items) > self._max_entries:
            evicted, _ = self._items.popitem(last=False)
            logger.debug("MAS id evicted: session=%r", evicted)

    async def resolve(
        self, client: ScopeApi, session_id: str, events: Sequence[Mapping[str, Any]]
    ) -> str | None:
        """The session's MAS id, or None when it has none or the lookup failed. Never raises."""
        if session_id in self._items:
            self._items.move_to_end(session_id)
            logger.debug("MAS id cache hit: session=%r", session_id)
            return self._items[session_id]
        self.lookups += 1
        try:
            async with asyncio.timeout(self._timeout):
                response = await client.get_session_start_span(plain_session_id(session_id, events))
        except ScopeStatusError as exc:
            reason = f"HTTP {exc.status_code}"
        except (TimeoutError, httpx.TimeoutException):
            reason = f"timeout after {self._timeout:g}s"
        except httpx.HTTPError as exc:
            reason = f"connection error: {type(exc).__name__}"
        except Exception as exc:
            reason = f"unexpected error: {type(exc).__name__}"
        else:
            mas_id = _application_id(response.spans)
            self._remember(session_id, mas_id)
            logger.debug("MAS id looked up: session=%r found=%s", session_id, mas_id is not None)
            return mas_id
        logger.warning("MAS id lookup failed: session=%r reason=%s", session_id, reason)
        return None
