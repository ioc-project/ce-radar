#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from ioc_radar.checker import ScopeChecker
from ioc_radar.config import Settings
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import DetectionService
from ioc_radar.metrics import Metrics
from ioc_radar.sessions import COMPLETED, STARTED, SessionStore
from ioc_radar.state import HealthState
from tests.detection_fakes import FakeDetector, debate
from tests.fake_scope import FakeScope, make_event

T0 = datetime(2026, 10, 30, 12, 0, 0, tzinfo=UTC)
TEST_CE_ID = "11111111-2222-3333-4444-555555555555"


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


class Rig:
    def __init__(self, clock=None, ce_id=None, *, scope=None, cache_bytes=10_000_000, **settings):
        # The index delay is 0 unless a test asks for one, so ended sessions are ready at once.
        defaults = {
            "events_page_size": 100,
            "check_timeout_seconds": 0.5,
            "event_index_delay_seconds": 0,
        }
        self.settings = Settings(
            _env_file=None, scope_api_base_url="http://scope.test:8000", **(defaults | settings)
        )
        self.scope = scope if scope is not None else FakeScope()
        self.drops: list[tuple[str, int]] = []
        self.metrics = Metrics()
        self.store = SessionStore(
            self.settings.max_ended_sessions,
            self.settings.max_events_per_session,
            self.settings.running_session_max_age_seconds,
            index_delay_seconds=self.settings.event_index_delay_seconds,
            **({"clock": clock} if clock else {}),
            on_drop=lambda kind, n: (
                self.drops.append((kind, n)),
                self.metrics.record_drop(kind, n),
            ),
        )
        self.state = HealthState()
        self.detector = FakeDetector()
        self.cache = StateCache(cache_bytes)
        self.detection = DetectionService(
            self.detector,
            self.settings,
            self.metrics,
            self.cache,
            ce_id if ce_id is not None else (lambda: TEST_CE_ID),
        )
        self.checker = ScopeChecker(
            self.settings,
            self.state,
            sessions=self.store,
            metrics=self.metrics,
            transport=httpx.MockTransport(self.scope),
            detection=self.detection,
        )

    def start(self, *ids: str) -> None:
        for sid in ids:
            self.store.apply_event(STARTED, sid)

    def ids(self, sid: str) -> list[str]:
        return [e["event_id"] for e in self.store.get(sid).events]


@pytest.fixture
async def rig():
    made: list[Rig] = []

    def build(**settings):
        r = Rig(**settings)
        made.append(r)
        return r

    yield build
    for r in made:
        await r.checker.aclose()


def eid(n: int) -> str:
    return f"e{n:06d}"


# ---- the request ----


async def test_first_request_has_only_the_page_size(rig):
    r = rig(events_page_size=50)
    r.scope.add("s1", 1, 3)
    r.start("s1")
    await r.checker.run_round()
    (request,) = r.scope.requests
    assert request.method == "GET"
    assert request.url.raw_path.startswith(b"/api/v1/realtime/sessions/s1/events?")
    assert r.scope.queries() == [{"limit": "50"}]


async def test_later_requests_resume_from_the_last_stored_event(rig):
    r = rig(events_page_size=50)
    r.scope.add("s1", 1, 3)
    r.start("s1")
    await r.checker.run_round()
    r.scope.add("s1", 4, 5)
    await r.checker.run_round()
    assert r.scope.queries() == [{"limit": "50"}, {"limit": "50", "start_event_id": eid(3)}]
    assert r.ids("s1") == [eid(n) for n in range(1, 6)]


