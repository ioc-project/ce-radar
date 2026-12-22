#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime, timedelta

import pytest

from ioc_radar.sessions import (
    COMPLETED,
    STARTED,
    SessionLimits,
    SessionStore,
)

T0 = datetime(2026, 10, 30, 12, 0, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def drops() -> list[tuple[str, int]]:
    return []


@pytest.fixture
def store(clock, drops) -> SessionStore:
    return SessionStore(
        max_ended_sessions=3,
        max_events_per_session=5,
        max_running_age_seconds=100,
        clock=clock,
        on_drop=lambda kind, n: drops.append((kind, n)),
    )


def event(n: int) -> dict:
    return {"event_id": f"e{n:04d}", "type": "llm.started"}


# ---- transitions (data-model.md) ----


def test_started_creates_a_running_session(store, clock):
    assert store.apply_event(STARTED, "s1") is True
    s = store.get("s1")
    assert s.state == "running"
    assert s.first_seen_at == T0 and s.last_activity_at == T0
    assert s.ended_at is None and s.cursor is None and s.final_pending is False
    assert (store.running_count, store.ended_count) == (1, 0)


def test_completed_creates_an_ended_session_pending_a_final_collection(store, clock):
    store.apply_event(COMPLETED, "s1", T0 - timedelta(seconds=5))
    s = store.get("s1")
    assert s.state == "ended" and s.final_pending is True
    assert s.ended_at == T0 - timedelta(seconds=5)
    assert (store.running_count, store.ended_count) == (0, 1)


def test_completed_ends_a_running_session(store, clock):
    store.apply_event(STARTED, "s1")
    clock.advance(10)
    store.apply_event(COMPLETED, "s1", clock.now)
    s = store.get("s1")
    assert s.state == "ended" and s.ended_at == clock.now and s.final_pending is True
    assert s.first_seen_at == T0
    assert (store.running_count, store.ended_count) == (0, 1)


def test_started_on_a_running_session_changes_nothing_but_activity(store, clock):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(1)])
    clock.advance(5)
    store.apply_event(STARTED, "s1")
    s = store.get("s1")
    assert s.state == "running" and len(s.events) == 1 and s.cursor == "e0001"
    assert s.first_seen_at == T0 and s.last_activity_at == clock.now
    assert store.running_count == 1


def test_started_on_an_ended_session_does_not_reopen_it(store):
    store.apply_event(COMPLETED, "s1")
    store.apply_event(STARTED, "s1")
    assert store.get("s1").state == "ended"
    assert (store.running_count, store.ended_count) == (0, 1)


def test_duplicate_completed_is_a_no_op(store, clock):
    store.apply_event(STARTED, "s1")
    store.apply_event(COMPLETED, "s1", T0)
    first = store.get("s1").ended_at
    clock.advance(30)
    store.apply_event(COMPLETED, "s1", clock.now)
    assert store.get("s1").ended_at == first
    assert store.ended_count == 1


def test_completed_before_started_ends_up_ended(store):
    store.apply_event(COMPLETED, "s1")
    store.apply_event(STARTED, "s1")
    assert store.get("s1").state == "ended"


def test_completed_keeps_events_already_stored(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(1), event(2)])
    store.apply_event(COMPLETED, "s1")
    assert [e["event_id"] for e in store.get("s1").events] == ["e0001", "e0002"]


@pytest.mark.parametrize("session_id", ["", None])
def test_an_empty_session_id_is_ignored(store, session_id):
    assert store.apply_event(STARTED, session_id) is False
    assert (store.running_count, store.ended_count) == (0, 0)


def test_other_event_types_are_ignored(store):
    assert store.apply_event("llm.started", "s1") is False
    assert store.get("s1") is None


def test_due_sessions_are_running_ones_and_ended_ones_awaiting_a_final_pass(store):
    store.apply_event(STARTED, "run")
    store.apply_event(STARTED, "done")
    store.apply_event(COMPLETED, "done")
    store.apply_event(COMPLETED, "late")
    assert {s.id for s in store.due_sessions()} == {"run", "done", "late"}
    store.mark_collected("done")
    assert {s.id for s in store.due_sessions()} == {"run", "late"}
    store.mark_collected("late")
    store.mark_collected("run")  # a running session stays due
    assert {s.id for s in store.due_sessions()} == {"run"}


def test_get_unknown_session_is_none(store):
    assert store.get("nope") is None


# ---- events ----


def test_add_events_keeps_order_and_advances_the_cursor(store, clock):
    store.apply_event(STARTED, "s1")
    clock.advance(3)
    assert store.add_events("s1", [event(1), event(2)]) == 2
    s = store.get("s1")
    assert [e["event_id"] for e in s.events] == ["e0001", "e0002"]
    assert s.cursor == "e0002" and s.last_activity_at == clock.now


