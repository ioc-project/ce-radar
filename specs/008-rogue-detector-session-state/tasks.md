---

description: "Task list for Rogue Detector Session Processing with Persisted Session State"
---

# Tasks: Rogue Detector Session Processing with Persisted Session State

**Input**: Design documents from `/specs/008-rogue-detector-session-state/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Required, written first. Existing practice (feature 007) is test-first; each test task comes before the code it covers and MUST fail before the code exists.

**Organization**: Grouped by user story. Paths are relative to the repository root. `SVC` = `ioc-ce-security-detections`, `PKG` = `SVC/src/ioc_ce_security_detections`, `DET` = `PKG/detection`, `LIB` = `ioc-governance-security-detections-techniques/library`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on unfinished tasks)
- **[Story]**: US1 = detect over a running session (stores `input` and `output`), US2 = continue from saved `state`, US3 = memory-bounded state cache, US4 = per-session failure isolation

## Phase 1: Setup

- [x] T001 Run `uv run pytest` in `SVC/` and confirm the baseline is green; stop and report if not
- [x] T002 Add `belief-rogue-detector` to the dependencies of `SVC/pyproject.toml` with `[tool.uv.sources] belief-rogue-detector = { path = "../ioc-governance-security-detections-techniques/library" }`; run `uv lock` (needs `UV_INDEX_OUTSHIFT_PYPI_*` credentials) to update `SVC/uv.lock`; confirm `uv run python -c "from belief_rogue_detector.detector import Detector"` works
- [x] T003 Make the image build with the library: in `SVC/Dockerfile` copy `ioc-governance-security-detections-techniques/library` into the builder at the path the uv source expects, before the dependency `uv sync`; update `SVC/Dockerfile.dockerignore` if it excludes it; keep credentials as build secrets only
- [x] T004 [P] Requirement for the stored detector input added to `specs/008-rogue-detector-session-state/spec.md` as FR-018 with a User Story 1 scenario (done during analysis remediation)
- [x] T005 Create `DET/__init__.py` (empty package)

---

## Phase 2: Foundational (blocks all user stories)

- [ ] T006 (BLOCKED: needs the live stack and an LLM endpoint; the mapping is tested on synthetic `llm.completed` events built to the exporter schema, `SVC/tests/detection_fakes.py`) Capture a real session through the exporter (needs an LLM endpoint and the stack's credentials): run a short debate from `ioc-governance-security-detections-techniques/mad_attack_env` against the stack (see `scripts/bash/test-stack.sh`), save its events (sanitized, no credentials) under `SVC/tests/fixtures/events/debate/`, and update `specs/008-rogue-detector-session-state/contracts/trace-mapping.md` so its rules match what the events really contain (where the question, agent and message live; choices and options are not mapped for now). Stop and report if the events cannot yield a `DetectionInput`
- [x] T007 [P] Write settings tests in `SVC/tests/contract/test_settings_detector.py`: defaults and bounds of every variable in `contracts/settings.md`, `IOCCE_DETECTOR_MODEL` required (startup fails naming it), `IOCCE_DETECTOR_SHUTDOWN_SECONDS` default and bound, error lines name the variable and never include the value
- [x] T008 Add the settings of `contracts/settings.md` to `PKG/config.py` (`state_cache_max_mib`, `detector_model`, `detector_threshold`, `detector_decision_score`, `detector_detect_from_round`, `detector_judge`, `detector_timeout_seconds`, `detector_max_attempts`, `detector_shutdown_seconds`) and update fixtures in `SVC/tests/conftest.py` that build `Settings` so existing tests still pass
- [x] T009 [P] Write cache tests in `SVC/tests/unit/test_cache.py`: LRU order refreshed by get and put; eviction until total <= limit; replacing an entry adjusts the total; a state larger than the limit is not stored, evicts nothing and removes a stale entry for that key; size is the byte length of the state's JSON
- [x] T010 Implement `StateCache` in `DET/cache.py` per `data-model.md` (get, put, current bytes, entry count, evictions counter) with no I/O
- [x] T011 [P] Write store tests in `SVC/tests/unit/test_store_items.py` using `httpx.MockTransport`: items for keys `input`, `state`, `output` carry namespace, `ce_id`, `metadata.session_id`, `metadata.trace_id` and no `mas_id`; the read of `state` filters by `ce_id`, namespace, key and `metadata_session_id`; empty list means None; several items return the newest `timestamp`; non-200 and transport errors give a reason (status code or class name) and not None-for-missing
- [x] T012 Generalize `PKG/store.py`: add `build_item(ce_id, session_id, key, value, trace_id)`, `write_item` and `read_state_item(client, settings, ce_id, session_id)` (returns a value, None, or a failure reason) next to the existing `example_output_value`, `build_request` and `store_output`, which stay as shims until T023 so the tree keeps working; `SVC/tests/unit/test_store_ce_id.py` is updated in T023
- [x] T013 [P] Write metrics tests in `SVC/tests/unit/test_metrics_detection.py`: counters `detector_runs{outcome}` and `detection_failures{stage}` (stages `mapping`, `state_read`, `detect`, `store_input`, `store_state`, `store_output`), no session ids or content in labels
- [x] T014 Add those counters to `PKG/metrics.py` and keep the existing `record_store` semantics, labelled by key; update the existing assertions in `SVC/tests/unit/test_metrics.py` and `SVC/tests/contract/test_metrics_contract.py` for the new `key` label
- [x] T015 [P] Write session tests in `SVC/tests/unit/test_sessions.py` for `detected_cursor`: None at creation; set by a mark-detected call; an ended session with `final_pending` cleared and no run is reported as due for detection; `events_dropped` is False at creation and True once the retention limit evicts an event
- [x] T016 Add `detected_cursor`, `events_dropped` (set where `add_events` evicts the oldest event), a `mark_detected` method and a `detection_due` query to `PKG/sessions.py` per `data-model.md` and research R8

**Checkpoint**: settings, cache, store helpers, metrics and session bookkeeping exist; user stories can start.

---

## Phase 3: User Story 1 - Detect rogue participants in a running session (Priority: P1) MVP

**Goal**: events are converted to a `DetectionInput`, the detector runs once on every completed round, the input is stored under `input` and the result under `output`.

**Independent Test**: feed a session's events through the collection loop with a fake detector and a mock OXP; the detector receives a valid record and the result is written under `output`.

### Tests for User Story 1 (write first)

- [x] T017 [P] [US1] Write mapping tests in `SVC/tests/unit/test_mapping.py` using the T006 fixtures: valid events give the expected `DetectionInput`, with `options == [{id: 0, text: ""}]` and every `choice` null; a partial last round is dropped while `session_ended=False`, together with every later round; with `session_ended=True` a missing turn becomes an empty message and a null choice and the rounds with at least one real turn are kept; no complete round returns None; the input is built from all events, not a delta (two calls with a growing event list give prefixes of each other); turn order in the events does not change the result; participant position follows first appearance; duplicates do not duplicate turns; a record that breaks R1-R4 raises `MappingError` carrying only the rule code, never message or option text; events that no longer include the first round (trimmed) are not handed to the mapping at all (see T032)
- [x] T018 [P] [US1] Write service tests in `SVC/tests/unit/test_detection_service.py` with a fake `Detector`: one `detect` call per handling, with all rounds so far; no call when there is no complete round; the `DetectionInput` is written under `input` before `detect` is called; the result is written under `output`; with no CE id available, no `detect` call is made and nothing is stored or cached (FR-016)
- [x] T019 [P] [US1] Write integration tests in `SVC/tests/integration/test_checker_detection.py` with `httpx.MockTransport` for OXP: a running session whose new events complete a round triggers one run; a pass with no new events triggers none; an ended session gets a final run after its last collection, with gaps filled as in `contracts/trace-mapping.md`; a round held back while running is included once its turn arrives, in a run that also carries all earlier rounds; the old fixed example output is never written

### Implementation for User Story 1

- [x] T020 [US1] Implement `build_input(session_id, events, *, session_ended)` and `MappingError` in `DET/mapping.py` per `contracts/trace-mapping.md` (pure, no logging)
- [x] T021 [US1] Implement `DetectionService` in `DET/service.py`: build the input, write `input`, run `detector.detect` through `asyncio.to_thread` with no prior state yet, write `output` from `response.result` (JSON mode); take the CE id from the existing `ce_id` callable and keep the 007 rules (no id: one warning, nothing written)
- [x] T022 [US1] Build the `Detector` once in `PKG/main.py` from the T008 settings (`DetectorConfig`, `LLMSettings`) and pass a `DetectionService` into `OxpChecker`; add a wiring test in `SVC/tests/integration/test_detection_wiring.py` that the `Detector` is built once and shared by all sessions, and that a missing `IOCCE_DETECTOR_MODEL` fails startup; do not fail startup when the model endpoint is unreachable (the library connects lazily)
- [x] T023 [US1] In `PKG/checker.py` replace `_store_output` and the `build_request`/`store_output` imports with a call to `DetectionService` after `_collect` stored events or finished the final pass of an ended session, using `detection_due` and `mark_detected`; remove the now unused `example_output_value`, `build_request` and `store_output` from `PKG/store.py` and update `SVC/tests/unit/test_store_ce_id.py` to `build_item`; update the existing tests that assert the old end-of-session output (`SVC/tests/unit/test_checker.py`, `test_checker_loop.py`, `test_collector.py`, `SVC/tests/integration/test_session_lifecycle.py`)

**Checkpoint**: a session's events produce `input` and `output` in the store; User Story 1 works alone with each run starting from no state.

---

## Phase 4: User Story 2 - Continue a session from saved detector state (Priority: P1)

**Goal**: the state returned by each run is saved under `state` and cached, and the next run starts from it, from the cache or from the store after a restart.

**Independent Test**: two rounds through the loop; round one's state is under `state`, round two's `detect` receives it; with the cache emptied the state is read back from the store.

### Tests for User Story 2 (write first)

- [x] T024 [P] [US2] Extend `SVC/tests/unit/test_detection_service.py`: a cache hit passes the cached state and does no store read; a miss reads the store by session id and passes the stored state; an empty store passes None; the returned state is written under `state` (before `output`) and put in the cache
- [x] T025 [P] [US2] Write `SVC/tests/integration/test_state_resume.py`: run a session two rounds, build a new service, checker, empty cache and a fresh `SessionStore` on the same mock store, have the mock OXP re-deliver the session's events from the beginning plus round three, and assert exactly one `state` read and that `detect` received the state saved after round two

### Implementation for User Story 2

- [x] T026 [US2] In `DET/service.py` look the state up in `StateCache`, else with `read_state_item`; pass it to `detect`; after a run write `state` (from `response.state`, JSON mode) then `output`, then put the state in the cache; build the `StateCache` in `PKG/main.py` from `state_cache_max_mib`

**Checkpoint**: sessions continue across rounds and restarts.

---

## Phase 5: User Story 3 - Bound memory use with a configurable cache size (Priority: P2)

**Goal**: cached states stay within the configured memory limit, evicted sessions reload from the store, and operators can see the cache.

**Independent Test**: set a limit just over two states, run three sessions, and verify the least recently used session reloads its state from the store.

### Tests for User Story 3 (write first)

- [x] T027 [P] [US3] Write `SVC/tests/integration/test_state_cache_limit.py`: with a limit a little over twice one state, three sessions evict the least recently used; its next run does exactly one store read; a state larger than the limit is stored but never cached and evicts nothing; a state that grows with a new round re-accounts and may evict others
- [x] T028 [P] [US3] Extend `SVC/tests/contract/test_metrics_contract.py` for the gauges `state_cache_bytes`, `state_cache_entries` and counter `state_cache_evictions_total`, with no session id or content in labels

### Implementation for User Story 3

- [x] T029 [US3] Export the cache's bytes, entries and evictions from `PKG/metrics.py` (read at scrape time from `StateCache`, no per-session labels) and wire it in `PKG/main.py`

**Checkpoint**: memory use is bounded and observable.

---

## Phase 6: User Story 4 - Keep the CE running when a session cannot be processed (Priority: P2)

**Goal**: any failure affects only its session, is counted by stage, and leaves earlier stored `state` and `output` untouched.

**Independent Test**: one session with malformed events and one store failure; other sessions still get output and the failures show in metrics and logs without content.

### Tests for User Story 4 (write first)

- [x] T030 [P] [US4] Write `SVC/tests/unit/test_detection_failures.py`: `MappingError` skips the session, counts `mapping`, writes nothing; a detector error writes no `state` or `output` and keeps the old ones; a `ValueError` refusal of the stored state counts and does not overwrite; a state read failure (not "empty") skips the session and counts `state_read`; a `state` write failure still attempts `output` and keeps the new state in the cache; an `input` write failure does not stop the run; an invalid stored state value is treated like a refusal; a session with `events_dropped` never calls `detect`, is counted once under `mapping` with reason `events_trimmed`, and leaves stored items unchanged
- [x] T031 [P] [US4] Write `SVC/tests/integration/test_detection_isolation.py`: in one round, a failing session does not prevent a healthy one from producing `input`, `state` and `output`; `RoundSummary` outcome is `partial`

### Implementation for User Story 4

- [x] T032 [US4] Implement the failure handling in `DET/service.py` and `PKG/checker.py` per research R6: reasons are status codes or exception class names, ids with `%r`, mapping failures log the rule code only; skip sessions with `events_dropped` once (research R10); update `RoundOutcome` accounting so a failed detection counts the session as failed

**Checkpoint**: all four stories work; failures are isolated.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [x] T033 [P] Write `SVC/tests/integration/test_detection_nonblocking.py` (the only event-loop-blocking check): with a fake `detect` that blocks for several seconds, `/health`, `/metrics`, `POST /callback` and `POST /notification` still answer in under 1 s (SC-006)
- [x] T034 [P] Write `SVC/tests/integration/test_detection_no_content_logged.py`: over success and every failure path of US1 to US4, captured logs (at debug) and `/metrics` contain none of the message, question, option or explanation text (SC-005)
- [x] T035 Re-run `SVC/tests/integration/test_collection_under_load.py` and `test_callback_burst.py` and confirm 100 events/s is not degraded while a fake detector is running
- [x] T040 [P] Write `SVC/tests/integration/test_detection_shutdown.py`: with a fake `detect` that blocks far longer than `IOCCE_DETECTOR_SHUTDOWN_SECONDS`, `OxpChecker.stop()` returns within that bound plus a small margin and the abandoned run writes nothing
- [x] T041 Implement the bounded shutdown wait in `PKG/checker.py` (`stop`) and `DET/service.py` per research R3
- [x] T036 [P] Update `SVC/README.md` and `CLAUDE.md` (constraints line for feature 008): new settings, the `input`/`state`/`output` keys, `OPENAI_BASE_URL` and `OPENAI_API_KEY` environment-only credentials, the library dependency and rebuild-after-submodule-update note; add the detector variables to `SVC/docker-compose.yml` and the root `docker-compose.yml`
- [x] T037 Run `uv run ruff check`, `uv run ruff format --check`, `uv run mypy` and `uv run pytest` in `SVC/`; fix findings
- [x] T038 Build the image with `docker build -f ioc-ce-security-detections/Dockerfile ...` from the repository root and run `SVC/scripts/smoke-container.sh`
- [ ] T039 (needs the live stack, like T006) Walk through `specs/008-rogue-detector-session-state/quickstart.md` against the stack and tick each check

---

## Dependencies & Execution Order

- **Setup (1)** then **Foundational (2)**. T006 (real events) gates T017 and T020 (the mapping), but not the other foundational tasks.
- **US1 (3)** needs Foundational. **US2 (4)** needs US1 (it extends `DetectionService`). **US3 (5)** needs the cache (T010) and US2's wiring. **US4 (6)** needs US1 and US2; it can overlap US3 once T026 is done.
- **Polish (7)** needs all stories.
- Within a story, tests (marked failing first) before implementation; T020 before T021; T021 before T022 and T023.

### Parallel opportunities

- Foundational: T007, T009, T011, T013, T015 are different files and can be written together; their implementations T008, T010, T012, T014, T016 are likewise independent of each other.
- US1 tests T017, T018, T019 together. US2 tests T024, T025 together. US3 tests T027, T028 together. US4 tests T030, T031 together.
- Polish: T033, T034, T036, T040 together; T041 after T040.

### Parallel example: Foundational

```text
T007 settings tests    T009 cache tests    T011 store tests    T013 metrics tests    T015 session tests
then, independently:  T008 config.py       T010 cache.py       T012 store.py         T014 metrics.py       T016 sessions.py
```

## Implementation Strategy

- **MVP**: Phases 1 to 3 (US1). It stores `input` and `output` from a real detector run; each run starts from no state, which is correct but repeats model work.
- **Increment 2**: US2 (resume from saved state), which is needed before running long sessions in earnest.
- **Increment 3**: US3 (bounded cache) and US4 (failure isolation), then Polish.
- **Risk to settle first**: T006. If the real events cannot yield a question, participants and per-round messages, stop and agree on what the producer must emit before building the mapping.
