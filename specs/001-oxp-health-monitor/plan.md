# Implementation Plan: OXP Health Monitor Service

**Branch**: `feat/001-oxp-health-monitor` | **Date**: 2026-10-14 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/001-oxp-health-monitor/spec.md` (including the 2026-10-14 clarifications)

> **Renamed 2026-10-23**: the project directory `oxp-health-monitor/` is now `ioc-ce-security-detections/`, the package is `ioc_ce_security_detections`, and the env prefix `OXPMON_` is now `IOCCE_`. This document uses the new names; the spec directory keeps its original name.

## Summary

A small FastAPI service exposing only `GET /health` and `GET /metrics`. A background asyncio task, started in the app lifespan, sends `GET {OXP_API_BASE_URL}/healthz` every `CHECK_INTERVAL_SECONDS` using a shared `httpx.AsyncClient`. HTTP 200 within the timeout is success; any other status, timeout or connection error is a failure. The latest result and Prometheus metrics are held in memory, and the endpoints only read them. The service does not use `oxp.client` and has no dependency on the OXP codebase (see [research.md](research.md) R1).

## Technical Context

**Language/Version**: Python 3.13 (matches the OXP codebase's `requires-python >=3.13`)
**Primary Dependencies**: FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client
**Storage**: N/A (in-memory latest result and metrics only; no `db-migration.md`)
**Testing**: pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the OXP API, FastAPI `TestClient`
**Target Platform**: Linux server / container; developed on macOS
**Project Type**: web-service (single project)
**Performance Goals**: `/health` and `/metrics` respond < 1 s (SC-002); in practice milliseconds since they read memory
**Constraints**: endpoints never trigger a check; checks never overlap; bounded memory during a 24 h outage (SC-005); no redirects followed; no credentials in config
**Scale/Scope**: one instance, one check loop, 2 endpoints, 6 source modules

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Specs as source of truth | PASS | Plan follows spec.md including FR-006 as clarified. |
| IV. Test-first quality gates | PASS | Each acceptance scenario maps to a test; layout follows `tests/unit\|integration\|contract` per TESTING.md. |
| V. Structured documentation | PASS | Artifacts in `specs/001-oxp-health-monitor/`; ARCHITECTURE.md update is a task. |
| VI. Security by default | PASS | No secrets in config; base URL userinfo rejected at startup (FR-014); TLS verification on by default; no extra endpoints; unauthenticated probes on an internal network per spec assumption. |
| VII. Simplicity | PASS | One HTTP GET, one asyncio task, no scheduler library, no OXP dependency, no persistence. |

Post-design re-check: PASS. No Complexity Tracking entries.

## Project Structure

### Documentation (this feature)

```text
specs/001-oxp-health-monitor/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── openapi.yaml        # endpoints this service exposes
│   └── oxp-healthz.md      # the upstream endpoint this service consumes
└── tasks.md                # /speckit.tasks output (must be regenerated for this plan)
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── pyproject.toml
├── .env.example
├── src/ioc_ce_security_detections/
│   ├── __init__.py
│   ├── main.py          # create_app(), lifespan (start/stop checker), run() entrypoint
│   ├── config.py        # Settings (pydantic-settings) and URL validation
│   ├── checker.py       # OxpChecker: one GET /healthz, run_once(), sequential loop
│   ├── state.py         # CheckResult dataclass, HealthState
│   ├── metrics.py       # Prometheus registry and series
│   └── routes.py        # /health, /metrics
└── tests/
    ├── unit/
    ├── integration/
    └── contract/
```

**Structure Decision**: A new top-level `ioc-ce-security-detections/` project. The `ioc-scaling-oxp` directory is a submodule and is not modified or imported.

## Complexity Tracking

No violations.
