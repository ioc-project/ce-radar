# Research: Session Tracking and Incremental Event Collection

All unknowns from the Technical Context are resolved below. Findings about OXP come from `ioc-scaling-oxp` (event-exporter schema, analytics API) and the installed `oxp-client`.

## R1. The "session ended" event type

- **Finding**: The event exporter schema (`realtime-client-event.schema.json`, `sessionEvent`) allows only `topology.session.started` and `topology.session.completed`. There is no `topology.session.ended`; `client_event.go` and the analytics API use `.completed` too. Any `.ended` delivery would already be rejected by schema validation (422).
- **Decision**: Treat `topology.session.completed` as the end-of-session event. The spec's "ended" is the state name; the event type is `completed`.
- **Rationale**: It is the only end event OXP produces. Accepting a type the schema forbids would be dead code (constitution VII).
- **Alternatives**: Also accept `topology.session.ended` (rejected: can never arrive); change the schema upstream (rejected: submodule files are never edited).

## R2. How to ask OXP for only new events

- **Finding**: `GET /api/v1/realtime/sessions/{session_id}/events` returns a page `{session_id, events, has_more}` ordered by `(event_time, event_id)`. Filters: `start_time` (inclusive), `start_event_id` (inclusive, `>=` on the same ordering), `end_event_id`, `categories`, `event_types`, `limit` (1-1000, default 100). `start_time` and `start_event_id` are mutually exclusive. Each event carries `event_id` and `time`. `oxp-client` exposes this as `get_session_events_api_v1_realtime_sessions_session_id_events_get` (async). Event items are untyped (`additional_properties` dict).
- **Decision**: Keep the last stored `event_id` per session as the cursor. Request with `start_event_id=<cursor>` and `limit=<page size>`; no cursor on the first request. Because the bound is inclusive, drop the first returned event if its id equals the cursor. Continue while `has_more` is true. No `event_types`/`categories` filter: the store wants the whole session.
- **Rationale**: The event id is exact and avoids time-precision and equal-timestamp problems that `start_time` would have. It also gives deduplication for free, since the order is total.
- **Alternatives**: `start_time=<last event time>` (rejected: inclusive, ties on the timestamp, needs an id set to dedupe); a seen-id set (rejected: grows with the session, cursor is enough).
- **Known limitation**: If OXP no longer holds the cursor event (its retention), the request fails with a 4xx every round. The failure is reported for that session only (it does not change OXP reachability, R3) and the other sessions are unaffected. Recovery is out of scope; the stale expiry (R6) eventually ends the session.

## R3. What happens to the health check

- **Decision**: Remove the `GET /healthz` call. `OxpChecker` keeps its name, settings and loop, and `run_once` becomes `run_round`. Every request that gives information about OXP itself records a `CheckResult` into the existing `HealthState`: a 2xx is a success; a connection error, timeout or 5xx is a failure; a 4xx about one session is a per-session failure and is recorded as a successful request, since OXP answered. So `/health`, `oxp_up` and `oxp_last_success_timestamp_seconds` keep their meaning: "the latest OXP request succeeded". A round with no running sessions makes no request and leaves the status unchanged (unknown until the first request).
- **Rationale**: Keeps `/health` and metrics compatible (FR-019, FR-020) with the smallest change, and reuses `CheckResult`/`HealthState` as they are.
- **Alternatives**: Keep a separate `/healthz` check (rejected by the spec, FR-018); add a new health field (rejected: breaks nothing today but adds surface for no need).

## R4. Where session state lives and how it is shared

- **Decision**: A new `SessionStore` in `sessions.py`, one instance per app, shared by the callback (writer of session state) and the checker (reader of running sessions, writer of events). Both run on the one asyncio loop and the store's methods contain no `await`, so each call is atomic without locks.
- **Rationale**: Matches how `HealthState` is shared today; no locking code to get wrong.
- **Alternatives**: `asyncio.Lock` (rejected: nothing to protect across awaits); external database (rejected: spec FR-023, in-memory only).

## R5. Ordering and duplicate session events

- **Decision**: Session record states `running` and `ended`. `started` on an unknown session creates it running; on a running or ended session it is a no-op. `completed` on an unknown session creates it ended; on a running session ends it; on an ended session it is a no-op. A session ended by `completed` is flagged `final_pending` until one more collection succeeds, then it is never visited again.
- **Rationale**: Implements FR-001 to FR-004 and FR-012 and the out-of-order edge case with two transitions and one flag.

## R6. Bounds

- **Decision**: Four new optional settings with defaults: `IOCCE_MAX_EVENTS_PER_SESSION=10000`, `IOCCE_MAX_ENDED_SESSIONS=1000`, `IOCCE_EVENTS_PAGE_SIZE=500` (2 to 1000; 1000 is the OXP maximum and a resumed page must hold more than the repeated cursor event), `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS=86400`. Events per session are kept in a `deque(maxlen=...)`; the oldest are dropped and counted. Ended sessions are evicted oldest-ended first and counted. A running session with no activity for the idle age is marked ended (stale) at the start of a round, so sessions whose sender died do not stay running forever; the expected running count is in the hundreds (spec assumption).
- **Decision (index delay)**: `IOCCE_EVENT_INDEX_DELAY_SECONDS` (default 5, 0 disables the wait) delays the final request after an end. The callback delivers events straight from the exporter, while OXP serves them from its store, so a request sent the instant a session completes could still miss the last events. The delay is measured from the service's receipt time, not the event's `time`, so sender clock skew cannot shorten it.
- **Rationale**: Gives FR-024 and SC-008 a fixed ceiling per session and per retained history. The cursor lives outside the deque, so dropping old events never causes re-download.
- **Risk**: A single event can be up to the callback's size scale; the bound is by count, not bytes. Accepted for now and documented.

## R7. Failure handling and fairness

- **Decision**: Each OXP request runs under `asyncio.timeout(IOCCE_CHECK_TIMEOUT_SECONDS)` with redirects off, as today. A 404 or an empty page for a session with no cursor means "nothing yet": nothing stored, no failure, retried next round (spec FR-028). Per-session failures are caught inside the loop over sessions and mapped to the existing reason strings (`HTTP N`, `timeout after Ts`, `connection error: Class`, `unexpected error: Class`). The cursor is advanced only after a page's events are stored. Round outcomes: `ok`, `partial` (some sessions failed), `failed` (every attempted session failed), `idle` (no request made).
- **Decision (malformed events)**: An event without a string `event_id`, or whose `session.id` differs from the requested session, is skipped and counted (`collection_events_skipped`), never logged with content.

## R8. Metrics

- **Decision**: Keep `oxp_checks{outcome}`, `oxp_check_duration_seconds` (now per OXP request), `oxp_up`, `oxp_last_success_timestamp_seconds`, `callback_*`. Add: `sessions_running`, `sessions_ended` (gauges read from the store at scrape), `collection_rounds{outcome}`, `collected_events` (counter), `collection_events_skipped`, `store_dropped{kind}` with kinds `events`, `sessions` and `stale`.
