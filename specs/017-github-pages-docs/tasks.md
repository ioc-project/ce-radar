---

description: "Task list for the RADAR documentation site on GitHub Pages"
---

# Tasks: RADAR documentation site on GitHub Pages

**Input**: Design documents from `/specs/017-github-pages-docs/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: The constitution requires test-first gates. The only new executable logic is the configuration-reference check, so its self-test is written first (US3). Pages are gated by `mkdocs build --strict`; everything else by the existing checks.

**Organization**: Grouped by user story. The site builds after every phase: the navigation lists only pages that exist, and each later task that adds a page adds its `nav` entry.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 site shell, US2 content, US3 CI and publishing, US4 repository rules

## Path Conventions

Repository root: `mkdocs.yml`, `overrides/`, `docs/`, `scripts/`, `.github/workflows/`, `Makefile`. Service code (`ioc-radar/src`) is not changed.

---

## Phase 1: Setup

- [X] T001 Pin the documentation dependencies in `docs/requirements.txt`: exact versions of `mkdocs` (a 1.x release that `mkdocs-material` 9.7.7 supports) and `mkdocs-material==9.7.7`; verify by installing into a scratch environment with `uv run --with-requirements docs/requirements.txt mkdocs --version`
- [X] T002 [P] Copy from `ioc-project/scope` `main` (record the commit with `gh api repos/ioc-project/scope/commits/main --jq .sha`): `overrides/partials/header.html`, `overrides/partials/nav.html`, `overrides/partials/source.html`, `docs/assets/extra.css`, `docs/assets/outshift-logo.svg`, byte for byte (use `gh api .../contents/<path> --jq .content | base64 -d`)
- [X] T003 [P] Write `docs/assets/PROVENANCE.md`: the SCOPE commit, the five copied paths and their local paths, the Material version the overrides target (9.7.7), the Google Fonts note from research R7
- [X] T004 [P] Add Makefile targets in `Makefile` (and to `.PHONY`): `docs-serve` (`uv run --with-requirements docs/requirements.txt mkdocs serve`), `docs-build` (the same with `mkdocs build --strict -d` into a temporary directory removed afterwards), each with a `##` help line and a clear error when `uv` is missing, as `stack-experiment` does

---

## Phase 2: Foundational (blocks all stories)

- [X] T005 Create `mkdocs.yml` from SCOPE's, following `contracts/site-config.md`: RADAR identity, same theme and extensions, `pymdownx.snippets` (`base_path: ['.']`, `check_paths: true`), `exclude_docs` for `requirements.txt`, `assets/PROVENANCE.md`, `migrations/`, `plans/`, no `analytics` or `consent`; initial `nav` is only `Overview: index.md`; the first two lines are the repository's license lines (`#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates` and `#  SPDX-License-Identifier: Apache-2.0`, as in `.github/workflows/ci.yml`; `scripts/bash/check-license-headers.sh` fails a `.yml` without them), followed by the provenance comment in SCOPE's style; `site_url`: the repository is private and Pages is not yet enabled (`gh api repos/cisco-eti/radar/pages` returns 404), so use the default pattern `https://cisco-eti.github.io/radar/`, and after a maintainer enables Pages compare it with the `page_url` the `deploy` job prints and correct it (this is the only place the address is written)
- [X] T006 Create a minimal `docs/index.md` (title and one sentence) and run `make docs-build`; it must exit 0. Fix configuration until it does (this proves T001 to T005 together)

**Checkpoint**: an empty RADAR site builds strictly.

---

## Phase 3: User Story 1 - Read the RADAR documentation as a website (Priority: P1) MVP

**Goal**: A published-style site with SCOPE's look, the landing page, and all seven topic tabs.

**Independent Test**: `make docs-serve`; the landing page and every tab open; header shows *Internet of Cognition / RADAR*; search for `detector` returns results; the edit link points at the page's source.

