#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Session event collection: each round asks SCOPE, through ``scope_api``, for the new events of
every running session and stores them per session. When a session has events the detector has
not covered, the detection service then runs over all of the session's events.

A request resumes from the newest stored event of the session (``start_event_id``), so only new
events are transferred. Every request that shows how SCOPE itself is doing also updates the health
state.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from scope_client.models import RealtimeEventPage

from ioc_radar.config import Settings
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi, ScopeStatusError
from ioc_radar.session_settings import SessionSettingsResolver
from ioc_radar.sessions import Session, SessionStore
from ioc_radar.state import CheckResult, HealthState

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]
RoundOutcome = Literal["ok", "partial", "failed", "idle"]


@dataclass(frozen=True)
class RoundSummary:
    sessions: int
    events: int
    outcome: RoundOutcome


class _SessionFailed(Exception):
    """One session could not be collected; the reason holds no URLs, payloads or credentials."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ScopeChecker:
    """Runs collection rounds sequentially, so they can never overlap, and owns the SCOPE client."""

    def __init__(
        self,
        settings: Settings,
        state: HealthState,
        *,
        sessions: SessionStore | None = None,
        metrics: Metrics | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        detection: DetectionService | None = None,
        session_settings: SessionSettingsResolver | None = None,
    ) -> None:
        self._settings = settings
        self._session_settings = session_settings
        self._detection = detection
        self._detection_failed = False
        self._stopping = False
        self._state = state
        self._sessions = sessions if sessions is not None else SessionStore()
        self._metrics = metrics
        self._sleep = sleep
        self._task: asyncio.Task[None] | None = None
        self._timeout = settings.check_timeout_seconds
        self.verify_tls = settings.scope_verify_tls
        self.client = ScopeApi(
            settings.scope_api_base_url,
            self._timeout,
            verify_tls=self.verify_tls,
            transport=transport,
        )

    async def run_round(self) -> RoundSummary:
        """Collect once for every due session. A failing session never stops the others."""
        self._sessions.expire_stale()
        due = [s.id for s in self._sessions.due_sessions()]
        stored = failed = 0
        for session_id in due:
            self._detection_failed = False
            try:
                stored += await self._collect(session_id)
                if self._detection_failed:
                    failed += 1
            except _SessionFailed as exc:
                failed += 1
                # %r escapes control characters in client-supplied ids.
                logger.warning("Collection failed: session=%r reason=%s", session_id, exc.reason)
        if not due:
            outcome: RoundOutcome = "idle"
        elif failed == 0:
            outcome = "ok"
        elif failed == len(due):
            outcome = "failed"
        else:
            outcome = "partial"
        summary = RoundSummary(len(due), stored, outcome)
        if self._metrics is not None:
            self._metrics.record_round(outcome)
        logger.debug(
            "Collection round: sessions=%d stored=%d outcome=%s", len(due), stored, outcome
        )
        return summary

    async def _collect(self, session_id: str) -> int:
        """Page through one session until it has caught up; returns the events stored.

        An ended session counts as collected only when a request sent after it ended, and after
        the assumed SCOPE indexing delay, has caught up, so every event produced up to its end
        has been asked for once SCOPE could return it.
        """
        stored_total = 0
        while True:
            session = self._sessions.get(session_id)
            if session is None:  # evicted while a request was in flight
                return stored_total
            sent_after_end = self._sessions.final_ready(session_id)
            page = await self._fetch(session_id, session.cursor, self._page_size(session))
            if page is not None:  # None: SCOPE has nothing for this session yet
                events, skipped = _usable_events(page, session_id, session.cursor)
                stored = self._sessions.add_events(session_id, events)
                stored_total += stored
                if events and session.limits is None:
                    await self._choose_limits(session_id, events)
                _log_collected(session_id, events)
                if self._metrics is not None:
                    self._metrics.record_collected(stored)
                    self._metrics.record_skipped(skipped)
                if page.has_more:
                    if stored == 0:  # no progress: stop rather than ask for the same page forever
                        return stored_total
                    continue
            current = self._sessions.get(session_id)
            if current is not None and current.state == "ended" and not sent_after_end:
                # It ended while that request was in flight. Ask once more, but only after the
                # indexing delay; until then the final pass stays pending for a later round.
                if self._sessions.final_ready(session_id):
                    continue
                return stored_total
            break
        self._sessions.mark_collected(session_id)
        await self._detect(session_id)
        return stored_total

    async def _detect(self, session_id: str) -> None:
        """Run the detector over all of the session's events when it has not covered them."""
        if self._detection is None or self._stopping:
            return
        session = self._sessions.get(session_id)
        if session is None:
            return
        if session.events_dropped:
            # The early rounds are gone, so the record cannot be rebuilt: say so once.
            if self._sessions.report_dropped(session_id):
                self._detection_failed = True
                if self._metrics is not None:
                    self._metrics.record_detection_failure("mapping")
                logger.warning("Detection skipped: session=%r reason=events_trimmed", session_id)
            return
        if not self._sessions.detection_due(session_id):
            logger.debug("Detection not due: session=%r state=%s", session_id, session.state)
            return
        cursor, ended = session.cursor, session.state == "ended"
        logger.debug(
            "Detection starting: session=%r events=%d ended=%s",
            session_id,
            len(session.events),
            ended,
        )
        outcome = await self._detection.run(
            self.client, session_id, list(session.events), ended=ended, limits=session.limits
        )
        logger.debug("Detection finished: session=%r outcome=%s", session_id, outcome)
        if outcome == "ok":
            self._sessions.mark_detected(session_id, cursor=cursor, ended=ended)
        elif outcome == "failed":
            self._detection_failed = True

    async def _choose_limits(self, session_id: str, events: list[dict[str, Any]]) -> None:
        """Fix the session's limits from its application, once; a lookup that failed leaves them
        unset, so the next round asks again. Never raises."""
        if self._session_settings is None:
            return
        limits = await self._session_settings.resolve(self.client, session_id, events)
        if limits is not None:
            self._sessions.set_limits(session_id, limits)

    def _page_size(self, session: Session) -> int:
        """The session's own page size once its limits are chosen, else the server-wide one."""
        if session.limits is not None:
            return session.limits.events_page_size
        return self._settings.events_page_size

    async def _fetch(
        self, session_id: str, cursor: str | None, page_size: int
    ) -> RealtimeEventPage | None:
        """One request to SCOPE. Returns None for "nothing yet", raises ``_SessionFailed``."""
        started = time.monotonic()
        page: RealtimeEventPage | None = None
        reachable = True  # False only for failures that say SCOPE itself is not answering
        reason: str | None = None
        try:
            # httpx timeouts are per phase; this enforces a total deadline.
            async with asyncio.timeout(self._timeout):
                page = await self.client.get_session_events(
                    session_id, limit=page_size, start_event_id=cursor
                )
        except ScopeStatusError as exc:
            if exc.status_code == 404 and cursor is None:
                pass  # a session SCOPE has not indexed yet
            else:
                reason = f"HTTP {exc.status_code}"
                # A 4xx is about this session: SCOPE answered, so it is not "unreachable".
                reachable = 400 <= exc.status_code < 500
        except (TimeoutError, httpx.TimeoutException):
            reason, reachable = f"timeout after {self._timeout:g}s", False
        except httpx.HTTPError as exc:
            # Class name only: exception messages may echo URLs or other input.
            reason, reachable = f"connection error: {type(exc).__name__}", False
        except Exception as exc:
            reason, reachable = f"unexpected error: {type(exc).__name__}", False

        result = CheckResult(
            checked_at=datetime.now(UTC),
            success=reachable,
            duration_seconds=time.monotonic() - started,
            reason=None if reachable else reason,
        )
        self._state.update(result)
        if self._metrics is not None:
            self._metrics.record(result)
        if reason is not None:
            raise _SessionFailed(reason)
        return page

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self.run_forever(), name="scope-checker")

    async def run_forever(self) -> None:
        while True:
            try:
                await self.run_round()
            except Exception:
                logger.exception("Unexpected error in collection round")
            await self._sleep(self._settings.check_interval_seconds)

    async def stop(self) -> None:
        """Cancel any running round and release the HTTP client.

        A detector call in flight gets ``IOCCE_DETECTOR_SHUTDOWN_SECONDS`` to finish, then it
        is abandoned and records nothing."""
        task, self._task = self._task, None
        self._stopping = True
        if task is not None and self._detection is not None:
            await self._detection.drain(self._settings.detector_shutdown_seconds)
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        await self.aclose()

    async def aclose(self) -> None:
        await self.client.aclose()


def _log_collected(session_id: str, events: list[dict[str, Any]]) -> None:
    if not logger.isEnabledFor(logging.DEBUG):
        return
    for event in events:
        # Identifiers only: input/output are never logged. %r escapes control characters.
        logger.debug(
            "Event collected: session=%r event_id=%r type=%r time=%r",
            session_id,
            event.get("event_id"),
            event.get("type"),
            event.get("time"),
        )


def _usable_events(
    page: RealtimeEventPage, session_id: str, cursor: str | None
) -> tuple[list[dict[str, Any]], int]:
    """The events to store, in order, and how many were skipped as malformed.

    The SCOPE bound is inclusive, so an event equal to the cursor comes back first and is dropped.
    """
    events = [item.to_dict() for item in page.events]
    if cursor is not None and events and events[0].get("event_id") == cursor:
        events = events[1:]
    if page.session_id != session_id:
        return [], len(events)
    usable = []
    for event in events:
        event_id = event.get("event_id")
        session = event.get("session")
        other_session = isinstance(session, dict) and session.get("id", session_id) != session_id
        if not isinstance(event_id, str) or not event_id or other_session:
            continue
        usable.append(event)
    return usable, len(events) - len(usable)
