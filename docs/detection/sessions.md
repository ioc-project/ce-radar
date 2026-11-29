# Sessions and the check loop

RADAR learns that a session exists from the event exporter, and it reads the session's events from the SCOPE API. This page describes how both parts work.

## Session lifecycle events

The event exporter posts realtime client events to `POST /callback` (see [HTTP endpoints](../integration/http.md)). Two event types change the session store:

| Event type | Effect |
|------------|--------|
| `topology.session.started` | Creates the session as running, or refreshes its last activity. |
| `topology.session.completed` | Ends a running session and marks it for a final collection. |

The event schema has no `.ended` type. An ended session is never reopened: a session id is not reused. Every other event type is counted in the metrics but does not change the store, because RADAR takes the session's events from SCOPE, not from the callback.

## The session store

The store is in memory. It is lost when the service restarts, and it holds one entry per session with the events collected so far, the id of the newest stored event (the cursor) and the bookkeeping for the detector. Event contents are held as received and are never logged.

These optional settings bound it. See the [configuration reference](../configuration/index.md) for all settings.

| Setting | Default | Bound |
|---------|---------|-------|
| `IOCCE_MAX_EVENTS_PER_SESSION` | `10000` | Events kept per session. When more arrive, the oldest are dropped and the session is no longer detected (the early rounds cannot be rebuilt); a warning is logged once. |
| `IOCCE_MAX_ENDED_SESSIONS` | `1000` | Ended sessions kept. The oldest ended session is evicted first. |
| `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | `86400` | A running session with no activity for longer than this is ended. |

## The check loop

One loop runs on the service's event loop. Every `IOCCE_CHECK_INTERVAL_SECONDS` (default `30`) it runs a round. A round never overlaps another. In a round, for each due session, RADAR does the following:

1. It requests the session's events from the SCOPE API with `limit` set to `IOCCE_EVENTS_PAGE_SIZE` (default `500`, from 2 to 1000) and, once it has events, `start_event_id` set to the id of the newest stored event. Only new events are transferred. The SCOPE bound is inclusive, so the first returned event, which equals the cursor, is dropped.
2. While the page says `has_more`, it requests the next page. If a page adds nothing, it stops rather than ask for the same page again.
3. It stores the new events. Malformed events, and events of another session, are skipped and counted.
4. It runs the detector if a run is due (below).

A session is due while it is running, and after it ended until its final collection is done. A failure for one session is logged with a status code or class name only and does not stop the others. A 404 for a session that has no stored events yet is treated as "SCOPE has not indexed it yet".

### The final request for an ended session

SCOPE may still be indexing events when a session ends. The last request for an ended session is therefore sent only after `IOCCE_EVENT_INDEX_DELAY_SECONDS` (default `5`) has passed since RADAR received the completion. Until then the final collection stays pending for a later round.

## When a detector run is due

The detector runs over all of a session's events, once per session and round, and only when something new needs covering:

- For a running session, when the newest stored event is not the one the last successful run covered.
- For an ended session, after its final collection, when there are events the last run did not cover or the last run did not know the session had ended.
- Never for a session that lost events to the per-session bound.
- A run that finds no complete round yet is skipped, and the session stays due.

A run that fails is retried in a later round. See [Verdicts](verdicts.md) for what a run produces and [Cognition store](store.md) for where it goes.
