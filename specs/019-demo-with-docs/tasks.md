---

description: "Task list for feature 019: interactive demo published with the docs"
---

# Tasks: Interactive demo published with the docs

**Input**: Design documents from `/specs/019-demo-with-docs/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/site-layout.md, quickstart.md

**Tests**: The constitution requires test-first gates, so the merge script's Bash self-test (T005) is written before the script (T006). The remaining checks are the strict docs build, the demo type-check and the manual browser check in quickstart.md.

**Organization**: grouped by user story. US1 (demo at `/demo`) is the MVP; US2 (docs references) can start in parallel with it; US3 (CI and deploy) and US4 (local preview) wrap the script from US1.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1 to US4, from spec.md

## Phase 1: Setup

- [X] T001 Check `.gitignore` for `site/`, `interactive-demo/frontend/dist/` and `interactive-demo/frontend/node_modules/`; add the missing entries in `.gitignore`
- [X] T002 Resolve the commit SHA and release tag of `actions/setup-node` (latest v4 release; the workflow sets `node-version: 22`) with `gh api repos/actions/setup-node/git/ref/tags/<tag>` and note it in `specs/019-demo-with-docs/research.md` (R7)
- [X] T003 Verify the demo builds as it stands: `cd interactive-demo/frontend && npm ci && npm run build` succeeds on Node 22 (baseline for FR-013)

---

## Phase 2: Foundational (blocks US1, US3, US4)

- [X] T004 Fix the root-absolute reload in `interactive-demo/frontend/src/components/Layout.tsx` (~line 110): replace `window.location.replace("/#/applications")` with the current path plus `#/applications` (`window.location.pathname`), keeping the following reload; search `interactive-demo/frontend/src` and `index.html` once more for other root-absolute navigations or asset paths and record the result in `research.md` (R2)

**Checkpoint**: the demo is safe to serve from any directory.

---

## Phase 3: User Story 1 - Open the demo from the published site (Priority: P1) MVP

**Goal**: the combined site serves the working demo at `/demo/`.

**Independent Test**: run `scripts/docs/build-site.sh site`, serve `site/`, open `/demo/`, play an investigation and the tour, open `/demo/#/settings` and reload it (quickstart "Verify the demo").

- [X] T005 [US1] Write the self-test `scripts/bash/test-build-site.sh` first (license header, bash 3.2 compatible, same pattern as `test-check-config-reference.sh`): it builds a tiny fake docs tree and fake demo `dist/` in a temp directory and asserts the contract in `contracts/site-layout.md` (both `index.html` files present; `demo/CNAME` and `demo/404.html` removed; failure on a built demo file with an external `http(s)` script or stylesheet and the demo replacing the docs placeholder `demo/index.html`); run it and see it fail
- [X] T006 [US1] Create `scripts/docs/build-site.sh <out-dir>` (license header, `set -euo pipefail`, bash 3.2 compatible): strict `mkdocs build` via `uv run --no-project --python 3.13 --with-requirements docs/requirements.txt`, then `npm ci` and `npm run build -- --base ./` in `interactive-demo/frontend`, copy `dist/` to `<out>/demo/`, delete `CNAME` and `404.html` there, replace the docs placeholder `demo/` with it, run the external-reference check, fail with a one-line message naming the step; make the demo and docs build commands overridable by environment variables so T005 can stub them; run T005 until it passes
- [ ] T007 [US1] Run `scripts/docs/build-site.sh site` for real, serve `site/` with `python3 -m http.server`, and walk the quickstart verification (landing, investigation, tour, settings reload, `/demo` without slash behaviour noted for Pages); record any defect and fix it in the script or in `Layout.tsx`
- [X] T008 [US1] Run `scripts/bash/check-license-headers.sh` and `shellcheck` on the two new scripts

**Checkpoint**: US1 delivers the demo in the combined site locally.

---

## Phase 4: User Story 2 - Find the demo from the docs (Priority: P1)

**Goal**: the docs mention and link to the demo from the places in FR-008 to FR-011.

**Independent Test**: from `docs/index.md` and `getting-started/index.md` reach the demo link in at most two clicks; `make docs-build` passes with no warnings.

- [X] T009 [P] [US2] Create `docs/interactive-demo.md`: what the demo is (offline, recorded debates and saved detector results, AI Decision Team and AI Law Team), how to use it (Start investigation, Interactive tour, `/settings`), what it is not (no CE or SCOPE connection, not a security product), how it differs from [Demo: run the attack experiment](getting-started/demo.md), and the link `https://ioc-project.github.io/ce-radar/demo/`; include the page's license line style used by the other docs
- [X] T010 [US2] Add the nav entry `Interactive demo: interactive-demo.md` as a top-level item after Overview in `mkdocs.yml` (FR-011)
- [X] T011 [P] [US2] Add a "Try it without installing" row and sentence with the demo link to `docs/index.md` (FR-008)
- [X] T012 [P] [US2] Describe the demo and its difference from the attack experiment in `docs/getting-started/index.md`, and add a cross-link at the top of `docs/getting-started/demo.md` (FR-009)
- [X] T013 [P] [US2] Point to the demo from `docs/detection/verdicts.md` (verdict colours: green benign, yellow suspicious, red malicious) and `docs/detection/index.md` (FR-010)
- [X] T014 [US2] Run `make docs-build` and `make ci-md`; fix any warning (strict) or markdown lint finding in the edited pages

**Checkpoint**: US2 complete and independent of US1's build; links resolve once the site is published.

