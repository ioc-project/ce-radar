# Feature Specification: Per-Application Settings for New Sessions

**Feature Branch**: `feat/2026-12-16-app-config-per-session`
**Created**: 2026-12-16
**Status**: Draft
**Input**: User description: "add support to use the config namespace settings for an application/mas-id whenever a new session is reported. Use the settings that apply to the session and/or app."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A new session follows its application's settings (Priority: P1)

An operator has edited the stored settings item of one application (for example, to collect fewer events per session, or to wait longer before the last request for an ended session). When a new session of that application is reported, RADAR watches that session with the application's values, not with the server-wide ones. Sessions of other applications are unaffected.

**Why this priority**: This is the point of the feature. Today the per-application items are created and kept but never read, so editing one changes nothing.

**Independent Test**: Store an item for application A with a lower event cap than the default, report a new session of A and one of B (no item changed), and check that A's session stops collecting at its cap while B's uses the default.

**Acceptance Scenarios**:

1. **Given** an application with a stored settings item whose values differ from the default, **When** a new session of that application is reported, **Then** the session is watched with the item's values for every setting that applies to a single session.
2. **Given** two applications with different stored items, **When** a new session of each is reported, **Then** each session uses its own application's values.
3. **Given** a session already running, **When** an operator edits its application's item, **Then** that session keeps the values it started with, and the edit applies to the next new session of that application.

---

### User Story 2 - Sessions without usable application settings keep working (Priority: P1)

A new session whose application is unknown, has no stored item yet, or has an item that cannot be read or has unusable values is still watched, with the server-wide values, so detection never stops for lack of per-application settings.

**Why this priority**: The first session of a new application arrives before its item exists, and operators make mistakes when editing. Detection must not depend on either.

**Independent Test**: Report a session with no application id, one whose item is absent, one whose item is unreachable, and one with a bad value in one field; check that each is watched and that only the bad field falls back.

**Acceptance Scenarios**:

1. **Given** a session with no application id, **When** it is reported, **Then** it uses the server-wide values.
2. **Given** an application with no stored item, **When** its first session is reported, **Then** it uses the server-wide values (the item is created from the default as it is today).
3. **Given** an item in which one value is unusable, **When** a new session is reported, **Then** that one setting uses the server-wide value and the others use the item's values; the item is not rewritten.
4. **Given** the store cannot be reached when the session's settings are chosen, **When** the session is collected, **Then** it uses the server-wide values; the callback and the intake are not blocked, and collection waits at most the check timeout.

---

### User Story 3 - Operators can see which values a session uses (Priority: P2)

An operator who wonders why a session behaves as it does can tell, from the service's logs and metrics, whether the session got its application's values or the server-wide ones, and why a fallback happened (no id, no item, unusable value, store unreachable).

**Why this priority**: Without it a wrong edit looks the same as a feature that does nothing.

**Independent Test**: Report sessions covering each fallback reason and check that a count by outcome is exposed and that a log line names the application id and the reason, never any event content.

**Acceptance Scenarios**:

1. **Given** sessions that used an application's item and sessions that fell back, **When** the metrics are read, **Then** they show how many of each, with the fallback reason.
2. **Given** a fallback for one setting, **When** the logs are read, **Then** one line names the application id, the setting and the reason, and no event content.

---

### Edge Cases

- A session's application id is only learned after the session is first reported: the settings are chosen when the id first becomes known, and the session uses the server-wide values until then.
- Two applications report sessions at the same moment: each gets its own values, with no mix-up.
- An application's item is edited between two sessions reported in quick succession: each session uses what the store held when it was chosen.
- The application id is `default` (the reserved key): it never selects an item and is treated as having no application settings.
- A value in an item is outside the allowed range: it is treated as unusable for that setting only.
- Many applications: nothing is kept per application, so the number of applications adds no memory.
- A session ends before its application's settings are chosen: when they are chosen, the wait before its last request is counted from the end with the session's own value, and an end that already passed counts too.
- A setting that does not belong to one session (how often the whole server checks, the total time allowed for one check, how many ended sessions are kept) is not changed by an application's item.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: When a session is first collected, the system MUST choose the settings for that session from the stored item of the session's application, where the application is known.
- **FR-002**: The system MUST apply an application's stored values only to the settings that concern a single session: the cap on events kept per session, the size of the pages in which a session's events are collected, the wait before the last request for an ended session, and the age after which a running session is dropped.
- **FR-003**: The settings that concern the server as a whole (the interval between checks, the total time allowed for one check, the number of ended sessions kept) MUST keep coming from the server-wide values.
- **FR-004**: For each per-session setting, the system MUST use the application's stored value if it is present and valid, and otherwise the server-wide value, so one bad value does not discard the others.
- **FR-005**: A session MUST keep the settings chosen when it was first collected for its whole life; edits to an item MUST apply only to sessions first collected after the edit; a session whose end was reported before its settings were chosen gets the wait before its last request recomputed once, when they are chosen.
- **FR-006**: A session with no application id, an application with no stored item, or the reserved `default` key MUST use the server-wide values and MUST still be watched and detected.
- **FR-007**: If the store cannot be read, the system MUST use the server-wide values for the session, MUST NOT block the callback or the intake (collection waits at most the check timeout), and MUST try the store again for the next new session.
- **FR-008**: The system MUST NOT write or repair an application's item when reading it; creating a missing item stays as it is today.
- **FR-009**: Reading application settings MUST NOT slow the intake of events or the health, metrics and callback responses beyond their present limits, and MUST NOT run once per event.
- **FR-010**: The system MUST expose, by metrics, how many sessions used an application's values and how many fell back, by reason, and MUST log each fallback by application id, setting and reason only.
- **FR-011**: No credential, URL or event content MUST be stored, logged or put in metrics by this feature.
- **FR-012**: Behaviour for deployments with no per-application items, or with items equal to the default, MUST be unchanged.

### Key Entities

- **Application settings item**: the stored item, keyed by application (MAS) id, holding the tunables that may differ per application; created from the default the first time the application is seen, edited by operators.
- **Server-wide settings**: the stored `default` item merged with the environment and built-in values, as already resolved at start.
- **Session settings** (the `SessionLimits` of the design): the values one session uses, made of the application's values where valid and the server-wide values elsewhere, fixed when the session is first collected.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After an operator edits an application's item, 100% of that application's sessions reported afterwards use the new values, and 0% of other applications' sessions change.
- **SC-002**: 100% of sessions reported with no application id, no item, an unreadable store or an unusable value are still watched to completion, with the server-wide value for the affected setting.
- **SC-003**: With no per-application differences configured, session behaviour and the 100 events per second throughput are the same as before the feature.
- **SC-004**: For any session, an operator can find one log line that says whether it used its application's values and, if not, the reason, and the metrics show the totals by reason.
- **SC-005**: Reading an application's settings adds no noticeable delay to reporting a new session (the callback still answers in under 1 second).

## Assumptions

- "Whenever a new session is reported" means when the session first appears in the service; the application id of a session is learned from the session's start record, as it is today, so choosing the settings can wait until that id is known.
- Only the four per-session settings in FR-002 are meaningful per application; the other three tunables in the item exist for operators but cannot differ per session, and stay server-wide (FR-003). This follows the user's "settings that apply to the session and/or app".
- Values are chosen once per session and not re-read while it runs; applying edits to running sessions is out of scope.
- Server-wide values and their precedence (stored default, then environment, then built-in) are unchanged.
- The application item is read once per new session, with no cache of items; an edit is therefore seen by the next new session without delay.
