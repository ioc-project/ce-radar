# Implementation Plan: Interactive demo published with the docs

**Branch**: `feat/019-demo-with-docs` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/019-demo-with-docs/spec.md`

## Summary

Build the `interactive-demo/frontend` app with a relative asset base and copy its output into the MkDocs output as `/demo/`, so one Pages artifact carries both. One script (`scripts/docs/build-site.sh`) does the docs strict build, the demo build and the merge; the docs workflow (PR check and `main` deploy) and two new Make targets call it. The docs link to the demo with relative links to a placeholder page `docs/demo/index.md` (in `not_in_nav`), which the script replaces with the demo's build, so the links work on Pages and in the local preview. One demo source line changes (a root-absolute reload in `Layout.tsx`).

## Technical Context

**Language/Version**: Bash (macOS bash 3.2 compatible); Node 22 LTS for the demo build (React 19, Vite 6, TypeScript 5.8 as the demo already declares); MkDocs 1.6.1 / Material 9.7.7 (pinned in `docs/requirements.txt`)
**Primary Dependencies**: existing `uv`, `mkdocs`; `npm ci` from `interactive-demo/frontend/package-lock.json`; GitHub action `actions/setup-node` pinned by commit SHA
**Storage**: N/A (static files; no database migration)
**Testing**: `mkdocs build --strict`; Bash self-test `scripts/bash/test-build-site.sh` for the merge and link-consistency checks; `npm run build` (type-check); manual browser check of `/demo/` (SC-001)
**Target Platform**: GitHub Pages (static) built on `ubuntu-latest` and the ARC runner group; previewed on macOS and Linux
**Project Type**: documentation site added to an existing web-service repository
**Performance Goals**: site live within 10 minutes of merge (SC-003); local `make site-build` under 3 minutes on a clean checkout
**Constraints**: no backend; no analytics, consent banner, credentials or runtime network calls; demo content unchanged except one served-address fix; every action pinned by SHA; new scripts and workflow carry the license header; `make ci` stays network-free (the demo build is not added to it)
**Scale/Scope**: about 1 MB of demo source and 1.2 MB of recorded data; 1 new script plus self-test, 2 Make targets, 1 workflow edit, ~5 docs edits, 1 new docs page

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Specs as source of truth | Pass: spec 019 precedes this plan. |
| III. Test-first gates | Pass: the self-test for the merge script is written before the script; strict build and demo type-check are gates in CI. |
| IV. Structured documentation | Pass: docs, `CLAUDE.md`, the demo README and `docs/plans/{TESTING,ARCHITECTURE}.md` are updated (FR-018). |
| V. Security by default | Pass: static files only, actions pinned by SHA, no secrets, no analytics; `npm ci` uses the committed lock file. |
| VI. Simplicity | Pass: one script, no new framework, no submodule, no second deploy. Router stays as is. |

No violations; Complexity Tracking not needed. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/019-demo-with-docs/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── site-layout.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
scripts/docs/build-site.sh                 # new: docs strict build + demo build + merge into one directory
scripts/bash/test-build-site.sh            # new: self-test (merge layout, CNAME/404 removal, link check)
Makefile                                   # site-build, site-serve targets
.github/workflows/docs.yml                 # setup-node, call build-site.sh, add interactive-demo/** paths
mkdocs.yml                                 # nav entry "Interactive demo" pointing to the new docs page
docs/index.md                              # mention + link
docs/demo/index.md                         # placeholder page, replaced by the demo build in the combined site
docs/interactive-demo.md                   # new top-level page: what it is, how it differs from the attack experiment
docs/getting-started/index.md              # mention + link
docs/getting-started/demo.md               # cross-link to the offline demo
docs/detection/verdicts.md                 # point to the demo for the verdict colours
docs/detection/index.md                    # point to the demo
docs/development/ci.md                     # the docs job also builds the demo
docs/development/writing-docs.md           # how to link to the demo, local preview
docs/plans/TESTING.md                      # strict-build row covers the demo; new self-test listed
docs/plans/ARCHITECTURE.md                 # docs site also publishes the demo at /demo
interactive-demo/frontend/src/components/Layout.tsx   # root-absolute reload fixed (line ~110)
interactive-demo/README.md                 # published at /demo
CLAUDE.md                                  # replace "Not deployed from this repo"
```

**Structure Decision**: no new project. The demo stays in `interactive-demo/`; the merge happens in the build output, never in the source tree.

## Complexity Tracking

None.
