# Feature Specification: Session Tracking and Incremental Event Collection

**Feature Branch**: `feat/005-session-event-tracking`  
**Created**: 2026-10-30  
**Status**: Draft  
**Input**: User description: "update the `ioc-ce-security-detections` server to manage sessions instead of doing health checks periodically. For events received with `topology.session.started`, the server should save the session id and mark it ended when later a `topology.session.ended` event is received. The checker should then update an internal storage for each session by using the client to pull all events since the last time it checked and add them to the internal storage per session. It should use the client to only receive the new events using the necessary filters. The checker should iterate over running sessions and do the updates."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Know which sessions are running (Priority: P1)

The event exporter delivers realtime events to the service. Two of them mark the edges of a session: a "session started" event and a "session completed" event (the end of a session). The operator wants the service to keep a record of every session it has been told about, and whether each one is still running or has ended, so that everything else the service does can be scoped to sessions that matter right now.

**Why this priority**: The session list is the foundation. Without it there is nothing to collect events for, so stories 2 and 3 cannot be delivered.

**Independent Test**: Send a "session started" event, then a "session completed" event for the same session, to the service's callback. Inspect the session record after each: it is running after the first and ended after the second.

**Acceptance Scenarios**:

1. **Given** no known sessions, **When** a valid "session started" event arrives for session S, **Then** S is recorded as running, with the time it was first seen.
2. **Given** S is running, **When** a valid "session completed" event arrives for S, **Then** S is marked ended, with the time it ended, and is no longer considered running.
3. **Given** S is already running, **When** another "session started" event arrives for S, **Then** S stays a single running session and nothing already collected for it is lost.
4. **Given** S is already ended, **When** a duplicate "session completed" event for S arrives, **Then** the record is unchanged.
5. **Given** an event of any other type arrives, **When** it is accepted, **Then** the set of known sessions does not change and the delivery is acknowledged exactly as before.
6. **Given** an invalid delivery is rejected (bad media type, too large, malformed, schema violation), **When** the service handles it, **Then** no session is created or changed.

---

### User Story 2 - Collect each running session's new events (Priority: P1)

The realtime callback only tells the service about a few events as they happen. The full history of a session lives in the OXP API. The operator wants the service to periodically walk through every running session, ask OXP only for the events that session has produced since the previous collection, and add them to the service's own per-session store, so the service holds a complete, ordered, duplicate-free picture of each running session without re-downloading what it already has.

**Why this priority**: This is the purpose of the feature and replaces the periodic health check. It depends only on story 1.

**Independent Test**: Start a session, let OXP report some events for it, run one collection, add more events on the OXP side, run another collection. The store holds all events for the session exactly once, and the second request to OXP asked only for events after the first batch.

**Acceptance Scenarios**:

1. **Given** a running session that has never been collected, **When** a collection round runs, **Then** all of the session's available events are retrieved and stored under that session.
2. **Given** a running session that was collected before, **When** a collection round runs, **Then** the request to OXP excludes everything already stored, and only new events are added.
3. **Given** more events exist than fit in one reply, **When** a collection round runs for that session, **Then** the service keeps requesting until it has caught up, without storing any event twice.
4. **Given** several running sessions, **When** a collection round runs, **Then** each is processed in turn and each one's events are stored only under its own session.
5. **Given** an ended session, **When** a collection round runs, **Then** it is not asked about, except once more to collect the events produced up to and including its end if that has not been done yet.
6. **Given** no running sessions, **When** a collection round runs, **Then** no request is made to OXP and the service stays idle until the next round.
7. **Given** OXP returns an error, times out or cannot be reached while collecting one session, **When** the round runs, **Then** that failure is recorded with a short reason containing no URLs, payloads or credentials, the remaining sessions are still attempted, nothing is lost or duplicated, and the failed session is retried in the next round from where it left off.
8. **Given** a session has just started and OXP has no events for it yet (OXP answers "not found" or an empty page, and the session has no stored events), **When** a round runs, **Then** nothing is stored, no failure is recorded, and the session is asked again in the next round.
9. **Given** OXP answers one session's request with a client error (4xx) while it answers other sessions normally, **When** a round runs, **Then** only that session is recorded as failed, OXP is still reported reachable, and the other sessions are collected.

---

### User Story 3 - See session and collection health at a glance (Priority: P2)

The operator used to read OXP reachability from `/health` and `/metrics`, driven by the periodic health check. With the health check gone, they still need to tell whether the service is working: whether OXP is answering, how many sessions are running and ended, and whether collection is keeping up.

**Why this priority**: The service is useful without it, but an operator cannot run a service blind, and existing health consumers (compose healthchecks, dashboards) must keep working.

**Independent Test**: Run the service against a reachable OXP and then an unreachable one; check `/health` and `/metrics` after each.

**Acceptance Scenarios**:

