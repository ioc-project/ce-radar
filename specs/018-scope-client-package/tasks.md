---

description: "Task list for feature 018: ioc-scope-client package"
---

# Tasks: Switch RADAR to the ioc-scope-client package

**Input**: Design documents from `/specs/018-scope-client-package/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/scope-api-module.md, quickstart.md, db-migration.md

**Tests**: Requested by the constitution (test-first gates) and the spec (FR-003, FR-004, FR-008). Wire-format and leak tests are written first and must fail (or, where they pass on the old module, they pin behavior) before the module is rewritten.

**Organization**: Grouped by user story. All paths are relative to the repository root. `ioc-radar/` is the service project.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 (SCOPE API through the official client: FR-001 to FR-007), US2 (no leak through the new client: FR-004, FR-008), US3 (lighter dependency set, documentation, measurements: FR-009 to FR-011)

---

## Phase 1: Setup

**Purpose**: Record what "unchanged" means and the "before" numbers.

- [X] T001 Run `make ci` on the branch as it is and confirm it is green; note test count and coverage in `docs/migrations/018-scope-client-package.md` (new file, headings: "Baseline", "Measurements", "Dependency set", "Left behind")
- [X] T002 [P] Record the "before" measurements from `specs/018-scope-client-package/quickstart.md` (image size, cold build time, installed package count) in the "Measurements" table of `docs/migrations/018-scope-client-package.md`
- [X] T003 [P] Capture the current request shapes as fixtures for later comparison: run the existing `ioc-radar/tests/unit/test_scope_api.py` and `ioc-radar/tests/unit/test_store_item_body_compat.py` and save the exact method, path, query keys and JSON bodies of the three calls under "Baseline" in the migration note

**Checkpoint**: baseline green and recorded.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: Swap the dependency so the new types can be imported.

- [X] T004 In `ioc-radar/pyproject.toml` replace `ioc-scope-api==1.2.0` with `ioc-scope-client==0.2.0`, update the `description` line, run `uv lock` in `ioc-radar/`, and check `httpx` resolves under `<0.29` with the dev group; commit the new `ioc-radar/uv.lock`; record the dependency count and any removed package (`ruff`, database drivers) in "Dependency set" of the migration note. If `uv lock` fails to resolve (for example `httpx<0.29` against another pin), stop and report the conflict instead of loosening pins. `mad_attack_env/` has its own lock and is not touched
- [X] T005 In `ioc-radar/pyproject.toml` delete the mypy override for `scope.models.*` and its comment: `scope_client` 0.2.0 ships `py.typed` (confirm it is in `ioc-radar/.venv/lib/python3.13/site-packages/scope_client/`; if it is missing, repoint the override to `scope_client.*` instead); record the result in the migration note. Note: the suite does not import until T009 to T011 are done, so Phase 2 intentionally leaves tests red until US1

**Checkpoint**: environment resolves; the old package is gone from the lock.

---

## Phase 3: User Story 1 - RADAR talks to the SCOPE API through the official client (Priority: P1)

**Goal**: `ioc-scope-client` is the only source of SCOPE API types, `scope_api.py` makes the calls through it, behavior is unchanged.

**Independent Test**: unit, integration and golden-equivalence tests pass with unchanged behavioral assertions.

### Tests for User Story 1 (write first)

- [X] T006 [US1] Rewrite `ioc-radar/tests/unit/test_scope_api.py` against `specs/018-scope-client-package/contracts/scope-api-module.md` using `httpx.MockTransport`: method, path (`/api/v1/realtime/sessions/{id}/events`, `/api/v1/cognition-store/store`), query keys (`start_event_id` omitted when `None`, `limit`, `ce_id`, `namespace`, `key`, `metadata.session_id`), session id percent-encoded, parsing into `scope_client.models.*`, unknown extra field tolerated, 3xx not followed and raised, timeouts and connection errors propagate as `httpx` exceptions. Run it and see it fail (module still on the old package)
- [X] T007 [P] [US1] Update `ioc-radar/tests/unit/test_store_item_body_compat.py` to build bodies with `scope_client.models.StoreItemRequest` and compare the JSON with the baseline from T003: no `type`, no null metadata fields, `trace_id` omitted when empty, `value` sent verbatim including `None` and nested nulls (research R4)
- [X] T008 [P] [US1] Update the store and checker unit tests that construct or read package types (`ioc-radar/tests/unit/test_store_items.py`, `test_store_ce_id.py`, `test_fake_store_identity.py`, `test_checker.py`, `test_collector.py`, `test_sessions.py`, `test_events.py` and any other found by `git grep -l "scope.models\|RealtimeEventPage" ioc-radar/tests`) to the `scope_client` types and `UNSET` handling. Add a test that `RealtimeEventPageEventsItem.to_dict()` returns exactly the original event dict, including nested objects and null values (FR-007)

### Implementation for User Story 1

- [X] T009 [US1] Rewrite `ioc-radar/src/ioc_radar/scope_api.py` per the contract: build the `httpx.AsyncClient` as today (`base_url`, `httpx.Timeout`, `verify`, `follow_redirects=False`, optional `transport`), hand it to `scope_client.Client(base_url=...)` with `set_async_httpx_client`; `get_session_events` and `list_store_items` make the request on the package client's HTTP client, check the status first, then parse with `from_dict` (the generated `asyncio_detailed` functions are not used, research R3); `get_session_events` also checks `session_id` is a string and `has_more` a bool; `create_store_item` posts `item.to_dict()` to `/api/v1/cognition-store/store` and checks the status only; delete `store_item_body` and `_known_fields`; keep `ScopeStatusError`, `is_closed`, `aclose`, and the license header
- [X] T010 [US1] Update `ioc-radar/src/ioc_radar/store.py`: imports from `scope_client.models`, `build_item` uses `UNSET` for an empty `trace_id` (never `None`), `_newest` and `read_item` read `StoreItem` attributes and treat `UNSET` metadata safely
- [X] T011 [US1] Update `ioc-radar/src/ioc_radar/checker.py`: import `RealtimeEventPage` from `scope_client.models`; in `_usable_events` use `item.to_dict()` instead of `dict(item)`
- [X] T012 [US1] Check `ioc-radar/src/ioc_radar/detection/service.py` and the rest of `ioc-radar/src` and `ioc-radar/tools` for any other import of `scope.models` (`git grep -n "scope\.models\|scope_api" ioc-radar`); fix any found
- [X] T013 [US1] Run `cd ioc-radar && uv run pytest` including `tests/integration/test_golden_equivalence.py` (must be byte-equal), `uv run mypy`, `uv run ruff check . && uv run ruff format --check .`; fix until green and the coverage floor holds

**Checkpoint**: US1 complete; RADAR runs on `scope_client`; golden replay byte-equal.

---

## Phase 4: User Story 2 - Nothing sensitive leaks through the new client (Priority: P1)

**Goal**: no response body, parse-error text or event content reaches an exception, log line or metric.

**Independent Test**: error bodies and malformed bodies carrying a marker string never show the marker.

- [X] T014 [US2] Add leak tests to `ioc-radar/tests/unit/test_scope_api.py`: for a 500 with a body, a 422 with a body, a 200 with malformed JSON, a 200 whose JSON lacks required fields, and a 200 with an unparsable field value, each carrying the marker `LEAK-MARKER`, assert the raised `ScopeStatusError` text is exactly `HTTP <status>` (200 for unparsable), `__cause__` is `None`, `__suppress_context__` is True, and `caplog` holds no marker
- [X] T015 [P] [US2] Add a checker-level test in `ioc-radar/tests/unit/` (next to the existing checker tests) that a SCOPE error body with the marker produces health and metric reasons that are status codes or class names only, and a 4xx about one session does not mark SCOPE unreachable
- [X] T016 [US2] Make T014 and T015 pass by adjusting `scope_api.py` (a `from_dict` failure on a 200 raises `ScopeStatusError(200) from None`); confirm `raise_on_unexpected_status` is never set and `UnexpectedStatus` is never imported (`git grep -n UnexpectedStatus ioc-radar`)

**Checkpoint**: US2 complete.

---

## Phase 5: User Story 3 - Lighter dependency set, docs and measurements (Priority: P2)

**Goal**: the gain is visible and recorded; every document names the new package.

**Independent Test**: sweep finds no old package name; the migration note has before and after numbers.

- [X] T017 [US3] Remove the `uv pip uninstall ... ruff` step and its comment (`ioc-radar/Dockerfile` lines 35-37) if `uv.lock` no longer lists `ruff` as a runtime dependency of the package (T004); otherwise leave it and say why in the migration note; rebuild the image
- [X] T018 [P] [US3] Update `CLAUDE.md` (project-constraints lines naming `ioc-scope-api`: dependency list, SCOPE checker, package access, absorbed projects) to `ioc-scope-client` 0.2.0 and describe `scope_api.py` as using the client's detailed calls; keep historical feature numbers
- [X] T019 [P] [US3] Update `ioc-radar/README.md` (line about the types of the public package), `docs/integration/scope-api.md` (package, pin, error handling, never-logged section) and any other hit of `git grep -n "ioc-scope-api"` outside `specs/` and `docs/migrations/`
- [X] T020 [P] [US3] Run `make ci-docs` and `make docs-build` to confirm the documentation site still builds strictly
- [X] T021 (decided: no guard; see the migration note) [US3] Add a guard against the old package name to `scripts/bash/check-no-old-name.sh` only if the script's pattern is the right place for it (it covers the old project name); otherwise rely on the sweep in T024 and say so in the migration note; if changed, update its self-test `scripts/bash/test-check-no-old-name.sh`
- [X] T022 [US3] Record the "after" measurements (image size, cold build time, installed package count, test count and coverage) in `docs/migrations/018-scope-client-package.md` and check that the image is no larger than before (SC-003)

**Checkpoint**: US3 complete.

---

## Phase 6: Polish and cross-cutting

- [ ] T023 Run `make ci` end to end (license headers, old-name, lint, tests, docs, schema and compose drift as available offline); fix findings; confirm `pip-audit` reports no new finding on `ioc-scope-client` and none is silenced
- [X] T024 Final sweep: `git grep -n -E "ioc-scope-api|scope\.models"` outside `specs/` and `docs/migrations/` is empty; `git status` shows no `.env` or credential files
- [ ] T025 Run `ioc-radar/scripts/smoke-container.sh`, then the quickstart steps 5 and 6 against the full stack (`make stack-up`, `make stack-experiment`): events collected, store items `input`, `state`, `output`, `history` written and read, `/health` shows SCOPE reachable; check the sustained 100 events/s and the 1 s response limits if the existing load check is available; record results and "Left behind" in the migration note

---

## Dependencies and execution order

- Phase 1 first. Phase 2 (T004, T005) blocks everything after it.
- US1: tests T006 to T008 before implementation T009 to T012; T013 closes the phase.
- US2 depends on T009 (module rewritten); T014 and T015 first, then T016.
- US3 depends on US1; T017 depends on T004; T022 depends on T017.
- Polish last.

## Parallel opportunities

- T002, T003 together; T007, T008 together; T018, T019, T020 together; T015 beside T014 once T009 is done.

## Implementation strategy

- MVP is Phase 1, Phase 2 and US1: the dependency is swapped and tests are green.
- Then US2 (the leak guard) before merging; US3 measures and documents.
- Commit per phase with conventional commits (`build(deps)`, `refactor`, `test`, `docs`).
