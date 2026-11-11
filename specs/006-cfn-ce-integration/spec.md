# Feature Specification: CFN Integration for the Security Detections CE

**Feature Branch**: `feat/006-cfn-ce-integration`
**Created**: 2026-11-11
**Status**: Draft
**Input**: User description: "Add CFN integration to ioc-ce-security-detections, modeled on ioc-scale-cf-demo-ce/template-ce: (1) a gRPC ioc.ce.v1.CognitionEngine service (Evaluate, GetInfo) returning a configurable fixed ALLOW/DENY decision, never logging intent/response content; (2) a POST /notification endpoint for MAS lifecycle pings that pulls MAS details from CFN (failures never fail the response); (3) CE registration with CFN at startup (create, or update the existing record on conflict; errors logged and never fatal; skipped when no CFN URL is set), registering the existing health endpoint. Configurable through IOCCE_* settings."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The CE registers itself with the fabric at startup (Priority: P1)

An operator starts the CE with the fabric's address configured. The CE announces itself to the fabric (name, version, type, where to send enforcement requests, where to check health, where to send notifications) so it appears in the management plane without manual steps. The identifier the fabric issues is the one the CE uses when it stores its output. Restarting the CE, possibly at a new address, updates the existing record instead of failing.

**Why this priority**: Without registration the fabric does not know the CE exists, so neither enforcement nor notifications are ever used.

**Independent Test**: Start the CE against a fake fabric API and check the registration request content; start it again and check the existing record is updated; end a session and check the stored output carries the fabric-issued identifier.

**Acceptance Scenarios**:

1. **Given** the fabric address is set and the CE is not yet known, **When** the CE starts, **Then** exactly one registration request is sent with the configured name, version, type, enforcement address and service name, health address and path (`/health`), and notification address and path when notifications are enabled.
2. **Given** the fabric already holds a record for the same name and version, **When** the CE starts, **Then** the existing record's addresses are updated and the CE keeps the identifier the fabric returned.
3. **Given** no fabric address is set, **When** the CE starts, **Then** it logs that it runs unregistered, sends no request, and serves all its other endpoints normally.
4. **Given** the fabric is unreachable or rejects the registration, **When** the CE starts, **Then** the failure is logged without credentials or request content, and the CE still starts and serves.
5. **Given** the first registration attempt failed and the fabric becomes reachable within the retry limit, **When** a later attempt succeeds, **Then** the CE adopts the identifiers the fabric returns without a restart and stops retrying.
6. **Given** registration succeeded, **When** a session ends and its output is stored, **Then** the stored item carries the fabric-issued CE identifier.
7. **Given** no fabric address is set, **When** a session ends and its output is stored, **Then** the stored item carries the configured default CE identifier.
8. **Given** a fabric address is set but registration has not yet succeeded, **When** a session ends, **Then** no output is stored for it and one warning is logged (not one per session).

---

### User Story 2 - The fabric asks the CE for an authorization decision (Priority: P1)

The fabric calls the CE over its enforcement interface with a description of an in-scope agent action and receives an ALLOW or DENY decision with a reason and the same trace identifier. For this first version the decision is a fixed value chosen by the operator (default ALLOW). The fabric can also ask the CE for its type and version.

**Why this priority**: This is the enforcement contract the fabric dials; without it registration points at nothing.

**Independent Test**: Call both operations on a running CE with a test client, with the decision set to each value.

**Acceptance Scenarios**:

1. **Given** the decision is configured as allow (or unset), **When** an evaluation request arrives, **Then** the response is ALLOW with a reason, the request's trace identifier and a timestamp.
2. **Given** the decision is configured as deny, **When** an evaluation request arrives, **Then** the response is DENY with a reason, the trace identifier and a timestamp.
3. **Given** any evaluation request, **When** it is processed, **Then** the original intent, task intent and response content never appear in logs or error messages.
4. **Given** a running CE, **When** the fabric asks for CE information, **Then** it receives the configured type and version.
5. **Given** an invalid decision setting, **When** the CE starts, **Then** it refuses to start and names the setting without echoing other configuration.

---

### User Story 3 - The CE learns about multi-agent system changes (Priority: P2)