- [X] T007 [P] [US1] Draw `docs/assets/diagrams/radar-architecture.svg` in the style and color code of SCOPE's `scope-architecture.svg` (fetch it for reference): SCOPE (events, sessions, cognition store) and the Cognition Fabric around the RADAR service (endpoints, check loop, session store, detector, store writer); include `<title>` and `<desc>`; no external references
- [X] T008 [US1] (after T007 and T009: it links the topic index pages, and a link to a missing page fails the strict build) Write the landing page `docs/index.md` (FR-005): what RADAR is, the Cognition Fabric context, what it detects, relation to SCOPE (events and sessions in, store outputs back), the diagram with a text alternative in prose below it, a reading guide linking each topic. Source facts: `ioc-radar/README.md`, `CLAUDE.md` project constraints
- [X] T009 [P] [US1] Write the topic index pages, each a short orientation with links to the pages that will follow (links added as pages land): `docs/getting-started/index.md`, `docs/detection/index.md`, `docs/configuration/index.md`, `docs/integration/index.md`, `docs/operations/index.md`, `docs/development/index.md`
- [X] T010 [US1] Extend `nav` in `mkdocs.yml` to the seven tabs with only their index pages (`Overview`, `Getting started`, `Detection`, `Configuration`, `Integration`, `Operations`, `Development`); `make docs-build` passes
- [ ] T011 [US1] Look at the site with `make docs-serve` next to `https://ioc-project.github.io/scope/`: same header banner, palette, fonts, footer and edit link, search works and returns the page for 3 different page titles among its first 5 suggestions (SC-005, SC-006); note any difference and fix it in `mkdocs.yml` or the copied files' use, not by editing the copies _(not done: needs a person to compare with the SCOPE site in a browser; verified only that the built page has the header link, repository link and title)_

**Checkpoint**: US1 is a complete, deployable MVP shell.

---

## Phase 4: User Story 2 - Learn what RADAR does and how to run and use it (Priority: P1)

**Goal**: Content for every topic, accurate to the repository (FR-006 to FR-012).

**Independent Test**: following only the site, start RADAR in the full stack and reach a healthy `/health`; find `IOCCE_OUTPUT_HISTORY_LENGTH` in the reference; explain how a session becomes a verdict.

Each page task: read the named sources, write the page, add its `nav` entry from `contracts/site-config.md`, run `make docs-build`. Verify every command, setting, endpoint, path and file name against the repository before finishing (FR-012).

### Getting started and configuration

- [X] T012 [P] [US2] `docs/getting-started/standalone.md`: prerequisites, build and run the `ioc-radar` image alone, required settings (`IOCCE_DETECTOR_MODEL`, model credentials), confirm with `/health`. Sources: `ioc-radar/README.md`, `ioc-radar/Dockerfile`, `ioc-radar/docker-compose.yml`, `ioc-radar/.env.example`, `ioc-radar/scripts/smoke-container.sh`
- [X] T013 [P] [US2] `docs/getting-started/full-stack.md`: Docker Compose and Make prerequisites, `make stack-setup`, `make stack-up`, `make stack-down`/`stack-clean`, where credentials go (`.env`, never committed), first health check, Docker Desktop on macOS note. Sources: `Makefile`, `scripts/bash/stack.sh`, `.env.example`, `deploy/`
- [X] T014 [US2] Fill `docs/getting-started/index.md` with the choice between the two paths and a prerequisites table
- [X] T015 [US2] `docs/configuration/index.md` per `contracts/config-reference.md`: one table per group (Service, SCOPE and sessions, CFN, Detector, Store) with every `IOCCE_` field of `Settings` in `ioc-radar/src/ioc_radar/config.py` (name, meaning, default or `required`, notes), a `Model credentials` prose section for `OPENAI_BASE_URL` and `OPENAI_API_KEY`, and a `Retired settings` table (detector threshold, decision-score, detect-from-round)

### Detection

