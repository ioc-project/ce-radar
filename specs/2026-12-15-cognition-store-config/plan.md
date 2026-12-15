# Implementation Plan: Cognition Store Configuration

**Branch**: `feat/2026-12-15-cognition-store-config` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/2026-12-15-cognition-store-config/spec.md`

## Summary

Add a `config` item kind to the cognition store (`ioc.ce.radar.config`). At start, after CFN
registration gives the `ce_id`, the service reads the `default` item: absent → it is written from
the startup `Settings`; present → its valid values replace the nine tunables of `Settings` (stored
value > environment > `.env` > built-in default). A second item per MAS id (key = MAS id) is
created from `default` the first time `DetectionService` resolves a MAS id it has not ensured yet.
Two small pydantic models (`ServerConfig`, `ApplicationConfig`) define what may be stored.

## Technical Context

**Language/Version**: Python 3.13
**Primary Dependencies**: FastAPI, httpx, pydantic / pydantic-settings, `ioc-scope-client` 0.2.0 (all existing; nothing new)
**Storage**: SCOPE cognition store, via `ioc_radar.scope_api`; no database. Store identity is (namespace, key) alone and a repeated pair replaces, so create-if-absent is read-then-write (see research R3).
**Testing**: pytest, `httpx.MockTransport` through `tests/fake_scope.py`, existing `tests/unit` and `tests/integration`
**Target Platform**: Linux container; developed on macOS
**Project Type**: web-service (single project, `ioc-radar/`)
**Performance Goals**: no effect on `/health`, `/metrics`, `/callback` (< 1 s) or 100 events/s; the one extra read at start and one read+write per new MAS id are off the hot path
**Constraints**: store content is only the listed tunables (no secrets, no event content); failure reasons are status codes or class names; store unreachable never blocks start or detection; one instance
**Scale/Scope**: nine fields in `default`, seven per MAS id; MAS ids bounded by the existing `mas_id_cache_size`

## Constitution Check

| Principle | Status |
|-----------|--------|
| I Spec as source of truth | Pass: spec exists; CLAUDE.md constraints line updated at the end. |
| III Test-first | Pass: tasks put failing tests first for each story. |
| IV Documentation | Pass: `docs/configuration/index.md` updated; `make ci-docs` drift check keeps it in sync with `Settings`. |
| V Security | Pass: models whitelist fields, so credentials/URLs cannot be stored; no values beyond tunable names logged for invalid input. |
| VI Simplicity | Pass: no live reload, no consumption of per-MAS entries (spec assumptions); one new module. |

Post-design re-check: unchanged, no violations; Complexity Tracking not needed.

## Project Structure

### Documentation (this feature)

```text
specs/2026-12-15-cognition-store-config/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/store-config-items.md
└── tasks.md            # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-radar/
├── src/ioc_radar/
│   ├── store_config.py     # NEW: ServerConfig, ApplicationConfig, load/publish `default`,
│   │                       #      ApplicationConfigRegistrar (ensure per MAS id)
│   ├── store.py            # add "config" to ITEM_KINDS; read/write helpers accept a config item
│   ├── scope_api.py        # list_store_items: session_id filter optional
│   ├── config.py           # Settings unchanged; helper to apply a ServerConfig over Settings
│   ├── main.py             # run(): after registration, load/publish `default`, apply, log
│   └── detection/service.py# after MasIdCache.resolve: registrar.ensure(mas_id)
├── tests/unit/             # models, precedence, registrar, store helpers
├── tests/integration/      # startup with fake SCOPE: absent / present / invalid / unreachable
docs/configuration/index.md # new section
CLAUDE.md                   # constraints line (store namespaces, precedence)
```

**Structure Decision**: single project; one new module beside `store.py`, no new package.

## Design Notes

- **Startup** (`main.run`): `Settings()` → `register_ce` (gives `ce_id`; without CFN, `default_ce_id`) → one bounded `load_default` using a short-lived `ScopeApi` → `Settings.model_copy` with validated overrides → `create_app`. Unreachable store: continue with startup settings, publish/log later (R4).
- **Merge rule**: for each of the nine fields, a stored value that passes the field's `Settings` constraint wins; otherwise the startup value is used and the field name is logged at WARNING. An item with any invalid value is never rewritten (fallback in memory only); an item missing only fields is completed and rewritten; an absent item is written.
- **Per-MAS entry**: `ApplicationConfigRegistrar.ensure(ce_id, mas_id)`: skip if the id is in a bounded in-memory "ensured" set, or equals `default`, or is empty; else read the item; if absent, read the stored `default` now and write the entry from it (the effective startup values if that read fails); add to the set on success only (failure retries on next encounter, FR-012).
- **Concurrency**: an `asyncio.Lock` per registrar serialises ensure calls in one instance (FR-010); one instance per `ce_id` is assumed (spec Assumptions). It runs after the "no complete round" skip, where the MAS id is already resolved, so an application gets its entry on its first detection run.

## Complexity Tracking

None.
