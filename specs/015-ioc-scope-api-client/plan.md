# Implementation Plan: Switch RADAR to the public ioc-scope-api package and the scope submodule, and rename OXP to SCOPE

**Branch**: `feat/015-ioc-scope-api-client` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/015-ioc-scope-api-client/spec.md`

## Summary

Replace the private `oxp-client` with the public `ioc-scope-api==1.2.0`, drop all Artifactory support, and swap the `ioc-scaling-oxp` submodule for `ioc-project/scope`. Research found that `ioc-scope-api` 1.2.0 is the SCOPE backend: its client is database-backed, not HTTP, so it cannot replace `oxp-client` call for call. The plan uses the package for its request and response **models** and puts RADAR's HTTP calls (event pages, cognition store items) in one small `httpx` module, `ioc_radar/scope_api.py`. Per the 2026-11-27 clarification, OXP is renamed to SCOPE everywhere RADAR owns a name (full rename, no aliases, FR-018 to FR-021); behavior, endpoints, metric labels, store formats and the detector otherwise stay as they are. The submodule moves with identical schema bytes and an exporter whose only differences are license headers and a Go module name. See [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (the package requires >=3.13); Bash (macOS bash 3.2 compatible), YAML
**Primary Dependencies**: adds `ioc-scope-api==1.2.0` (public PyPI, models only); removes `oxp-client==0.2.0`; `httpx` already present; no extras of the package. Its transitive tree is heavy (R3) and is measured.
**Storage**: Cognition store items `ioc.ce.radar.{input,state,output,history}` through the SCOPE API, unchanged (see [db-migration.md](db-migration.md): no-op)
**Testing**: pytest with `httpx.MockTransport`, FastAPI `TestClient`, 80% coverage floor, golden equivalence test, `scripts/bash/test-stack.sh`, `ioc-radar/scripts/smoke-container.sh`, `scripts/bash/check-no-old-name.sh`
**Target Platform**: Linux container (`python:3.13-slim-trixie`); developed on macOS with Docker Desktop
**Project Type**: web-service (`ioc-radar`) plus stack scripts
**Performance Goals**: unchanged: `/health`, `/metrics`, `/callback` under 1 s; 100 events/s sustained
**Constraints**: no private registry or credentials anywhere; redirects not followed; total deadline `IOCCE_CHECK_TIMEOUT_SECONDS`; failure reasons are status codes or class names only; event `input`/`output` never logged; submodule tracked files never edited; assertions re-pointed, never loosened
**Scale/Scope**: about 626 mentions of "oxp" in roughly 80 tracked files outside `specs/` (mostly tests and docs) for the rename; about 31 files mention the old package, registry or submodule

## Constitution Check

| Principle | Status |
|---|---|
| I. Specs as source of truth | Pass. Spec 015 first; the plan flags where research changed an assumption (R1) and the spec's FR-001 wording is amended in the report to the user. |
| II. Agentic-first | Pass. Mechanical re-pointing, no per-step human input. |
| III. Test-first gates | Pass. Contract tests for `scope_api.py` and the no-old-name check are written before the swap; existing tests keep their assertions. |
| IV. Structured documentation | Pass. Migration note under `docs/migrations/`, README and `CLAUDE.md` updated. |
| V. Security by default | Pass, improved: no credentials or build secrets for packages; `pip-audit` now covers the tree. |
| VI. Simplicity | Pass. One small module instead of a generated client; no `LocalClient`, no compatibility layer. |

No violations; Complexity Tracking is empty. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/015-ioc-scope-api-client/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── db-migration.md
├── contracts/
│   └── scope-api-module.md
├── checklists/requirements.md
└── tasks.md              # /speckit.tasks, not created here
```

### Source Code (repository root)

```text
.gitmodules                          # ioc-scaling-oxp entry replaced by scope (path scope, ioc-project/scope)
scope/                               # new submodule (replaces ioc-scaling-oxp/)
docker-compose.yml                   # event-exporter build: scope/integrations/cognition-fabric/event-exporter
.env.example                         # ARTIFACTORY_* removed
.github/workflows/ci.yml             # registry env and pip-audit comment removed
CLAUDE.md                            # constraints updated
README.md                            # submodule table, build notes
deploy/event-exporter-rules.yaml     # comment link
scripts/bash/
├── stack.sh                         # registry preflight removed; submodule name scope
├── test-stack.sh                    # registry cases removed, no-credential case added, fixtures renamed
├── check-no-old-name.sh             # new forbidden names, exclusion renamed
└── test-check-no-old-name.sh        # self-test updated
docs/migrations/015-ioc-scope-api-and-scope-submodule.md   # inventory, pinned commit, measurements

ioc-radar/
├── pyproject.toml                   # ioc-scope-api==1.2.0; index and source blocks removed
├── uv.lock                          # regenerated
├── Dockerfile, Dockerfile.dockerignore, docker-compose.yml, .env.example, README.md
├── scripts/smoke-container.sh
├── src/ioc_radar/
│   ├── scope_api.py                 # new: httpx wrapper, scope.models types
│   ├── checker.py, store.py, detection/service.py, config.py, main.py, metrics.py, routes.py, state.py, sessions.py, detection/mapping.py   # re-pointed and renamed
└── tests/
    ├── conftest.py                  # schema path
    ├── fake_scope.py                # renamed from fake_oxp.py
    ├── unit/test_scope_api.py       # new: paths, query keys, bodies, errors, no redirects
    ├── unit/test_checker.py, test_store_items.py, test_output_history.py, test_detection_service.py
    └── integration/golden_scenarios.py, test_real_detector.py, test_state_compat.py
```

**Structure Decision**: single existing web-service project. One new module isolates the HTTP boundary so a future `RemoteClient` in `ioc-scope-api` can replace it in one place.

## Implementation phases (for /speckit.tasks)

1. **Guards first**: extend `check-no-old-name.sh` and its self-test (red), add `test_scope_api.py` contract tests (red).
2. **Client swap**: copy exact paths and bodies from the installed `oxp_client`, write `scope_api.py`, re-point `checker.py`, `store.py`, `detection/service.py`, tests; update `pyproject.toml`, regenerate `uv.lock`; run golden test.
3. **Rename OXP to SCOPE** (FR-018 to FR-021): contract tests first (health field `scope`, `scope_*` metrics, `IOCCE_SCOPE_*` settings, startup failure naming the new variable when only the old one is set), then source, tests (`FakeOxp` → `FakeScope`, `fake_oxp.py` → `fake_scope.py`), compose files, `.env.example` files, `stack.sh` (`OXP_URL` → `SCOPE_URL`) and its tests, `Makefile`, docs; extend the naming check with the old names and a commented allowlist (the platform's `oxp-api` host in `deploy/docker-compose.cf-overrides.yml`, owned by `cognition-fabric`); write the renamed-names table into the migration note. Do the mechanical rename in one commit so the diff reviews as a rename.
4. **Registry removal**: Dockerfile, compose files, scripts, CI, env examples, docs; update `test-stack.sh`.
5. **Submodule swap**: `git submodule deinit` and `git rm ioc-scaling-oxp`; `git submodule add https://github.com/ioc-project/scope scope`; diff the exporter source at the pinned commit; re-point every reference; migration note. Check how CI checks out submodules and the event schema, and make `scope` available the same way.
6. **Verify and measure**: `make ci`, container smoke test, full stack (R7), image size, build time, start-up, idle memory before and after.

## Complexity Tracking

None.
