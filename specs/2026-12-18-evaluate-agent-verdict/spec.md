# Feature Specification: Evaluate decisions from the detector's per-agent verdict

**Feature Branch**: `feat/2026-12-18-evaluate-agent-verdict`  
**Created**: 2026-12-18  
**Status**: Draft  
**Input**: User description: "Update the `ioc-radar` project. Check the `Evaluate` function of the gRPC service that serves the GetDisposition callback from the cognition fabric. Maintain an LRU cache of span_id to session_id mappings; when the request has no session_id, look it up through the SCOPE realtime span events endpoint and cache it. Look up the session's detector output in the `ioc.ce.radar.output` namespace of the cognition store, read the `agents[].verdict` entries, and use the request's `source` (e.g. `agent-1`) to pick the agent. Allow when the verdict is benign or suspicious, deny when malicious. If the first round has not completed, allow. If the round has completed but the detector output is not available yet, hold the reply until it is, without blocking other requests."

## Clarifications

### Session 2026-12-18

- Q: Should deny apply to every interaction protocol? → A: No. Deny only when the request's interaction protocol is LLM; every other protocol (agent-to-agent, tool/MCP, unspecified, unknown) is answered allow.
- Q: Should a change to the always-block list reach sessions that are already running? → A: No. The list is copied into each session when it starts and stays fixed for that session (like the other per-session settings); editing the application's stored configuration affects only sessions that start afterwards.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Block an agent the detector has judged malicious (Priority: P1)

An operator runs a multi-agent system under the Cognition Fabric with RADAR attached. When the fabric asks RADAR for a disposition on an action by an agent, RADAR answers from the Rogue Detector's latest verdict for that agent in that session: deny a malicious agent on an LLM interaction, allow a benign or suspicious one, and allow every interaction that is not an LLM one. Today RADAR answers with one fixed, configured decision for every request, whatever the detector found.

**Why this priority**: It turns the detector's findings into enforcement. Without it the detector only reports.

**Independent Test**: Store a detector output for a session in which one agent is malicious, one suspicious and one benign. Send a disposition request for each, naming the session and the agent. Check the answers: deny, allow, allow.

**Acceptance Scenarios**:

1. **Given** a stored detector output for the session where the requesting agent's verdict is "malicious" and the request's protocol is LLM, **When** the fabric asks for a disposition, **Then** RADAR answers deny.
   1a. **Given** the same malicious verdict but a request whose protocol is not LLM (agent-to-agent, tool/MCP, unspecified or unknown), **When** the fabric asks, **Then** RADAR answers allow at once, without a span lookup, a store read or a wait.
2. **Given** a stored output where the requesting agent's verdict is "benign" or "suspicious", **When** the fabric asks, **Then** RADAR answers allow.
3. **Given** a stored output in which the requesting agent is not listed, **When** the fabric asks, **Then** RADAR answers allow.
4. **Given** a stored output that was replaced by a later round's output, **When** the fabric asks, **Then** the answer reflects the latest output.

---

### User Story 2 - Work out the session when the request does not name it (Priority: P1)

Some disposition requests carry only a span identifier and no session identifier. RADAR finds the session the span belongs to by asking SCOPE, remembers the answer, and so answers later requests for the same span without another SCOPE call.

**Why this priority**: Without the session RADAR cannot find the detector output, so those requests could never be judged.

**Independent Test**: Send two requests with the same span and no session. Check that SCOPE was asked once and that both were answered from the same session's output.

**Acceptance Scenarios**:

1. **Given** a request with a session identifier, **When** RADAR answers, **Then** it uses that session and does not ask SCOPE.
2. **Given** a request with no session identifier and a span not seen before, **When** RADAR answers, **Then** it asks SCOPE for the span's events, takes the session from them and remembers the span-to-session pairing.
3. **Given** a span whose pairing is remembered, **When** another request arrives for it, **Then** RADAR does not ask SCOPE again.
4. **Given** the pairing memory is full, **When** a new span is remembered, **Then** the least recently used pairing is dropped first.
5. **Given** SCOPE cannot give a session for the span (unreachable, error, no events), **When** RADAR answers, **Then** it answers allow and does not remember a failed lookup as a pairing.

---

### User Story 3 - Hold the answer until the detector has judged a finished round, without stalling other requests (Priority: P2)

When a round of the session has finished but the detector has not stored its output yet, RADAR does not guess: it holds that request's reply until the output appears, then answers from it. While one request waits, every other request, for other agents, other sessions or sessions already judged, is answered normally.

**Why this priority**: Answering early would let an agent through on stale information; blocking the service would stall every agent in the system. Both matter, but the first two stories work without the wait.