async def test_no_time_or_type_filters_are_sent(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    await r.checker.run_round()
    await r.checker.run_round()
    for query in r.scope.queries():
        assert not set(query) - {"limit", "start_event_id"}


@pytest.mark.parametrize("session_id", ["a/b c", "../../x", "s?q=1#f"])
async def test_session_ids_are_path_encoded(rig, session_id):
    r = rig()
    r.scope.add(session_id, 1, 1)
    r.start(session_id)
    await r.checker.run_round()
    assert r.ids(session_id) == [eid(1)]
    assert all(q.url.raw_path.startswith(b"/api/v1/realtime/sessions/") for q in r.scope.requests)


async def test_redirect_is_not_followed(rig):
    r = rig()
    r.start("s1")
    r.scope.fail["s1"] = httpx.Response(302, headers={"location": "http://other.test/x"})
    summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert [str(q.url.host) for q in r.scope.requests] == ["scope.test"]
    assert r.state.latest.reason == "HTTP 302" and r.state.scope_status == "unreachable"


# ---- storage ----


async def test_a_new_session_stores_everything_in_order(rig):
    r = rig()
    r.scope.add("s1", 1, 7)
    r.start("s1")
    summary = await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 8)]
    assert (summary.sessions, summary.events, summary.outcome) == (1, 7, "ok")


async def test_paging_continues_until_caught_up_without_duplicates(rig):
    r = rig(events_page_size=3)
    r.scope.add("s1", 1, 10)
    r.start("s1")
    summary = await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 11)]
    assert summary.events == 10
    queries = r.scope.queries()
    assert "start_event_id" not in queries[0]
    assert [q["start_event_id"] for q in queries[1:]] == [eid(3), eid(5), eid(7), eid(9)]


async def test_a_boundary_event_returned_again_is_stored_once(rig):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.start("s1")
    await r.checker.run_round()
    await r.checker.run_round()  # nothing new: SCOPE returns only the cursor event
    assert r.ids("s1") == [eid(1), eid(2), eid(3)]


async def test_events_are_stored_only_under_their_own_session(rig):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.scope.add("s2", 10, 11)
    r.start("s1", "s2")
    await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in (1, 2, 3)]
    assert r.ids("s2") == [eid(10), eid(11)]


async def test_a_thousand_events_over_many_rounds_have_none_missing_or_repeated(rig):
    r = rig(events_page_size=7, max_events_per_session=5000)
    r.start("s1")
    n = 0
    while n < 1000:
        step = min(1000 - n, 1 + (n * 37) % 60)
        r.scope.add("s1", n + 1, n + step)
        n += step
        await r.checker.run_round()
    assert r.ids("s1") == [eid(i) for i in range(1, 1001)]


async def test_only_new_events_are_retrieved_for_a_large_session(rig):
    r = rig(events_page_size=1000, max_events_per_session=20_000)
    r.scope.add("s1", 1, 10_000)
    r.start("s1")
    await r.checker.run_round()
    r.scope.requests.clear()
    r.scope.add("s1", 10_001, 10_005)
    summary = await r.checker.run_round()
    assert summary.events == 5
    assert r.scope.queries() == [{"limit": "1000", "start_event_id": eid(10_000)}]
    assert len(r.store.get("s1").events) == 10_005


# ---- bounds and malformed input ----


async def test_events_beyond_the_bound_drop_the_oldest_but_keep_the_cursor(rig, caplog):
    r = rig(max_events_per_session=4, events_page_size=100)
    r.scope.add("s1", 1, 10)
    r.start("s1")
    with caplog.at_level(logging.DEBUG, logger="ioc_radar"):
        await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(7, 11)]
    assert r.store.get("s1").cursor == eid(10)
    assert ("events", 6) in r.drops
    await r.checker.run_round()
    assert r.scope.queries()[-1]["start_event_id"] == eid(10)
    assert not [x for x in caplog.records if "SECRET" in x.getMessage()]


async def test_malformed_events_are_skipped_and_counted(rig):
    r = rig()
    good = [make_event("s1", n) for n in (1, 4)]
    bad = [
        {"type": "no id"},
        {"event_id": "", "session": {"id": "s1"}},
        {"event_id": 7, "session": {"id": "s1"}},
        make_event("other", 3),
    ]
    r.scope.events["s1"] = [good[0], *bad, good[1]]
    r.scope.events["s1"].sort(key=lambda e: str(e.get("event_id")))
    r.start("s1")
    summary = await r.checker.run_round()
    assert summary.outcome == "ok"
    assert r.ids("s1") == [eid(1), eid(4)]
    text = r.metrics.render().decode()
    assert "collection_events_skipped_total 4.0" in text


