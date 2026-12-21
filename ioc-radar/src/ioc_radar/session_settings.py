#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The limits of a new session, chosen from its application's stored item.

The first time a session is collected, ``SessionSettingsResolver`` learns its MAS id (the shared
``MasIdCache``), reads that application's item of the ``config`` namespace and returns the four
per-session tunables: the item's value where it is usable, the server-wide value otherwise. The
three tunables that belong to the server as a whole are never taken from an item. The item is
only read, never written, and is read once per session. Every failure is a fallback, never an
exception; failure reasons are status codes or class names only and no item value, event
content or session text is logged.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ioc_radar.config import Settings
from ioc_radar.mas_id import MasIdCache
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.sessions import SessionLimits
from ioc_radar.store import ItemRead, read_config_item
from ioc_radar.store_config import DEFAULT_ENFORCEMENT, DEFAULT_KEY, parse_enforcement, parse_stored

logger = logging.getLogger(__name__)

# The item's field for each limit, in the order of ``SessionLimits``.
SESSION_FIELDS = (
    "max_events_per_session",
    "events_page_size",
    "event_index_delay_seconds",
    "running_session_max_age_seconds",
    "always_block_agents",
)


class SessionSettingsResolver:
    def __init__(
        self,
        settings: Settings,
        ce_id: Callable[[], str | None],
        mas_ids: MasIdCache,
        metrics: Metrics | None = None,
    ) -> None:
        self._settings = settings
        # Read at each call, so an id obtained later takes effect at once.
        self._ce_id = ce_id
        self._mas_ids = mas_ids
        self._metrics = metrics

    async def resolve(
        self, client: ScopeApi, session_id: str, events: Sequence[Mapping[str, Any]]
    ) -> SessionLimits | None:
        """The session's limits, or ``None`` when its application could not be looked up (try
        again later). Never raises."""
        try:
            return await self._resolve(client, session_id, events)
        except Exception as exc:
            return self._done(
                session_id,
                None,
                self._values(),
                "server",
                "store_unreachable",
                detail=f"unexpected error: {type(exc).__name__}",
            )

    async def _resolve(
        self, client: ScopeApi, session_id: str, events: Sequence[Mapping[str, Any]]
    ) -> SessionLimits | None:
        start_span = await self._mas_ids.resolve(client, session_id, events)
        if not self._mas_ids.known(session_id):
            return None  # the lookup failed; limits stay unset and the next round asks again
        mas_id = start_span.mas_id
        server = self._values()
        if not mas_id or mas_id == DEFAULT_KEY:
            return self._done(session_id, None, server, "server", "no_application")
        ce_id = self._ce_id()
        if ce_id is None:
            return self._done(session_id, mas_id, server, "server", "no_ce_id")
        read = await read_config_item(client, self._settings, ce_id, mas_id)
        server["block_verdicts"] = await self._block_verdicts(client, ce_id, read)
        if read.reason is not None:
            return self._done(
                session_id, mas_id, server, "server", "store_unreachable", detail=read.reason
            )
        if not read.found:
            return self._done(session_id, mas_id, server, "server", "no_item")
        stored = parse_stored(read.value, SESSION_FIELDS)
        if not stored.well_formed:
            return self._done(session_id, mas_id, server, "server", "invalid_item")
        # A field the item lacks takes the server value without complaint; an unusable one is
        # named in the log (never its value) and the item's other fields still apply.
        values = {**server, **stored.valid}  # the rule is no SESSION_FIELD: it stays as chosen
        if stored.invalid:
            return self._done(
                session_id, mas_id, values, "mixed", "invalid_value", fields=stored.invalid
            )
        return self._done(session_id, mas_id, values, "application", "item")

    def _values(self) -> dict[str, Any]:
        values = {name: getattr(self._settings, name) for name in SESSION_FIELDS}
        return {**values, "block_verdicts": DEFAULT_ENFORCEMENT["block_verdicts"]}

    async def _block_verdicts(self, client: ScopeApi, ce_id: str, app: ItemRead) -> list[str]:
        """The application's rule, else the general one of ``default``, else the built-in."""
        verdicts = _block_verdicts_of(app)
        if verdicts is None and app.reason is None:
            general = await read_config_item(client, self._settings, ce_id, DEFAULT_KEY)
            verdicts = _block_verdicts_of(general)
        return DEFAULT_ENFORCEMENT["block_verdicts"] if verdicts is None else verdicts

    def _done(
        self,
        session_id: str,
        mas_id: str | None,
        values: Mapping[str, Any],
        source: str,
        reason: str,
        *,
        fields: Sequence[str] = (),
        detail: str | None = None,
    ) -> SessionLimits:
        if self._metrics is not None:
            self._metrics.record_session_settings(source, reason)
        # %r escapes control characters in ids that come from clients.
        logger.log(
            logging.DEBUG if reason == "item" else logging.INFO,
            "Session settings: session=%r application=%r source=%s reason=%s fields=%s detail=%s",
            session_id,
            mas_id,
            source,
            reason,
            ",".join(fields) or "-",
            detail or "-",
        )
        return SessionLimits(
            max_events=values["max_events_per_session"],
            events_page_size=values["events_page_size"],
            index_delay_seconds=values["event_index_delay_seconds"],
            max_running_age_seconds=values["running_session_max_age_seconds"],
            source=source,
            reason=reason,
            always_block_agents=frozenset(values["always_block_agents"]),
            block_verdicts=frozenset(values["block_verdicts"]),
        )


def _block_verdicts_of(item: ItemRead) -> list[str] | None:
    """The usable ``enforcement.block_verdicts`` of a read config item, else ``None``."""
    state, rule = parse_enforcement(item.value if item.found else None)
    return rule["block_verdicts"] if state == "valid" and rule else None
