# Feature Specification: Switch RADAR to the ioc-scope-client package

**Feature Branch**: `feat/018-scope-client-package`
**Created**: 2026-11-30
**Status**: Draft
**Input**: User description: "Replace the ioc-scope-api package (models only, pinned 1.2.0) with the official successor ioc-scope-client (pinned 0.2.0, public PyPI) in ioc-radar. Keep ioc_radar/scope_api.py as the single HTTP boundary. Behavior, wire format, redirects not followed, status-only error text and golden replay stay unchanged. Update tests, docs, CLAUDE.md, Dockerfile comment, mypy override, and add a migration note with before/after image size."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - RADAR talks to the SCOPE API through its official client package (Priority: P1)

A maintainer replaces `ioc-scope-api` (used only for its request and response types, with RADAR's own HTTP module making the calls) with `ioc-scope-client`, the official client for the SCOPE API, pinned to 0.2.0. Everything RADAR does with the SCOPE API (collecting session events, writing and reading cognition store items, reporting SCOPE reachability) keeps the same observable behavior.

**Why this priority**: This is the whole request; nothing else has a purpose without it.

**Independent Test**: Run the unit, integration and golden-equivalence tests with the SCOPE API mocked. Their assertions about requests, results, health and metrics pass unchanged; only construction, imports and type handling are re-pointed.

**Acceptance Scenarios**:

1. **Given** RADAR's declared dependencies, **When** the environment is resolved and installed, **Then** `ioc-scope-client` 0.2.0 is installed from the public index and `ioc-scope-api` is not.
2. **Given** a running session with new events, **When** the check loop runs, **Then** RADAR requests the same events (same start event, limit and paging) and updates its session store and health state as before.
3. **Given** a session due for detection, **When** the detector finishes, **Then** the store items (`input`, `state`, `output`, `history`, keyed by session id) are written with identical JSON bodies and replace-on-repeat behavior, and an arbitrary `value` is sent exactly as given.
4. **Given** the SCOPE API answers with an error status, a redirect, a timeout or no connection, **When** RADAR makes a request, **Then** the failure reasons logged and counted are still only status codes or class names, redirects are not followed, and a 4xx about one session still does not mark SCOPE unreachable.
5. **Given** the golden replay of a recorded session, **When** it runs, **Then** the output is byte-for-byte the recorded one.

---

### User Story 2 - Nothing sensitive leaks through the new client (Priority: P1)

A reviewer checks that the new package's error handling does not put SCOPE response content in logs, errors or metrics.

**Why this priority**: The service never logs or echoes event `input`/`output`, and the new client's strict-status mode includes the response body in its exception text.

**Independent Test**: Make the mocked SCOPE API return error bodies and malformed bodies containing a marker string; assert the marker appears in no exception text, log line or metric label.

**Acceptance Scenarios**:

1. **Given** a non-200 answer with a body, **When** RADAR raises its status error, **Then** the text is the status code only (no body, URL or credential).
2. **Given** a 200 whose body does not parse as the expected type, **When** RADAR reads it, **Then** it is reported as a status-200 failure with no body content, and no parse exception text reaches logs.

---

### User Story 3 - A lighter dependency set and a measured result (Priority: P2)

A maintainer sees the dependency tree and image shrink, and the change is documented with before and after measurements.

**Why this priority**: The old package pulls many runtime dependencies RADAR never uses; showing the gain justifies the change but is not required for correctness.

**Independent Test**: The migration note lists installed dependency count, image size and cold build time before and after.

**Acceptance Scenarios**:

1. **Given** the new lock file, **When** the dependency set is listed, **Then** it contains no package that only `ioc-scope-api` required.
2. **Given** the image built before and after, **When** sizes are compared, **Then** the migration note records both and the new one is not larger.
3. **Given** the tracked files, **When** searched for `ioc-scope-api` or `scope.models` outside `specs/` and `docs/migrations/`, **Then** nothing matches.

---

### Edge Cases

- The client's models report unset fields differently from the old ones (an "unset" marker instead of `None`); optional store fields (`type`, `metadata`, `trace_id`) must still be omitted from request bodies when absent.
- Unknown fields from a newer server are tolerated on reads and must not break parsing or leak into logs.
- Malformed payloads raise different exception classes than before; all of them must end as the status-only error.
- Event items are now objects instead of mappings; the detector's input events must stay identical dictionaries.
- The injectable mock transport used by tests must still work with the new client.
- The package is a young release (0.2.0); the pin is exact and a lock file regenerated on the new package must pass `pip-audit` in CI.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `ioc-radar` MUST depend on `ioc-scope-client` 0.2.0 from the public index and MUST NOT depend on `ioc-scope-api`; `uv.lock` MUST be regenerated.
- **FR-002**: `ioc_radar/scope_api.py` MUST remain the only module that makes SCOPE API HTTP calls. Calls go through the package client's HTTP client with its models (`to_dict`, `from_dict`); the status is checked before any body is parsed, so a non-200 never parses a body and the reported status is always the real one (research R2, R3). The store write does not read its response body (research R4).
- **FR-003**: Requests MUST keep the same method, path, query keys and JSON bodies as today (`start_event_id` omitted when not set, `limit`, `ce_id`, `namespace`, `key`, `metadata.session_id`; no null fields except inside `value`).
- **FR-004**: For reads, only a 200 with a body that parses is a success; for the store write, a 200 is a success and its body is not read. Every other outcome MUST raise the status-only error whose text has no body, URL or credential.
- **FR-005**: Redirects MUST NOT be followed; the total deadline and TLS-verification settings MUST keep their current configuration variables and behavior.
- **FR-006**: Transport failures MUST propagate as `httpx` exceptions so callers keep reporting class names as reasons.
- **FR-007**: Event items passed to the detector MUST be identical to those produced before (golden replay byte-equal).
- **FR-008**: Event content, store values and parse-error text MUST NOT appear in logs, metrics or exceptions.
- **FR-009**: The type-check override, Dockerfile comment about the old package's linter dependency, `CLAUDE.md`, README, `docs/integration/scope-api.md` and the old-name check MUST be updated to the new package.
- **FR-010**: A migration note `docs/migrations/018-scope-client-package.md` MUST record the dependency count, image size and cold build time before and after.
- **FR-011**: `make ci` MUST pass, with the coverage floor kept and no new `pip-audit` finding silenced.

### Key Entities

- **Session events page**: a page of one session's events with a "more available" flag.
- **Store item**: a value held by the cognition store under (namespace, key) with optional type and session metadata.
- **Status error**: RADAR's own failure carrying only an HTTP status code.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All existing tests pass with unchanged behavioral assertions, and the golden replay output is byte-for-byte equal.
- **SC-002**: The installed dependency set no longer contains any package required only by `ioc-scope-api`; the count before and after is recorded.
- **SC-003**: The built image is no larger than before; both sizes are recorded.
- **SC-004**: A search of tracked files outside `specs/` and `docs/migrations/` finds no reference to `ioc-scope-api`.
- **SC-005**: The full-stack smoke test shows events collected and store items written and read against the real SCOPE API.
- **SC-006**: `/health`, `/metrics` and `/callback` still respond in under 1 s and 100 events/s is still sustained.

## Assumptions

- The user confirmed `ioc-scope-client` is the official successor to `ioc-scope-api` for RADAR.
- The Python floor stays 3.13 (matches the SCOPE codebase), though the new package allows 3.11.
- Behavior, configuration variables, metrics, health output and store formats do not change.
