# Implementation Plan: RADAR documentation site on GitHub Pages

**Branch**: `feat/017-github-pages-docs` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/017-github-pages-docs/spec.md`

## Summary

Publish a MkDocs Material site, built from Markdown in the root `docs/`, that copies the SCOPE site's configuration, theme overrides, stylesheet, wordmark and Pages workflow shape (ontology generation removed), with RADAR content in seven topics: overview, getting started, detection, configuration, integration, operations, development. The detector's existing documents stay where they are and are included into the site by reference (one canonical copy). A pinned `docs/requirements.txt` drives both the local preview (`make docs-serve`, via `uv run --with-requirements`) and CI. A new workflow `docs.yml` builds strictly on pull requests (no deploy) and builds and deploys to GitHub Pages on merge to `main` and on manual start. A new offline check, `scripts/docs/check-config-reference.py`, compares the settings `ioc_radar.config.Settings` reads with the configuration reference page and joins `make ci`. No service code changes.

## Technical Context

**Language/Version**: Markdown, YAML, Jinja2 (theme overrides), CSS; Bash (macOS bash 3.2 compatible); one Python 3.13 helper script (the service's interpreter, run through `uv`)
**Primary Dependencies**: `mkdocs` and `mkdocs-material` (versions pinned in `docs/requirements.txt`; material pinned to the version the copied overrides were written against, 9.7.7, as the SCOPE overrides state), `pymdown-extensions` (pulled in by material); GitHub actions `checkout`, `setup-python`, `upload-pages-artifact`, `deploy-pages` pinned by commit SHA as in SCOPE's workflow; `uv` (already used by `ci.yml`)
**Storage**: N/A (static files; no database migration)
**Testing**: `mkdocs build --strict` (broken links, anchors, omitted files are errors); the config-reference check with a Bash self-test (`scripts/bash/test-check-config-reference.sh`, same pattern as `test-check-license-headers.sh`); existing license-header, old-name, markdown and yaml lint checks; a manual visual comparison with the SCOPE site (SC-006)
**Target Platform**: Static site on GitHub Pages; built on `ubuntu-latest` (deploy) and the repository's ARC runner group (pull-request check, like `ci.yml`); previewed on macOS and Linux
**Project Type**: documentation site added to an existing single-project web-service repository
**Performance Goals**: site update visible within 10 minutes of merge (SC-001); `make docs-build` under 1 minute locally
**Constraints**: `make ci` stays free of network use for the new check (the existing `ci-schema` and `ci-compose` are unchanged); no credentials, no submodules; every action pinned by SHA; the new workflow, scripts and YAML carry the license header; no use of the previous project name; no copy of SCOPE's analytics identifier
**Scale/Scope**: about 30 pages, 1 to 3 SVG diagrams, 5 copied theme files, 1 workflow, 1 check script plus its self-test, 3 Makefile targets

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|-----------|------------|
| I. Specifications as the source of truth | Pass. Work starts from `specs/017-github-pages-docs/spec.md`; the site is written from existing specs and the code, and FR-012 and FR-014 keep it from contradicting them. |
| II. Agentic-first | Pass. Page sources and the drift check are mechanical to regenerate and verify. |
| III. Test-first quality gates | Pass. The config-reference check gets a failing self-test first (tasks order: self-test, then script); the strict build is the gate for pages; `docs/plans/TESTING.md` gates are unchanged and still run. |
| IV. Structured documentation | Pass. Adds user-facing docs under `docs/`; `docs/plans/` is excluded from the site, and `TESTING.md` (new gates) and `ARCHITECTURE.md` (one line) get small updates (task T041b). |
| V. Security and compliance | Pass. Third-party actions pinned by SHA, copied assets have recorded provenance, least-privilege permissions, no secrets, no analytics identifier (FR-019). The hosting choice is a supply-chain surface (fonts from Google Fonts, as in SCOPE): recorded in research R7. |
| VI. Simplicity | Pass with one noted deviation: a new Python helper is added where SCOPE has none, because FR-014 asks for a machine-checked reference; it is about 60 lines and reuses `Settings` rather than parsing source. |

No unjustified violations; Complexity Tracking is empty.

**Post-design re-check (after Phase 1)**: unchanged. Design adds no service dependency, no network use to `make ci`, no new runtime component.

## Project Structure

### Documentation (this feature)

```text
specs/017-github-pages-docs/
├── plan.md              # This file
├── research.md          # Phase 0: decisions with rationale and alternatives
├── data-model.md        # Phase 1: pages, topics, navigation, settings reference rows
├── quickstart.md        # Phase 1: preview, check, publish, enable Pages
├── contracts/
│   ├── site-config.md           # mkdocs.yml contract: identity, theme, validation, nav
│   ├── config-reference.md      # format of the configuration page the drift check reads
│   └── workflows.md             # triggers, permissions and jobs of docs.yml
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit.tasks, not created here)
```

### Source Code (repository root)

```text
mkdocs.yml                         # new: copied from SCOPE, RADAR identity and nav
overrides/partials/
├── header.html                    # new: copied from SCOPE (Internet of Cognition / RADAR)
├── nav.html                       # new: copied from SCOPE
└── source.html                    # new: copied from SCOPE (license under repo name)
docs/
├── requirements.txt               # new: pinned mkdocs, mkdocs-material (excluded from the site)
├── index.md                       # new: landing page
├── assets/
│   ├── extra.css                  # copied from SCOPE
│   ├── outshift-logo.svg          # copied from SCOPE
│   ├── PROVENANCE.md              # new: source commit and file list of the copies (excluded from the site)
│   └── diagrams/radar-architecture.svg   # new: in the SCOPE diagram style
├── getting-started/               # index, standalone, full-stack
├── detection/                     # index, sessions, verdicts, store; detector/ (included docs)
├── configuration/index.md         # the reference the check reads
├── integration/                   # index, http, grpc, cfn, scope-api
├── operations/                    # index, health-and-metrics, stack, experiments
├── development/                   # index, layout-and-tests, ci, writing-docs
├── migrations/                    # existing, excluded from the site
└── plans/                         # existing, excluded from the site
scripts/
├── docs/check-config-reference.py         # new: Settings vs configuration page
└── bash/
    ├── check-config-reference.sh          # new: runs the Python check through uv
    └── test-check-config-reference.sh     # new: self-test (missing, extra, clean)
.github/workflows/docs.yml         # new: PR build (strict, no deploy); main + manual: build and deploy
Makefile                           # edit: docs-serve, docs-build, ci-docs (in ci)
README.md, CONTRIBUTING.md, CLAUDE.md   # edit: point to the site and the preview command
ioc-radar/docs/belief-rogue-detector/*.md   # edit only links (see research R4)
```

**Structure Decision**: The site is a documentation layer at the repository root (`docs/`, `mkdocs.yml`, `overrides/`), next to the existing `docs/migrations` and `docs/plans`, which `exclude_docs` keeps out. The service folder `ioc-radar/` and its image are untouched; the detector documents remain in `ioc-radar/docs/belief-rogue-detector/` and are pulled into the site with the snippets extension, so there is one canonical copy. Helper scripts follow the repository's existing split: `scripts/bash/` for entry points and their self-tests, with the one Python helper beside them in `scripts/docs/`.

## Complexity Tracking

No violations to justify.
