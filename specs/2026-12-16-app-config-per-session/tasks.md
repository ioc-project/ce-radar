---

description: "Task list for Per-Application Settings for New Sessions"
---

# Tasks: Per-Application Settings for New Sessions

**Input**: Design documents from `/specs/2026-12-16-app-config-per-session/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/observability.md, quickstart.md

**Tests**: Included. The constitution requires test-first quality gates (Principle III): write each test, see it fail, then implement.

**Organization**: Grouped by user story. Paths are relative to the repository root; the service is `ioc-radar/`, run tests with `cd ioc-radar && uv run pytest ...`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1, US2, US3 from spec.md

---

## Phase 1: Setup

None (no new dependency, setting or item kind).

---

## Phase 2: Foundational (blocks all stories)

**Purpose**: a session can carry its own limits, and the stores and the checker read them from it. With no limits set, behaviour is exactly today's (FR-012).

- [X] T001 [P] Write failing unit tests in `ioc-radar/tests/unit/test_sessions.py`: a session without limits uses the store's constructor values; after `set_limits` its own event cap, final-request delay (set when it ends) and idle expiry age apply and other sessions are unaffected; `set_limits` is ignored if limits are already set (fixed for life); lowering the cap below the stored events drops the oldest and marks `events_dropped` like an overflow; `set_limits` on a session that has already ended with its final request still pending recomputes `final_ready_at` as end receipt time + its own delay, and on one already collected changes nothing
- [X] T002 [P] Write failing unit tests in `ioc-radar/tests/unit/test_mas_id.py` that `MasIdCache.known(session_id)` is False before a lookup and after a failed one, and True after an answer, including "no application id"
- [X] T003 Add `SessionLimits` (frozen: `max_events`, `events_page_size`, `index_delay_seconds`, `max_running_age_seconds`, plus `source` and `reason`) in `ioc-radar/src/ioc_radar/sessions.py`, next to `Session`; add `Session.limits: SessionLimits | None` and `SessionStore.set_limits(session_id, limits)`; make `add_events`, `_end` and `expire_stale` use the session's limits when set (the event deque and `add_events` use `Session.limits.max_events` when set, else the store value, with no separate `_max_events` use left), and keep the receipt time of the end on `Session` so `set_limits` can recompute `final_ready_at` (T001 passes)
- [X] T004 Add `MasIdCache.known(session_id)` in `ioc-radar/src/ioc_radar/mas_id.py` (T002 passes)
- [X] T005 [P] Write failing unit test in `ioc-radar/tests/unit/test_checker.py` that a request for a session with limits asks for that session's `events_page_size`, and without limits for the server-wide one; then read the page size from the session in `ScopeChecker._fetch`/`_collect` in `ioc-radar/src/ioc_radar/checker.py`
- [X] T006 [P] Add `session_settings_total{source,reason}` with fixed label sets and `Metrics.record_session_settings(source, reason)` (`source` in application, mixed, server; reasons as in `contracts/observability.md`; unexpected values create no series) in `ioc-radar/src/ioc_radar/metrics.py`, with failing-first tests in `ioc-radar/tests/unit/test_metrics_session_settings.py`

**Checkpoint**: limits can be set on a session and are honoured; nothing chooses them yet.

---

## Phase 3: User Story 1 - A new session follows its application's settings (Priority: P1) 🎯 MVP

**Goal**: a new session of an application uses that application's stored values for the four per-session limits.

**Independent Test**: store an item for application A with a lower event cap and page size, run a session of A and of B (no item); A's session uses its values, B's the server-wide ones; an edit after A's session started changes only later sessions.

- [X] T007 [P] [US1] Write failing unit tests in `ioc-radar/tests/unit/test_session_settings.py` for `SessionSettingsResolver.resolve`: item with four valid values gives `source=application, reason=item`; only the four per-session fields are read (`check_interval_seconds`, `check_timeout_seconds`, `max_ended_sessions` in the item change nothing); two applications resolve independently; no write is ever sent to the store (FR-008)
- [X] T008 [US1] Implement `SessionSettingsResolver(settings, ce_id: Callable[[], str | None], mas_ids: MasIdCache, metrics)` (`resolve(client, session_id, events) -> SessionLimits | None`) in `ioc-radar/src/ioc_radar/session_settings.py`: `MasIdCache.resolve`, `read_config_item` inside `asyncio.timeout(settings.check_timeout_seconds)`, `parse_stored` over the four item fields, merge with the server-wide values (T007 passes)
- [X] T009 [US1] Write a failing integration test in `ioc-radar/tests/integration/test_app_settings_per_session.py` with `tests/fake_scope.py`: sessions of applications A and B, A's item with `max_events_per_session` and `events_page_size` lowered; A's session requests the lowered page size after its first page and keeps at most the lowered cap, B's is unchanged; editing A's item while its session runs does not change that session, the next session of A uses the edit (FR-005); the store-read count and the start-span lookup count for a session are each 1 across many pages and rounds (FR-009)
- [X] T010 [US1] In `ScopeChecker._collect`, after a page is stored for a session whose `limits` is `None`, call the resolver and `SessionStore.set_limits` (a `None` result sets nothing), in `ioc-radar/src/ioc_radar/checker.py`; build one `MasIdCache` and the resolver in the lifespan in `ioc-radar/src/ioc_radar/main.py` with `app.state.ce_id_provider`, and pass the same cache to `DetectionService` (`mas_ids=`) and the resolver; keep `ScopeChecker`'s new parameter optional so existing tests are unchanged (T009 passes)

**Checkpoint**: User Story 1 works on its own.

---

## Phase 4: User Story 2 - Sessions without usable application settings keep working (Priority: P1)

**Goal**: every fallback case still collects and detects, with the server-wide value for what is unusable.

**Independent Test**: sessions with no application id, no item, an unreachable store, a non-object item, and one bad field are all collected to completion, and only the bad field falls back.

- [X] T011 [P] [US2] Write failing unit tests in `ioc-radar/tests/unit/test_session_settings.py` for each fallback: no MAS id or MAS id `default` → `no_application`; no CE id → `no_ce_id`; no item → `no_item`; item not an object → `invalid_item`; one invalid field → `source=mixed, reason=invalid_value` with the other three from the item; store read fails (HTTP 5xx, connection error) or hangs until the check timeout → `store_unreachable` with limits fixed; any unexpected exception → `store_unreachable`, never raised; failed MAS-id lookup → `None` (retried next round) and a later success resolves
- [X] T012 [US2] Implement the fallbacks and the never-raise guard in `ioc-radar/src/ioc_radar/session_settings.py` (T011 passes)
- [X] T013 [P] [US2] Write failing integration tests in `ioc-radar/tests/integration/test_app_settings_per_session.py`: for each fallback case the session is collected to its end and detected; an unreachable store does not delay the callback (< 1 s) or the round beyond the check timeout; with no per-application item differences, collected events and outputs equal today's (FR-012, compare against the existing `tests/integration/test_session_lifecycle.py` scenario)

**Checkpoint**: User Stories 1 and 2 work together.

---

## Phase 5: User Story 3 - Operators can see which values a session uses (Priority: P2)

**Goal**: metrics and logs say, per session, whether the application's values were used and why not.

**Independent Test**: run sessions covering every reason; `/metrics` shows one count per `(source, reason)`; one log line per fallback names the application id, fields and reason and nothing else.

- [X] T014 [P] [US3] Write failing tests in `ioc-radar/tests/unit/test_session_settings.py` and `ioc-radar/tests/integration/test_detection_no_content_logged.py` (extend): the counter increments once per session when limits are fixed (not on a retry that returns `None`); every non-`item` outcome, including a session with no application id, logs one line with `session`, `application`, `source`, `reason` and field names with `%r` ids; no item value, event content, intent or response text appears in logs or metrics; no session or application id is a metric label
- [X] T015 [US3] Record the metric and write the log lines in the resolver in `ioc-radar/src/ioc_radar/session_settings.py`, per `contracts/observability.md` (T014 passes)

**Checkpoint**: all three stories work.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T016 [P] Document in `docs/configuration/index.md` which four tunables an application item changes, which three stay server-wide, when the values are chosen (first collection of a new session, fixed for its life) and the new metric; run `make ci-docs`
- [X] T017 [P] Update the "Stored configuration" line in `CLAUDE.md` (per-MAS items are now consumed for four tunables; remove "not yet consumed") and the out-of-scope sentence in `specs/2026-12-15-cognition-store-config/spec.md` only if it would now mislead (a pointer to this feature)
- [X] T018 Check the quickstart in `specs/2026-12-16-app-config-per-session/quickstart.md` against the running stack (`make stack-up`) or its test equivalent, and fix it where it differs
- [X] T019 Run `make ci` (lint, types, license headers, docs drift, tests) and confirm 100 events/s (`tests/integration/test_collection_under_load.py`) and `/callback` < 1 s still pass

---

## Dependencies & Execution Order

- Phase 2 first. T001, T002, T005 (test half), T006 are parallel; T003 needs T001; T004 needs T002; T005's change needs T003.
- US1 needs Phase 2; US2 and US3 both extend `session_settings.py`, so they follow US1 in order (T008 → T012 → T015); their tests (T011, T013, T014) can be written in parallel once T008's signature exists.
- Polish after the stories.

### Parallel example

```text
T001, T002, T006        # Phase 2 tests, different files
T007, T011, T014        # resolver tests once the signature from T003 exists
T016, T017              # docs, different files
```

## Implementation Strategy

- **MVP**: Phases 2 and 3 plus T012 (User Story 1 with the fallbacks and the never-raise guard of User Story 2); a resolver that can fail a collection must not ship.
- Then US2 in full, then US3, then Polish. Each phase ends with `uv run pytest` green.
