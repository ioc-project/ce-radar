# Tasks: Detector Output History

**Input**: `/specs/011-detector-output-history/` (plan.md, spec.md, research.md, data-model.md, contracts/cognition-store-items.md, contracts/settings.md, quickstart.md, db-migration.md)
**Tests**: included. The fake stores already replace on a repeated `(namespace, key)` (feature 010); the history scenarios run against them (FR-011, SC-008).
**Format**: `- [ ] T### [P?] [US?] Description with file path`. Paths are relative to `ioc-ce-security-detections/` unless they start with `scripts/`, `specs/`, `Makefile`, `README.md` or `CLAUDE.md` (repo root).
**Identity**: namespace `ioc.ce.security-detections.history`, key = the session id, value = JSON array of `DetectionResult`, oldest first (spec, clarified 2026-11-23).
**Run order** (research R4): `input` → detector → `state` → `history` → `output`.

## Phase 1: Setup

- [x] T001 Confirm the baseline on branch `feat/011-detector-output-history`: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src` all pass before any change

## Phase 2: Foundational (blocks all stories)

- [x] T002 [P] In `src/ioc_ce_security_detections/config.py` add `output_history_length: int = Field(default=10, ge=0)` (env `IOCCE_OUTPUT_HISTORY_LENGTH`) with a comment: superseded results kept per session in the `history` item, 0 turns the history off; an invalid value must fail at start naming the setting like the other settings
- [x] T003 [P] In `src/ioc_ce_security_detections/metrics.py` add `"history"` to `STORE_KEYS` and `"history_read"` and `"store_history"` to `DETECTION_STAGES` (the stage label is a whitelist: unknown stages are silently dropped, and the series are pre-created from it); update the comments and help text that list the kinds and stages; extend `tests/unit/test_metrics_detection.py` to assert the two new stages are exposed at 0 and increment
- [x] T004 In `src/ioc_ce_security_detections/store.py` add `HISTORY_KEY = "history"` and append it to `ITEM_KINDS` (so `item_namespace("history")` returns `ioc.ce.security-detections.history` and `build_item` accepts it); update the module docstring
- [x] T005 In `src/ioc_ce_security_detections/store.py` generalise the state read: add `ItemRead(value, found, reason)` and `async read_item(client, settings, ce_id, session_id, kind)` (the current `read_state_item` body with `namespace=item_namespace(kind)`; `found` is False for an empty result; same newest-timestamp rule and content-free reasons); keep `read_state_item` and `StateRead` working for the state read by delegating, so existing callers and tests do not change
- [x] T006 [P] In `src/ioc_ce_security_detections/store.py` add the pure function `append_history(history: Any, superseded: Any, limit: int) -> list[Any]`: a non-list `history` counts as empty, appends `superseded`, keeps the newest `limit` entries (`limit >= 1`), never mutates its input (data-model, FR-003, FR-007)
- [x] T007 [P] Extend the test doubles: in `tests/detection_fakes.py` (`FakeStore`) make `fail_read` selectable per item kind (a dict like `fail_write`, keeping the current single value working for the state read) and record `read:<kind>` in `FakeStore.order`; in `tests/fake_oxp.py` apply the same to its cognition-store branch
- [x] T008 [P] Add unit tests in `tests/unit/test_store_items.py` for T004–T006: `item_namespace("history")`, `build_item(..., "history", [..])` (array value, key = session id, `metadata.session_id`, `ce_id`), `read_item` for each kind (found, not found, 500, timeout, connection error, newest of two items), and `append_history` (empty, non-list, below, at and above the limit, input not mutated)
- [x] T009 [P] Add settings tests in `tests/unit/test_config.py`: default 10, `0` accepted, `3` accepted, `-1` and `abc` and `1.5` fail naming `IOCCE_OUTPUT_HISTORY_LENGTH`

**Checkpoint**: the kind, the setting, the generic read and the append function exist and are tested; the service does not use them yet.

## Phase 3: User Story 1 - A session's earlier results are kept (P1) 🎯 MVP

**Goal**: each re-detection appends the superseded `output` to the session's `history` before the new `output` replaces it.
**Independent Test**: one session detected in three rounds leaves `output` = round 3 and `history` = `[round 1, round 2]`.

- [x] T010 [P] [US1] Add `tests/unit/test_output_history.py` against `FakeStore` and `FakeDetector`: (a) first detection writes `output` and no `history` item (spec US1.1, FR-004); (b) second detection writes `history` = `[r1]` and `output` = r2 (US1.2); (c) third gives `[r1, r2]` and `output` = r3, in round order (US1.3, SC-001); (d) two sessions interleaved never change each other's `history` or `output` (US1.4, SC-003); (e) every history item has namespace `ioc.ce.security-detections.history`, key = session id, `metadata.session_id`, trace id when known and the CFN `ce_id` (US1.5); (f) write order per run is `input`, `state`, `history`, `output` (FR-001, FR-008); (g) with an empty state cache (restart) the history is still extended, because it is read from the store (FR-005); (h) `input`, `state` and `output` items are identical in key, namespace and content to a run before this feature (FR-008)
- [x] T011 [US1] In `src/ioc_ce_security_detections/detection/service.py` add `async _update_history(client, ce_id, session_id, trace_id) -> bool` and call it between the `state` write and the `output` write, NOT folding its result into `failed` (a history problem only counts and logs; it never changes the run outcome): when `settings.output_history_length > 0`, read `output` then `history` with `read_item`, return True with no write when `output` is not found, otherwise write `append_history(history.value if found else None, output.value, length)` through `self._write(..., HISTORY_KEY, ...)`; log only the session id and outcome at debug level (no values), update the `run` docstring and the `_write` comment to list the four kinds (FR-001, FR-002, FR-004, FR-005, FR-009); a read with a failure reason must already skip the history step without writing (never write a partial array); counting and reporting that failure is T016
- [x] T012 [US1] Update existing tests that assert the exact set or count of store writes or requests per run so they still hold for the default length (`tests/unit/test_detection_service.py`, `tests/unit/test_collector.py`, `tests/integration/test_checker_detection.py`, `tests/integration/test_state_resume.py`, `tests/integration/test_detection_isolation.py`, `tests/integration/test_real_detector.py`): count writes by kind and keep every behavioural assertion; `tests/integration/test_detection_no_content_logged.py` must pass unchanged

**Checkpoint**: US1 passes alone with the default length; a failed read already skips the history step safely, and US3 adds the counting and the failure tests.

## Phase 4: User Story 2 - The history stays bounded (P1)

**Goal**: the history never holds more than the configured number of entries, and 0 disables it.
**Independent Test**: length 3, six rounds: `history` is the 3 newest superseded results, oldest first.

- [x] T013 [P] [US2] Add tests to `tests/unit/test_output_history.py`: (a) length 3 over six rounds keeps `[r3, r4, r5]` with `output` r6 and never more than 3 entries (US2.1, SC-002); (b) default length 10 applies when unset (US2.2); (c) a stored history longer than a lowered limit is cut to the limit in that write (US2.3); (d) length 0: neither history nor the stored output is read and no history is written, the request set of a run equals the pre-feature set (US2.4, SC-004); (e) length 1 keeps only the last superseded result; (f) an identical re-run still appends (history records replaced writes); (g) an item with no history, written before this feature, gets `[output]` on its next re-detection; (h) session ids such as `a:b`, `a/b` and a 300-character id are used unchanged as the history key
- [x] T014 [US2] Wire the setting into the deployment files (the service already reads it from its `_settings`, T011): in `docker-compose.yml` add `IOCCE_OUTPUT_HISTORY_LENGTH: ${IOCCE_OUTPUT_HISTORY_LENGTH:-10}` next to `IOCCE_STATE_CACHE_MAX_MIB`, add `IOCCE_OUTPUT_HISTORY_LENGTH=10` with a comment to `.env.example`, and add the row to the settings table of `README.md` (in `ioc-ce-security-detections/`) and to `specs/008-rogue-detector-session-state/contracts/settings.md` with a pointer to feature 011
- [x] T015 [P] [US2] Add an integration test in `tests/integration/test_startup_validation.py`: the app fails fast at start naming `IOCCE_OUTPUT_HISTORY_LENGTH` for `-1` (US2.5)

**Checkpoint**: US1 and US2 together deliver the feature (the shippable MVP).

## Phase 5: User Story 3 - A failing history never costs the result (P2)

**Goal**: a history problem never blocks `output` or `state` and never shortens a stored history.
**Independent Test**: fail the `output` read, the `history` read, then the `history` write: `output` and `state` are still written each time and the stored history is unchanged.

- [x] T016 [US3] In `src/ioc_ce_security_detections/detection/service.py` finish `_update_history` failure handling: a read reason other than "not found" for `output` or `history` skips the history step (no write), counts the failure (`self._metrics.record_store(False, key=HISTORY_KEY)` and `self._metrics.record_detection_failure("history_read")`), logs a content-free warning with the session id and reason, and leaves the run outcome unchanged while `output` is still written; a `history` write failure is already counted and logged by `_write` as `store_history` and its result is ignored (FR-006); log a content-free notice when a stored history was not an array (FR-007)
- [x] T017 [P] [US3] Add tests to `tests/unit/test_output_history.py` and `tests/unit/test_detection_failures.py`: (a) `output` read fails (500, timeout, connection error): `history` item unchanged, new `output` and `state` written, failure counted under `history_read` and `key="history"` (US3.1, SC-005); (b) `history` read fails: same, and a previously stored 3-entry history is never replaced by a 1-entry one; (c) `history` write fails (`fail_write["history"]`): `output` is still written, `store_history` failure counted, the run is still reported `ok` and the session is marked detected, so the detector is not run again (US3.2); (d) a stored `history` that is a JSON object or string is treated as empty and replaced by a valid one-entry array (US3.3, FR-007); (e) when the `output` write fails after history succeeded, the run is failed and re-run, the retry appends the same superseded result again, and that duplicate is the only one; (f) detector failure, mapping failure, no CE id and state-read failure read and write no history (spec edge cases)
- [x] T018 [P] [US3] Extend `tests/integration/test_detection_no_content_logged.py` to run with history enabled over several rounds and assert that no result text appears in logs or metrics, that metric `key` labels are exactly `input`, `state`, `output`, `history`, and that no session id is a label (FR-009, SC-007)

**Checkpoint**: all three stories work.

## Phase 6: Operator helper, docs and polish

- [x] T019 [P] Update `scripts/bash/test-stack.sh` `test_60_store_query`: `STORE_ITEM=history` selects namespace `ioc.ce.security-detections.history` with `key=<session id>`; the invalid-`STORE_ITEM` message now names `input`, `state`, `output` and `history`; the empty-result message for `history` names the session and the kind (FR-010, SC-006)
- [x] T020 In `scripts/bash/stack.sh` `cmd_store_query` accept `history` in the `case "$item"` list and in its `die` message, and update the header comment; in `Makefile` change the `stack-store-query` help text to `STORE_ITEM=output[default]|input|state|history`
- [x] T021 [P] Update `specs/008-rogue-detector-session-state/contracts/cognition-store-items.md` and `specs/010-per-session-store-keys/contracts/cognition-store-items.md` with the `history` row and a one-line pointer to `specs/011-detector-output-history/contracts/cognition-store-items.md`; make the helper line say `STORE_ITEM=input|state|output|history` (FR-010)
- [x] T022 [P] Update `ioc-ce-security-detections/README.md`: the "Cognition store items" paragraph (fourth kind, meaning of `history` versus `output`, ordering, bound, failure behaviour, growth bounded by the length) and the metrics description (the `key` label now has four values; note that the metric label `key` and the debug log field `key=` hold the item kind, while the store key is the session id)
- [x] T023 [P] Update `CLAUDE.md` outside the SPECKIT block: in the Detection line, "namespace `ioc.ce.security-detections.{input,state,output,history}`" and a clause "feature 011: `history` holds the superseded outputs, newest last, bounded by `IOCCE_OUTPUT_HISTORY_LENGTH` (default 10, 0 off)"
- [x] T024 Run the full checks: `uv run pytest -q`, `uv run ruff check .`, `uv run mypy src` in `ioc-ce-security-detections`; `shellcheck scripts/bash/stack.sh`; `scripts/bash/test-stack.sh`; fix findings
- [x] T025 Confirm the tests guard the behaviour by mutation: temporarily append the new result instead of the superseded one, then drop the truncation, and confirm `tests/unit/test_output_history.py` fails each time; revert
- [ ] T026 Walk through `specs/011-detector-output-history/quickstart.md` on the stack if available (steps 3–5); otherwise record that only steps 1–2 were run

## Dependencies and order

- Phase 1 → Phase 2 → Phase 3 (US1) → Phase 4 (US2) → Phase 5 (US3) → Phase 6.
- Phase 2: T002, T003, T006, T007 are independent; T004 then T005 (same file); T008 needs T004–T006; T009 needs T002.
- US1: T010 (tests) before T011; T012 after T011.
- US2: T013 and T015 can be written alongside T014; they need T011 and T002.
- US3: T016 follows T011 (same function); T017 and T018 after T016.
- Phase 6: T019 before T020 (test first); T021–T023 are independent; T024–T026 last.

## Parallel examples

- Phase 2: T002 ‖ T003 ‖ T006 ‖ T007 (four files), then T004 → T005, then T008 ‖ T009.
- Phase 6: T019 ‖ T021 ‖ T022 ‖ T023.

## Implementation strategy

- **MVP**: Phases 1–4 (US1 and US2): history is kept, bounded and can be turned off. Ship-ready if US3's failure handling is accepted as minimal; recommended to land US3 with it because a failing history read must not clobber a stored history (T016).
- **Increment**: US3 hardens failure paths; Phase 6 gives the operator helper and docs.

## Implementation notes

- T007: `tests/fake_oxp.py` got a `reads_of(kind)` helper (store reads by namespace) instead of a per-kind read failure, because nothing there needs to fail reads; `FakeStore.fail_read` accepts a dict keyed by item kind.
- T012: besides the write counts, the state-read counters (`store_reads`) in `test_state_cache_limit.py` and `test_state_resume.py` now count state reads only (`reads_of("state")`).
- T018: the no-content check for the history runs in `tests/unit/test_output_history.py` (`test_no_result_text_reaches_logs_or_metrics`), with a detector whose result carries a marker; `test_detection_no_content_logged.py` passes unchanged.
- T024: 718 tests pass, `ruff check`, `mypy src` and `scripts/bash/test-stack.sh` (220 checks) pass. `ruff format --check` reports 5 files that were already unformatted before this feature; `shellcheck` reports one info-level SC2016 on an existing line of `test-stack.sh`.
- T025: dropping the truncation fails 4 tests; appending a different value than the superseded `output` fails 18.
- T026: not run (needs the full stack); quickstart steps 1-2 were covered by the test suites.