def test_add_no_events_changes_nothing(store, clock):
    store.apply_event(STARTED, "s1")
    clock.advance(3)
    assert store.add_events("s1", []) == 0
    assert store.get("s1").last_activity_at == T0
    assert store.get("s1").cursor is None


def test_add_events_for_an_unknown_session_is_ignored(store):
    assert store.add_events("nope", [event(1)]) == 0


def test_events_beyond_the_bound_drop_the_oldest_and_report_it(store, drops):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(n) for n in range(1, 5)])
    assert drops == []
    store.add_events("s1", [event(n) for n in range(5, 9)])
    s = store.get("s1")
    assert [e["event_id"] for e in s.events] == [f"e{n:04d}" for n in range(4, 9)]
    assert s.cursor == "e0008"
    assert drops == [("events", 3)]


# ---- retention ----


def test_ended_sessions_beyond_the_bound_are_evicted_oldest_first(store, drops):
    for n in range(1, 4):
        store.apply_event(COMPLETED, f"s{n}")
    assert store.ended_count == 3 and drops == []
    store.apply_event(COMPLETED, "s4")
    assert store.ended_count == 3
    assert store.get("s1") is None and store.get("s4") is not None
    assert drops == [("sessions", 1)]


def test_eviction_removes_events_and_never_touches_running_sessions(store, drops):
    store.apply_event(STARTED, "run")
    store.add_events("run", [event(1)])
    for n in range(1, 6):
        store.apply_event(COMPLETED, f"s{n}")
    assert store.get("run") is not None and store.running_count == 1
    assert store.ended_count == 3
    assert sum(n for kind, n in drops if kind == "sessions") == 2


def test_an_evicted_session_awaiting_its_final_pass_is_no_longer_due(store):
    for n in range(1, 5):
        store.apply_event(COMPLETED, f"s{n}")
    assert {s.id for s in store.due_sessions()} == {"s2", "s3", "s4"}


def test_expire_stale_ends_an_idle_running_session(store, clock, drops):
    store.apply_event(STARTED, "s1")
    clock.advance(101)
    assert store.expire_stale() == 1
    s = store.get("s1")
    assert s.state == "ended" and s.ended_at == clock.now and s.final_pending is True
    assert drops == [("stale", 1)]
    assert (store.running_count, store.ended_count) == (0, 1)
    assert store.expire_stale() == 0  # already ended


def test_expire_stale_leaves_recently_active_sessions(store, clock, drops):
    store.apply_event(STARTED, "s1")
    store.apply_event(STARTED, "s2")
    clock.advance(90)
    store.add_events("s2", [event(1)])
    clock.advance(20)
    assert store.expire_stale() == 1
    assert store.get("s1").state == "ended" and store.get("s2").state == "running"


def test_a_session_at_exactly_the_age_is_not_stale(store, clock):
    store.apply_event(STARTED, "s1")
    clock.advance(100)
    assert store.expire_stale() == 0


def test_a_stale_session_is_still_collected_once_more(store, clock):
    store.apply_event(STARTED, "s1")
    clock.advance(200)
    store.expire_stale()
    assert [s.id for s in store.due_sessions()] == ["s1"]
    store.mark_collected("s1")
    assert store.due_sessions() == []


def test_bounds_hold_under_load(clock, drops):
    store = SessionStore(
        max_ended_sessions=10,
        max_events_per_session=20,
        max_running_age_seconds=100,
        clock=clock,
        on_drop=lambda kind, n: drops.append((kind, n)),
    )
    total_events = 0
    for n in range(300):
        sid = f"s{n}"
        store.apply_event(STARTED, sid)
        store.add_events(sid, [event(i) for i in range(50)])
        total_events += 50
        store.apply_event(COMPLETED, sid)
    assert store.ended_count == 10 and store.running_count == 0
    assert all(len(store.get(f"s{n}").events) == 20 for n in range(290, 300))
    assert sum(n for k, n in drops if k == "sessions") == 290
    assert sum(n for k, n in drops if k == "events") == 300 * 30
    assert total_events == 300 * 50


# ---- index delay ----


def delayed(clock, delay=5):
    return SessionStore(
        max_ended_sessions=3, max_events_per_session=5, clock=clock, index_delay_seconds=delay
    )


def test_an_ended_session_is_due_only_after_the_index_delay(clock):
    store = delayed(clock)
    store.apply_event(STARTED, "s1")
    store.apply_event(COMPLETED, "s1", T0 - timedelta(hours=1))  # the sender's clock is ignored
    assert store.due_sessions() == [] and store.final_ready("s1") is False
    clock.advance(4.9)
    assert store.due_sessions() == [] and store.final_ready("s1") is False
    clock.advance(0.1)
    assert [s.id for s in store.due_sessions()] == ["s1"] and store.final_ready("s1") is True
    store.mark_collected("s1")
    assert store.due_sessions() == []