async def test_a_reply_for_another_session_is_skipped(rig):
    r = rig()
    r.start("s1")
    r.scope.events["s1"] = []

    def wrong(request):
        return httpx.Response(
            200, json={"session_id": "other", "events": [make_event("other", 1)], "has_more": False}
        )

    r.checker.client._client._transport = httpx.MockTransport(wrong)
    await r.checker.run_round()
    assert r.ids("s1") == []
    assert "collection_events_skipped_total 1.0" in r.metrics.render().decode()


# ---- failures ----


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(503), "HTTP 503"),
        (httpx.ConnectError("secret http://user:pw@host"), "connection error: ConnectError"),
        (httpx.ReadTimeout("slow"), "timeout after 0.5s"),
        (RuntimeError("boom"), "unexpected error: RuntimeError"),
    ],
)
async def test_an_scope_failure_keeps_the_cursor_and_marks_scope_unreachable(rig, failure, reason):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.start("s1")
    await r.checker.run_round()
    r.scope.add("s1", 4, 5)
    r.scope.fail["s1"] = failure
    summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert r.ids("s1") == [eid(1), eid(2), eid(3)] and r.store.get("s1").cursor == eid(3)
    assert r.state.scope_status == "unreachable" and r.state.latest.reason == reason
    assert "pw" not in reason
    del r.scope.fail["s1"]
    await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 6)]
    assert r.state.scope_status == "reachable"


@pytest.mark.parametrize("status", [404, 422])
async def test_a_client_error_for_one_session_does_not_mark_scope_unreachable(rig, status):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.scope.add("s2", 1, 3)
    r.start("s1", "s2")
    await r.checker.run_round()
    r.scope.add("s1", 4, 5)
    r.scope.add("s2", 4, 5)
    r.scope.fail["s1"] = httpx.Response(status, json={"detail": "x"})
    summary = await r.checker.run_round()
    assert summary.outcome == "partial"
    assert r.ids("s2") == [eid(n) for n in range(1, 6)]
    assert r.ids("s1") == [eid(n) for n in range(1, 4)]
    assert r.state.scope_status == "reachable"
    assert r.state.latest.reason is None


async def test_a_scope_error_body_never_reaches_health_logs_or_metrics(rig, caplog):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.start("s1")
    await r.checker.run_round()
    r.scope.add("s1", 4, 5)
    r.scope.fail["s1"] = httpx.Response(500, text="LEAK-MARKER event input")
    await r.checker.run_round()
    assert r.state.scope_status == "unreachable"
    assert r.state.latest.reason == "HTTP 500"
    assert "LEAK-MARKER" not in caplog.text and "LEAK-MARKER" not in repr(r.state.latest)


async def test_one_failing_session_among_fifty_does_not_stop_the_others(rig):
    r = rig()
    ids = [f"s{n}" for n in range(50)]
    for sid in ids:
        r.scope.add(sid, 1, 5)
    r.start(*ids)
    await r.checker.run_round()
    for sid in ids:
        r.scope.add(sid, 6, 8)
    r.scope.fail["s17"] = httpx.Response(500)
    summary = await r.checker.run_round()
    assert (summary.sessions, summary.outcome, summary.events) == (50, "partial", 49 * 3)
    assert all(len(r.store.get(s).events) == 8 for s in ids if s != "s17")
    assert len(r.store.get("s17").events) == 5
    del r.scope.fail["s17"]
    summary = await r.checker.run_round()
    assert (summary.outcome, summary.events) == ("ok", 3)
    assert r.ids("s17") == [eid(n) for n in range(1, 9)]


async def test_a_failure_on_a_later_page_keeps_the_earlier_pages(rig):
    r = rig(events_page_size=3)
    r.scope.add("s1", 1, 9)
    r.start("s1")
    calls = []
    original = r.scope.__call__

    def flaky(request):
        calls.append(1)
        if len(calls) == 3:
            return httpx.Response(500)
        return original(request)

    r.checker.client._client._transport = httpx.MockTransport(flaky)
    summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert r.ids("s1") == [eid(n) for n in range(1, 6)] and r.store.get("s1").cursor == eid(5)
    r.checker.client._client._transport = httpx.MockTransport(r.scope)
    await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 10)]