- [X] T016 [P] [US2] `docs/detection/sessions.md`: `topology.session.started`/`completed` events, the in-memory session store, the check loop (`start_event_id`, paging while `has_more`, bounds and their settings), when a detector run is due. Sources: `ioc-radar/README.md`, `ioc-radar/src/ioc_radar/{sessions,checker,callback}.py`, `specs/005-session-event-tracking/spec.md`
- [X] T017 [P] [US2] `docs/detection/verdicts.md`: verdict levels and the lead/hold-round rules, claims, forecast samples, state restart on protocol or configuration change, what is never logged. Sources: `CLAUDE.md` detection constraints, `ioc-radar/docs/belief-rogue-detector/README.md`
- [X] T018 [P] [US2] `docs/detection/store.md`: namespaces `ioc.ce.radar.{input,state,output,history}`, key = session id, replace-on-repeat, history length, state cache and read-back, inspecting with `make stack-store-query` and `stack-store-list`. Sources: `CLAUDE.md`, `ioc-radar/src/ioc_radar/store.py`, `Makefile`
- [X] T019 [US2] Include the detector documents (research R4): rewrite in `ioc-radar/docs/belief-rogue-detector/{README,ARCHITECTURE,PIPELINE}.md` the links to `../../src/...` schema files and `index.html` as absolute repository URLs (`https://github.com/cisco-eti/radar/blob/main/...`), rewrite the `../README.md` link in `ARCHITECTURE.md` to `README.md`, keep the links between the three files as plain file names; then add `docs/detection/detector/README.md` (MkDocs treats it as the folder's index; the file name must match so `README.md` links resolve on the site), `docs/detection/detector/ARCHITECTURE.md`, `docs/detection/detector/PIPELINE.md`, each containing only a `--8<--` include of the canonical file; add the nav entries (`detection/detector/README.md` first); run `make docs-build` and confirm no unresolved link; run `uv run --project ioc-radar pytest ioc-radar/tests/belief_rogue_detector -q -k input_spec` to confirm the README is still readable by its test
- [X] T020 [US2] Fill `docs/detection/index.md`: the path from event to verdict in order, linking T016 to T019 pages

### Integration and operations

- [X] T021 [P] [US2] `docs/integration/http.md`: `/health`, `/metrics`, `POST /callback` (1 MiB cap), `POST /notification`, response behaviour and limits, plain HTTP only, nothing triggers a SCOPE check. Sources: `ioc-radar/src/ioc_radar/{routes,callback,notification}.py`
- [X] T022 [P] [US2] `docs/integration/grpc.md`: `ioc.ce.v1.CognitionEngine` on `IOCCE_GRPC_PORT` (default 50051), `details.schema` `ioc-radar.v1`, source `ioc-radar/proto/`, `grpc_server.py`
- [X] T023 [P] [US2] `docs/integration/cfn.md`: CE type `DETECTIVE`, registration once before start with bounded background retry, the CFN-issued `ce_id` versus `IOCCE_DEFAULT_CE_ID`, store output under that id. Source: `registration.py`
- [X] T024 [P] [US2] `docs/integration/scope-api.md`: which SCOPE API calls RADAR makes, deadlines, redirects not followed, failure reasons, `ioc-scope-api` pinned from the public index, no credentials in config or image; and a "what is never logged or echoed" section (event input/output, evaluation and notification content, message, question and explanation text). Sources: `scope_api.py`, `CLAUDE.md`
- [X] T025 [US2] Fill `docs/integration/index.md`: a table of every interface (name, direction, page)
- [X] T026 [P] [US2] `docs/operations/health-and-metrics.md`: what `/health` reports, the metrics exposed (read `metrics.py`), response-time and throughput targets, `ioc-radar/scripts/smoke-container.sh`
- [X] T027 [P] [US2] `docs/operations/stack.md`: every `make stack-*` target with its variables (from the `##` help lines in `Makefile`), `make test-stack`, the vendored platform files and the drift checks that guard them
- [X] T028 [P] [US2] `docs/operations/experiments.md`: `make stack-experiment`, `EXPERIMENT_APP` values, `mad_attack_env/` as a standalone project, `make stack-mas-onboard`; sources `mad_attack_env/README.md`, `deploy/mad_attack_env/`
- [X] T029 [US2] Fill `docs/operations/index.md` with a task-oriented index to T026 to T028

### Development

- [X] T030 [P] [US2] `docs/development/layout-and-tests.md`: repository layout, the service package, absorbed projects (014), running the service tests (`uv sync --frozen`, ruff, mypy, pytest with the coverage floor from `.github/workflows/ci.yml`), the golden equivalence test
- [X] T031 [P] [US2] `docs/development/ci.md`: each workflow that exists now (`ci.yml`, `lint.yml`, `schema-drift.yml`, `stale.yml`; `docs.yml` is added in T041a) and what fails it; the drift checks (schema, compose), license-header and old-name checks with their self-tests; `make ci`
- [X] T032 [P] [US2] `docs/development/writing-docs.md`: from `quickstart.md`: preview, build, adding a page and its `nav` entry, the configuration-reference check, the one-time Pages setting, where the SCOPE-derived assets come from and how to re-sync them
- [X] T033 [US2] Fill `docs/development/index.md`
- [X] T034 [US2] Accuracy pass (FR-012, SC-002): grep the pages for every backticked `make` target, `IOCCE_` name, path and endpoint and confirm each exists (`make help`, `grep -rn`, `ls`); fix pages, not the repository; and grep the pages for credentials, tokens, `@cisco.com` addresses and the previous name

**Checkpoint**: a reader can complete the independent test using only the site.

---

## Phase 5: User Story 3 - Documentation changes are checked and published automatically (Priority: P2)

**Goal**: A strict check on pull requests, publish on merge, and the configuration drift check in `make ci` (FR-013 to FR-017).

**Independent Test**: a deliberately broken link fails the PR check; removing one setting row fails `make ci-docs`; a merge to `main` deploys.

### Tests first

- [X] T035 [US3] Write `scripts/bash/test-check-config-reference.sh` (license header; bash 3.2 compatible; modeled on `scripts/bash/test-check-license-headers.sh`): builds three fixture pages in a temp dir (complete, one setting removed, one invented setting) from the real page, runs `scripts/bash/check-config-reference.sh <page>`, asserts exit 0, 1 naming the missing setting, 1 naming the unknown one, and a missing page gives exit 2; run it now and confirm it fails because the check does not exist

### Implementation

- [X] T036 [US3] Write `scripts/docs/check-config-reference.py` per `contracts/config-reference.md` (license header; optional page path argument, default `docs/configuration/index.md`; builds the expected set from `ioc_radar.config.ENV_PREFIX` and `Settings.model_fields`; parses first-column backticked `IOCCE_*` cells of tables outside the `Retired settings` heading; never reads the environment or `.env`; never prints values)
- [X] T037 [US3] Write `scripts/bash/check-config-reference.sh` (license header; `uv run --project ioc-radar python scripts/docs/check-config-reference.py "$@"`; clear message if `uv` is missing); run T035's self-test until it passes and run the check against the real page
- [X] T038 [US3] Add `ci-docs` to `Makefile` (self-test with output discarded, then the check, as `ci-license` does), add it to the `ci` target's list and to `.PHONY`, with a help note that a synced `ioc-radar` environment (`uv sync` in `ioc-radar/`) is needed offline; run `make ci-docs`
- [X] T039 [US3] Write `.github/workflows/docs.yml` per `contracts/workflows.md`: license header, triggers and paths, `check`, `build`, `deploy` jobs, permissions, concurrency; pin every action by full commit SHA (start from SCOPE's SHAs for `checkout`, `setup-python`, `upload-pages-artifact`, `deploy-pages`, add `astral-sh/setup-uv` pinned to the SHA of the tag `ci.yml` uses; verify each SHA resolves with `gh api repos/<owner>/<repo>/git/commits/<sha>`); Python 3.13
- [X] T040 [US3] Prove the gates locally: add a bad link to a scratch copy of a page, confirm `make docs-build` fails naming it, revert; delete one `IOCCE_` row in a scratch copy of the reference, confirm `scripts/bash/check-config-reference.sh <copy>` fails naming it
- [ ] T041 [US3] List the one-time Pages setting (Settings, Pages, Source: GitHub Actions; the page is documented in T032) in the pull request description when the branch is opened _(at pull-request time)_
- [X] T041a [US3] Add the `docs.yml` workflow to `docs/development/ci.md` (triggers, the `check`, `build` and `deploy` jobs, what fails it) now that T039 has written it
- [X] T041b [US3] Update `docs/plans/TESTING.md` (add the documentation build and the configuration-reference check as quality gates, in its gate list style) and add a line about the documentation site to `docs/plans/ARCHITECTURE.md`, per constitution principle IV

**Checkpoint**: US3 complete; the first merge to `main` deploys once a maintainer enables Pages.

---

## Phase 6: User Story 4 - Existing project rules still hold (Priority: P2)

**Goal**: The new files pass the repository's own checks, and the maintained documents point to the site (FR-017, FR-018, FR-019).

**Independent Test**: `make ci` passes; no tracked file in the site uses the previous name; no analytics identifier in the built site.

- [X] T042 [US4] Run `make ci-md ci-yaml ci-license` and `scripts/bash/check-no-old-name.sh`; fix every finding in the new files. Where an MkDocs construct (`!!!`, `===`, `--8<--`, attribute lists) violates a markdown rule, relax only that rule for `docs/**` in `.github/linters/.markdownlint.yml` with a comment, per research R8
- [X] T043 [P] [US4] Run `uv run --with-requirements docs/requirements.txt mkdocs build --strict -d "$(mktemp -d)"` and grep the output for `G-SRSXDZ0G92`, `consent` and `ioc-project/scope"` as `repo_url`; there must be no hit (contract site-config property 2)
- [ ] T044 [P] [US4] Update `.github/workflows/lint.yml` `FILTER_REGEX_EXCLUDE` (and the matching Makefile and linter config) only for copied files that fail linting (`docs/assets/extra.css`, `overrides/**`, the SVG), with the comment style already used there; skip this task if nothing fails _(not needed: `make ci` passes with no new exclusions; the super-linter workflow was not run locally)_
- [X] T045 [P] [US4] Point to the site and the preview command: add a "Documentation" section to `README.md` and a note to `CONTRIBUTING.md` (`make docs-serve`, `make docs-build`, `make ci-docs`); add one line to the "Project Constraints" list in `CLAUDE.md` above the `<!-- SPECKIT:BEGIN -->` marker for feature 017 (site in `docs/` and `mkdocs.yml`, pinned `docs/requirements.txt`, `ci-docs`, `docs.yml`, detector docs included by snippets, no analytics)
- [X] T046 [US4] Run `make ci` end to end and `make docs-build`; both pass (the network-dependent `ci-schema` and `ci-compose` may fail offline; report that separately)

---

## Phase 7: Polish

- [ ] T047 [P] Check every page with `make docs-serve` at a narrow window for horizontal scroll, and check that the diagram has its text alternative and `<title>` (edge case on images) _(not done: needs a browser at narrow width)_
- [X] T048 Walk `quickstart.md` top to bottom and fix any step that does not work as written
- [ ] T049 Tick the matching items in `specs/017-github-pages-docs/checklists/requirements.md` notes if any assumption changed (for example: fonts, analytics, link rewrites), and list SC-001 and SC-006 as verified-after-merge in the pull request description since they need the live site _(at pull-request time)_

---

## Dependencies and order

- Phase 1 to Phase 2 first; T001 before T006; T002 before T005's first build.
- US1 (Phase 3) needs Phase 2. US2 needs US1's index pages (T009) and `nav`. US3's T036 to T038 need T015 (the real reference page) for T035's fixtures; its T039 needs T001 only. US4 needs all earlier phases to have produced files to check.
- Within US3: T035 (failing test) before T036 and T037.
- T019 changes files outside `docs/` (the detector documents): run its test command before moving on.

## Parallel examples

- Phase 1: T002, T003, T004 together after T001.
- US1: T007 and T009 together; T008 after both.
- US2: T012, T013, T016, T017, T018, T021 to T024, T026 to T028, T030 to T032 are different files and can run together; the topic index pages (T014, T020, T025, T029, T033) after their children.
- US4: T043, T044, T045 together after T042.

## Implementation strategy

1. **MVP**: Phases 1 to 3 give a deployable shell with landing page and seven tabs; stop and compare with SCOPE (T011).
2. Add US2 content topic by topic (any order, each page leaves the build green).
3. Add US3 so the content is checked and published; enable Pages once.
4. US4 and Polish close out; open the pull request only after `make ci` and `make docs-build` pass.

## Summary

- Tasks: 51. Setup 4, Foundational 2, US1 5, US2 23, US3 9, US4 5, Polish 3.
- Independent tests: see each story's section.
- Suggested MVP: Phases 1 to 3 (T001 to T011).