def test_running_sessions_are_always_due_and_never_final_ready(clock):
    store = delayed(clock)
    store.apply_event(STARTED, "s1")
    assert [s.id for s in store.due_sessions()] == ["s1"] and store.final_ready("s1") is False
    assert store.final_ready("nope") is False


def test_a_stale_session_waits_for_the_delay_too(clock):
    store = SessionStore(max_running_age_seconds=10, clock=clock, index_delay_seconds=5)
    store.apply_event(STARTED, "s1")
    clock.advance(11)
    store.expire_stale()
    assert store.due_sessions() == []
    clock.advance(5)
    assert [s.id for s in store.due_sessions()] == ["s1"]


def test_no_delay_by_default(clock):
    store = SessionStore(clock=clock)
    store.apply_event(COMPLETED, "s1")
    assert store.final_ready("s1") is True and [s.id for s in store.due_sessions()] == ["s1"]


# --- detection bookkeeping (specs/008) ---


def test_a_new_session_has_nothing_detected_and_no_dropped_events(store):
    store.apply_event(STARTED, "s1")
    session = store.get("s1")
    assert session.detected_cursor is None
    assert session.events_dropped is False
    assert store.detection_due("s1") is False  # no events yet


def test_a_session_with_new_events_is_due_until_marked_detected(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(1), event(2)])
    assert store.detection_due("s1") is True
    store.mark_detected("s1", cursor="e0002", ended=False)
    assert store.get("s1").detected_cursor == "e0002"
    assert store.detection_due("s1") is False
    store.add_events("s1", [event(3)])
    assert store.detection_due("s1") is True


def test_an_unknown_session_is_never_due(store):
    assert store.detection_due("nope") is False
    store.mark_detected("nope", cursor="e1", ended=False)  # no error


def test_an_ended_session_waits_for_its_final_collection(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(1)])
    store.mark_detected("s1", cursor="e0001", ended=False)
    store.apply_event(COMPLETED, "s1")
    assert store.get("s1").final_pending is True
    assert store.detection_due("s1") is False  # final collection still pending
    store.mark_collected("s1")
    assert store.detection_due("s1") is True  # the end itself needs a run (gaps are filled)
    store.mark_detected("s1", cursor="e0001", ended=True)
    assert store.detection_due("s1") is False


def test_an_ended_session_with_new_final_events_is_due_again(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(1)])
    store.apply_event(COMPLETED, "s1")
    store.mark_collected("s1")
    store.mark_detected("s1", cursor="e0001", ended=True)
    store.add_events("s1", [event(2)])
    assert store.detection_due("s1") is True


def test_an_ended_session_without_events_is_not_due(store):
    store.apply_event(COMPLETED, "s1")
    store.mark_collected("s1")
    assert store.detection_due("s1") is False


def test_events_dropped_is_set_when_the_retention_limit_evicts_events(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(n) for n in range(1, 6)])  # exactly the limit of 5
    assert store.get("s1").events_dropped is False
    store.add_events("s1", [event(6)])
    assert store.get("s1").events_dropped is True


def test_a_dropped_session_is_never_due_and_is_reported_once(store):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(n) for n in range(1, 8)])
    assert store.detection_due("s1") is False
    assert store.report_dropped("s1") is True
    assert store.report_dropped("s1") is False
    assert store.report_dropped("nope") is False


# ---- per-session limits (feature 026-app-config-per-session) ----


def limits(**changes):
    values = {
        "max_events": 5,
        "events_page_size": 500,
        "index_delay_seconds": 0.0,
        "max_running_age_seconds": 100.0,
        "source": "application",
        "reason": "item",
    }
    values.update(changes)
    return SessionLimits(**values)


def test_a_session_without_limits_uses_the_store_values(store):
    store.apply_event(STARTED, "s1")
    assert store.get("s1").limits is None
    assert store.get("s1").max_events == 5


def test_the_sessions_own_event_cap_applies_and_other_sessions_keep_the_store_cap(store):
    store.apply_event(STARTED, "a")
    store.apply_event(STARTED, "b")
    assert store.set_limits("a", limits(max_events=2)) is True
    store.add_events("a", [event(n) for n in range(1, 5)])
    store.add_events("b", [event(n) for n in range(1, 5)])
    assert [e["event_id"] for e in store.get("a").events] == ["e0003", "e0004"]
    assert len(store.get("b").events) == 4
    assert store.get("a").events_dropped is True and store.get("b").events_dropped is False


def test_limits_are_fixed_for_the_life_of_the_session(store):
    store.apply_event(STARTED, "s1")
    assert store.set_limits("s1", limits(max_events=2)) is True
    assert store.set_limits("s1", limits(max_events=4)) is False
    assert store.get("s1").limits.max_events == 2
    assert store.set_limits("missing", limits()) is False