1. **Given** the latest collection round reached OXP, **When** `/health` and `/metrics` are read, **Then** OXP is reported as reachable.
2. **Given** the latest collection attempt could not reach OXP or OXP answered with an error, **When** they are read, **Then** OXP is reported as unreachable with the short failure reason.
3. **Given** no collection has been attempted yet (for example no sessions have ever started), **When** they are read, **Then** OXP status is reported as unknown, and the service itself is still reported as up.
4. **Given** the service is running, **When** `/metrics` is read, **Then** it shows the number of running sessions, the number of ended sessions, collection rounds by outcome, and the number of events collected.
5. **Given** any request to `/health`, `/metrics` or the callback, **When** it is handled, **Then** it does not itself trigger a request to OXP and still responds within the existing time limits.

---

### Edge Cases

- A "session completed" event arrives for a session the service never saw start (for example the service restarted in between): the session is recorded as ended, and its events are collected once so its history is not lost.
- A "session started" event arrives for a session that already ended: the record is not reopened silently; it is treated as a duplicate or out-of-order delivery and ignored. [See Assumptions.]
- Delivery order is not guaranteed: "completed" may arrive before "started" for the same session. The session must end up ended, not running.
- A session never receives a "completed" event (the sender died): after the configured idle age with no new events and no new session events it is marked ended as stale, collected once more, and then handled like any ended session.
- OXP returns an event the service already holds (overlapping boundary, redelivery, or retry after a partial failure): it is stored once.
- OXP returns a session id that does not match the one requested, or a malformed event: the offending event is skipped and counted, and does not stop the round.
- OXP does not recognise a session that already has stored events (for example its last stored event is no longer held by OXP): the failure is reported for that session only, the other sessions are unaffected, and the session keeps being retried.
- OXP is slow or unavailable only for new sessions it has not yet indexed: those sessions simply have nothing to collect yet and are retried without being reported as failures.
- The service restarts: all in-memory sessions and events are gone and the service starts empty; sessions already running at that moment are learned again only when their next events arrive. [See Assumptions.]
- Many sessions or very large sessions: stored data per session and in total is bounded, and the bounds are reported when they cause events or sessions to be dropped.
- A collection round takes longer than the interval between rounds: rounds never overlap; the next one starts after the current one finishes.
- Event contents (`input`, `output`) are never written to logs or returned by the service's endpoints, as for the callback today.

## Requirements *(mandatory)*

### Functional Requirements

**Session tracking**

- **FR-001**: On accepting a valid "session started" event, the service MUST record the event's session id as a running session, with the time it was first seen.
- **FR-002**: On accepting a valid "session completed" event, the service MUST mark that session as ended, with the end time, and MUST stop treating it as running.
- **FR-003**: Repeated "session started" or "session completed" events for the same session MUST NOT create duplicate session records or discard events already stored for it.
- **FR-004**: A "completed" event MUST win over a "started" event for the same session regardless of arrival order.
- **FR-005**: Events of other types MUST NOT change the set of sessions, and callback responses, validation and rejection behaviour MUST remain as they are today.
- **FR-006**: Rejected deliveries MUST NOT create or change sessions.

**Event collection**

- **FR-007**: The service MUST run a recurring collection round that visits every running session in turn, and MUST NOT run two rounds at the same time.
- **FR-008**: For each visited session, the service MUST ask OXP for that session's events only, and only for events newer than the latest one it already holds for that session; a session with nothing stored is asked for all of its events.
- **FR-009**: The service MUST keep requesting for a session until OXP reports no further new events, and MUST ask for them in bounded batches rather than all at once.
- **FR-010**: Collected events MUST be stored per session, in the order OXP reports them, with no event stored twice.
- **FR-011**: The point from which the next request for a session starts MUST advance only after the events it covers are stored, so a failure never causes events to be skipped.
- **FR-012**: When a session has ended, the service MUST collect its remaining events once and then stop asking about it.
- **FR-013**: A failure while collecting one session MUST NOT prevent the other sessions in the round from being attempted, and MUST NOT stop later rounds.
- **FR-014**: Each request to OXP MUST be limited by the existing total time limit setting, and redirects MUST NOT be followed.
- **FR-015**: Failure reasons MUST be limited to status codes or error class names, with no URLs, payloads or credentials.
- **FR-016**: Malformed events in an OXP reply MUST be skipped and counted without failing the session's round.
- **FR-017**: When no sessions are running, a round MUST make no requests to OXP.

**Replacing the periodic health check**

- **FR-018**: The service MUST no longer perform a stand-alone periodic OXP health check.
- **FR-019**: OXP reachability reported by `/health` and `/metrics` MUST be derived from the most recent request made to OXP during collection: success on any non-error reply, failure on a connection error, a timeout or a server error (5xx). A client error (4xx) about one session is a failure of that session only and MUST NOT mark OXP unreachable. Reachability is unknown until a request has been made.
- **FR-020**: `/health` MUST keep reporting the service itself as up whether or not OXP is reachable or any session exists, and its response MUST stay compatible with current consumers.
- **FR-021**: `/metrics` MUST expose the count of running sessions, the count of ended sessions, collection rounds by outcome, and the total number of events collected, in addition to the metrics that exist today.
- **FR-022**: `/health`, `/metrics` and the callback MUST NOT trigger a request to OXP.

**Storage and limits**

