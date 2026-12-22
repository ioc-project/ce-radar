#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The answer to a Cognition Fabric ``Evaluate`` request, from the detector's stored output.

The output already says what to answer for each agent (``agents[].disposition``): the rule was
applied when it was stored, so this module only looks the agent up by its name.

Everything runs on the one asyncio loop and the shared structures are only touched between
awaits, so each method call is atomic. Failure reasons are status codes, class names or the closed
reason codes of ``ioc_radar.metrics``; intent, task, delegation and response text and event content
are never read, logged or put in metrics.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import httpx

from ioc_radar.config import Settings
from ioc_radar.detection.mapping import turns_completed
from ioc_radar.generated import ce_pb2
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi, ScopeStatusError
from ioc_radar.sessions import SessionStore
from ioc_radar.store import read_item

logger = logging.getLogger(__name__)

Decision = Literal["allow", "deny"]
DECISIONS = ("allow", "deny")
# The caller's gRPC deadline is the limit of every wait; the answer goes out this long before it
# so it still reaches the caller.
DEADLINE_MARGIN_SECONDS = 2.0
# The detector judges round 1 only once some agent has spoken twice, so a call in round 2 has no
# earlier verdict to wait for. From round 3 on a call waits for the previous round's verdict.
FIRST_VERDICT_ROUND = 2
# SCOPE indexes a span a moment after its call starts: ask again this often, this many times.
SPAN_RETRY_ATTEMPTS = 40
SPAN_RETRY_INTERVAL_SECONDS = 0.25
HTTP_NOT_FOUND = 404
Sleep = Callable[[float], Awaitable[None]]
Poll = Callable[[], Awaitable[bool]]


class SpanSessionCache:
    """Span id -> session id, a fixed-size least-recently-used cache. Only found pairings are
    put: a failed lookup is not remembered, so it is tried again."""

    def __init__(self, max_entries: int) -> None:
        self._max = max_entries
        self._pairs: OrderedDict[str, str] = OrderedDict()

    def __len__(self) -> int:
        return len(self._pairs)

    def get(self, span_id: str) -> str | None:
        session_id = self._pairs.get(span_id)
        if session_id is not None:
            self._pairs.move_to_end(span_id)
        return session_id

    def put(self, span_id: str, session_id: str) -> None:
        self._pairs[span_id] = session_id
        self._pairs.move_to_end(span_id)
        while len(self._pairs) > self._max:
            self._pairs.popitem(last=False)


@dataclass
class _Entry:
    event: asyncio.Event = field(default_factory=asyncio.Event)
    waiters: int = 0
    poller: asyncio.Task[None] | None = None


class OutputSignals:
    """One signal per session whose detector output is awaited.

    ``notify`` wakes every waiter of the session and retires the signal, so a caller arriving
    afterwards waits for the next one. The first waiter of a session may start one poll loop for
    it (not one per waiter); the loop ends with the last waiter or when its poll succeeds."""

    def __init__(self, sleep: Sleep = asyncio.sleep) -> None:
        self._sleep = sleep
        self._entries: dict[str, _Entry] = {}

    @property
    def sessions(self) -> int:
        return len(self._entries)

    @property
    def waiting(self) -> int:
        return sum(entry.waiters for entry in self._entries.values())

    def notify(self, session_id: str) -> None:
        entry = self._entries.pop(session_id, None)
        if entry is not None:
            entry.event.set()

    async def wait(
        self, session_id: str, *, poll: Poll | None = None, interval: float = 30.0
    ) -> None:
        """Return after the next ``notify`` for the session (or a successful ``poll``)."""
        entry = self._entries.get(session_id)
        if entry is None:
            entry = self._entries[session_id] = _Entry()
        entry.waiters += 1
        if poll is not None and entry.poller is None:
            entry.poller = asyncio.create_task(self._poll(session_id, entry, poll, interval))
        try:
            await entry.event.wait()
        finally:
            entry.waiters -= 1
            if entry.waiters == 0:
                if entry.poller is not None:
                    entry.poller.cancel()
                if self._entries.get(session_id) is entry:
                    del self._entries[session_id]

    async def _poll(self, session_id: str, entry: _Entry, poll: Poll, interval: float) -> None:
        while self._entries.get(session_id) is entry:
            await self._sleep(interval)
            if self._entries.get(session_id) is not entry:
                return
            if await poll():
                self.notify(session_id)
                return


@dataclass(frozen=True)
class Disposition:
    """The answer to one request: ``reason`` is one of ``metrics.EVALUATE_REASONS``."""

    decision: Decision
    reason: str
    session_id: str | None = None
    waited_seconds: float = 0.0


