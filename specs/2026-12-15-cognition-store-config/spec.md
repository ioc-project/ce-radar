# Feature Specification: Cognition Store Configuration

**Feature Branch**: `feat/2026-12-15-cognition-store-config`
**Created**: 2026-12-15
**Status**: Draft
**Input**: User description: "Add support in the ioc-radar project for managing configurations in the cognition store: a new `config` namespace with a special `default` key holding the server's tunable settings (highest priority over environment variables), and a per-application entry created automatically when a new application (MAS) id is first seen."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Server-wide tunables live in the cognition store (Priority: P1)

An operator wants to see and change RADAR's operational tunables (check cadence, limits, caches) in one shared place, the cognition store, instead of editing environment variables and restarting containers on each host. On start, RADAR publishes its tunables as the `default` configuration; if a `default` configuration is already stored, RADAR adopts it, so the stored values, not the local environment, decide how the server runs.

**Why this priority**: This is the core of the feature. Every other story depends on a `default` configuration existing and being honoured.

**Independent Test**: Start the service with an empty store and given environment values; confirm `default` appears with exactly those values. Edit `default` in the store, restart with different environment values; confirm the service runs with the stored values.

**Acceptance Scenarios**:

1. **Given** no `default` entry exists in the configuration namespace, **When** the server starts, **Then** a `default` entry is written containing the nine tunables, taking values from the server's startup configuration (environment variables including `.env`, and built-in defaults).
2. **Given** a valid `default` entry already exists, **When** the server starts with different environment values, **Then** the server runs with the stored values and does not overwrite the entry.
3. **Given** a stored `default` entry that omits some tunables, **When** the server starts, **Then** the missing ones take the startup configuration's values and the entry is completed in the store.
4. **Given** the `default` entry holds a value that is invalid (for example a non-positive interval), **When** the server starts, **Then** the server does not use the invalid value, falls back to the startup configuration's value for that tunable, and reports the problem in its log without leaking other content.

---

### User Story 2 - Per-application configuration is created automatically (Priority: P2)

When RADAR first sees an application (MAS id) it has no configuration for, it creates an entry for it in the configuration namespace, keyed by the application id, so operators have a ready-to-edit record per monitored application.

**Why this priority**: It builds on the `default` entry and prepares per-application tuning, but the server works without it.

**Independent Test**: With a `default` entry in the store, send events for a new application id; confirm an entry keyed by that id appears with the seven per-application tunables copied from `default`. Repeat with the same id; confirm the entry is untouched.

**Acceptance Scenarios**:

1. **Given** a new application id and no entry for it, **When** the server first processes a detection run for it, **Then** an entry keyed by that id is written containing check interval, check timeout, max events per session, max ended sessions, events page size, event index delay and running-session max age, with values copied from the current `default`.
2. **Given** an entry for the application id already exists (including one edited by an operator), **When** the server encounters that id again or after a restart, **Then** the entry is left unchanged.
3. **Given** several sessions of the same new application arrive together, **When** they are processed, **Then** exactly one entry is created.
4. **Given** the store is unreachable when a new application id is found, **When** the write fails, **Then** event processing continues and the entry creation is retried the next time the id is encountered.

---

### User Story 3 - Configuration is documented and visible (Priority: P3)

An operator can learn from the documentation which tunables are in the store, the key and namespace names, the precedence rule, and how the stored values relate to the existing settings reference.

**Why this priority**: Needed for adoption, but does not change behaviour.

**Independent Test**: Read the configuration reference; every stored tunable and the precedence rule are described, and the existing check that keeps the reference in sync with the settings still passes.

**Acceptance Scenarios**:

1. **Given** the published configuration reference, **When** an operator looks up a stored tunable, **Then** they find its meaning, default, and the note that a stored `default` overrides the environment.

---

### Edge Cases