The fabric sends a lifecycle notification when a multi-agent system (MAS) changes. The CE accepts it immediately, then retrieves the MAS details from the fabric and logs a readable summary (agents, topology, tools) that omits configuration, schemas and raw snapshots.

**Why this priority**: It gives the CE awareness of the systems it protects, but enforcement works without it.

**Independent Test**: Post a notification to a running CE with a fake fabric API and check the response and the summary log; repeat with the fabric API failing.

**Acceptance Scenarios**:

1. **Given** a valid notification, **When** it is received, **Then** the CE answers success and logs the event type, MAS identifier and timestamp.
2. **Given** a valid notification and a reachable fabric, **When** details are retrieved, **Then** a summary of the MAS is logged.
3. **Given** the fabric is unreachable, slow or returns an error, **When** a notification arrives, **Then** the answer is still success and a warning is logged.
4. **Given** a body that is not JSON, is not an object, or exceeds the existing body size cap, **When** it is received, **Then** it is rejected with the same status codes the event callback uses.
5. **Given** notifications are disabled in configuration, **When** the CE registers, **Then** no notification address is announced.

### Edge Cases

- Registration conflict response without an existing record identifier: log an error and continue unregistered.
- Fabric address containing credentials, a query or a fragment: configuration is rejected like the existing OXP address.
- Notification path or enforcement port colliding with an existing endpoint or port: startup is refused naming the setting.
- Notification arrives with a missing or non-string MAS identifier: accepted and logged as not supplied, no retrieval attempted.
- CE stops while a registration or retrieval is in flight: shutdown completes within a bounded time.
- The fabric probes the health endpoint before the CE's HTTP server is listening: this is expected, because registration completes before the server starts; the fabric is assumed to retry the probe.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The CE MUST serve the `ioc.ce.v1.CognitionEngine` enforcement interface with the evaluation and CE-information operations, on a configurable port (default 50051).
- **FR-002**: The evaluation operation MUST return the operator-configured fixed decision (ALLOW or DENY, default ALLOW) with a reason, the request's trace identifier and an ISO-8601 timestamp.
- **FR-003**: The CE MUST NOT log or echo the original intent, task intent, delegated task or response content of an evaluation request; only identifiers and enumerated values may be logged.
- **FR-004**: The CE-information operation MUST return the CE type `DETECTIVE` and the configured version.
- **FR-005**: The CE MUST accept `POST` notifications at a configurable path (default `/notification`) and answer success once the body is accepted.
- **FR-006**: On a notification with a MAS identifier and a configured fabric address, the CE MUST retrieve the MAS details from the fabric (bounded wait) and log a summary that excludes configuration, schemas and raw snapshots; any failure MUST only produce a warning.
- **FR-007**: Notification requests MUST be subject to the same content-type and body-size checks as the event callback.
- **FR-008**: When a fabric address is configured, the CE MUST register at startup, announcing name, version, type, enforcement address and service name, health address with path `/health`, and, when enabled, notification address and path.
- **FR-009**: When the fabric reports the (name, version) already exists, the CE MUST update the existing record's addresses rather than create a duplicate.
- **FR-010**: Registration failure of any kind MUST NOT stop the CE and MUST be logged without credentials or payload content. The first registration attempt runs before the CE's HTTP and enforcement endpoints start, with a bounded total wait per attempt (configurable, default 10 seconds), so an unreachable fabric delays startup by at most that bound; if it fails, the CE keeps trying in the background (FR-018).
- **FR-011**: When no fabric address is configured the CE MUST skip registration and fabric retrieval and log that it runs unregistered. The notification endpoint still accepts and acknowledges notifications in this state; it just performs no fabric lookup.
- **FR-012**: All new settings MUST use the `IOCCE_` prefix and be validated at startup with messages that never include secret values; no credentials are stored in configuration or the image.
- **FR-013**: The new endpoints MUST NOT trigger any request to the OXP API, and existing `/health`, `/metrics` and `/callback` behavior MUST NOT change.
- **FR-014**: The CE MUST expose counts of evaluation decisions and received notifications with a bounded set of label values.
- **FR-015**: On shutdown the CE MUST stop accepting enforcement calls, cancel any in-flight registration retry or fabric lookup, and release its fabric connections within a bounded time.
- **FR-016**: The identifiers the fabric returns at registration (CE identifier and fabric identifier) MUST be available to the running CE for later use; until registration succeeds they are absent, and once a later attempt succeeds they become available without a restart.
- **FR-017**: The CE identifier written with each cognition store item MUST be the fabric-issued CE identifier, read at the time of each write so a later successful registration takes effect without a restart. The previously fixed identifier setting (`IOCCE_CE_ID`) is removed. When registration is not enabled (no fabric address), the CE MUST use the configured default identifier (`IOCCE_DEFAULT_CE_ID`, intended for testing and standalone runs). When registration is enabled but has not yet succeeded, no cognition store output is written and one warning is logged.
- **FR-018**: When the first registration attempt fails and a fabric address is configured, the CE MUST retry in the background at a configurable interval (default 30 seconds) for a configurable maximum number of attempts (default 10, 0 disables retry), stop after the first success, update the identifiers available to the running CE, log an error when it gives up, and stop promptly on shutdown. Retries MUST NOT delay or block any endpoint.

