# Research: Per-Application Settings for New Sessions

## R1. Where the MAS id is first known
- **Decision**: resolve in the checker, right after the first page of a session is stored, using the shared `MasIdCache`.
- **Rationale**: the id comes from the `session.start` span via SCOPE, and the lookup needs one event to strip the service-name prefix. The callback (`topology.session.started`) carries no MAS id and must stay under 1 s, so it cannot wait for a lookup. The cache is already consulted by detection, so sharing it costs no extra request.
- **Alternatives**: resolve in the callback (blocks it on SCOPE; no event to derive the plain id); resolve in detection (too late: it runs after collection, so the limits would not apply to collection).

## R2. Which tunables apply per session
- **Decision**: `max_events_per_session`, `events_page_size`, `event_index_delay_seconds`, `running_session_max_age_seconds`.
- **Rationale**: each is read for one session at a time (deque cap, request page size, final-request delay, idle expiry). `check_interval_seconds` drives one loop for all sessions, `check_timeout_seconds` is fixed in the HTTP client and the MAS-id cache at construction, `max_ended_sessions` bounds one shared store.
- **Alternatives**: honour all seven (needs per-application loops and clients; rejected under Simplicity).

## R3. Caching the application item
- **Decision**: none; one read per new session.
- **Rationale**: sessions are new far less often than events arrive, the read is off the hot path, and no cache means edits are seen by the next session with no staleness rule to document. Spec's last assumption is relaxed accordingly.
- **Alternatives**: LRU by MAS id bounded by `mas_id_cache_size` (adds invalidation questions for no measured need).

## R4. A lookup that fails versus a session with no id
- **Decision**: add `MasIdCache.known(session_id)`; unknown after `resolve` means the lookup failed, so limits stay unset and are retried next round. A found "no id" is final.
- **Rationale**: `resolve` returns an empty `StartSpan` for both; the cache stores only answers.
- **Alternatives**: change `resolve` to return a failure marker (touches detection and its tests).

## R5. Changing the event cap after events were stored
- **Decision**: rebuild the deque with the new `maxlen`; if fewer fit, oldest events go and the session is marked as having dropped events, as an overflow already does.
- **Rationale**: keeps one rule for "events lost", which detection already honours; a lowered cap on the first page is rare (first page is at most one page).

## R6. Store unreachable or CE id missing at that moment
- **Decision**: server-wide limits, fixed for the session (spec FR-007: try the store again for the next new session).
- **Rationale**: the spec fixes values at session start; retrying within the session would make behaviour depend on timing.