- The cognition store is unreachable at start: the server starts with its startup configuration and retries in the background; once the store is reachable it publishes `default` if absent, and a `default` that already exists is applied at the next start (see Assumptions).
- The `default` entry has an invalid value or is not a configuration object (wrong shape or unreadable): the server never crashes on it, uses startup values for the unusable tunables in memory only, and leaves the stored entry untouched. The entry is rewritten only when the sole problem is missing tunables.
- An application id is empty: no entry is created and the condition is logged without the id's surrounding content.
- The application id is literally `default`: it must not collide with, or overwrite, the server-wide `default` entry.
- Many distinct application ids appear: entry creation stays bounded by the existing application-id cache so a burst of ids does not flood the store.
- The server holds more tunables than those in the store (credentials, URLs, model, ports): these never appear in the store.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST keep configuration items in a dedicated cognition store namespace whose name ends in `config`, following the existing naming of the output and history namespaces (so, with the default prefix, `ioc.ce.radar.config`).
- **FR-002**: The system MUST define a configuration model for the server-wide entry containing exactly: check interval (seconds), check timeout (seconds), max events per session, max ended sessions, events page size, event index delay (seconds), running-session max age (seconds), application-id cache size and state cache size (MiB). No other setting may be stored.
- **FR-003**: The system MUST store the server-wide configuration under the reserved key `default`.
- **FR-004**: On start, if no `default` entry exists, the system MUST write one from its startup configuration (environment variables including `.env`, and built-in defaults).
- **FR-005**: On start, if a `default` entry exists, the system MUST NOT overwrite its values with startup values; it MUST complete only tunables that are absent from the entry. An entry containing any invalid value MUST NOT be rewritten by the server.
- **FR-006**: Values in the stored `default` entry MUST take the highest priority over environment variables (including `.env`) and built-in defaults when the server resolves its configuration.
- **FR-007**: Each stored value MUST be validated with the same constraints the corresponding setting has today; an invalid stored value MUST NOT be applied, MUST fall back to the next-priority source for that tunable, and MUST be reported in the log (tunable name only).
- **FR-008**: The system MUST define a per-application configuration model containing exactly: check interval, check timeout, max events per session, max ended sessions, events page size, event index delay and running-session max age.
- **FR-009**: When a detection run first resolves an application id (MAS id) that has no entry in the configuration namespace, it MUST create an entry keyed by that id using the current stored `default` values for the seven per-application tunables.
- **FR-010**: The system MUST NOT overwrite an existing per-application entry, and MUST create at most one entry per application id even under concurrent arrival.
- **FR-011**: The reserved key `default` MUST NOT be usable as an application entry; an application id equal to `default` MUST NOT overwrite the server-wide entry.
- **FR-012**: Failure to read or write the configuration namespace MUST NOT stop event processing or detection; the system MUST continue with the best available configuration and retry.
- **FR-013**: Configuration items MUST contain only the tunables listed above: no credentials, URLs, model names, event content or other session data.
- **FR-014**: The system MUST NOT log configuration values' surrounding content beyond tunable names and non-sensitive values, consistent with the existing logging rules.
- **FR-015**: The configuration reference documentation MUST describe the namespace, the `default` and per-application keys, the stored tunables and the precedence rule.
- **FR-016**: The stack's store inspection commands (`make stack-store-query`, `make stack-store-list`) MUST support the configuration namespace: no session id needed, the key `default` or a MAS id, and no session filter.

### Key Entities

- **Server configuration (`default`)**: The server-wide tunables: check interval, check timeout, max events per session, max ended sessions, events page size, event index delay, running-session max age, application-id cache size, state cache size. One per namespace, under the reserved key `default`.
- **Application configuration**: Per-application tunables (the seven listed in FR-008), keyed by application (MAS) id, created from `default` when the application is first seen.
- **Configuration namespace**: The cognition store namespace, ending in `config`, that holds both kinds of entry.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a fresh store, 100% of starts produce a `default` entry containing all nine tunables with the startup values.
- **SC-002**: With a stored `default` entry, the server's effective values match the stored values for all nine tunables in 100% of starts, regardless of environment values.
- **SC-003**: Every application id seen by a detection run has exactly one configuration entry once that run completes, and no existing entry is ever changed by the server.
- **SC-004**: With the store unreachable, the server still starts and processes events with no loss of detection output compared to today.
- **SC-005**: An operator can find every stored tunable and the precedence rule in the documentation without reading the source.

## Assumptions

- The user's "timeout_seconds_seconds" is read as the existing check timeout setting (`check_timeout_seconds`), matching the per-application list.
- Stored values are read when the server starts (and when it completes a deferred first read after the store was unreachable). Applying edits to a running server without restart, and using per-application entries to change how each application is checked, are out of scope for this feature: per-application entries are created and kept, not yet consumed.
- The existing environment variables (including `.env`) remain the way to supply the initial values and everything not in the store; only precedence of the nine tunables changes.
- The namespace uses the existing configurable prefix with the suffix `config`, next to `input`, `state`, `output` and `history`.
- "Current settings in `default`" for a new application means the `default` values read from the store at the moment the application id is found, so operator edits made after start are picked up; if `default` cannot be read then, the effective startup values are used.
- An application is "seen" when a detection run for one of its sessions resolves its id; sessions without a complete round yet do not create an entry.
- One instance per cognition store identity (`ce_id`); simultaneous starts of two instances give no consistency guarantee.
- Existing environment validation limits for each tunable apply unchanged to stored values.