- **FR-023**: Sessions and their events MUST be held in service memory only; no database or file is introduced.
- **FR-024**: The number of events kept per session, and the number of ended sessions kept, MUST be bounded by settings with documented defaults; when a bound is reached the oldest data is dropped first and the drop is counted in metrics and logged without event contents. Running sessions are bounded by an idle age (FR-027).
- **FR-025**: The collection interval and per-request time limit MUST be configurable. The existing interval and timeout settings keep their names and meaning, and no new setting is required to start the service.
- **FR-026**: Event `input` and `output` MUST NOT appear in logs, metrics, `/health`, or any other response from the service.
- **FR-027**: A running session that has had no new stored event and no new session event for the configured idle age (default 24 hours) MUST be marked ended as stale, collected once more, and counted in metrics as a drop of kind stale.
- **FR-028**: A session with no stored events for which OXP answers "not found" or returns an empty page MUST NOT be recorded as a failure, MUST store nothing, and MUST be asked again in the next round.
- **FR-029**: The last request for an ended session MUST be sent at least a configured delay (default 5 seconds, the assumed time OXP needs to index an event) after the end was received, and a session is collected only once such a request has caught up; until then the final pass stays pending and is retried.

### Key Entities

- **Session**: One run being tracked, identified by the session id carried in events. Has a state (running or ended), the time it was first seen, the time it ended (if it has), and the point up to which its events have been collected.
- **Collected Event**: One event for a session as reported by OXP, with its own identifier and time, held under exactly one session and never repeated within it.
- **Collection Round**: One pass over all running sessions. Has a start time, a duration, the number of sessions visited, the number of new events stored, and an outcome (`ok` when every request succeeded, `partial` when some sessions failed, `failed` when every attempted session failed, `idle` when no request was needed).
- **OXP Reachability**: The most recent success or failure of a request to OXP during collection, with its time and a short reason when failed. Unknown until the first request.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a session starts, it appears as running in the service within 1 second of the "started" event being accepted, and after it ends it no longer counts as running within 1 second of the "completed" event being accepted.
- **SC-002**: For a running session, every event OXP has for it is held by the service within two collection intervals of the event being produced, with 0 missing and 0 duplicate events across 1,000 consecutive events spread over many rounds.
- **SC-003**: After the first collection of a session, each later request for that session transfers only new events; in a test where a session already holds 10,000 events and 5 new ones appear, only those 5 are retrieved.
- **SC-004**: A failure on one of 50 running sessions does not delay or prevent collection for the other 49 in that round, and the failed session catches up with 0 lost events in the next successful round.
- **SC-005**: With 0 running sessions, the service makes 0 requests to OXP over any period.
- **SC-006**: `/health`, `/metrics` and the callback keep responding in under 1 second and the callback keeps sustaining 100 events per second, while collection is running against 50 running sessions.
- **SC-007**: An operator can tell from `/health` or `/metrics` within one scrape whether OXP is reachable, how many sessions are running and ended, and whether the last round succeeded.
- **SC-008**: Memory use stays within the configured bounds under a sustained load of one million events across thousands of sessions, with dropped data reported rather than silently lost.
- **SC-009**: No event `input` or `output` content appears in any log line, metric or response during the full test suite.

## Assumptions

- This feature replaces the periodic OXP health check introduced in features 001 and 004; the check loop is repurposed as the collection loop, and the existing interval and timeout settings are reused for it.
- Session identity is the session id in the received event; sessions are tracked from the moment the service sees a "started" event. Sessions that began before the service started, or while it was down, are not discovered until a "started" or "ended" event for them arrives.
- Session and event storage is in memory only and is lost on restart, consistent with how the service holds state today. Persistence is out of scope.
- The OXP API can return a session's events filtered to those after a given point in time or event, in batches, and with its own event ids that can be used to avoid duplicates. The client library already exposes this per-session query.
- The point from which to continue is the newest stored event of the session, with the event id used to remove an event that is returned twice at the boundary.
- A "started" event for an already ended session is ignored rather than reopening the session, since a session id is not reused.
- Ended sessions and their events are kept for inspection up to a bounded count and then discarded oldest first; the exact defaults are decided at planning time.
- Exposing the stored events (for example through a new endpoint) is out of scope; this feature builds the store and the collection behind it.
- Authentication to OXP, the registry setup and the callback's validation rules are unchanged.
- No more than a few hundred sessions are expected to be running at once; collection is sequential per round.
- OXP's end-of-session event is `topology.session.completed`; its event schema has no `topology.session.ended`, so the user's "ended" wording means that event. The service keeps *ended* as the name of the session state.
- The idle age for stale running sessions is configurable and defaults to 24 hours.
- OXP may need some time to index an event after it happens. The service assumes a configurable maximum (default 5 seconds) and sends the last request for an ended session only after it, measured from when the service received the end, not from the sender's clock.
- During a quiet period with no running sessions the reported OXP status is the one from the last request made; `last_check_at` in `/health` tells the operator how old it is.
- OXP is queried without a tenant or application scope; scoping to a tenant is out of scope.
