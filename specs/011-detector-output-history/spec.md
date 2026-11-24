# Feature Specification: Detector Output History

**Feature Branch**: `feat/011-detector-output-history`  
**Created**: 2026-11-23  
**Status**: Draft  
**Input**: User description: "update the `ioc-ce-security-detections` detector loop to add an additional key to the store of kind 'history'. Before saving the output of the detector by replacing the 'output' kind value for the session (key), the loop should append the current 'output' to the history kind value (an array) and truncate it to a configurable length."

## Background

A session is detected again in every later round, and each run replaces the session's `output` item in the cognition store (feature 010: namespace `ioc.ce.security-detections.output`, key = the session id). Only the newest detection result of a session survives. A consumer cannot see how the verdict of a session evolved from round to round, or what the previous result was before the latest one replaced it.

This feature keeps a bounded trail of the results that were replaced, in a new item kind `history`, next to the existing `input`, `state` and `output`.

## Clarifications

### Session 2026-11-23

- Q: Which result is appended to the history: the one about to be replaced, or the new one? → A: The one about to be replaced (the stored `output` of the session before this run overwrites it), as the description says ("append the current 'output'" before "replacing the 'output'"). The newest result therefore lives in `output`, and `history` holds the results it superseded, oldest first, newest last.
- Q: How does `history` appear in the store identity? → A: As a fourth kind, the same way as feature 010: namespace `ioc.ce.security-detections.history`, key = the session id, `metadata.session_id` set, the CFN-issued `ce_id` as owner. The value is an array of detection results.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A session's earlier results are kept (Priority: P1)

An operator or a downstream consumer reads a session's `history` item and sees the detection results the session had in earlier rounds, in order, while `output` still shows the newest result.

**Why this priority**: This is the whole feature; without it the evolution of a verdict is lost each round.

**Independent Test**: Detect one session in three consecutive rounds against a fake store that replaces an item on a repeated (namespace, key). After round 3, `output` is round 3's result and `history` is `[round 1 result, round 2 result]`.

**Acceptance Scenarios**:

1. **Given** a session detected for the first time (no stored `output`), **When** the run completes, **Then** `output` holds the result and no `history` item is written (there is nothing superseded yet).
2. **Given** a session with a stored `output` and no `history`, **When** it is detected again, **Then** `history` is written holding an array of that one previous result, and `output` is replaced by the new result.
3. **Given** a session with a stored `history`, **When** it is detected again, **Then** the stored `output` is appended as the last element of the array and `output` is replaced by the new result.
4. **Given** two sessions, **When** either is detected, **Then** the other's `history` and `output` are unchanged (identity is per session, as in feature 010).
5. **Given** an item in the store, **When** it is read, **Then** its namespace is `ioc.ce.security-detections.history`, its key is the session id, `metadata.session_id` is set and the owner is the CFN-issued `ce_id`.

---

### User Story 2 - The history stays bounded (Priority: P1)

The operator sets how many results a history keeps. Once the history is longer than that, the oldest results are dropped, so the stored item does not grow without limit.

**Why this priority**: Long sessions run many rounds; an unbounded array would make the item, and every write of it, grow without limit.

**Independent Test**: With the length set to 3, detect a session in six rounds: `history` has exactly the 3 most recent superseded results, oldest first.

**Acceptance Scenarios**:

1. **Given** a history length of N and a stored history already holding N results, **When** the session is detected again, **Then** the new history holds the N newest results (the oldest is dropped, the just-superseded `output` is last).
2. **Given** the length is not configured, **When** the CE starts, **Then** a documented default applies.
3. **Given** the stored history is longer than the configured length (the setting was lowered), **When** the session is detected again, **Then** it is cut to the configured length in that write.
4. **Given** the length is set to 0, **When** sessions are detected, **Then** no `history` item is read or written and behaviour is as before this feature.
5. **Given** an invalid length (negative or not a whole number), **When** the CE starts, **Then** it fails fast naming the setting, like the other settings.

---

### User Story 3 - A failing history never costs the result (Priority: P2)

If the history cannot be read or written, the session's new `output` (and `state`) is still stored, and the failure is counted like any other store failure.

**Why this priority**: The history is secondary; the current result and the saved state are what the CE exists to deliver.

**Independent Test**: Make the history read, then the history write, fail in a fake store: the run still writes `output` and `state`, the failure is counted under the history kind, and no stored history is overwritten by a partial value.

**Acceptance Scenarios**:

1. **Given** the read of the stored `output` or `history` fails (any error other than "not found"), **When** the session is detected, **Then** the `history` item is left untouched (never replaced by a shortened or empty array), the new `output` is still written, and the failure is counted.
2. **Given** the `history` write fails, **When** the run continues, **Then** `output` is still written, the failure is counted and logged, and the run's outcome is unaffected: the session is marked detected, so the detector is not run again just to retry the history.
3. **Given** the stored `history` value is not an array (corrupt or foreign), **When** the session is detected again, **Then** it is treated as empty and replaced by an array holding the superseded result, and the discard is logged without content.