### Key Entities

- **Registration record**: the CE's identity in the fabric: name, version, type, enforcement address and service name, health address and path, optional notification address and path; the fabric returns the CE identifier and its own identifier.
- **Evaluation request / decision**: an in-scope agent action description (identifiers, action class, direction, intent text) and the resulting decision, reason, trace identifier and timestamp.
- **Lifecycle notification**: event type, MAS identifier and timestamp sent by the fabric.
- **MAS summary**: a log-only readable view of a MAS's agents, topologies and tools.

## Assumptions

- The enforcement interface definition is taken unchanged from the template CE and is not modified by this feature.
- The CE type is the fixed value `DETECTIVE` (this CE detects, it is not a CASA); it is announced at registration and returned by the CE-information operation and is not configurable.
- The CE name defaults to `ioc-ce-security-detections` and the CE version defaults to the installed package version (falling back to `0.0.0` if the package metadata is unavailable); both are configurable. The (name, version) pair is the fabric's key for "already registered", so a restart with unchanged settings updates the existing record and a new release creates a new one.
- The advertised host defaults to `localhost`; operators set it to the name the fabric can reach.
- Enforcement uses plain (unencrypted) transport like the template; transport security is out of scope.
- Real detection logic in evaluation (using tracked sessions) is a later feature.
- The first registration attempt runs at startup; if it fails, the CE retries in the background at a fixed interval (default 30 seconds) for a bounded number of attempts (default 10) and then stops, logging an error. There is no periodic re-registration after success;
- The fabric retries its health probe and tolerates early enforcement or notification attempts failing (connection refused, gRPC UNAVAILABLE) shortly after registration, because the CE registers before its endpoints start listening.
- Terms: "fabric" and "CFN" are the same system; the "evaluation operation" is the `Evaluate` RPC and the "CE-information operation" is the `GetInfo` RPC.
- A session that ends while registration is enabled but has not yet succeeded gets no cognition store output; it is not written retroactively after a later registration.
- The existing `/health` endpoint is registered as the health path; no `/healthz` alias is added.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the fabric reachable, the CE appears as registered within 10 seconds of starting, and a restart results in an update, not a duplicate, in 100% of trials.
- **SC-002**: With no fabric address set, startup time is unchanged; with the fabric unreachable, the CE serves `/health`, `/metrics` and the callback within the configured registration wait (default 10 seconds) plus the normal startup time.
- **SC-003**: 100% of evaluation requests in a test run receive a decision matching the configured value and echoing the request's trace identifier, each in under 1 second.
- **SC-004**: In a log review of a test run using sample requests containing marker text in intent fields, the marker text appears 0 times.
- **SC-005**: 100% of notifications with a failing fabric lookup still receive a success answer.
- **SC-006**: The existing test suite passes (apart from the cognition-store test updated for the FR-017 identifier and the route-set test updated for the new notification endpoint) and event callback throughput (100 events/s sustained) is not degraded.
