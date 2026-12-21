#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""In-memory session store, shared by the callback (session lifecycle) and the checker (events).

Everything runs on one asyncio loop and no method awaits, so each call is atomic.
Event contents are held as received and are never logged.
"""

from __future__ import annotations

from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from ioc_radar.store_config import DEFAULT_ENFORCEMENT

STARTED = "topology.session.started"
COMPLETED = "topology.session.completed"

SessionState = Literal["running", "ended"]
DropKind = Literal["events", "sessions", "stale"]
DropHandler = Callable[[DropKind, int], None]


@dataclass(frozen=True)
class SessionLimits:
    """The limits one session runs with, fixed when its application's settings are chosen.

    ``source`` and ``reason`` say where they came from (see ``ioc_radar.session_settings``)."""

    max_events: int
    events_page_size: int
    index_delay_seconds: float
    max_running_age_seconds: float
    source: str = "server"
    reason: str = "no_application"
    # Agents always denied on LLM interactions, copied from the application's item (or the
    # server-wide value) when the session starts; fixed for the session's life.
    always_block_agents: frozenset[str] = frozenset()
    # Verdicts that get an agent denied (``enforcement.block_verdicts`` of the application's item,
    # else of ``default``); fixed for the session's life like the rest.
    block_verdicts: frozenset[str] = frozenset(DEFAULT_ENFORCEMENT["block_verdicts"])


@dataclass
class Session:
    id: str
    first_seen_at: datetime
    last_activity_at: datetime
    max_events: int
    state: SessionState = "running"
    ended_at: datetime | None = None
    # event_id of the newest stored event; the next request to SCOPE starts from it.
    cursor: str | None = None
    final_pending: bool = False
    # Earliest time the final request may be sent: SCOPE may still be indexing events until then.
    final_ready_at: datetime | None = None
    # Detection bookkeeping: the cursor and end state the last successful run covered.
    detected_cursor: str | None = None
    detected_ended: bool = False
    # True once the retention limit evicted an event: the session can no longer be detected.
    events_dropped: bool = False
    drop_reported: bool = False
    # Chosen once, from the session's application; None until then (the store's values apply).
    limits: SessionLimits | None = None
    # Our own receipt time of the end, so a late ``set_limits`` can recompute the final request.
    ended_received_at: datetime | None = None
    events: deque[dict[str, Any]] = field(init=False)

    def __post_init__(self) -> None:
        self.events = deque(maxlen=self.max_events)


class SessionStore:
    def __init__(
        self,
        max_ended_sessions: int = 1_000,
        max_events_per_session: int = 10_000,
        max_running_age_seconds: float = 86_400,
        *,
        index_delay_seconds: float = 0,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        on_drop: DropHandler | None = None,
    ) -> None:
        self._max_ended = max_ended_sessions
        self._max_events = max_events_per_session
        self._max_age = max_running_age_seconds
        self._index_delay = timedelta(seconds=index_delay_seconds)
        self._clock = clock
        self._on_drop = on_drop
        self._sessions: dict[str, Session] = {}
        # Ended session ids, oldest ended first: the eviction order.
        self._ended: OrderedDict[str, None] = OrderedDict()

    @property
    def running_count(self) -> int:
        return len(self._sessions) - len(self._ended)

    @property
    def ended_count(self) -> int:
        return len(self._ended)

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def resolve_id(self, session_id: str) -> str:
        """The id the session is stored under for an id a caller gave.

        Events carry ``<service_name>_<id>``; a caller may give the bare id. An id that is known
        is returned as is, else the one known session whose id ends with ``_<id>``; an unknown
        or ambiguous id comes back unchanged."""
        if session_id in self._sessions:
            return session_id
        suffix = f"_{session_id}"
        matches = [known for known in self._sessions if known.endswith(suffix)]
        return matches[0] if len(matches) == 1 else session_id

    def due_sessions(self) -> list[Session]:
        """Sessions to collect now: running ones, and ended ones whose final pass is ready."""
        now = self._clock()
        return [
            s
            for s in self._sessions.values()
            if s.state == "running" or (s.final_pending and self._final_ready(s, now))
        ]

    def final_ready(self, session_id: str) -> bool:
        """True when an ended session's final request may be sent (the index delay has passed)."""
        session = self._sessions.get(session_id)
        return session is not None and session.state == "ended" and self._final_ready(session)

    def apply_event(
        self, event_type: str, session_id: str | None, event_time: datetime | None = None
    ) -> bool:
        """Apply a session lifecycle event. Returns False when the event is not one."""
        if event_type not in (STARTED, COMPLETED) or not session_id:
            return False
        now = self._clock()
        session = self._sessions.get(session_id)
        if session is None:
            session = Session(session_id, now, now, self._max_events)
            self._sessions[session_id] = session
        if event_type == STARTED:
            # An ended session is never reopened: a session id is not reused.
            if session.state == "running":
                session.last_activity_at = now
            return True
        if session.state == "running":
            session.last_activity_at = now
            self._end(session, event_time or now)
        return True

    def set_limits(self, session_id: str, limits: SessionLimits) -> bool:
        """Fix the session's limits, once. Returns False when it is unknown or already has them.

        The event cap replaces the session's own; a cap below the events already held drops the
        oldest, as an overflow does. An ended session whose final request is still pending has
        the time of that request recomputed from its end with its own delay."""
        session = self._sessions.get(session_id)
        if session is None or session.limits is not None:
            return False
        session.limits = limits
        session.max_events = limits.max_events
        overflow = max(0, len(session.events) - limits.max_events)
        session.events = deque(session.events, maxlen=limits.max_events)
        if overflow:
            session.events_dropped = True
            self._dropped("events", overflow)
        if session.final_pending and session.ended_received_at is not None:
            session.final_ready_at = session.ended_received_at + timedelta(
                seconds=limits.index_delay_seconds
            )
        return True

    def add_events(self, session_id: str, events: list[dict[str, Any]]) -> int:
        """Append already validated events; returns how many were stored."""
        session = self._sessions.get(session_id)
        if session is None or not events:
            return 0
        overflow = max(0, len(session.events) + len(events) - session.max_events)
        session.events.extend(events)
        session.cursor = str(events[-1]["event_id"])
        session.last_activity_at = self._clock()
        if overflow:
            session.events_dropped = True
            self._dropped("events", overflow)
        return len(events)

    def mark_collected(self, session_id: str) -> None:
        session = self._sessions.get(session_id)
        if session is not None:
            session.final_pending = False

    def detection_due(self, session_id: str) -> bool:
        """True when the detector should run: events not yet covered by a run, or an ended
        session whose end (and so its filled gaps) is not. An ended session waits for its
        final collection, and a session that lost events is never due."""
        session = self._sessions.get(session_id)
        if session is None or session.cursor is None or session.events_dropped:
            return False
        if session.state == "running":
            return session.cursor != session.detected_cursor
        if session.final_pending:
            return False
        return session.cursor != session.detected_cursor or not session.detected_ended

    def mark_detected(self, session_id: str, *, cursor: str | None, ended: bool) -> None:
        """Record what a successful run covered; ``cursor`` and ``ended`` are as they were
        when its input was built."""
        session = self._sessions.get(session_id)
        if session is not None:
            session.detected_cursor = cursor
            session.detected_ended = ended

    def report_dropped(self, session_id: str) -> bool:
        """True the first time it is called for a session that lost events."""
        session = self._sessions.get(session_id)
        if session is None or not session.events_dropped or session.drop_reported:
            return False
        session.drop_reported = True
        return True

    def expire_stale(self, now: datetime | None = None) -> int:
        """End running sessions idle for longer than the maximum age; returns how many."""
        now = now or self._clock()
        stale = [
            s
            for s in self._sessions.values()
            if s.state == "running"
            and (now - s.last_activity_at).total_seconds() > self._max_age_of(s)
        ]
        for session in stale:
            self._end(session, now)
        if stale:
            self._dropped("stale", len(stale))
        return len(stale)

    def _max_age_of(self, session: Session) -> float:
        return session.limits.max_running_age_seconds if session.limits else self._max_age

    def _index_delay_of(self, session: Session) -> timedelta:
        if session.limits is not None:
            return timedelta(seconds=session.limits.index_delay_seconds)
        return self._index_delay

    def _final_ready(self, session: Session, now: datetime | None = None) -> bool:
        return session.final_ready_at is None or session.final_ready_at <= (now or self._clock())

    def _end(self, session: Session, ended_at: datetime) -> None:
        session.state = "ended"
        session.ended_at = ended_at
        session.final_pending = True
        # Our own receipt time, not the event's: it does not depend on the sender's clock.
        session.ended_received_at = self._clock()
        session.final_ready_at = session.ended_received_at + self._index_delay_of(session)
        self._ended[session.id] = None
        evicted = 0
        while len(self._ended) > self._max_ended:
            oldest, _ = self._ended.popitem(last=False)
            del self._sessions[oldest]
            evicted += 1
        if evicted:
            self._dropped("sessions", evicted)

    def _dropped(self, kind: DropKind, count: int) -> None:
        if self._on_drop is not None:
            self._on_drop(kind, count)