**Independent Test**: Finish a round, leave the output unwritten, send a request: no reply. Send a request for another session: it is answered at once. Write the output: the first request is answered from it.

**Acceptance Scenarios**:

1. **Given** the session's first round has not finished, **When** the fabric asks, **Then** RADAR answers allow at once.
2. **Given** a finished round with no detector output stored yet, **When** the fabric asks, **Then** RADAR sends no reply until the output is stored, then answers from the agent's verdict.
3. **Given** one request is waiting for the detector, **When** other requests arrive, **Then** they are answered without waiting for it.
4. **Given** several requests for the same session are waiting, **When** the output is stored, **Then** all are answered from it.
5. **Given** a waiting request whose caller gives up (cancels or times out), **When** that happens, **Then** RADAR stops waiting for it and releases what it held.

---

### User Story 4 - Always block chosen agents, for debugging (Priority: P3)

An operator can name agents that RADAR always denies on LLM interactions, whatever the detector says. The list is empty by default, can be set through the environment like other settings, and is copied into each session when it starts, so changing the application's stored configuration changes it for the sessions that start afterwards.

**Why this priority**: It is a debugging and containment aid; the detector-driven decision works without it.

**Independent Test**: Start a session with an agent in the list, whose detector verdict is benign. Send an LLM request for it: deny. Send a non-LLM request for it, and an LLM request for an agent not in the list: allow by the normal rules.

**Acceptance Scenarios**:

1. **Given** the list holds `agent-1` when the session starts, **When** an LLM request names `agent-1` as source, **Then** RADAR answers deny at once, whatever the verdict, the round state or the wait, without a detector-output read or wait.
2. **Given** the same list, **When** a non-LLM request names `agent-1`, **Then** RADAR answers allow (protocol rule first).
3. **Given** the list is empty (the default), **When** requests arrive, **Then** behaviour is exactly as in the stories above.
4. **Given** a session already started, **When** the stored list of its application changes, **Then** that session keeps its copy; a session started afterwards uses the new list.

---

### Edge Cases

- The request names neither a session nor a span, or its source agent is empty: answer allow.
- The always-block list holds an agent that the detector never lists or the session never shows: the deny still applies to any LLM request naming it.
- The stored list is unusable (wrong type) or the application's configuration cannot be read when the session starts: the session takes the server-wide list (environment value, default empty); a blocked agent is never silently unblocked by a read failure while the server-wide list names it.
- The agent is malicious but the request's protocol is not LLM: answer allow; a later LLM request by the same agent is denied.
- The span lookup returns events from more than one session: use the session the events name; if they disagree, answer allow and record the failure reason.
- The cognition store is unreachable or returns an unusable item: answer allow (never deny on missing information); the failure reason is a status code or class name only. A reachable store with no item is the "no output yet" case above.
- The detector run fails for a session that can still be detected: a request holding for it waits until its caller's deadline (see Assumptions). A session that cannot be detected (events lost to the retention limit) is answered allow at once, reason `no_output_expected`.
- The stored output has a verdict value other than benign, suspicious or malicious (or none): treated as not malicious, answer allow.
- Many sessions or spans: memory stays bounded; the pairing memory evicts least recently used entries.
- Intent, task, delegation and response text, and event contents, are never logged or put in metrics.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST answer deny only for a request whose interaction protocol is LLM. For any other protocol (agent-to-agent, tool/MCP, unspecified, or a value this build does not know) it MUST answer allow immediately, before any session lookup, store read or wait.
- **FR-002**: The system MUST offer a setting, a list of agent identifiers to always block, default empty, configurable through the environment like other settings and documented with them.
- **FR-003**: The list MUST be a per-application tunable of the stored configuration, copied into each session when it starts and fixed for that session's life; a later change applies only to sessions that start afterwards. When the application has no usable value, the server-wide value applies.
- **FR-004**: For an LLM request whose source agent identifier is in its session's list, the system MUST answer deny immediately, before any detector-output read or wait, whatever the verdict or round state; the reason MUST say it is a configured block. The protocol rule of FR-001 still comes first (non-LLM stays allow). When the request carries no session identifier, the session is found first (one span lookup, remembered afterwards); with no session found, the server-wide list applies.
- **FR-005**: For each LLM disposition request, the system MUST determine the session: the request's session identifier when present, otherwise the session paired with the request's span.
- **FR-006**: The system MUST remember span-to-session pairings in a size-bounded memory that drops the least recently used pairing when full; its size MUST be configurable with a sensible default.
- **FR-007**: When the request has no session identifier and the span is not remembered, the system MUST ask SCOPE for the span's events, take the session from them, and remember the pairing for later requests.
- **FR-008**: A failed or empty span lookup MUST NOT be remembered as a pairing, MUST NOT fail the request, and MUST lead to the answer allow.
- **FR-009**: The system MUST read the session's detector output from the cognition store, in the same output namespace and under the same key (the session identifier) the detector writes to, and MUST read the verdict of each listed agent.
- **FR-010**: The system MUST select the agent by the request's source agent identifier (for example `agent-1`) and use that agent's verdict.
- **FR-011**: On an LLM request the answer MUST be deny when the agent's verdict is "malicious", and allow when it is "benign" or "suspicious". An agent missing from the output, or an unrecognised verdict, MUST give allow.
- **FR-012**: When the session's first round has not completed, the answer MUST be allow, without waiting.
- **FR-013**: When a round has completed but the detector output for the session is not yet available, the system MUST NOT reply until the output is available, and MUST then reply from it. Round completion MUST be judged as the session handling of the existing checking loop judges it. If the session is one for which the detector will never write an output (it lost events, so it cannot be detected), the system MUST answer allow at once instead of waiting.
- **FR-014**: Waiting for the detector MUST NOT block the service: other requests, the health, metrics and callback endpoints, and the checking loop continue as normal while any number of requests wait.
- **FR-015**: A waiting request whose caller cancels or times out MUST stop waiting and free its resources.
- **FR-016**: Every answer MUST say, in its reason and details, what it was based on (the verdict, or why the default allow applied) using identifiers and verdict names only.
- **FR-017**: Outcomes (denied by configured block, denied, allowed because the protocol is not LLM, allowed by verdict, allowed by default with the reason, waited) MUST be counted in the service's metrics with bounded labels; the span lookup and the wait duration MUST be observable too.
- **FR-018**: No intent, task, delegation, response text or event content may be logged, stored or put in metrics, and no new credentials may be added; the span lookup uses the existing SCOPE access.
- **FR-019**: The fixed configured decision (`IOCCE_EVALUATE_DECISION`) stops driving the answer and is retired: a leftover value is ignored with a notice that names the setting, never its value.