async def test_slow_scope_hits_the_total_deadline(rig):
    r = rig(check_timeout_seconds=0.05)
    r.start("s1")

    async def slow(request):
        await asyncio.sleep(5)
        return httpx.Response(200)

    r.checker.client._client._transport = httpx.MockTransport(slow)
    summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert r.state.latest.reason == "timeout after 0.05s"
    assert r.state.latest.duration_seconds < 1


async def test_failure_logs_one_warning_without_urls_or_content(rig, caplog):
    r = rig()
    r.start("s1")
    r.scope.fail["s1"] = httpx.ConnectError("http://user:pw@host/secret")
    with caplog.at_level(logging.DEBUG, logger="ioc_radar"):
        await r.checker.run_round()
    (warning,) = [x for x in caplog.records if x.levelno == logging.WARNING]
    text = warning.getMessage()
    assert "connection error: ConnectError" in text and "pw" not in text and "secret" not in text


# ---- lifecycle rules ----


async def test_no_due_sessions_means_no_request_and_an_idle_round(rig):
    r = rig()
    summary = await r.checker.run_round()
    assert (summary.sessions, summary.events, summary.outcome) == (0, 0, "idle")
    assert r.scope.requests == []
    assert r.state.latest is None and r.state.scope_status == "unknown"


async def test_an_idle_round_keeps_the_last_scope_status(rig):
    r = rig()
    r.scope.add("s1", 1, 1)
    r.start("s1")
    await r.checker.run_round()
    before = r.state.latest
    r.store.apply_event(COMPLETED, "s1")
    await r.checker.run_round()  # final pass
    r.scope.requests.clear()
    await r.checker.run_round()
    assert r.scope.requests == [] and r.state.latest is not None
    assert r.state.scope_status == "reachable" and r.state.latest.checked_at >= before.checked_at


async def test_an_ended_session_gets_one_final_pass_then_no_more(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    await r.checker.run_round()
    r.scope.add("s1", 3, 4)
    r.store.apply_event(COMPLETED, "s1")
    await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 5)]
    n = len(r.scope.requests)
    await r.checker.run_round()
    assert len(r.scope.requests) == n