---

## Phase 5: User Story 3 - Published and checked together with the docs (Priority: P2)

**Goal**: one workflow builds, checks and publishes both.

**Independent Test**: a pull request that breaks the demo build fails the `docs` check; a merge to `main` deploys the docs and the demo together.

- [X] T015 [US3] Edit `.github/workflows/docs.yml`: add `interactive-demo/**` and `scripts/bash/*build-site*` to both `paths:` lists (`scripts/docs/**` is already there); add an `actions/setup-node` step (SHA from T002, Node 22, npm cache keyed on `interactive-demo/frontend/package-lock.json`) to the `check` and `build` jobs; replace the direct `mkdocs build` step with `scripts/docs/build-site.sh site`; add `scripts/bash/test-build-site.sh` before it; keep the `upload-pages-artifact` path `./site` and the `deploy` job unchanged
- [X] T016 [US3] Validate the workflow: run `make ci-yaml`, and `actionlint` if available; confirm every `uses:` is pinned by SHA with a version comment
- [X] T017 [US3] Update `docs/development/ci.md` (the docs job now also builds the demo, paths that trigger it, the Node step) and the workflow header comment in `.github/workflows/docs.yml`

**Checkpoint**: the PR check and the deploy build the same combined site.

---

## Phase 6: User Story 4 - Local preview of the whole site (Priority: P3)

**Goal**: one command previews docs and demo together.

**Independent Test**: `make site-serve` then open `/` and `/demo/` on one address.

- [X] T018 [US4] Add `site-build` (runs `scripts/docs/build-site.sh site`) and `site-serve` (builds, then `python3 -m http.server 8000 --bind 127.0.0.1 --directory site`) to `Makefile`; add both to the `.PHONY` line and give each a `##` help comment like the neighbouring targets; keep `docs-serve`, `docs-build` and `ci` unchanged
- [X] T019 [US4] Document the two targets and the note that docs links to the demo point to the published address (research R3) in `docs/development/writing-docs.md`
- [X] T020 [US4] Run `make site-serve` from a clean checkout state (`site/`, `dist/` removed) and time it against SC-006

**Checkpoint**: all four stories work.

---

## Phase 7: Polish and cross-cutting

- [X] T021 [P] Update `interactive-demo/README.md`: published at `/demo` of the docs site, the stand-alone `npm start` steps unchanged (FR-013, FR-018)
- [X] T022 [P] Update `CLAUDE.md` (hand-maintained part): replace "Not deployed from this repo; `public/CNAME` is for a site published elsewhere" with the published-at-`/demo` statement (build with `--base ./`, `CNAME` and `404.html` dropped from the output, `scripts/docs/build-site.sh`, `make site-build` / `site-serve`), and add feature 019 to the documentation-site line
- [X] T026 [P] Update `docs/plans/TESTING.md` (strict documentation build row: the check also builds the demo; add `scripts/docs/build-site.sh` and `scripts/bash/test-build-site.sh`) and `docs/plans/ARCHITECTURE.md` (the docs site is published together with the demo at `/demo`)
- [ ] T023 Run `make ci` and confirm it still passes (license headers, old-name check, lint, config reference), and that `git status` shows no build output
- [X] T024 Confirm the privacy rule (FR-015): grep `site/demo` for analytics or tracker hosts and external `http(s)` references; confirm `site/` contains no analytics identifier
- [ ] T025 Run the full `quickstart.md` verification once more on the final tree and mark spec success criteria SC-001 to SC-007 as met or not in a short note at the end of `specs/019-demo-with-docs/checklists/requirements.md`
- [ ] T027 After the merge to `main` (post-deploy): open `https://ioc-project.github.io/ce-radar/demo` without a trailing slash and confirm it reaches the demo (FR-004), open `/demo/#/settings` and reload, and time merge to live against SC-003 (10 minutes); record the result in `checklists/requirements.md`
- [X] T028 [US2] In `docs/getting-started/demo.md`, add a one-line subtitle or note that this is the live attack-experiment demo, distinct from the offline [interactive demo](../interactive-demo.md) (terminology, with T012)
- [X] T029 [US2] Switch the docs links to the demo from full URLs to relative links to a placeholder page `docs/demo/index.md` (in `not_in_nav` in `mkdocs.yml`) that `scripts/docs/build-site.sh` replaces with the demo; drop the `site_url` link check; update the self-test and the notes in `writing-docs.md`, `CLAUDE.md`, `docs/plans/TESTING.md` and this spec (research R3)

---

## Dependencies and execution order

- Phase 1 first; T002 gates T015; T003 can run any time before T004.
- Phase 2 (T004) blocks US1, US3 and US4.
- US1: T005 → T006 → T007 → T008.
- US2 is independent of the others (T009 before T010 to T013 only for the page name; T014 last).
- US3 needs T006 and T002; US4 needs T006.
- Polish after the stories; T026 with T021/T022; T027 only after the merge; T028 with T012; T022 after T018 so it names the real targets.

## Parallel examples

- After T004: T005 (US1) and T009, T011, T012, T013 (US2) run in parallel; they touch different files.
- In Polish: T021, T022 and T026 in parallel.

## Implementation strategy

1. **MVP**: Phases 1, 2 and 3 (T001 to T008): the demo builds into the combined site locally.
2. Add US2 (docs references) and US3 (CI and deploy); these two together make the feature visible to readers.
3. Add US4 and polish; finish with `make ci` and the quickstart walk-through.
