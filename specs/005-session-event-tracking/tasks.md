---

description: "Task list for Session Tracking and Incremental Event Collection"
---

# Tasks: Session Tracking and Incremental Event Collection

**Input**: Design documents from `/specs/005-session-event-tracking/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/collector-behavior.md, quickstart.md

**Tests**: Required. The constitution mandates test-first (principle IV), and the spec's acceptance scenarios become tests. Test tasks come before the code they cover and MUST fail first.

**Organization**: Grouped by user story. Paths are relative to the repository root. `SVC` = `ioc-ce-security-detections`, `PKG` = `SVC/src/ioc_ce_security_detections`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on unfinished tasks)
- **[Story]**: US1 = know which sessions are running, US2 = collect each running session's new events, US3 = session and collection health at a glance

## Phase 1: Setup

**Purpose**: Baseline and spec alignment before any code changes

- [x] T001 Align `specs/005-session-event-tracking/spec.md` with the OXP schema: the end event is `topology.session.completed`, renamed throughout the requirements while the quoted Input line is unchanged (applied during the analysis remediation of findings I1, I2, U1, C1)
- [x] T002 Run `uv run pytest` in `SVC/` and confirm the suite is green; if any test fails, stop and fix or report it before continuing, since the baseline must be green
- [x] T003 [P] Confirm `SVC/tests/fixtures/events/valid/topology.session.started.json` and `topology.session.completed.json` validate against the schema and share one `session.id`; if they differ, add a small helper `make_session_event(type_, session_id)` to `SVC/tests/conftest.py` that builds a valid event from the started fixture for any id and type

---

## Phase 2: Foundational (blocks all user stories)

**Purpose**: The four optional settings every later story reads

- [x] T004 [P] Write failing tests in `SVC/tests/unit/test_config_sessions.py`: defaults (`max_events_per_session=10000`, `max_ended_sessions=1000`, `events_page_size=500`, `running_session_max_age_seconds=86400`), values read from `IOCCE_MAX_EVENTS_PER_SESSION`, `IOCCE_MAX_ENDED_SESSIONS`, `IOCCE_EVENTS_PAGE_SIZE`, `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS`, rejection of 0 or negative values, rejection of a page size above 1000 or below 1, error lines named `IOCCE_<SETTING>: ...` without echoing the value, and that no new setting is required to start
- [x] T005 Add `max_events_per_session`, `max_ended_sessions`, `events_page_size` and `running_session_max_age_seconds` (float, greater than 0) to `Settings` in `PKG/config.py` with the defaults and constraints from `data-model.md`; make T004 pass

**Checkpoint**: Settings load and validate; existing config tests still pass.

---

## Phase 3: User Story 1 - Know which sessions are running (Priority: P1) MVP

**Goal**: The callback records sessions from `topology.session.started` and ends them on `topology.session.completed`, with correct handling of duplicates and out-of-order delivery.

**Independent Test**: Post a started then a completed fixture to `/callback`; the store shows the session running, then ended.

### Tests for User Story 1 (write first, must fail)

- [x] T006 [P] [US1] In `SVC/tests/unit/test_sessions.py` test every transition row in `data-model.md`: new `started` creates a running session with `first_seen_at` and `last_activity_at`; new `completed` creates an ended session with `final_pending`; `started` on running and on ended is a no-op; `completed` on running ends it and sets `ended_at`; duplicate `completed` is a no-op; an empty session id is ignored; `due_sessions()` returns running sessions and ended ones with `final_pending`, nothing else
- [x] T007 [P] [US1] In `SVC/tests/unit/test_sessions.py` test retention: ended sessions beyond `max_ended_sessions` are evicted oldest-`ended_at` first together with their events, the drop callback receives `("sessions", n)`, running sessions are never evicted by that bound, and a session evicted while `final_pending` is no longer due; test `expire_stale(now)`: a running session idle longer than the max age becomes ended with `ended_at=now`, `final_pending=True` and the drop callback receives `("stale", 1)`, a session with recent activity is untouched, and activity (an event or stored events) resets the idle clock
- [x] T008 [P] [US1] In `SVC/tests/unit/test_callback_sessions.py` test through `TestClient` with the real schema validator: an accepted started event makes the session running; completed ends it; both are visible in the store by the time the response returns, within 1 second (SC-001); an accepted event of another type (for example `llm.started`) leaves the store unchanged; each rejection (415, 413, 400, 422) leaves the store unchanged; the response body and status of accepted deliveries are identical to today's `{"status": "accepted"}` 200

### Implementation for User Story 1

- [x] T009 [US1] Create `PKG/sessions.py` with `SessionState`, `Session` and `SessionStore` per `data-model.md`: `apply_event(type_, session_id, event_time)`, `due_sessions()`, `get(session_id)`, `expire_stale(now)`, `running_count`, `ended_count`, `last_activity_at` tracking, ended-session eviction at `max_ended_sessions`, stale expiry at `running_session_max_age_seconds`, and an optional `on_drop(kind, count)` callable; methods contain no `await`; make T006 and T007 pass
- [x] T010 [US1] In `PKG/callback.py` extend `register_callback` to take the `SessionStore` and call `apply_event` for `topology.session.started` and `topology.session.completed` after the event is validated and counted, passing `event["session"]["id"]` and `event["time"]`; keep logging of type, session and source only, never `input`/`output`
- [x] T011 [US1] In `PKG/main.py` and `PKG/routes.py` create one `SessionStore(settings.max_ended_sessions, settings.max_events_per_session, settings.running_session_max_age_seconds)` in `create_app`, keep it on `app.state.sessions`, and pass it to `register_callback`; make T008 pass and run the existing callback tests unchanged

**Checkpoint**: Sessions are tracked from the callback alone; the service still runs its existing check loop.

---

## Phase 4: User Story 2 - Collect each running session's new events (Priority: P1)

**Goal**: Each round fetches only new events for every due session through `oxp-client` and stores them once, in order, per session, replacing the `/healthz` check.

**Independent Test**: With a mock OXP, start a session, run a round, add events on the OXP side, run another round; the store holds each event once and the second request carried `start_event_id=<last stored id>`.

### Tests for User Story 2 (write first, must fail)

- [x] T012 [P] [US2] In `SVC/tests/unit/test_collector.py` (using `httpx.MockTransport`) test the request: path `/api/v1/realtime/sessions/{id}/events`, first request carries `limit=<page size>` and no `start_event_id`, `start_time`, `event_types` or `categories`; later requests carry `start_event_id=<cursor>`; the page-size setting is used; redirects are not followed (3xx is a failure `HTTP 3xx`)
- [x] T013 [P] [US2] In `SVC/tests/unit/test_collector.py` test storage: events are stored under their own session in OXP order; a first returned event equal to the cursor is dropped; `has_more=true` causes follow-up requests until false with the cursor advancing per page; a replayed page stores nothing twice; with two sessions each one's events land only under its own id; a 1,000-event session delivered across many rounds with overlapping boundaries ends with 0 missing and 0 duplicate events (SC-002); a session already holding 10,000 events with 5 new ones on OXP makes a request carrying `start_event_id` and stores exactly those 5 (SC-003)
- [x] T014 [P] [US2] In `SVC/tests/unit/test_collector.py` test the bounds and malformed input: events beyond `max_events_per_session` drop the oldest and call `on_drop("events", n)` while the cursor still points to the newest, and a `caplog` check shows the drop is logged with counts only and no event content (FR-024); an event without a string `event_id`, or whose `session.id` differs from the requested session, is skipped and counted and the rest of the page is stored
- [x] T015 [P] [US2] In `SVC/tests/unit/test_collector.py` test failures: an HTTP 500, a timeout and a connection error each leave the session's cursor and events unchanged, record the reason strings from the contract (`HTTP N`, `timeout after Ts`, `connection error: <Class>`, `unexpected error: <Class>`) in `HealthState`, do not stop the other sessions in the same round, and are retried from the same cursor next round; an HTTP 404 or 422 for a session that has a cursor fails that session only, leaves `HealthState` showing OXP reachable, and does not stop the round; with 50 running sessions and one failing, the other 49 are collected in the same round and the failed one catches up with 0 lost events in the next successful round (SC-004); a failure on the second page of a session keeps the first page's events and cursor
- [x] T016 [P] [US2] In `SVC/tests/unit/test_collector.py` test lifecycle rules: with no due sessions no request is made (SC-005); an ended session with `final_pending` is requested once more and, after a successful pass with `has_more=false`, never again; a failed final pass is retried; a `completed`-before-`started` session ends up ended and is collected once; a new session whose first request returns 404 or an empty page stores nothing, records no failure and is requested again next round (FR-028); a stale session is collected one last time after `expire_stale` ends it
- [x] T017 [P] [US2] In `SVC/tests/unit/test_checker_loop.py` adapt the loop tests: rounds never overlap (the next starts only after the previous ends and the injected `sleep` returns), an exception inside a round is logged and the loop continues, `stop()` cancels an in-flight round and closes the client; remove the cases that assert `GET /healthz`
- [x] T018 [P] [US2] In `SVC/tests/unit/test_collector.py` use `caplog` to assert that no log line contains any `input` or `output` value from the mocked events, URLs or credentials, including on failures (SC-009)

### Implementation for User Story 2

- [x] T019 [US2] Add `add_events(session_id, events)` to `PKG/sessions.py`: appends to the bounded deque, advances the cursor to the last appended `event_id`, updates `last_activity_at` when at least one event is stored, counts and reports drops through `on_drop`, and clears `final_pending` only through a separate `mark_collected(session_id)`; extend `SVC/tests/unit/test_sessions.py` first with the cases it needs
- [x] T020 [US2] In `PKG/checker.py` replace `run_once` with `run_round`: call `store.expire_stale(now)` first; then for each session from `store.due_sessions()`, page through `get_session_events_api_v1_realtime_sessions_session_id_events_get.asyncio_detailed(session_id, client=self.client, limit=..., start_event_id=cursor or UNSET)` under `asyncio.timeout(self._settings.check_timeout_seconds)`; validate and filter events per the malformed rules; store each page before advancing the cursor; call `mark_collected` when `has_more` is false; treat a 404 or an empty page for a session with no cursor as "nothing yet" (no failure); record a `CheckResult` in `HealthState` and metrics only for a 2xx (success) and for a 5xx, 3xx, timeout or transport error (failure) using the existing reason strings; a 4xx for a session with a cursor fails that session only with reason `HTTP N` and leaves the OXP status unchanged; return a round summary (sessions visited, events stored, outcome `ok`, `partial`, `failed` or `idle`); remove the `health_check_healthz_get` import
- [x] T021 [US2] In `PKG/checker.py` update `run_forever` to call `run_round` and keep the pause `IOCCE_CHECK_INTERVAL_SECONDS` between rounds; update `OxpChecker.__init__` to accept the `SessionStore` and `PKG/main.py` to pass it; update the module and class docstrings; make T012 to T018 pass
- [x] T022 [US2] Delete the superseded health-check cases from `SVC/tests/unit/test_checker.py` (any case that asserts `/healthz`); keep and adapt only cases that still describe behaviour (client construction with `verify_ssl`, `follow_redirects=False`, close on stop)

**Checkpoint**: Collection works end to end against a mocked OXP; `/health` still reports reachability from the latest request.

---

## Phase 5: User Story 3 - See session and collection health at a glance (Priority: P2)

**Goal**: Operators read OXP reachability, session counts and collection results from `/health` and `/metrics` with existing consumers unaffected.

**Independent Test**: Run the service against a reachable then an unreachable mock OXP and read `/health` and `/metrics` after each.

### Tests for User Story 3 (write first, must fail)

- [x] T023 [P] [US3] In `SVC/tests/contract/test_metrics_contract.py` assert the new series from `contracts/collector-behavior.md`: `sessions_running`, `sessions_ended`, `collection_rounds{outcome}` with all four outcome labels present at 0 before any round, `collected_events`, `collection_events_skipped`, `store_dropped{kind}` for `events`, `sessions` and `stale`; assert every existing metric name is still present
- [x] T024 [P] [US3] In `SVC/tests/contract/test_health_contract.py` and `SVC/tests/unit/test_routes_health.py` assert: `/health` shape is unchanged; `oxp.status` is `unknown` and `last_check_at` is null before any OXP request; stays unchanged (including `last_check_at`) after an idle round; is `reachable` after a successful request and `unreachable` with a short `reason` after a 5xx, a timeout or a connection error; stays `reachable` after a 4xx about one session; the service `status` is `alive` in all cases
- [x] T025 [P] [US3] In `SVC/tests/integration/test_session_lifecycle.py` run the full app with `TestClient`, a mock OXP and an injected `sleep`: post started, run a round, check `/metrics` (`sessions_running 1`, `collected_events` equals the events returned, `collection_rounds{outcome="ok"}` 1), post completed, run rounds, check `sessions_ended 1`, one final collection and then no OXP requests
- [x] T026 [P] [US3] In `SVC/tests/integration/test_outage_bounded.py` and `SVC/tests/integration/test_lifespan.py` adapt the outage and lifespan cases to rounds: with an unreachable OXP and running sessions, `/health` and `/metrics` still answer in under 1 s, rounds stay bounded by the timeout and do not overlap, shutdown cancels and releases the client; `/health`, `/metrics` and `/callback` never cause an OXP request

### Implementation for User Story 3

- [x] T027 [US3] In `PKG/metrics.py` add the series from the contract: gauges `sessions_running` and `sessions_ended` read from the store at scrape time through a collector like the existing one, counters `collection_rounds{outcome}` (all outcomes pre-registered), `collected_events`, `collection_events_skipped`, `store_dropped{kind}` (kinds `events`, `sessions`, `stale`); add `record_round(summary)`, `record_collected(n)`, `record_skipped(n)`, `record_drop(kind, n)`; update help text of `oxp_checks`, `oxp_check_duration_seconds` and `oxp_up` to say "OXP request"
- [x] T028 [US3] Wire metrics in `PKG/main.py` and `PKG/checker.py`: `SessionStore(on_drop=metrics.record_drop)`, the checker calls `record_round`, `record_collected` and `record_skipped`; the gauges read `app.state.sessions`; update `log_startup` and the interval/timeout warning text to say "collection round" and log the four new settings; make T023 to T026 pass

**Checkpoint**: All three stories work together; existing health and metrics tests pass with unchanged expected outputs.

---

## Phase 6: Polish and cross-cutting

- [x] T029 [P] Add a load test in `SVC/tests/integration/test_collection_under_load.py`: 50 running sessions being collected against a mock OXP while 100 events/s are posted to `/callback`; assert `/health`, `/metrics` and the callback respond in under 1 s (SC-006)
- [x] T030 [P] Add a bounded-memory test in `SVC/tests/unit/test_sessions.py`: a large number of events across many sessions never exceeds the configured per-session and ended-session bounds and every drop is counted (SC-008)
- [x] T031 [P] Update `SVC/README.md`: replace the health-check description with session tracking and collection, document the four new settings, the new metrics, the `completed` end event, stale expiry of running sessions, which failures make OXP unreachable (connection error, timeout, 5xx) and which do not (4xx about one session), that `last_check_at` shows how old the OXP status is when no sessions are running, the in-memory/restart behaviour and the known limitation when OXP no longer holds a session's cursor event
- [x] T032 [P] Search for `healthz` in `SVC/` (excluding `.venv/` and `uv.lock`), including `SVC/docker-compose.yml`, `SVC/Dockerfile`, `SVC/scripts/smoke-container.sh` and `SVC/README.md`, and update or remove every hit that describes the periodic OXP check; leave hits that refer to the container's own HTTP health check
- [x] T033 Remove dead code left by the change (unused imports, the `/healthz` test helpers and fixtures, the `health_check_healthz_get` import) per constitution VII, keep `CheckResult` and `HealthState` unchanged, and run the linter and type checker configured in `SVC/pyproject.toml` with no new warnings
- [x] T034 [P] Update `docs/plans/ARCHITECTURE.md`: the bullet around L155-160 that describes the periodic `GET /healthz` check and says "Events are not stored", and the diagram line near L176 that shows `GET host.docker.internal:8081/healthz`, so they describe session tracking, per-session event collection and the in-memory store; `docs/plans/CHANGELOG.md` was left alone: it records changes to the repository template, not to this service
- [x] T035 Run the full suite with `uv run pytest` in `SVC/` and the container smoke check `SVC/scripts/smoke-container.sh`; walk through `specs/005-session-event-tracking/quickstart.md` and fix any step that does not behave as written

---

## Dependencies and order

- Phase 1, then Phase 2, block everything else.
- US1 (Phase 3) has no story dependency and is the MVP.
- US2 (Phase 4) needs US1's `SessionStore` (T009) and the settings (T005).
- US3 (Phase 5) needs US2's checker for the round summary and per-request health update, and US1's store for the gauges.
- Polish follows all stories; T029 and T030 need US2 and US3.
- Within a story: tests first and failing, then implementation. T009 before T010 and T011; T019 before T020; T020 before T021 and T022; T027 before T028.

## Parallel opportunities

- Phase 1: T003 alongside T002.
- Phase 2: T004 while T001 to T003 run.
- US1 tests T006, T007 and T008 together (T006 and T007 share a file, so write them in one pass).
- US2 tests T012 to T018 touch two files and can be drafted together before T019 starts.
- US3 tests T023 to T026 are in four different files.
- Polish T029 to T032 and T034 are in different files.

## Implementation strategy

1. **MVP**: Phases 1 to 3. Sessions are tracked and visible through the store, while the old check loop still runs.
2. **Increment 2**: Phase 4 swaps the `/healthz` check for collection and keeps `/health` working.
3. **Increment 3**: Phase 5 adds the operator-facing metrics and the end-to-end lifecycle test.
4. **Finish**: Phase 6 hardens, documents and cleans up.

## Phase 7: Follow-up - final request after the OXP indexing delay

- [x] T036 Fix the race where a session completing during an in-flight request cleared its final pass: `_collect` in `PKG/checker.py` marks an ended session collected only when a request sent after the end has caught up, and asks again otherwise; tests in `SVC/tests/unit/test_collector.py`
- [x] T037 Add `IOCCE_EVENT_INDEX_DELAY_SECONDS` (default 5, >= 0) to `PKG/config.py`, README, `.env.example` and `SVC/docker-compose.yml`, with tests in `SVC/tests/unit/test_config_sessions.py`
- [x] T038 Add `final_ready_at` and `final_ready()` to `PKG/sessions.py`: set from the service's receipt time of the end (also for stale ends), `due_sessions()` skips an ended session until it has passed; tests in `SVC/tests/unit/test_sessions.py`
- [x] T039 In `PKG/checker.py`, send the last request only once `final_ready`, and when a session ends mid-request ask again only after the delay; tests for the wait, every post-end request being at least the delay after the end, the mid-request case, stale sessions and retry after a failure