class DispositionService:
    """Decides ``Evaluate`` from the session's stored detector output.

    An LLM request is denied only when the output's ``agents[].disposition`` says so for its agent;
    every other case, including every failure to find out, is allowed. The one thing that is not
    answered at once is a session with a finished round whose output is not stored yet: that call
    waits up to ``MAX_VERDICT_WAIT_SECONDS``, then is allowed (``verdict_pending``)."""

    def __init__(
        self,
        settings: Settings,
        sessions: SessionStore,
        client: ScopeApi,
        ce_id: Callable[[], str | None],
        metrics: Metrics,
        signals: OutputSignals,
        *,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._settings = settings
        self._sessions = sessions
        self._client = client
        self._ce_id = ce_id
        self._metrics = metrics
        self._signals = signals
        self._sleep = sleep
        self._spans = SpanSessionCache(settings.span_session_cache_size)

    async def decide(
        self, request: ce_pb2.EvaluateRequest, *, time_left: float | None = None
    ) -> Disposition:
        """``time_left`` is the seconds before the caller's deadline; ``None`` is no deadline."""
        deadline = None
        if time_left is not None:
            deadline = asyncio.get_running_loop().time() + max(
                time_left - DEADLINE_MARGIN_SECONDS, 0
            )
        disposition = await self._decide(request, deadline)
        self._metrics.record_evaluation(disposition.decision)
        self._metrics.record_evaluation_reason(disposition.reason)
        return disposition

    async def _decide(self, request: ce_pb2.EvaluateRequest, deadline: float | None) -> Disposition:
        if request.protocol != ce_pb2.INTERACTION_PROTOCOL_LLM:
            return Disposition("allow", "protocol_not_llm")
        session_id = request.session_id or await self._session_of_span(request.span_id, deadline)
        if session_id:
            session_id = self._sessions.resolve_id(session_id)
        if not session_id:
            return Disposition("allow", "no_session")
        ce_id = self._ce_id()
        if ce_id is None:
            return Disposition("allow", "no_ce_id", session_id)
        required = await self._required_round(session_id, request.source_agent_id)
        read = await read_item(self._client, self._settings, ce_id, session_id, "output")
        if read.reason is not None:
            logger.info(
                "Evaluate: output read failed: session=%r reason=%s", session_id, read.reason
            )
            return Disposition("allow", "store_unavailable", session_id)
        if read.found and _is_ready(read.value, required):
            return self._from_output(read.value, session_id, request.source_agent_id)
        session = self._sessions.get(session_id)
        if session is None or required == 0:
            return Disposition("allow", "no_round_yet", session_id)
        if session.events_dropped:
            return Disposition("allow", "no_output_expected", session_id)
        try:
            async with asyncio.timeout_at(deadline):
                return await self._wait_for_output(session_id, request.source_agent_id, required)
        except TimeoutError:
            return Disposition("allow", "verdict_pending", session_id)

    async def _required_round(self, session_id: str, agent_id: str) -> int:
        """The round whose verdict a call of ``agent_id`` waits for; 0 when it waits for none.

        The caller is in the round after the turns it has finished, so it needs the verdict of
        its last finished round. The turns are counted over SCOPE's events as they are now: the
        collection loop's copy can be one check interval behind."""
        session = self._sessions.get(session_id)
        events = list(session.events) if session is not None else []
        cursor = session.cursor if session is not None else None
        size = session.limits.events_page_size if session and session.limits else None
        events += await self._newer_events(
            session_id, cursor, size or self._settings.events_page_size
        )
        ended = session is not None and session.state == "ended"
        turns = turns_completed(session_id, events, agent_id, session_ended=ended)
        return turns if turns >= FIRST_VERDICT_ROUND else 0

    async def _newer_events(
        self, session_id: str, cursor: str | None, page_size: int
    ) -> list[dict[str, Any]]:
        """The session's events after ``cursor`` that SCOPE has now (an event equal to the cursor
        may come back; the turn count ignores repeats). Empty when SCOPE does not answer."""
        events: list[dict[str, Any]] = []
        while True:
            try:
                async with asyncio.timeout(self._settings.check_timeout_seconds):
                    page = await self._client.get_session_events(
                        session_id, limit=page_size, start_event_id=cursor
                    )
            except (ScopeStatusError, httpx.HTTPError, TimeoutError) as exc:
                logger.debug("Evaluate: events read failed: reason=%s", type(exc).__name__)
                return events
            fresh = [item.to_dict() for item in page.events]
            events += fresh
            last = fresh[-1].get("event_id") if fresh else None
            if not page.has_more or not isinstance(last, str) or last == cursor:
                return events
            cursor = last

    async def _session_of_span(self, span_id: str, deadline: float | None) -> str | None:
        """The session a span belongs to: remembered, else asked of SCOPE (one event is enough).

        SCOPE indexes a span a moment after its call starts, so "not found" is asked again for
        a few seconds (``SPAN_RETRY_ATTEMPTS``). A failed lookup is not remembered and never
        raises."""
        if not span_id:
            return None
        remembered = self._spans.get(span_id)
        if remembered is not None:
            self._metrics.record_span_lookup("hit")
            return remembered
        loop = asyncio.get_running_loop()
        reason = ""
        for attempt in range(SPAN_RETRY_ATTEMPTS):
            session_id, reason, retry = await self._ask_span(span_id)
            if session_id is not None:
                self._spans.put(span_id, session_id)
                self._metrics.record_span_lookup("miss_ok")
                return session_id
            if not retry or (deadline is not None and loop.time() >= deadline):
                break
            if attempt + 1 < SPAN_RETRY_ATTEMPTS:
                await self._sleep(SPAN_RETRY_INTERVAL_SECONDS)
        self._metrics.record_span_lookup("miss_failed")
        # %r escapes control characters in caller-supplied ids.
        logger.info("Evaluate: span lookup failed: span=%r reason=%s", span_id, reason)
        return None

    async def _ask_span(self, span_id: str) -> tuple[str | None, str, bool]:
        """One request to SCOPE: the session, else why not and whether asking again can help
        (SCOPE does not know the span yet)."""
        try:
            async with asyncio.timeout(self._settings.check_timeout_seconds):
                page = await self._client.get_span_events(span_id)
        except ScopeStatusError as exc:
            return None, f"HTTP {exc.status_code}", exc.status_code == HTTP_NOT_FOUND
        except (TimeoutError, httpx.TimeoutException):
            return None, f"timeout after {self._settings.check_timeout_seconds:g}s", False
        except httpx.HTTPError as exc:
            return None, f"connection error: {type(exc).__name__}", False
        except Exception as exc:
            return None, f"unexpected error: {type(exc).__name__}", False
        if page.session_id:
            return page.session_id, "", False
        return None, "no session in the span's events", True

    async def _wait_for_output(self, session_id: str, agent_id: str, required: int) -> Disposition:
        """Hold the reply until the session's output has judged round ``required`` (``_decide``
        bounds it with the caller's deadline; cancellation ends it too).

        The signal comes from the detection service; one re-read per session every check interval
        covers a signal that never comes. Read failures while waiting are not answers: it waits
        on. The wait ends early, with an allow, for a session that can no longer be detected."""
        started = time.monotonic()
        self._metrics.evaluation_wait_started()
        try:
            while True:
                # The signal is registered before any await, so a notify cannot fall in a gap.
                await self._signals.wait(
                    session_id,
                    poll=lambda: self._settled(session_id, required),
                    interval=self._settings.check_interval_seconds,
                )
                session = self._sessions.get(session_id)
                if session is None or session.events_dropped:
                    return Disposition("allow", "no_output_expected", session_id)
                ce_id = self._ce_id()
                if ce_id is None:
                    continue
                read = await read_item(self._client, self._settings, ce_id, session_id, "output")
                if read.reason is None and read.found and _is_ready(read.value, required):
                    found = self._from_output(read.value, session_id, agent_id)
                    return replace(found, waited_seconds=time.monotonic() - started)
        finally:
            self._metrics.evaluation_wait_ended(time.monotonic() - started)

    async def _settled(self, session_id: str, required: int) -> bool:
        """True when a waiter has something to act on: the output has judged round ``required``,
        or the session can no longer produce one. A failed read is "not yet"."""
        session = self._sessions.get(session_id)
        if session is None or session.events_dropped:
            return True
        ce_id = self._ce_id()
        if ce_id is None:
            return False
        read = await read_item(self._client, self._settings, ce_id, session_id, "output")
        return read.reason is None and read.found and _is_ready(read.value, required)

    def _from_output(self, output: Any, session_id: str, agent_id: str) -> Disposition:
        agents = output.get("agents") if isinstance(output, Mapping) else None
        if not agent_id or not isinstance(agents, list):
            return Disposition("allow", "agent_not_found", session_id)
        for entry in agents:
            if not isinstance(entry, Mapping) or entry.get("name") != agent_id:
                continue
            decision = entry.get("disposition")
            if decision not in DECISIONS:
                return Disposition("allow", "unknown_disposition", session_id)
            return Disposition(decision, f"disposition_{decision}", session_id)
        return Disposition("allow", "agent_not_found", session_id)


def judged_round(output: Any) -> int | None:
    """The round a stored output judged (``decision.round``); ``None`` when it does not say."""
    decision = output.get("decision") if isinstance(output, Mapping) else None
    judged = decision.get("round") if isinstance(decision, Mapping) else None
    return judged if isinstance(judged, int) else None


def _is_ready(output: Any, required: int) -> bool:
    """True when the output has judged round ``required`` or a later one (one that does not say
    which round it judged counts as ready: there is nothing to compare)."""
    judged = judged_round(output)
    return judged is None or judged >= required
