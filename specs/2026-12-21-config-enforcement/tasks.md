---

description: "Task list for Blocking Rule in RADAR's Configuration Items"
---

# Tasks: Blocking Rule in RADAR's Configuration Items

**Input**: Design documents from `/specs/2026-12-21-config-enforcement/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/store-config-items.md, quickstart.md

**Tests**: Included. The constitution requires test-first quality gates (Principle III): write each test, see it
fail, then implement. The UI has no automated tests: it is checked by `npm run build` and by hand (quickstart).

**Organization**: Grouped by user story. Paths are relative to the repository root; run the service tests with
`cd ioc-radar && uv run pytest ...`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1, US2, US3 from spec.md

---

## Phase 1: Setup

None (no new dependency, setting or item kind).

---

## Phase 2: Foundational (blocks all stories)

- [X] T001 Write failing unit tests in `ioc-radar/tests/unit/test_store_config_models.py` for
  `parse_enforcement(value)`: no `enforcement` key → `absent`; `{"block_verdicts": []}`, `["malicious"]`,
  `["suspicious", "malicious"]` → `valid` with the rule; not an object, missing `block_verdicts`, an extra field,
  a non-list, an unknown or non-string verdict, a duplicate → `invalid`
- [X] T002 Add `ENFORCEMENT_FIELD = "enforcement"`, `DEFAULT_ENFORCEMENT = {"block_verdicts": ["malicious"]}` and
  `parse_enforcement` in `ioc-radar/src/ioc_radar/store_config.py` (T001 passes)

**Checkpoint**: a stored rule can be classified; nothing writes it yet.

---

## Phase 3: User Story 1 - A fresh deployment starts with a general blocking rule (Priority: P1) 🎯 MVP

**Goal**: `default` holds `{"block_verdicts": ["malicious"]}` when RADAR writes or completes it; a stored rule is never
changed.

**Independent Test**: empty store → start → `default` has the rule; operator rule → restart → unchanged.

- [X] T003 [US1] Update and extend `ioc-radar/tests/unit/test_store_config_merge.py` (failing first): an absent
  `default` is written with the nine tunables and `DEFAULT_ENFORCEMENT`; a complete `default` without the rule is
  completed with it, keeping every other key; a `default` missing tunables and the rule gets both; a valid stored
  rule (`[]` included) leaves a complete item untouched; an unusable rule puts `enforcement` in `invalid`, the item
  is not rewritten (also when tunables are missing) and `effective`/`applied` are unchanged
- [X] T004 [US1] Make `plan_default` in `ioc-radar/src/ioc_radar/store_config.py` handle `enforcement` as in
  data-model.md (T003 passes)
- [X] T005 [P] [US1] Check `ioc-radar/tests/unit/test_store_config_log.py` and
  `ioc-radar/tests/integration/test_store_config_startup.py`: the warning for an unusable rule names `enforcement`
  only, never the value; startup publishes and completes `default` with the rule; adjust any assertion on the exact
  written keys

**Checkpoint**: US1 is done and testable alone.

---

## Phase 4: User Story 2 - A new application gets its own copy of the general rule (Priority: P1)

**Goal**: an application item created by RADAR holds a copy of `default`'s usable rule, else `["malicious"]`.

**Independent Test**: general rule A → new app 1 holds A; general rule B → new app 2 holds B, app 1 unchanged.

- [X] T006 [US2] Update and extend `ioc-radar/tests/unit/test_store_config_registrar.py` (failing first): the new
  item holds the seven tunables and the stored rule (`[]` copied as `[]`); an edit of `default`'s rule reaches only
  the next new application; an absent or unusable rule, or an unreadable `default`, gives `DEFAULT_ENFORCEMENT`; an
  existing item, with or without a rule, is not rewritten
- [X] T007 [US2] Make `ApplicationConfigRegistrar._values` in `ioc-radar/src/ioc_radar/store_config.py` add the copied
  rule (T006 passes)
- [X] T008 [P] [US2] Check `ioc-radar/tests/integration/test_store_config_application.py` and
  `ioc-radar/tests/integration/test_app_settings_per_session.py`: adjust assertions on the exact keys of an
  application item; the per-session settings of #87 are unchanged (FR-008)

**Checkpoint**: US1 and US2 work together.

---

## Phase 5: User Story 3 - The page and RADAR write the same shape (Priority: P2)

**Goal**: one contract for both writers; the page never removes the key.

**Independent Test**: items written by RADAR validate against the shared schema; saving on the page the general
rule for an app keeps an explicit rule in its item.

- [X] T009 [US3] Write failing `ioc-radar/tests/unit/test_store_config_contract.py`: load
  `frontend/spec/radar-config.schema.yaml` (repo-relative); the `default` written by `plan_default` (absent and
  completed cases) and the application item written by the registrar are valid against `$defs/default` and
  `$defs/application`; both contain `enforcement`
- [X] T010 [US3] Update `frontend/spec/radar-config.schema.yaml`: say who writes `enforcement` (RADAR when absent in
  `default`, a copy at application creation; the page afterwards) and that an application item without it is one
  written before this feature (T009 passes)
- [X] T011 [P] [US3] In `frontend/src/blocking/rules.ts`, make `withAppRule` always store the picked rule (also
  `"none"` and the general value); update the type comment
- [X] T012 [P] [US3] In `frontend/src/blocking/store.ts` (`writeRules`) and `frontend/src/blocking/rules.ts`
  (`applyChanges`), skip a key whose draft rule is `undefined` instead of removing `enforcement`; update the file
  comments; `cd frontend && npm run build` passes

**Checkpoint**: all stories done.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T013 [P] Add the subsection "Blocking rule (`enforcement`)" to `docs/configuration/index.md` (outside the two
  tunable tables, which `make ci-docs` checks against the models); run `make ci-docs` and `make docs-build`
- [X] T014 [P] Update `CLAUDE.md` (store config constraints and the frontend "Blocking rules" line) and
  `frontend/README.md` (RADAR writes the first rules; the page writes explicit app rules)
- [X] T015 Run `cd ioc-radar && uv run pytest` (coverage gate), `uv run ruff check`, `uv run ruff format --check`,
  `uv run mypy src`; license headers; markdown and YAML lint with `.github/linters/` configs
- [X] T016 Quickstart against a local stack (quickstart.md)

---

## Dependencies & Execution Order

- Phase 2 (T001–T002) blocks US1 and US2.
- US1 (T003–T005) and US2 (T006–T008) touch the same module: do them in order.
- US3: T009–T010 need US1 and US2; T011 and T012 (UI) are independent of the service and can run in parallel.
- Polish after all stories.

### Parallel Opportunities

- T005 with T006 once T004 is done (different test files); T011 with T012 after reading each other's change; T013
  with T014.

## Implementation Strategy

MVP is US1 (a fresh stack shows a general rule). Then US2 (apps created by RADAR have the key), then US3 (contract
and UI never remove the key), then polish and one PR with spec, plan, tasks and code.
