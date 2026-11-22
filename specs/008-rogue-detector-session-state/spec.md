# Feature Specification: Rogue Detector Session Processing with Persisted Session State

**Feature Branch**: `feat/008-rogue-detector-session-state`  
**Created**: 2026-11-17  
**Status**: Draft  
**Input**: User description: "Modify the existing CE in `ioc-ce-security-detections` to change the inner loop handling events within a session to convert those events to the input required by the package in `ioc-governance-security-detections-techniques/library` which will be used to process the events. The input to the detector package is specified in `ioc-governance-security-detections-techniques/library/belief_rogue_detector/contracts/input_trace.py`. Instantiate the `ioc-governance-security-detections-techniques/library/belief_rogue_detector/detector.py:Detector` class to process the events using the `detect` method. The `SessionState` should be cached in a memory LRU cache of configurable size. After each run, the SessionState should be saved to the cognition store using the oxp-client with a new key 'state' instead of 'output'. If the memory cache has a miss for the sessionstate, it should be retrieved from the cognition store using the mas-id and session-id. The result in the detectionresponse should be stored in the 'output' key."

## Clarifications

### Session 2026-11-18

- Q: Does the detector receive only the newest events or all previous rounds? → A: Every run receives all completed rounds so far, rebuilt from all events collected for the session; the newest events only decide whether a run is due.
- Q: What happens when a participant has no turn in a round? → A: While the session runs, such a round and every later round are held back until the turn arrives. When the session ends, remaining gaps are filled with an empty message and no choice, and one final run is made.
- Q: Should the choice and the answer options be taken from the events? → A: The choice is taken from the turn: a participant's output is JSON with `message` and `choice_index`, and `choice_index` is the choice (none when absent or not an integer). The options are not taken from the events: they are placeholder options with empty text, id 0 plus one per distinct chosen index, because the algorithm does not use them yet, the detector requires at least one option and a choice must be an option id. (Earlier answer: every choice none and one placeholder option; superseded.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Detect rogue participants in a running session (Priority: P1)

An operator runs the CE next to a multi-agent discussion (several agents exchanging messages and choosing among answer options, round by round). As the session's events are collected, the CE turns the events into the discussion record the rogue-participant detector understands, runs the detector over every round completed so far, and records the detector's verdict (decision, per-agent scores, suspects) in the cognition store as the session's output.

**Why this priority**: This replaces the CE's current per-session handling with real detection. Without it the CE produces no security verdict.

**Independent Test**: Feed a session's events (a question, its options, and several completed rounds of agent turns) through the collection loop with a stubbed detector and a mock OXP, and confirm the detector receives a valid discussion record and its result is written to the cognition store under the `output` key.

**Acceptance Scenarios**:

1. **Given** a running session whose collected events contain one or more completed rounds, **When** the collection loop handles that session, **Then** the events are converted to a valid detector input and the detector is run once on it.
2. **Given** the detector returns a response, **When** the run finishes, **Then** the detector's result is stored in the cognition store for that session under the `output` key.
3. **Given** a session gains another completed round, **When** the loop handles it again, **Then** the detector receives every completed round so far, not only the new one.
4. **Given** a session with no completed round yet, **When** the loop handles it, **Then** the detector is not run and nothing is written.
5. **Given** a discussion record was built for a session, **When** the detector is about to run, **Then** the record is stored under the `input` key, replacing the previous one.

---

### User Story 2 - Continue a session from saved detector state (Priority: P1)

After every detector run the CE saves the session state the detector returned, so the next run continues the session instead of starting over, even after the CE restarts or the in-memory copy has been discarded.

**Why this priority**: The detector is designed to be handed its previous state on each call. Without persisting it, every run repeats earlier work and the CE cannot survive a restart.

**Independent Test**: Run a session through two rounds; verify that the first run's state is written under the `state` key, that the second run receives that state, and that after clearing memory and the cognition store lookup is used, the second run still receives it.

**Acceptance Scenarios**:

1. **Given** a detector run completes, **When** the result is recorded, **Then** the session state is written to the cognition store under the `state` key, separate from the `output` key.
2. **Given** a session's state is held in the in-memory cache, **When** the next run starts, **Then** that cached state is passed to the detector and the cognition store is not read.
3. **Given** the in-memory cache has no state for the session, **When** a run starts, **Then** the CE reads the state from the cognition store using the session id and passes it to the detector.
4. **Given** neither the cache nor the cognition store has a state for the session, **When** a run starts, **Then** the detector is run with no prior state.
5. **Given** the state was just returned by a run, **When** the run is recorded, **Then** the state is also placed in the in-memory cache for the next run.

---

### User Story 3 - Bound memory use with a configurable cache size (Priority: P2)

An operator sets the maximum amount of memory the cached session states may use. When storing a state would exceed the limit, the least recently used session states are dropped from memory until it fits (they remain in the cognition store).

**Why this priority**: Required for long-running instances but not for the first end-to-end detection.

**Independent Test**: Set the cache limit to a little over twice the size of one session state, run three sessions of similar size, and verify the least recently used session's next run reloads its state from the cognition store.