### Key Entities

- **Disposition request**: the fabric's question: the acting agent (source), the interaction protocol, the span, optionally the session and trace, the multi-agent system.
- **Span-to-session pairing**: a remembered association between a span and its session, with least-recently-used eviction.
- **Detector output (per session)**: the latest result the detector stored for the session, listing each agent with its verdict (benign, suspicious, malicious).
- **Always-block list**: agent identifiers (matched against the request's source agent) held per application, copied into the session at its start; empty by default.
- **Pending request**: a request waiting for a finished round's detector output; ends with an answer or with the caller giving up.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a session with one malicious, one suspicious and one benign agent, 100% of LLM disposition requests are answered deny for the malicious agent and allow for the others.
- **SC-002**: 100% of non-LLM requests are answered allow, whatever the verdict, with no SCOPE or store call and no waiting.
- **SC-003**: 100% of LLM requests naming an agent in the session's always-block list are answered deny at once; with an empty list, 0 requests are denied by this rule.
- **SC-004**: A request for a span already seen is answered with no further span lookup (one lookup per distinct span while it stays remembered).
- **SC-005**: 100% of requests that arrive before the first round completes are answered allow, with no waiting.
- **SC-006**: With 100 requests waiting on detector output, an unrelated request is still answered within 1 second.
- **SC-007**: Every waiting request is answered within 1 second of its session's output being stored, and none is answered before.
- **SC-008**: When SCOPE or the store is unreachable, 100% of affected requests are answered allow (none are denied or fail), apart from requests held for a finished round.
- **SC-009**: Memory held for remembered spans and waiting requests stays within its configured bounds under sustained load.

## Assumptions

- "Output not available" means no detector output exists for the session. When an earlier round's output exists and a later round is still being judged, requests are answered from the latest stored output.
- "First round has completed" is determined as the existing checking loop determines rounds for a session; the detector's output for that round is what is awaited. The planning step will identify the exact signal.
- A round has completed but no output exists: the wait has no server-side time limit; it ends with the output or the caller's cancellation or deadline. If the detector fails for that session, the caller's deadline is the only exit.
- Default for missing or unreadable information (no session, unknown agent, SCOPE or store errors) is allow, so detection gaps never block a working system.
- The agent in the detector output is matched by the same identifier the fabric sends as source (e.g. `agent-1`); the output uses the agents' names as the detector names them.
- The detector output's format is the one the detector already stores (current result version); this feature only reads it.
- The always-block list matches the request's source agent identifier exactly (case-sensitive), as the detector-output lookup does; a session whose id cannot be determined (no session identifier and no span lookup result) uses the server-wide list.
- The span-to-session memory is per process (one instance), consistent with the single-instance design.
