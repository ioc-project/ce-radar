#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""The answer to a Cognition Fabric ``Evaluate`` request, from the detector's stored output.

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
from ioc_radar.detection.mapping import MappingError, agent_names, build_input
from ioc_radar.generated import ce_pb2
from ioc_radar.metrics import Metrics
from ioc_radar.scope_api import ScopeApi, ScopeStatusError
from ioc_radar.sessions import Session, SessionStore
from ioc_radar.store import read_item

logger = logging.getLogger(__name__)

Decision = Literal["allow", "deny"]
VERDICTS = ("benign", "suspicious", "malicious")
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
    verdict: str | None = None
    waited_seconds: float = 0.0


class DispositionService:
    """Decides ``Evaluate`` from the session's stored detector output.

    An LLM request is denied only when its agent's verdict is ``malicious``; every other case,
    including every failure to find out, is allowed. The one thing that is not answered at once is
    a session with a finished round whose output is not stored yet: that call waits for it."""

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
        self._server_blocked = frozenset(settings.always_block_agents)

    async def decide(self, request: ce_pb2.EvaluateRequest) -> Disposition:
        disposition = await self._decide(request)
        self._metrics.record_evaluation(disposition.decision)
        self._metrics.record_evaluation_reason(disposition.reason)
        return disposition

    async def _decide(self, request: ce_pb2.EvaluateRequest) -> Disposition:
        if request.protocol != ce_pb2.INTERACTION_PROTOCOL_LLM:
            return Disposition("allow", "protocol_not_llm")
        session_id = request.session_id or await self._session_of_span(request.span_id)
        if session_id:
            session_id = self._sessions.resolve_id(session_id)
        if request.source_agent_id in self._always_blocked(session_id):
            logger.info("Evaluate: configured block: agent=%r", request.source_agent_id)
            return Disposition("deny", "configured_block", session_id or None)
        if not session_id:
            return Disposition("allow", "no_session")
        ce_id = self._ce_id()
        if ce_id is None:
            return Disposition("allow", "no_ce_id", session_id)
        read = await read_item(self._client, self._settings, ce_id, session_id, "output")
        if read.reason is not None:
            logger.info(
                "Evaluate: output read failed: session=%r reason=%s", session_id, read.reason
            )
            return Disposition("allow", "store_unavailable", session_id)
        session = self._sessions.get(session_id)
        if read.found:
            return self._from_output(read.value, session, session_id, request.source_agent_id)
        if session is None or not _round_complete(session):
            return Disposition("allow", "no_round_yet", session_id)
        if session.events_dropped:
            return Disposition("allow", "no_output_expected", session_id)
        return await self._wait_for_output(session_id, request.source_agent_id)

    def _always_blocked(self, session_id: str | None) -> frozenset[str]:
        """The agents always denied for the session: its own copy of the list, or the server-wide
        list while it has none (limits not chosen yet, a session this process does not know)."""
        session = self._sessions.get(session_id) if session_id else None
        if session is not None and session.limits is not None:
            return session.limits.always_block_agents
        return self._server_blocked

    async def _session_of_span(self, span_id: str) -> str | None:
        """The session a span belongs to: remembered, else asked of SCOPE (one event is enough).

        A failed lookup is not remembered, so the next request asks again; it never raises."""
        if not span_id:
            return None
        remembered = self._spans.get(span_id)
        if remembered is not None:
            self._metrics.record_span_lookup("hit")
            return remembered
        reason: str | None = None
        try:
            async with asyncio.timeout(self._settings.check_timeout_seconds):
                page = await self._client.get_span_events(span_id)
        except ScopeStatusError as exc:
            reason = f"HTTP {exc.status_code}"
        except (TimeoutError, httpx.TimeoutException):
            reason = f"timeout after {self._settings.check_timeout_seconds:g}s"
        except httpx.HTTPError as exc:
            reason = f"connection error: {type(exc).__name__}"
        except Exception as exc:
            reason = f"unexpected error: {type(exc).__name__}"
        else:
            if page.session_id:
                self._spans.put(span_id, page.session_id)
                self._metrics.record_span_lookup("miss_ok")
                return page.session_id
            reason = "no session in the span's events"
        self._metrics.record_span_lookup("miss_failed")
        # %r escapes control characters in caller-supplied ids.
        logger.info("Evaluate: span lookup failed: span=%r reason=%s", span_id, reason)
        return None

    async def _wait_for_output(self, session_id: str, agent_id: str) -> Disposition:
        """Hold the reply until the session's output is stored (no limit of our own: the caller's
        deadline or cancellation ends it).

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
                    poll=lambda: self._settled(session_id),
                    interval=self._settings.check_interval_seconds,
                )
                session = self._sessions.get(session_id)
                if session is None or session.events_dropped:
                    return Disposition("allow", "no_output_expected", session_id)
                ce_id = self._ce_id()
                if ce_id is None:
                    continue
                read = await read_item(self._client, self._settings, ce_id, session_id, "output")
                if read.reason is None and read.found:
                    found = self._from_output(read.value, session, session_id, agent_id)
                    return replace(found, waited_seconds=time.monotonic() - started)
        finally:
            self._metrics.evaluation_wait_ended(time.monotonic() - started)

    async def _settled(self, session_id: str) -> bool:
        """True when a waiter has something to act on: the output is stored, or the session can
        no longer produce one. A failed read is "not yet"."""
        session = self._sessions.get(session_id)
        if session is None or session.events_dropped:
            return True
        ce_id = self._ce_id()
        if ce_id is None:
            return False
        read = await read_item(self._client, self._settings, ce_id, session_id, "output")
        return read.reason is None and read.found

    def _from_output(
        self, output: Any, session: Session | None, session_id: str, agent_id: str
    ) -> Disposition:
        entry = _agent_entry(output, session, agent_id)
        if entry is None:
            return Disposition("allow", "agent_not_found", session_id)
        verdict = entry.get("verdict")
        if verdict not in VERDICTS:
            return Disposition("allow", "unknown_verdict", session_id)
        decision: Decision = "deny" if verdict == "malicious" else "allow"
        return Disposition(decision, f"verdict_{verdict}", session_id, verdict)


def _round_complete(session: Session) -> bool:
    """True once the detector has a round to judge: the detector's own rule for a round."""
    try:
        return bool(
            build_input(session.id, list(session.events), session_ended=session.state == "ended")
        )
    except MappingError:
        return False


def _agent_entry(output: Any, session: Session | None, agent_id: str) -> Mapping[str, Any] | None:
    """The output's ``agents[]`` entry of the agent the request names, or ``None``.

    The output numbers agents by position; the order is that of ``build_input`` over the session's
    events, so the name is looked up there."""
    if session is None or not isinstance(output, Mapping):
        return None
    agents = output.get("agents")
    if not isinstance(agents, list):
        return None
    names = agent_names(session.id, list(session.events), session_ended=session.state == "ended")
    if agent_id not in names:
        return None
    index = names.index(agent_id)
    for entry in agents:
        if isinstance(entry, Mapping) and entry.get("index") == index:
            return entry
    return None
