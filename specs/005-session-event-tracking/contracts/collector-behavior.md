# Contract: Session Tracking and Collection Behaviour

## Inbound: `POST <IOCCE_CALLBACK_PATH>` (unchanged externally)

Responses, status codes and validation are exactly as in feature 002. After a delivery is accepted, a side effect is added:

| Event `type` | Effect on the session store |
|--------------|-----------------------------|
| `topology.session.started` | session `session.id` becomes/stays known as running (see data-model transitions) |
| `topology.session.completed` | session becomes/stays ended and is marked for a final collection |
| anything else | none |

Rejected deliveries (415, 413, 400, 422) have no effect. Events with an empty `session.id` have no effect.

Note: the end event type is `completed`; the event schema does not allow `topology.session.ended` (see research R1).

## Outbound: OXP API, per due session

| Aspect | Value |
|--------|-------|
| Request | `GET <IOCCE_OXP_API_BASE_URL>/api/v1/realtime/sessions/{session_id}/events` made by `oxp-client` |
| Scope | no `tenant_id` or `mas_id` |
| Query | `limit=<IOCCE_EVENTS_PAGE_SIZE>` (2 to 1000: the bound is inclusive, so a resumed page of 1 could never advance); `start_event_id=<cursor>` when the session has a cursor; nothing else |
| Paging | repeat with the new cursor while `has_more` is true |
| Dedupe | a first returned event whose `event_id` equals the cursor is dropped |
| Deadline | `IOCCE_CHECK_TIMEOUT_SECONDS` per request |
| Redirects | not followed (3xx is a failure) |
| Overlap | none; rounds and sessions are sequential |
| No due sessions | no request |

Final pass rule: an ended session is marked collected only when a request sent at least `IOCCE_EVENT_INDEX_DELAY_SECONDS` after the end was received has caught up (the delay is measured on the service's clock from when the end arrived). Until then the session is not asked about. If the session ends while a request is in flight, the collector asks again once the delay has passed (in the same round if it already has, otherwise in a later round), so every event up to the end is requested after the end. A failed request leaves the final pass pending for the next round.

Cursor rule: after a page, the cursor becomes the last stored `event_id` only after that page's events are stored.

## Outcome mapping (per request)

| Outcome | Recorded in HealthState | Session effect |
|---------|-------------------------|----------------|
| HTTP 200 with a page | success | events stored, cursor advanced |
| HTTP 404, or a 200 with no events, for a session with no cursor | success (OXP answered) | nothing stored, no failure; retried next round |
| Other HTTP 4xx N | recorded as a success of the request (OXP answered) | session failed with reason `HTTP N`; cursor unchanged; retried next round |
| HTTP 5xx N, or 3xx N | failure, `HTTP N` | none; retried next round |
| Timeout | failure, `timeout after <T>s` | none; retried next round |
| Connection or transport error | failure, `connection error: <Class>` | none; retried next round |
| Any other exception | failure, `unexpected error: <Class>` | none; retried next round |

Reasons never include URLs, bodies, event input/output or credentials. A failure on one session does not stop the round.

## `/health` (shape unchanged)

`oxp.status` is `reachable`/`unreachable` from the latest OXP request made during collection (failure means a connection error, timeout, 5xx or unexpected redirect; a 4xx about one session does not count), and keeps its last value while no running session exists, with `last_check_at` showing its age; `unknown` before any; `oxp.last_check_at` is that request's time; `oxp.reason` its failure reason. `status` stays `"alive"`.

## `/metrics` (additions)

| Metric | Type | Labels |
|--------|------|--------|
| `sessions_running` | gauge | none |
| `sessions_ended` | gauge | none |
| `collection_rounds` | counter | `outcome` in `ok`, `partial`, `failed`, `idle` |
| `collected_events` | counter | none |
| `collection_events_skipped` | counter | none |
| `store_dropped` | counter | `kind` in `events`, `sessions`, `stale` |

Existing metrics keep names and meaning; `oxp_checks` and `oxp_check_duration_seconds` now count OXP requests during collection.

## Settings

See data-model "Settings". No new required setting.
