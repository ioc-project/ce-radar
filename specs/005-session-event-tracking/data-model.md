# Data Model: Session Tracking and Incremental Event Collection

All data is in memory (spec FR-023). Nothing is persisted, so there is no migration (`db-migration.md` omitted).

## Session

| Field | Type | Notes |
|-------|------|-------|
| `id` | string | Session id from the event envelope (`session.id`); key of the store. Never empty: events with an empty id are not session events and are ignored for tracking. |
| `state` | `running` \| `ended` | Starts `running` on `started`; `ended` on `completed`. |
| `first_seen_at` | datetime (UTC) | Time the service first learned of the session. |
| `last_activity_at` | datetime (UTC) | Time of the latest `started`/`completed` event for the session or of the latest stored event; drives stale expiry. |
| `ended_at` | datetime \| None | Event `time` of the `completed` event, or the time the session was marked stale. |
| `cursor` | string \| None | `event_id` of the newest stored event; `None` until something is stored. |
| `final_pending` | bool | True from `completed` until one collection after it succeeds. |
| `final_ready_at` | datetime \| None | Receipt time of the end plus `IOCCE_EVENT_INDEX_DELAY_SECONDS`; the final request is not sent before it. |
| `events` | bounded deque of Collected Event | Oldest dropped at `IOCCE_MAX_EVENTS_PER_SESSION`. |

### State transitions

| Current | Event | Result |
|---------|-------|--------|
| (none) | `started` | new, `running`, `final_pending=False` |
| (none) | `completed` | new, `ended`, `final_pending=True` |
| `running` | `started` | unchanged |
| `running` | `completed` | `ended`, `ended_at` set, `final_pending=True` |
| `ended` | `started` | unchanged (not reopened) |
| `ended` | `completed` | unchanged |
| `ended`, `final_pending` | a request sent after the session ended caught up (`has_more=false`, or nothing yet) | `final_pending=False` |
| `running` | idle longer than `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` (checked at the start of each round) | `ended` (stale), `ended_at=now`, `final_pending=True`, `store_dropped{kind="stale"}` +1 |

A session is **due for collection** when `state == running`, or `final_pending` is true and `final_ready_at` has passed.

## Collected Event

The event dict as returned by OXP. Required for storage: string `event_id`, and `session.id` equal to the owning session. `input`/`output` are held in memory as received and are never logged, put in metrics or returned by any endpoint. Unique within a session by `event_id`, guaranteed by the cursor rule (drop a leading event equal to the cursor).

## Collection Round

Not stored. Produces: sessions visited, events stored, outcome (`ok`, `partial`, `failed`, `idle`), recorded in `collection_rounds{outcome}` and the debug log.

## OXP Reachability

The existing `CheckResult` (`checked_at`, `success`, `duration_seconds`, `reason`) held in `HealthState.latest`; now written after each OXP request made during collection that shows OXP answering (2xx) or failing (5xx, 3xx, timeout, transport error); a 4xx about one session is written as a success, since OXP answered.

## Retention

- Events per session: newest `IOCCE_MAX_EVENTS_PER_SESSION` (default 10000).
- Ended sessions: the `IOCCE_MAX_ENDED_SESSIONS` most recently ended, in the order they ended (default 1000). Eviction removes the session and its events and increments `store_dropped{kind="sessions"}`.
- Running sessions: marked ended (stale) after `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` (default 86400) without activity, then retained or evicted like any ended session.

## Settings (additions; all optional)

| Variable | Default | Constraint |
|----------|---------|------------|
| `IOCCE_MAX_EVENTS_PER_SESSION` | 10000 | integer > 0 |
| `IOCCE_MAX_ENDED_SESSIONS` | 1000 | integer > 0 |
| `IOCCE_EVENTS_PAGE_SIZE` | 500 | 2 to 1000 |
| `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | 86400 | number > 0 |
| `IOCCE_EVENT_INDEX_DELAY_SECONDS` | 5 | number >= 0 |

`IOCCE_CHECK_INTERVAL_SECONDS` is now the pause between collection rounds and `IOCCE_CHECK_TIMEOUT_SECONDS` the deadline of each OXP request; names, defaults and validation are unchanged.