def test_lowering_the_cap_below_the_stored_events_drops_the_oldest_like_an_overflow(store, drops):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(n) for n in range(1, 5)])
    store.set_limits("s1", limits(max_events=2))
    assert [e["event_id"] for e in store.get("s1").events] == ["e0003", "e0004"]
    assert store.get("s1").events_dropped is True
    assert drops == [("events", 2)]
    assert store.report_dropped("s1") is True


def test_raising_the_cap_keeps_every_event_and_marks_nothing(store, drops):
    store.apply_event(STARTED, "s1")
    store.add_events("s1", [event(n) for n in range(1, 4)])
    store.set_limits("s1", limits(max_events=50))
    store.add_events("s1", [event(n) for n in range(4, 20)])
    assert len(store.get("s1").events) == 19
    assert store.get("s1").events_dropped is False and drops == []


def test_the_sessions_own_age_decides_when_it_expires(store, clock):
    store.apply_event(STARTED, "short")
    store.apply_event(STARTED, "long")
    store.set_limits("short", limits(max_running_age_seconds=10))
    store.set_limits("long", limits(max_running_age_seconds=1000))
    clock.advance(50)
    assert store.expire_stale() == 1
    assert store.get("short").state == "ended" and store.get("long").state == "running"
    clock.advance(100)  # the store's own 100 s age would have ended "long" by now
    assert store.expire_stale() == 0


def test_the_sessions_own_delay_sets_when_its_final_request_is_ready(store, clock):
    store.apply_event(STARTED, "s1")
    store.set_limits("s1", limits(index_delay_seconds=30))
    store.apply_event(COMPLETED, "s1")
    assert store.final_ready("s1") is False
    clock.advance(29)
    assert store.final_ready("s1") is False
    clock.advance(1)
    assert store.final_ready("s1") is True


def test_a_session_without_limits_keeps_the_store_delay(clock):
    store = SessionStore(index_delay_seconds=7, clock=clock)
    store.apply_event(STARTED, "s1")
    store.apply_event(COMPLETED, "s1")
    clock.advance(6)
    assert store.final_ready("s1") is False
    clock.advance(1)
    assert store.final_ready("s1") is True


def test_limits_set_after_the_end_recompute_the_final_request_time_from_the_end(clock):
    store = SessionStore(index_delay_seconds=0, clock=clock)
    store.apply_event(STARTED, "s1")
    store.apply_event(COMPLETED, "s1")
    assert store.final_ready("s1") is True  # the store's delay of 0 has passed
    clock.advance(10)
    store.set_limits("s1", limits(index_delay_seconds=30))
    assert store.final_ready("s1") is False  # counted from the end, 20 s still to wait
    clock.advance(19)
    assert store.final_ready("s1") is False
    clock.advance(1)
    assert store.final_ready("s1") is True


def test_limits_set_after_the_final_collection_change_nothing_about_it(clock):
    store = SessionStore(index_delay_seconds=0, clock=clock)
    store.apply_event(STARTED, "s1")
    store.apply_event(COMPLETED, "s1")
    store.mark_collected("s1")
    before = store.get("s1").final_ready_at
    store.set_limits("s1", limits(index_delay_seconds=30))
    assert store.get("s1").final_ready_at == before
    assert store.get("s1").final_pending is False


# ---- resolve_id (specs/2026-12-18-evaluate-agent-verdict, T004) ----


def test_resolve_id_returns_a_known_id_unchanged(store):
    store.apply_event("topology.session.started", "svc_abc")
    assert store.resolve_id("svc_abc") == "svc_abc"


def test_resolve_id_finds_the_prefixed_id_of_a_plain_one(store):
    store.apply_event("topology.session.started", "svc_abc")
    assert store.resolve_id("abc") == "svc_abc"


def test_resolve_id_gives_the_id_back_when_unknown_or_ambiguous(store):
    store.apply_event("topology.session.started", "one_abc")
    store.apply_event("topology.session.started", "two_abc")
    assert store.resolve_id("abc") == "abc"
    assert store.resolve_id("zzz") == "zzz"


def test_set_limits_keeps_the_agent_list_for_the_sessions_life(store):
    from ioc_radar.sessions import SessionLimits

    store.apply_event("topology.session.started", "s1")
    first = SessionLimits(5, 10, 0, 100, always_block_agents=frozenset({"a"}))
    assert store.set_limits("s1", first) is True
    assert (
        store.set_limits("s1", SessionLimits(5, 10, 0, 100, always_block_agents=frozenset({"b"})))
        is False
    )
    assert store.get("s1").limits.always_block_agents == frozenset({"a"})
