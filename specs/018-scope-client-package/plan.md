# Implementation Plan: Switch RADAR to the ioc-scope-client package

**Branch**: `feat/018-scope-client-package` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/018-scope-client-package/spec.md`

## Summary

Replace `ioc-scope-api==1.2.0` (pydantic models only) with `ioc-scope-client==0.2.0` (generated `attrs` client for the SCOPE API; depends on `httpx` and `attrs` only). `ioc_radar/scope_api.py` stays the single HTTP boundary and keeps its public surface (`ScopeApi`, `ScopeStatusError`), so the checker, store and detection service change only in imports and in how they read `attrs` models. Findings that shape the design (see [research.md](research.md)): the client's strict-status mode puts the response body in its exception, so RADAR checks the status itself on the package client's HTTP client before parsing with the models' `from_dict` (the generated `asyncio_detailed` functions parse inside the call and lose the status of a malformed 422); parse errors on a 200 become the status-only error; the generated parsers do not check types, so the paging fields are checked; the store write does not read its response and posts `StoreItemRequest.to_dict()`.

## Technical Context

**Language/Version**: Python 3.13 (unchanged; the new package allows >=3.11)
**Primary Dependencies**: replaces `ioc-scope-api==1.2.0` with `ioc-scope-client==0.2.0` (public PyPI; `httpx<0.29`, `attrs>=22.2`); RADAR's `httpx>=0.27` must resolve under `<0.29`
**Storage**: N/A for RADAR itself; cognition store items are written through the SCOPE API with unchanged bodies ([db-migration.md](db-migration.md): no-op)
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` injected into the `httpx.AsyncClient` handed to the package client; golden replay `tests/integration/test_golden_equivalence.py`; `make ci`; container and stack smoke tests
**Target Platform**: Linux container (`python:3.13-slim-trixie`), developed on macOS
**Project Type**: web-service (single project)
**Performance Goals**: unchanged: `/health`, `/metrics`, `/callback` under 1 s, 100 events/s sustained
**Constraints**: redirects not followed; status-only error text; event, store value and parse-error text never logged; no credentials; `scope_api.py` is the only module making SCOPE HTTP calls
**Scale/Scope**: 1 module rewritten (`scope_api.py`), 2 modules re-pointed (`store.py`, `checker.py`), `detection/service.py` checked, 2 test files updated, 1 mypy override and 1 Dockerfile line removed, about 6 documents updated, 1 migration note

## Constitution Check

*GATE: passed before Phase 0; re-checked after Phase 1.*

| Principle | Result |
|-----------|--------|
| I. Specs as source of truth | Spec 018 precedes the plan; CLAUDE.md lines naming the package are amended by this feature |
| III. Test-first | Tasks write the wire-format and leak tests first and watch them fail, then swap the module |
| IV. Structured documentation | README, `docs/integration/scope-api.md`, CLAUDE.md and a migration note are in scope |
| V. Security by default | Strict-status exception body leak is closed by design (R2, R3); the new dependency is pinned and `pip-audit` runs on it |
| VI. Simplicity | Net deletion: `_known_fields`, `store_item_body`, the ruff-uninstall Dockerfile step and the mypy override go; no new abstraction |

No violations; Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/018-scope-client-package/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── db-migration.md
├── contracts/
│   └── scope-api-module.md
├── checklists/requirements.md
└── tasks.md              # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-radar/
├── pyproject.toml                    # ioc-scope-client==0.2.0; mypy override removed
├── uv.lock                           # regenerated
├── Dockerfile                        # ruff-uninstall step and its comment removed (if ruff no longer installed)
├── src/ioc_radar/
│   ├── scope_api.py                  # rewritten on scope_client
│   ├── store.py                      # imports, UNSET handling of StoreItem fields
│   ├── checker.py                    # imports; item.to_dict() for events
│   └── detection/service.py          # only if it touches the package types
└── tests/unit/
    ├── test_scope_api.py             # wire format, status-only errors, leak tests
    └── test_store_item_body_compat.py
docs/integration/scope-api.md  ioc-radar/README.md  CLAUDE.md
docs/migrations/018-scope-client-package.md
scripts/bash/check-no-old-name.sh     # only if the package name needs a guard
```

**Structure Decision**: single existing web-service project; the HTTP boundary stays one module so the package is swappable in one place.

## Complexity Tracking

None.
