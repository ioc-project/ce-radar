---

description: "Task list for Cognition Store Configuration"
---

# Tasks: Cognition Store Configuration

**Input**: Design documents from `/specs/2026-12-15-cognition-store-config/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/store-config-items.md, quickstart.md

**Tests**: Included. The constitution requires test-first quality gates (Principle III): write each test, see it fail, then implement.

**Organization**: Grouped by user story. Paths are relative to the repository root; the service is `ioc-radar/`, run tests with `cd ioc-radar && uv run pytest ...`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1, US2, US3 from spec.md

---

## Phase 1: Setup

None (the former T001, a read-only check, was removed; IDs are not renumbered).

---

## Phase 2: Foundational (blocks all stories)

**Purpose**: the `config` item kind, the models, and a listing that works without a session.

- [X] T002 [P] Write failing unit tests for `ServerConfig` and `ApplicationConfig` (field set exactly as in data-model.md, constraints equal to `Settings`, extra fields ignored, per-field validation reports which fields are invalid) in `ioc-radar/tests/unit/test_store_config_models.py`
- [X] T003 [P] Write failing unit tests that `item_namespace("config")` returns `ioc.ce.radar.config`, `build_item` accepts kind `config` with no `session_id` metadata and with `mas_id` for application items, and an unknown kind still raises, in `ioc-radar/tests/unit/test_store_identity.py` (extend if it exists, else create)
- [X] T004 [P] Write failing unit test that `ScopeApi.list_store_items` omits the `metadata.session_id` parameter when no session id is given and still sends it otherwise, in `ioc-radar/tests/unit/test_scope_api_store.py`
- [X] T005 Make `session_id` optional in `ScopeApi.list_store_items` in `ioc-radar/src/ioc_radar/scope_api.py` (T004 passes)
- [X] T006 Add `CONFIG_KEY = "config"` to `ITEM_KINDS` and let `build_item` take a session-less config item (`session_id` metadata only when a session is given) in `ioc-radar/src/ioc_radar/store.py` (T003 passes); add a `read_config_item(client, settings, ce_id, key)` helper beside `read_item`
- [X] T007 Create `ioc-radar/src/ioc_radar/store_config.py` with `ServerConfig`, `ApplicationConfig`, the reserved key `DEFAULT_KEY = "default"`, and per-field validation that reuses the constraints of `Settings` from one shared set of constants in `ioc-radar/src/ioc_radar/config.py` (T002 passes; `Settings` behaviour unchanged, `tests/unit/test_config*.py` still pass)

**Checkpoint**: models and store plumbing ready.

---

## Phase 3: User Story 1 - Server-wide tunables live in the store (P1) 🎯 MVP

**Goal**: `default` is written from the startup settings when absent and, when present, its valid values override environment and CLI values.

**Independent Test**: empty store + env values → `default` appears with them; edit `default`, restart with other env values → effective settings equal the stored ones.

### Tests for User Story 1

- [X] T008 [P] [US1] Write failing unit tests for the merge rule (stored valid value wins; invalid value falls back and its name is logged without the value; missing field filled; complete item untouched; extra fields ignored; an item with any invalid value is not rewritten; an item missing only fields is completed) in `ioc-radar/tests/unit/test_store_config_merge.py`
- [X] T009 [P] [US1] Write failing integration tests for startup against the fake SCOPE: absent → written with all nine values; present → not overwritten and applied over different env values; partial → completed in the store; store unreachable (5xx and timeout) → start with startup values, no crash, in `ioc-radar/tests/integration/test_store_config_startup.py`
- [X] T010 [P] [US1] Write failing test for the background retry: after an unreachable start, an absent `default` is published once the store answers, a present one is not applied live and is logged as applying at next start, in `ioc-radar/tests/unit/test_store_config_retry.py`

### Implementation for User Story 1

- [X] T011 [US1] Implement `load_default(client, settings, ce_id)` (read, merge, write only when absent or when the sole problem is missing fields; returns the effective `Settings` and a status) in `ioc-radar/src/ioc_radar/store_config.py` (T008, T009 pass)
- [X] T012 [US1] Implement `retry_default(...)` background task following `reregister_loop` conventions (interval from `cfn_retry_interval_seconds`, bounded by `cfn_retry_max_attempts`, cancelled on shutdown) in `ioc-radar/src/ioc_radar/store_config.py` (T010 passes)
- [X] T013 [US1] Wire into `run()` after `register_ce`: open a short-lived `ScopeApi`, call `load_default`, pass the resulting `Settings` to `create_app`; start `retry_default` from the app lifespan only when the first read failed, in `ioc-radar/src/ioc_radar/main.py`
- [X] T014 [US1] Log the effective values and their source (`stored` / `startup`) in `log_startup` and add a metric-free INFO line for each fallback, never logging any value other than the nine numbers, in `ioc-radar/src/ioc_radar/main.py`
- [X] T015 [US1] Run `cd ioc-radar && uv run pytest tests/unit tests/integration -q` and fix regressions

**Checkpoint**: US1 works on its own; the service is shippable here.

---

## Phase 4: User Story 2 - Per-application configuration created automatically (P2)

**Goal**: first sight of a MAS id creates `config/<mas_id>` from `default`, once, never overwriting.

**Independent Test**: send events for a new MAS id → one entry with the seven values copied from `default`; repeat and restart → unchanged.

### Tests for User Story 2

- [X] T016 [P] [US2] Write failing unit tests for `ApplicationConfigRegistrar.ensure`: creates from the stored `default` read at ensure time (picks up an edit made after start; falls back to the effective values when that read fails); existing entry untouched (including operator edits); concurrent calls for one id write once; empty id and `default` skipped with a log; write failure not remembered so the next call retries; "ensured" set bounded by `mas_id_cache_size`, in `ioc-radar/tests/unit/test_store_config_registrar.py`
- [X] T017 [P] [US2] Write failing test that `DetectionService` calls the registrar after resolving a MAS id, never blocks or fails the detection run when the store errors, does not call it when no MAS id was found, and a detection run completes with its normal output when the config store returns errors (SC-004), in `ioc-radar/tests/unit/test_detection_service.py` (extend)
- [X] T018 [P] [US2] Write failing integration test: two sessions of a new application and a restart produce exactly one stored entry with `metadata.mas_id`, in `ioc-radar/tests/integration/test_store_config_application.py`

### Implementation for User Story 2

- [X] T019 [US2] Implement `ApplicationConfigRegistrar` (lock, bounded ensured set, read-then-write, reserved-key guard) in `ioc-radar/src/ioc_radar/store_config.py` (T016 passes)
- [X] T020 [US2] (no new metric: the failure is logged by class name only) Call `registrar.ensure(client, ce_id, start_span.mas_id)` after `self._mas_ids.resolve(...)`, wrapped so any failure is only logged and counted via the existing store-failure path, in `ioc-radar/src/ioc_radar/detection/service.py` (T017, T018 pass)
- [X] T021 [US2] Build the registrar in `create_app` and pass it to `DetectionService`, giving it the effective `Settings` only as the fallback for the seven fields, in `ioc-radar/src/ioc_radar/main.py`
- [X] T022 [US2] Run `cd ioc-radar && uv run pytest tests -q` and fix regressions

**Checkpoint**: US1 and US2 both work independently.

---

## Phase 5: User Story 3 - Documented and visible (P3)

**Goal**: operators find the namespace, keys, stored tunables and precedence in the docs.

**Independent Test**: `make ci-docs` and `make docs-build` pass and the new section lists all nine tunables.

- [X] T023 [US3] Add a "Configuration in the cognition store" section to `docs/configuration/index.md` (namespace `ioc.ce.radar.config`, keys `default` and `<mas_id>`, the nine and seven tunables, precedence stored > env/CLI > built-in, start-time application, per-application entries not yet consumed)
- [X] T024 [US3] Extend `scripts/bash/check-config-reference.sh` and its self-test `scripts/bash/test-check-config-reference.sh` so the stored subset named in the docs must match `ServerConfig` (a field added to one and not the other fails `make ci-docs`)
- [X] T025 [US3] Update the store-namespace bullets in `CLAUDE.md` (Detection line: add `config` to the namespaces, the `default` key, precedence) outside the `SPECKIT` block

- [X] T029 [US3] Support `STORE_ITEM=config` in `make stack-store-query` (no `SESSION_ID`, key `STORE_KEY` default `default`, no session filter) and `make stack-store-list` (first column `KEY`, tunables shown) in `scripts/bash/stack.sh`, with `scripts/bash/test-stack.sh` cases, the Makefile help and `README.md` (FR-016)

---

## Phase 6: Polish & Cross-Cutting

- [X] T026 [P] Verify license headers on new files and run `make ci` from the repository root; fix lint (ruff, shellcheck), type and doc-drift findings
- [ ] T027 Walk through `quickstart.md` against `make stack-up` (or the fake SCOPE if Docker is unavailable) and note the result in the PR description
- [X] T028 [P] Confirm no log line or metric label carries a stored value other than the nine numbers (grep new log calls in `store_config.py` and `main.py`)

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 → US1 (Phase 3) → US2 (Phase 4) → US3 (Phase 5) → Polish.
- US2 needs the effective `default` values from US1 (T011), so it follows US1; US3 can start in parallel with US2 once the field set is final (after T007).
- Within a story, tests come first and must fail before implementation. `store_config.py` tasks (T007, T011, T012, T019) edit one file and run in order.

### Parallel opportunities

- Foundational: T002, T003, T004 together.
- US1 tests: T008, T009, T010 together.
- US2 tests: T016, T017, T018 together.
- T023 can run in parallel with US2 work; T026 and T028 together at the end.

## Implementation Strategy

- **MVP**: Phases 1–3 (US1): server-wide `default` with precedence, store-outage behaviour.
- **Increment 2**: US2 per-application entries. **Increment 3**: docs and drift check.
- Stop after each checkpoint and run `uv run pytest` before moving on.
