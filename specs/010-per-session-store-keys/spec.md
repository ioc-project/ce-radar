# Feature Specification: Per-Session Cognition Store Items

**Feature Branch**: `feat/010-per-session-store-keys`  
**Created**: 2026-11-23  
**Status**: Draft  
**Input**: User description: "Make the cognition store items of the CE unique per session. The OXP cognition store identifies an item by (namespace, key) only: a write to an existing pair replaces the item, whatever its ce_id or metadata.session_id. The CE writes the fixed keys `input`, `state` and `output` under the one namespace `ioc.ce.security-detections`, so each new session overwrites the previous session's items and the cache-miss read of a session's saved state finds another session's or nothing. Change the keys the CE writes and reads so that every session has its own `input`, `state` and `output` items (the key carries the item kind and the session id, e.g. `output:<session_id>`), keep the namespace CE-specific and `metadata.session_id` set, read the saved state by its exact key, and update `make stack-store-query` and the docs and contracts that describe the store layout."

## Background

Observed on the full-stack environment: after several sessions the store held exactly one `input`, one `state` and one `output` item, all from the newest session; the results of earlier sessions were gone. The store's own documentation and schema say why: an item is identified by its namespace and key alone, and writing an existing pair replaces the item, including its owner and its session metadata. The session id is only a searchable attribute, not part of the identity.

Consequences today:

- Only the newest session's detection result survives; an operator or a downstream consumer cannot retrieve the result of any earlier session.
- A session's saved detector state is overwritten by the next session's, so after a restart or cache eviction the CE usually finds no state for the session (or the wrong one, which the metadata filter then hides) and restarts the session from its whole trace.
- Another CE that used the same namespace and key would replace this CE's items.

## Clarifications

### Session 2026-11-23

- Q: Are the items already stored under the fixed keys migrated? → A: No. They are left alone and no longer read (they sit in the base namespace `ioc.ce.security-detections` under the keys `input`, `state` and `output`, which the new layout never touches); a session whose saved state was under the old key restarts from its whole trace, which the detector supports.
- Q: How does the kind of an item (`input`, `state`, `output`) appear in its identity in the store? → A: In the namespace: `ioc.ce.security-detections.input`, `.state` and `.output`. The key is then only the session id. (Replaces the earlier proposal of a `<kind>:<session_id>` key.)
- Q: Should the store be cleaned up of old sessions' items? → A: Not by this feature; the store offers no per-item deletion, and retention is a separate concern.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every session keeps its own results (Priority: P1)

An operator runs several debates one after another. After each session is detected, its input record, its saved detector state and its detection result are stored in the cognition store and stay there when later sessions are processed. The operator can retrieve the result of any session, not only the newest.

**Why this priority**: This is the defect. Without it the CE's output is lost as soon as a second session is processed, so it is of no use to anyone who reads the store.

**Independent Test**: Process three sessions through the CE with a fake store that replaces an item on a repeated (namespace, key) as the real one does; confirm the store then holds three items in each of the namespaces `ioc.ce.security-detections.input`, `.state` and `.output`, each retrievable by its session id.

**Acceptance Scenarios**:

1. **Given** two sessions have each been detected, **When** the store is read, **Then** it holds a separate `input`, `state` and `output` item for each session, and the second session's write did not change the first session's items.
2. **Given** a session is detected again in a later round (more events, or the session ended), **When** the CE writes, **Then** that session's own three items are replaced, and no other session's item changes.
3. **Given** an item in the store, **When** it is read, **Then** its namespace shows the kind of item (`ioc.ce.security-detections.input`, `.state` or `.output`), its key is the session it belongs to, and `metadata.session_id` is still set to the session.
4. **Given** two sessions whose ids differ only slightly, or whose ids contain separators or other punctuation, **When** both are stored, **Then** their items never collide.

---

### User Story 2 - A session continues from its own saved state (Priority: P1)

After a restart of the CE, or after its in-memory cache dropped a session's state, the next detector run for that session reads the session's saved state back from the store and continues from it, instead of starting over.

**Why this priority**: The saved state is what lets a long session be detected incrementally and survive restarts. It only works if the stored state is the session's own.

