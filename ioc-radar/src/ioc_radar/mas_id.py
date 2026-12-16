#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The MAS (application) id and span id of a session, read from its ``session.start`` span.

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
from typing import Any, NamedTuple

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


class StartSpan(NamedTuple):
    """What the ``session.start`` span says: the MAS id (``None`` when it has no
    ``application_id``) and the span's own id (``None`` when the session has no such span)."""

    mas_id: str | None = None
    span_id: str | None = None


def _start_span(spans: Sequence[Any]) -> StartSpan:
    for span in spans:
        attributes = span.span_attributes
        value = getattr(attributes, "additional_properties", {}).get(ATTRIBUTE)
        span_id = span.span_id if isinstance(span.span_id, str) and span.span_id else None
        return StartSpan(value if isinstance(value, str) and value else None, span_id)
    return StartSpan()


class MasIdCache:
    """Remembers up to ``max_entries`` sessions' start-span facts (all ``None`` for "none")."""

    def __init__(self, max_entries: int, timeout_seconds: float) -> None:
        self._max_entries = max_entries
        self._timeout = timeout_seconds
        self._items: OrderedDict[str, StartSpan] = OrderedDict()
        self.lookups = 0

    @property
    def entries(self) -> int:
        return len(self._items)

    def _remember(self, session_id: str, found: StartSpan) -> None:
        self._items[session_id] = found
        self._items.move_to_end(session_id)
        while len(self._items) > self._max_entries:
            evicted, _ = self._items.popitem(last=False)
            logger.debug("MAS id evicted: session=%r", evicted)

    def known(self, session_id: str) -> bool:
        """True when the session has an answer, including "no application id". False before a
        lookup and after a failed one."""
        return session_id in self._items

    async def resolve(
        self, client: ScopeApi, session_id: str, events: Sequence[Mapping[str, Any]]
    ) -> StartSpan:
        """The session's start span facts; all ``None`` when it has none or the lookup failed.
        Never raises."""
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
            found = _start_span(response.spans)
            self._remember(session_id, found)
            logger.debug(
                "MAS id looked up: session=%r found=%s", session_id, found.mas_id is not None
            )
            return found
        logger.warning("MAS id lookup failed: session=%r reason=%s", session_id, reason)
        return StartSpan()