---

### Edge Cases

- The detector fails or the session is skipped (no complete round, mapping error, no CE id, state read failure): nothing is read or written for history; `output` is not replaced, so nothing is superseded.
- A re-run produces an `output` identical to the stored one (for example a retry): it is still appended; the history records replaced writes, not distinct verdicts.
- The write of `output` fails after the history write succeeded: the run is failed (as today) and re-run, so the retry appends the same superseded result again. The history is written first so a failure cannot lose a result; this duplicate is accepted and noted.
- Restart or cache eviction: the history is read from the store, not memory, so it survives restarts.
- Items written before this feature have no history; the first re-detection after the upgrade starts it.
- A very large session id or result: the id is the key unchanged, as in feature 010; the array is bounded by the configured length, and a store limit that rejects the item is a counted, content-free write failure.
- Metrics keep counting store reads and writes by kind of item (now four fixed kinds, never the session id); logs and metrics never contain result, message, question or explanation text.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Before replacing a session's `output` item, the detector loop MUST append the session's currently stored `output` value to the session's `history` item, an array ordered oldest first, then write the array, then write the new `output`.
- **FR-002**: The `history` item MUST be a fourth kind in the layout of feature 010: namespace `ioc.ce.security-detections.history`, key = the session id unchanged, `metadata.session_id` (and the trace id when known) set, the CFN-issued `ce_id` as owner, value = an array of detection results.
- **FR-003**: The history MUST be truncated to a configurable maximum number of entries, keeping the newest and dropping the oldest, in the same write that appends. The setting MUST have a documented default, MUST be validated at startup, and a value of 0 MUST disable the feature (no read, no write of history).
- **FR-004**: When no `output` is stored for the session (first detection), nothing MUST be appended and no `history` item written.
- **FR-005**: The current `output` and `history` MUST be read from the store at each run (not from memory), so the history survives restarts and cache eviction and is correct per session.
- **FR-006**: A failed read of the stored `output` or `history`, or a failed `history` write, MUST NOT prevent the new `output` and `state` from being written, MUST NOT replace the stored history with a partial value, and MUST be counted as a store failure under the history kind. A history failure MUST NOT change the outcome of the run (a failed outcome makes the checker re-run the detector, and each re-run would append the same superseded result again).
- **FR-007**: A stored `history` that is not an array MUST be treated as empty; the replacement MUST be a valid array.
- **FR-008**: The content of `input`, `state` and `output` items, their keys and namespaces, the order of the `input` write, the detector call and the `state` write, and the state cache MUST be unchanged.
- **FR-009**: Store metrics and logs MUST name the kind `history` the same way as the other kinds, never carry the session id as a label, and never contain result content.
- **FR-010**: The helper that shows a stored item (`make stack-store-query`) MUST accept `history` as a kind, and the documentation and contracts of the store layout (feature 008's contract, the CE README, project constraints, configuration reference) MUST describe the history item, its ordering, its length setting and its failure behaviour, consistently.
- **FR-011**: The behaviour MUST be verified against a test store that replaces on a repeated (namespace, key), including multi-round, truncation, disabled, first-detection, read-failure, write-failure and non-array scenarios.

### Key Entities

- **History item**: the stored array of a session's superseded detection results, oldest first, identified by the history namespace and the session id.
- **Superseded result**: the `output` value that a run is about to replace.
- **History length**: the configured maximum number of entries kept per session.

## Assumptions

- The default history length is 10 entries (large enough to see a trend, small enough to bound the item); the setting is an environment variable in the CE's `IOCCE_` family (name chosen at planning).
- The store accepts an array as an item value (the value is free-form JSON); to be confirmed at planning against the running OXP.
- Reading the stored `output` and `history` adds up to two store reads per detection run, which is negligible against a detector (model) call.
- The CE is the only writer of a session's items, and runs one detection at a time, so the read-modify-write of the history cannot interleave with another.
- Retention of whole sessions' items, and deletion of old histories, remain out of scope (as in feature 010).
- Consumers read `history` by its namespace; no consumer is known to need a different shape.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a session is detected in K rounds (K ≥ 2) with the length at least K−1, 100% of the K−1 superseded results are retrievable from the session's history, in round order.
- **SC-002**: With length N, a session detected in more than N+1 rounds never has more than N history entries, and they are always the N most recent superseded results.
- **SC-003**: Detecting one session never changes another session's `history` or `output` (compared before and after).
- **SC-004**: With the length at 0, the set of store requests of a run is identical to before this feature.
- **SC-005**: In every history failure scenario, the new `output` and `state` are still stored, and no stored history is ever replaced by a shorter or empty one because of a failed read.
- **SC-006**: An operator retrieves a session's history with one command and its session id, and gets an explicit "nothing stored" for a session with none.
- **SC-007**: Store metrics keep a fixed label set (four kinds) however many sessions are processed, and no result text or credential appears in logs or metrics.
- **SC-008**: The full automated suite passes, including the multi-round scenarios against a replace-on-same-identity store.