**Independent Test**: Detect session A, then session B, then clear the CE's cache and detect session A again: the detector must receive A's state (not B's, not nothing).

**Acceptance Scenarios**:

1. **Given** a session's state is not in memory, **When** a run starts, **Then** the CE reads the item in the state namespace whose key is that session's id, and passes that state to the detector.
2. **Given** other sessions have written their own states since, **When** the first session's state is read, **Then** it is unchanged and is the one that was saved for that session.
3. **Given** no state item exists for the session, **When** a run starts, **Then** the detector starts the session with no prior state, as today.
4. **Given** the store holds items from before this change under the base namespace and the old fixed keys, **When** any session runs, **Then** those items are not read and do not affect the run; the session starts from its whole trace if it has no state item of its own.
5. **Given** the read fails (any error other than "not found"), **When** a run starts, **Then** the session is skipped for that round and is not started from empty state, as today.

---

### User Story 3 - Operators find a session's items easily (Priority: P2)

An operator of the full-stack environment asks for a session's stored result by its session id and gets it, whichever other sessions have run since. They can ask for the input record or the saved state of the session instead.

**Why this priority**: The helper is how people inspect results today; it must follow the new layout or it will report "nothing stored" for every session.

**Independent Test**: Run the helper for a stored session and for an unknown session: the first shows the session's item, the second says nothing is stored for it.

**Acceptance Scenarios**:

1. **Given** a stored session, **When** the operator runs the query for its session id, **Then** the session's detection result is shown.
2. **Given** a stored session, **When** the operator asks for the `input` or the `state` item of the session, **Then** that item is shown instead.
3. **Given** a session id with no stored items, **When** the query is run, **Then** it says nothing is stored for that session and does not show another session's item.
4. **Given** the documentation and the contract of the store layout, **When** a reader looks up where a session's results are, **Then** they describe the per-kind namespaces, the session-id key and the metadata, and why the identity must carry the session.

---

### Edge Cases

- A session id is very long or contains characters such as `:`, `/` or spaces: it is used as the key unchanged, and the store accepts it; if a limit makes that impossible, the session is skipped with a counted, content-free failure rather than writing a colliding or truncated key.
- The three kinds of one session never collide with each other (different namespaces), and two sessions never share a key within a namespace, whatever their ids look like.
- A failed write of one item (for example the state) does not stop the others from being attempted, and does not change another session's item; failure accounting is as today.
- The store grows by up to three items per session and nothing removes them (there is no per-item deletion). This is accepted here and noted for a retention follow-up.
- Items written by earlier versions (base namespace, fixed keys) remain in the store as orphans; they are neither migrated nor read, and a consumer must not rely on them.
- Metrics keep counting store writes by the kind of item (`input`, `state`, `output`), never by the session id, so their labels stay a fixed small set.
- Logs and metrics never contain message, question or explanation text; a session id may appear in logs as it does today, but no new content does.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The CE MUST write each session's `input`, `state` and `output` items so that the store identity (namespace and key) is unique per session and per kind of item, and a write for one session never replaces an item of another session or of another kind.
- **FR-002**: The kind of item MUST be part of the namespace, `ioc.ce.security-detections.<kind>` with `<kind>` one of `input`, `state`, `output`, and the key MUST be the session id exactly as received, with no prefix, escaping or truncation; built the same way for every write and read.
- **FR-003**: The CE MUST keep the namespaces under the CE-specific base `ioc.ce.security-detections`, MUST keep setting `metadata.session_id` (and the trace id when known) on every item, and MUST keep the CFN-issued `ce_id` as the owner of the item.
- **FR-004**: When a run starts without the session's state in memory, the CE MUST read the session's state item by its exact namespace and key, and use the newest if the store returns several (defensive: the real store's identity rule makes that impossible).
- **FR-005**: Items in the base namespace under the old fixed keys MUST NOT be read, written or deleted by the CE.
- **FR-006**: A read error other than "not found" MUST still skip the session for that round, and an absent state item MUST still start the session with no prior state (including a state of an unsupported detector protocol, which is discarded as today).
- **FR-007**: The write order, the content of each item (the input record, the detector state, the detection result) and the failure accounting MUST be unchanged.
- **FR-008**: Store write metrics MUST keep counting by the kind of item only, and logs MUST NOT gain content.
- **FR-009**: The helper that shows a stored item for a session MUST find it by the kind's namespace and the session id, MUST show the `output` item by default and let the operator choose `input` or `state`, and MUST say that nothing is stored for a session that has no such item (never another session's).
- **FR-010**: The documentation and contracts that describe the store layout (feature 008's cognition store contract, the CE README and the project constraints) MUST describe the per-kind namespaces, the session-id key and the reason for them, and MUST be consistent with each other.
- **FR-011**: The behaviour MUST be verified against a test store that identifies an item by namespace and key alone and replaces an existing item, like the real one, so a regression to shared identities fails a test.

### Key Entities

- **Session item**: one stored document of a session, identified by a namespace that names the item kind and a key that is the session id; carries the CE as owner and the session (and trace) as metadata.
- **Item kind**: `input` (the discussion record sent to the detector), `state` (the detector's saved session state), `output` (the detection result).
- **Session state lookup**: the read of a session's `state` item by its exact key when the in-memory cache has no state for it.

## Assumptions

- The store's identity rule (namespace and key) is that of the running OXP version and is not changed by this feature; the CE adapts to it. Because the namespace is an exact-match filter and subscription scope, a consumer can read or subscribe to one kind of item (for example only results) by its namespace.
- Consumers outside this repository that read the old base namespace and fixed keys (if any) are not known and will need to read the new namespaces; this is a breaking change to the store layout, stated in the documentation.
- Session ids are opaque, non-empty text produced by the instrumented application; the key is the id unchanged.
- Per-session cleanup, retention and any store-side delete are out of scope.
- The CE's caching, collection loop, detection and endpoints are unchanged.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After N sessions have been detected, the store holds results for all N: 100% of sessions have their `output` retrievable by session id, with none lost to a later session (tested with at least 3 sessions).
- **SC-002**: After a restart or cache eviction, 100% of sessions that have a stored state continue from their own state, and none receives another session's state.
- **SC-003**: Detecting a session never changes any item of another session (verified by comparing every other item before and after).
- **SC-004**: An operator can retrieve a stored session's result with one command and its session id, and gets an explicit "nothing stored" for an unknown session; the command answers or fails within its 10-second request limit.
- **SC-005**: Store-related metrics keep a fixed, small label set (three kinds of item) however many sessions are processed.
- **SC-006**: The full automated suite passes, including a test against a store with the real replace-on-same-identity behaviour; reverting to shared identities makes at least one test fail.
- **SC-007**: No message, question or explanation text, and no credential, appears in logs or metrics in any scenario above.