async def test_a_failed_final_pass_is_retried(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    r.store.apply_event(COMPLETED, "s1")
    r.scope.fail["s1"] = httpx.Response(500)
    await r.checker.run_round()
    assert r.store.get("s1").final_pending is True
    del r.scope.fail["s1"]
    await r.checker.run_round()
    assert r.ids("s1") == [eid(1), eid(2)] and r.store.get("s1").final_pending is False


async def test_completed_before_started_is_collected_once_and_stays_ended(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.store.apply_event(COMPLETED, "s1")
    r.store.apply_event(STARTED, "s1")
    await r.checker.run_round()
    await r.checker.run_round()
    assert r.store.get("s1").state == "ended"
    assert len(r.scope.requests) == 1 and r.ids("s1") == [eid(1), eid(2)]


async def test_a_session_scope_does_not_know_yet_is_not_a_failure(rig):
    r = rig()
    r.start("s1")
    summary = await r.checker.run_round()
    assert (summary.outcome, summary.events) == ("ok", 0)
    assert r.state.scope_status == "reachable" and r.state.latest.reason is None
    r.scope.add("s1", 1, 2)
    await r.checker.run_round()
    assert r.ids("s1") == [eid(1), eid(2)]
    assert [q.get("start_event_id") for q in r.scope.queries()] == [None, None]


async def test_an_empty_page_for_a_new_session_is_retried(rig):
    r = rig()
    r.scope.events["s1"] = []
    r.start("s1")
    assert (await r.checker.run_round()).outcome == "ok"
    r.scope.add("s1", 1, 1)
    await r.checker.run_round()
    assert r.ids("s1") == [eid(1)]


async def test_a_stale_session_is_ended_and_collected_one_last_time(rig):
    r = rig(running_session_max_age_seconds=0.01)
    r.scope.add("s1", 1, 2)
    r.start("s1")
    await asyncio.sleep(0.05)
    await r.checker.run_round()
    assert r.store.get("s1").state == "ended" and ("stale", 1) in r.drops
    assert r.ids("s1") == [eid(1), eid(2)] and r.store.get("s1").final_pending is False
    n = len(r.scope.requests)
    await r.checker.run_round()
    assert len(r.scope.requests) == n


async def test_a_session_ended_while_a_request_is_in_flight_does_not_break_the_round(rig):
    r = rig(max_ended_sessions=1)
    r.scope.add("s1", 1, 2)
    r.start("s1")
    original = r.scope.__call__

    def evicting(request):
        response = original(request)
        r.store.apply_event(COMPLETED, "s1")
        r.store.apply_event(COMPLETED, "s2")  # evicts s1 (oldest ended)
        return response

    r.checker.client._client._transport = httpx.MockTransport(evicting)
    summary = await r.checker.run_round()
    assert summary.outcome == "ok" and r.store.get("s1") is None


# ---- content never leaks ----


async def test_event_input_and_output_are_never_logged(rig, caplog):
    r = rig(events_page_size=2)
    r.scope.add("s1", 1, 6)
    r.start("s1")
    with caplog.at_level(logging.DEBUG):
        await r.checker.run_round()
        r.scope.fail["s1"] = httpx.Response(500)
        await r.checker.run_round()
    assert caplog.records
    assert not [x for x in caplog.records if "SECRET" in x.getMessage()]
    assert "SECRET" not in r.metrics.render().decode()


# ---- every event up to the end is requested after the session ended ----


def end_state_per_request(r):
    """Wrap the fake SCOPE so each request records whether the session had ended when it arrived."""
    seen = []
    original = r.scope.__call__

    def spy(request):
        seen.append(r.store.get("s1").state if r.store.get("s1") else None)
        return original(request)

    r.checker.client._client._transport = httpx.MockTransport(spy)
    return seen


async def test_a_request_is_sent_after_the_session_has_ended(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    seen = end_state_per_request(r)
    await r.checker.run_round()
    assert seen == ["running"]
    r.scope.add("s1", 3, 3)  # produced just before the session completed
    r.store.apply_event(COMPLETED, "s1")
    await r.checker.run_round()
    assert seen[-1] == "ended"
    assert r.ids("s1") == [eid(1), eid(2), eid(3)] and r.store.get("s1").final_pending is False


async def test_a_session_that_ends_during_a_request_is_asked_again_after_it_ended(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    original = r.scope.__call__
    seen = []

    def completes_mid_request(request):
        if request.method != "GET":  # the cognition store write is not an events request
            return original(request)
        seen.append(r.store.get("s1").state)
        response = original(request)  # the reply was prepared before the session ended
        if len(seen) == 1:
            r.scope.add("s1", 3, 4)  # events produced right up to the end
            r.store.apply_event(COMPLETED, "s1")
        return response

    r.checker.client._client._transport = httpx.MockTransport(completes_mid_request)
    summary = await r.checker.run_round()
    assert seen == ["running", "ended"]
    assert r.ids("s1") == [eid(n) for n in range(1, 5)]
    assert r.store.get("s1").final_pending is False and summary.outcome == "ok"
    await r.checker.run_round()
    assert len(seen) == 2  # fully collected after the end: not asked again


async def test_a_failed_request_after_the_end_leaves_the_final_pass_pending(rig):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    await r.checker.run_round()
    r.store.apply_event(COMPLETED, "s1")
    r.scope.fail["s1"] = httpx.Response(500)
    await r.checker.run_round()
    assert r.store.get("s1").final_pending is True
    del r.scope.fail["s1"]
    r.scope.add("s1", 3, 3)
    await r.checker.run_round()
    assert r.ids("s1") == [eid(1), eid(2), eid(3)] and r.store.get("s1").final_pending is False


async def test_a_multi_page_session_that_ends_mid_collection_is_finished_after_the_end(rig):
    r = rig(events_page_size=3)
    r.scope.add("s1", 1, 9)
    r.start("s1")
    original = r.scope.__call__
    seen = []

    def completes_on_second_page(request):
        seen.append(r.store.get("s1").state)
        if len(seen) == 2:
            r.store.apply_event(COMPLETED, "s1")
        return original(request)

    r.checker.client._client._transport = httpx.MockTransport(completes_on_second_page)
    await r.checker.run_round()
    assert r.ids("s1") == [eid(n) for n in range(1, 10)]
    assert seen[-1] == "ended" and r.store.get("s1").final_pending is False


# ---- the final request waits for the assumed SCOPE indexing delay ----


async def test_the_final_request_waits_for_the_index_delay(rig):
    clock = Clock()
    r = rig(clock=clock, event_index_delay_seconds=5)
    r.scope.add("s1", 1, 2)
    r.start("s1")
    await r.checker.run_round()
    r.scope.add("s1", 3, 3)
    r.store.apply_event(COMPLETED, "s1")
    sent = len(r.scope.requests)

    clock.advance(4.9)
    summary = await r.checker.run_round()
    assert (summary.sessions, summary.outcome) == (0, "idle")
    assert len(r.scope.requests) == sent and r.store.get("s1").final_pending is True

    clock.advance(0.1)
    summary = await r.checker.run_round()
    assert summary.sessions == 1 and len(r.scope.requests) == sent + 1
    assert r.ids("s1") == [eid(1), eid(2), eid(3)] and r.store.get("s1").final_pending is False


async def test_every_request_after_the_end_is_at_least_the_delay_after_the_end(rig):
    clock = Clock()
    r = rig(clock=clock, event_index_delay_seconds=5, events_page_size=2)
    r.scope.add("s1", 1, 7)
    r.start("s1")
    original = r.scope.__call__
    sent_at = []

    def spy(request):
        if request.method == "GET":  # the cognition store write is not an events request
            sent_at.append((clock.now, r.store.get("s1").state))
        return original(request)

    r.checker.client._client._transport = httpx.MockTransport(spy)
    clock.advance(10)
    r.store.apply_event(COMPLETED, "s1")
    ended = clock.now
    for _ in range(4):
        await r.checker.run_round()
        clock.advance(2)
    assert sent_at, "the final pass never ran"
    assert all(t >= ended + timedelta(seconds=5) for t, _ in sent_at)
    assert r.ids("s1") == [eid(n) for n in range(1, 8)] and not r.store.get("s1").final_pending


async def test_a_session_ending_mid_request_is_asked_again_only_after_the_delay(rig):
    clock = Clock()
    r = rig(clock=clock, event_index_delay_seconds=5)
    r.scope.add("s1", 1, 2)
    r.start("s1")
    original = r.scope.__call__
    sent_at = []

    def completes_mid_request(request):
        if request.method != "GET":
            return original(request)
        sent_at.append(clock.now)
        response = original(request)
        if len(sent_at) == 1:
            r.scope.add("s1", 3, 4)
            r.store.apply_event(COMPLETED, "s1")
        return response

    r.checker.client._client._transport = httpx.MockTransport(completes_mid_request)
    await r.checker.run_round()
    assert len(sent_at) == 1  # it ended mid-request, so it must wait out the delay
    assert r.store.get("s1").final_pending is True and r.ids("s1") == [eid(1), eid(2)]
    clock.advance(5)
    await r.checker.run_round()
    assert len(sent_at) == 2 and sent_at[1] >= sent_at[0] + timedelta(seconds=5)
    assert r.ids("s1") == [eid(n) for n in range(1, 5)] and not r.store.get("s1").final_pending


async def test_a_stale_session_also_waits_for_the_delay(rig):
    clock = Clock()
    r = rig(clock=clock, event_index_delay_seconds=5, running_session_max_age_seconds=100)
    r.scope.add("s1", 1, 1)
    r.start("s1")
    await r.checker.run_round()
    clock.advance(101)
    await r.checker.run_round()  # ends it as stale; nothing to ask yet
    assert r.store.get("s1").state == "ended" and r.store.get("s1").final_pending is True
    n = len(r.scope.requests)
    clock.advance(5)
    await r.checker.run_round()
    assert len(r.scope.requests) == n + 1 and r.store.get("s1").final_pending is False


async def test_a_failed_final_request_is_retried_without_waiting_again(rig):
    clock = Clock()
    r = rig(clock=clock, event_index_delay_seconds=5)
    r.scope.add("s1", 1, 1)
    r.start("s1")
    r.store.apply_event(COMPLETED, "s1")
    clock.advance(5)
    r.scope.fail["s1"] = httpx.Response(500)
    await r.checker.run_round()
    assert r.store.get("s1").final_pending is True
    del r.scope.fail["s1"]
    await r.checker.run_round()
    assert r.ids("s1") == [eid(1)] and r.store.get("s1").final_pending is False


# ---- debug log of collected events ----


async def test_collected_events_are_logged_at_debug_without_content(rig, caplog):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.start("s1")
    with caplog.at_level(logging.DEBUG, logger="ioc_radar"):
        await r.checker.run_round()
    lines = [x.getMessage() for x in caplog.records if x.getMessage().startswith("Event collected")]
    assert lines == [
        f"Event collected: session='s1' event_id='{eid(n)}' type='llm.started' time=None"
        for n in (1, 2, 3)
    ]
    assert all(x.levelno == logging.DEBUG for x in caplog.records if "Event collected" in x.message)
    assert not [x for x in caplog.records if "SECRET" in x.getMessage()]


async def test_collected_events_are_not_logged_above_debug(rig, caplog):
    r = rig()
    r.scope.add("s1", 1, 3)
    r.start("s1")
    with caplog.at_level(logging.INFO, logger="ioc_radar"):
        await r.checker.run_round()
    assert not [x for x in caplog.records if "Event collected" in x.getMessage()]


async def test_a_boundary_event_is_logged_once(rig, caplog):
    r = rig()
    r.scope.add("s1", 1, 2)
    r.start("s1")
    with caplog.at_level(logging.DEBUG, logger="ioc_radar"):
        await r.checker.run_round()
        await r.checker.run_round()
    assert len([x for x in caplog.records if "Event collected" in x.getMessage()]) == 2


async def test_a_session_gets_a_run_while_running_and_a_final_run_when_it_ends(rig):
    r = rig()
    r.start("s1")
    r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
    await r.checker.run_round()
    assert len(r.scope.stored_by_kind("output")) == 1  # running: a has spoken twice
    await r.checker.run_round()
    assert len(r.scope.stored_by_kind("output")) == 1  # nothing new, no run
    r.store.apply_event(COMPLETED, "s1")
    await r.checker.run_round()
    await r.checker.run_round()
    assert len(r.scope.writes_of("output")) == 2  # the end gets one more run
    for kind in ("input", "state", "output"):
        (body,) = r.scope.stored_by_kind(kind)  # one item per session, replaced by the final run
        assert body["ce_id"] == TEST_CE_ID
        assert body["namespace"] == f"ioc.ce.radar.{kind}"
        assert body["key"] == "s1"
        assert body["metadata"] == {
            "session_id": "s1",
            "trace_id": "0123456789abcdef0123456789abcdef",
        }
    assert "trace_id" not in r.scope.stored_by_kind("output")[-1]["value"]
    await r.checker.aclose()


async def test_store_validation_error_is_logged_and_fails_the_session(rig, caplog):
    r = rig()
    r.start("s1")
    r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
    r.scope.store_response = httpx.Response(422, json={"detail": []})
    r.store.apply_event(COMPLETED, "s1")
    with caplog.at_level(logging.WARNING):
        summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert "reason=HTTP 422" in caplog.text
    await r.checker.aclose()


async def test_store_failure_is_logged_not_raised(rig, caplog):
    r = rig()
    r.start("s1")
    r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
    r.scope.store_response = httpx.Response(500)
    r.store.apply_event(COMPLETED, "s1")
    with caplog.at_level(logging.WARNING):
        summary = await r.checker.run_round()
    assert summary.outcome == "failed"
    assert "reason=HTTP 500" in caplog.text
    assert "SECRET" not in caplog.text
    await r.checker.aclose()