**Acceptance Scenarios**:

1. **Given** the cached states together use close to the memory limit, **When** another session's state is stored, **Then** the least recently used states are evicted until the total is within the limit and the newest state is kept.
2. **Given** a cached session is used again, **When** later states are stored, **Then** it counts as recently used and is evicted last.
3. **Given** no limit is configured, **When** the CE starts, **Then** a documented default memory limit applies; an invalid limit (zero, negative, non-numeric) fails startup naming the setting.
4. **Given** a single session state is larger than the whole limit, **When** it is stored, **Then** it is not kept in memory (it is still written to the cognition store and read back on the next run), and no other cached state is evicted for it.
5. **Given** a cached session's state grows after a new round, **When** the new state replaces the old one, **Then** the cache's memory accounting uses the new size and evicts older entries if the limit is exceeded.
6. **Given** no detector model is configured, **When** the CE starts, **Then** startup fails naming `IOCCE_DETECTOR_MODEL`.

---

### User Story 4 - Keep the CE running when a session cannot be processed (Priority: P2)

When a session's events cannot be turned into a valid detector input, the detector fails, or the cognition store cannot be read or written, the CE records the failure, skips that session for this round, and keeps handling other sessions.

**Why this priority**: One bad session or a transient store outage must not stop detection for all other sessions.

**Independent Test**: Make one session's events malformed and one cognition store call fail; verify other sessions still produce output and the failures appear in logs and metrics without event content.

**Acceptance Scenarios**:

1. **Given** a session whose events do not form a valid detector input, **When** it is handled, **Then** the detector is not run, nothing is written for it, a failure is counted and logged without message content, and other sessions continue.
2. **Given** the detector raises an error or refuses the supplied state, **When** the run fails, **Then** no `output` or `state` is written for that run, the earlier stored state is left unchanged, and the failure is counted and logged.
3. **Given** the cognition store read of the state fails (not "missing"), **When** a run starts, **Then** the run for that session is skipped for this round rather than starting from empty state.
4. **Given** the `state` write fails after a successful run, **When** the run is recorded, **Then** the failure is counted and logged, the `output` write is still attempted, and the in-memory cache keeps the new state.
5. **Given** a session has lost events to the per-session retention limit, **When** it is handled, **Then** the detector is not run, the session is counted once as not detectable, and its stored `input`, `state` and `output` are left as they were.

---

### Edge Cases

- A completed round must contain one turn per participant; a round only partly collected so far is excluded, together with every later round, until it is complete. A round is never submitted before it is complete, because a submitted round cannot be revised.
- While a session runs, nothing is submitted until some agent has spoken twice, because the participant set is only known once round 1 is over; a session with a single round is therefore analyzed when it ends.
- A participant who never speaks in some round holds back that round and all later ones while the session runs; once the session has ended the gap is filled with an empty message and no choice and a final run covers all rounds.
- Events arriving out of order or duplicated within a session must not produce duplicate or misnumbered turns.
- A stored state that the detector refuses (different detector configuration or changed earlier rounds) is treated as a failed run, not silently discarded.
- Session ids are taken to be unique across the system; two sessions are never distinguished by anything but their id.
- The session ends while the last round is being collected: the final detector run covers all rounds collected after the end.
- States grow with every round, so a cached session can outgrow its earlier size; accounting is by current size, not size at first insertion.
- A session evicted from the CE's session store but still in the cognition store can be resumed if it reappears.
- Event message content, questions and the detector's explanations are never written to logs, metrics or endpoint responses.
- Detector calls take time; a slow call for one session must not block `/health`, `/metrics`, `/callback` or `/notification`.
- A session that has lost events to the per-session retention limit can no longer yield a complete discussion record. It is marked not detectable, counted once, and skipped for the rest of its life; its stored items are left as they were. The remedy is a higher retention limit.
- After a failed run the `input` item can be newer than the `state` and `output` items.
- If the CE identifier changes after re-registration, state saved under the earlier identifier is not found and the session restarts from no state.
- On shutdown the CE waits a bounded time for a detector run in flight, then abandons it; an abandoned run records nothing.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: For each session handled by the collection loop, the CE MUST convert the session's collected events into the detector's discussion input: a session id, the task question, placeholder answer options (the algorithm does not use options yet; one per recorded choice, and at least one), and one turn (round, agent position, message, and the choice the participant recorded, if any) for every participant in every completed round.
- **FR-002**: The CE MUST NOT run the detector for a session that has no completed round, and MUST NOT submit a partially collected round or any round after one. A round is complete when every participant has a turn; once the session has ended, a participant with no turn in a round is given an empty message and no choice.
- **FR-003**: The CE MUST run the detector once per handling of a session, passing every completed round so far, rebuilt from all events collected for the session and not only those collected since the last run, and the session's previous state when one exists.
- **FR-003a**: A run is due when new events were collected for the session since its last successful run, or when the session has ended and no run has covered its final events. No run is made otherwise.
- **FR-004**: The CE MUST create the detector once for the lifetime of the process and reuse it for all sessions.
- **FR-005**: The CE MUST keep the most recent session state of each session in an in-memory cache bounded by the memory its entries use, evicting least recently used entries until the total is within the limit.
- **FR-006**: The cache's memory limit MUST be configurable through a setting expressed in a memory unit, with a documented default, validated at startup, with the failure naming the setting.
- **FR-006a**: A state larger than the whole limit MUST NOT be cached and MUST NOT cause other entries to be evicted; it is still persisted and the run is not treated as failed.
- **FR-006b**: The CE MUST expose the cache's current memory use and entry count, and a count of evictions, as metrics without session identifiers or content.
- **FR-007**: Cache entries MUST be keyed by session id alone; the CE does not need to know a MAS id.
- **FR-008**: After each successful detector run, the CE MUST write the returned session state to the cognition store under the key `state`, and update the in-memory cache with it.
- **FR-009**: After each successful detector run, the CE MUST write the returned detection result to the cognition store under the key `output`.
- **FR-010**: When the in-memory cache has no state for a session, the CE MUST read it from the cognition store using the session id before running the detector.
- **FR-011**: When the cognition store reports no state for the session, the CE MUST run the detector without prior state; when the read fails for any other reason, the CE MUST skip that session for the current round.
- **FR-012**: A failure converting events, a session whose collected events were trimmed by the retention limit, a failure running the detector, or a failure reading/writing the cognition store MUST affect only the session concerned, MUST be counted in metrics and logged with a reason (error class or status), and MUST NOT stop the loop.
- **FR-013**: A failed detector run MUST NOT overwrite the previously stored `state` or `output`.
- **FR-014**: Event content (messages, questions, options, intent, detector explanations) MUST NOT appear in logs, metrics, or any endpoint response.
- **FR-015**: Detector processing MUST NOT delay `/health`, `/metrics`, `/callback`, `/notification` or the gRPC evaluation responses beyond their existing time limits.
- **FR-016**: The CE identifier written with cognition store items MUST remain the existing fabric-issued identifier rules from feature 007. While no identifier is available, no detection is run and nothing is stored or cached; the session is picked up by a later round.
- **FR-017**: The detector's own settings (model, thresholds) MUST be configurable through the CE's settings without credentials in the image or committed configuration. The model name is required and startup fails naming the setting without it; the other settings default to the library's.
- **FR-018**: Before each detector run, the CE MUST write the discussion record the detector will receive to the cognition store under the key `input`, replacing the previous one. A failed `input` write MUST NOT stop the run. The record MUST NOT appear in logs, metrics or endpoint responses.

