# Implementation Plan: Session Tracking and Incremental Event Collection

**Branch**: `feat/005-session-event-tracking` | **Date**: 2026-10-30 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/005-session-event-tracking/spec.md`

## Summary

Replace the periodic `/healthz` check with session management. The callback records sessions from `topology.session.started` and ends them on `topology.session.completed` (the only end event OXP emits, research R1). The existing checker loop becomes a collection loop: each round visits every running session, plus ended sessions awaiting a final pass, and fetches that session's events through `oxp-client` with `start_event_id=<last stored event id>` and a page `limit`, paging while `has_more`. Events go into a bounded in-memory per-session store. Each OXP request still updates `HealthState`, so `/health` and the `oxp_*` metrics keep their shape; new metrics expose sessions and collection. Running sessions that go quiet are marked ended after a configurable idle age, and a 4xx about one session never marks OXP unreachable.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)  
**Primary Dependencies**: FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, `oxp-client` (unchanged; no new dependency)  
**Storage**: in-memory only (`SessionStore`); no database, so no `db-migration.md` (N/A)  
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` for OXP, FastAPI `TestClient`  
**Target Platform**: Linux container, developed on macOS (unchanged)  
**Project Type**: web-service (single project)  
**Performance Goals**: `/health`, `/metrics`, `/callback` < 1 s and 100 events/s while collecting across 50 running sessions (SC-006); each OXP request bounded by `IOCCE_CHECK_TIMEOUT_SECONDS`  
**Constraints**: event `input`/`output` never logged or exposed; endpoints never trigger an OXP request; redirects not followed; no overlap of rounds; memory bounded by five new optional settings  
**Scale/Scope**: hundreds of running sessions, up to 10k events each by default; one instance, one loop

## Constitution Check

*GATE: pass before research and re-checked after design.*

| Principle | Status |
|-----------|--------|
| I. Specs as source of truth | Pass. Plan follows spec; the `ended` vs `completed` naming difference is recorded in research R1 and the contract rather than silently diverging. |
| IV. Test-first | Pass. Tasks put failing tests (session transitions, incremental query, failure isolation, metrics) before code. |
| V. Structured documentation | Pass. Research, data model, contract, quickstart written; CLAUDE.md and README updated during implementation. |
| VI. Security by default | Pass. No credentials added; content never logged; failure reasons limited to codes and class names. |
| VII. Simplicity | Pass. One new module, one new store, no new dependency, no locks (single loop), no persistence, no seen-id sets. |

Post-design re-check: pass; nothing in the design added a violation.

## Project Structure

### Documentation (this feature)

```text
specs/005-session-event-tracking/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── collector-behavior.md
├── checklists/
│   └── requirements.md
└── tasks.md             # created by /speckit.tasks
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── src/ioc_ce_security_detections/
│   ├── sessions.py      # NEW: Session, SessionStore, transitions, bounds
│   ├── checker.py       # CHANGED: run_once(/healthz) -> run_round (per-session paged collection)
│   ├── callback.py      # CHANGED: apply session started/completed to the store after acceptance
│   ├── config.py        # CHANGED: three optional bound/page settings
│   ├── metrics.py       # CHANGED: session gauges, collection counters, drop counter
│   ├── main.py          # CHANGED: create the store, pass it to callback and checker, startup log
│   ├── routes.py        # CHANGED: register_callback gets the store (health output unchanged)
│   └── state.py         # unchanged
├── tests/
│   ├── unit/test_sessions.py        # NEW
│   ├── unit/test_collector.py       # NEW (replaces health-check cases in test_checker.py)
│   ├── unit/test_checker_loop.py    # CHANGED
│   ├── unit/test_config_sessions.py # NEW
│   ├── contract/test_metrics_contract.py, test_callback_contract.py  # CHANGED
│   └── integration/test_session_lifecycle.py, test_outage_bounded.py, test_lifespan.py  # NEW/CHANGED
└── README.md            # CHANGED: settings, metrics, session behaviour
```

**Structure Decision**: Single project, extending the existing package. `OxpChecker` keeps its name, settings and start/stop lifecycle so `main.py` and the loop tests change minimally; the session state is a separate module because the callback and checker both need it.

## Complexity Tracking

No constitution violations to justify.