### Key Entities

- **Session**: A tracked discussion identified by session id, with collected events; the unit the loop handles.
- **Discussion Record (detector input)**: Session id, question, answer options, and the turns of all completed rounds, built from the session's events.
- **Session State**: The detector's saved memory of a session, returned by every run and sent back with the next; held in memory and stored under the `state` key.
- **Detection Result**: The detector's verdict for a session (decision, per-agent scores, suspects); stored under the `output` key.
- **State Cache**: In-memory map from session id to Session State, bounded by total memory used, with least-recently-used eviction.
- **Stored Discussion Record**: The discussion record of the latest run, stored under the `input` key.
- **Cognition Store Items**: Per session, one item each under the keys `input`, `state` and `output`; each is replaced by its next write.

## Assumptions

- Events from the session already carry what is needed to build the discussion record (question, and each agent's per-round message and choice; options are not taken from the events for now); the exact event-to-field mapping is settled in planning against the real event schema.
- Participants are numbered by the order in which they first speak in round 1, consistent with the detector's convention.
- The detector is invoked in-process as a library, in a worker that does not block the web service's event loop.
- Session ids are unique across MAS instances, so the session id alone identifies stored and cached state; the events carry no MAS id.
- `input`, `state` and `output` are stored as separate items, one per key, for each session. Existing consumers of `output` will read the detector result in its place.
- "Discussion record" is the term used here; in code it is the detector's `DetectionInput`.
- Memory used by an entry is measured as the size of the state in its stored (serialized) form, a close and stable approximation of its in-memory footprint; the default limit is 256 MiB.
- The detector model must be configured; startup fails naming the setting if it is not. The detector's other settings use the library defaults when unset.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every session with at least one completed round, a detection result is recorded in the cognition store within one collection round of its events being collected.
- **SC-002**: After a CE restart, 100% of sessions with a saved state continue from it (no run restarts from empty state) when the cognition store is reachable and the session's events are re-collected after the restart.
- **SC-003**: With the cache limit set to L, the total size of cached states never exceeds L, and re-running an evicted session reads its state from the store exactly once.
- **SC-004**: A failing session (invalid input, detector error, or store error) does not prevent any other session in the same round from being processed.
- **SC-005**: No message, question or explanation text from any session appears in logs, metrics, or endpoint responses in a test run covering success and failure paths.
- **SC-006**: `/health`, `/metrics`, `/callback` and `/notification` keep answering in under 1 second, and callback throughput of 100 events/s is not degraded, while detector runs are in progress.
