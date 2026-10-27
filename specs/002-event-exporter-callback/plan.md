# Implementation Plan: Event Exporter Callback Endpoint and Container Packaging

**Branch**: `feat/002-event-exporter-callback` | **Date**: 2026-10-23 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/002-event-exporter-callback/spec.md` (including the 2026-10-23 container-packaging addition, User Story 5)

## Summary

Extend the existing FastAPI service (`ioc-ce-security-detections/`) with `POST /callback`, which validates each body against the event exporter's `realtime-client-event.schema.json` (JSON Schema 2020-12, compiled once at startup) and answers `200` on success or a specific `4xx` on failure. The handler reads the body itself, capped at a configurable size, so it controls every error status; error messages are built from schema keywords and JSON paths, never from submitted values. Received events and rejections are counted in the existing Prometheus registry. The service is then packaged: a multi-stage `Dockerfile` modeled on `ioc-scaling-oxp/ioc-analytics-api/api/Dockerfile` (uv, lock-file install, non-root runner) that also bakes the schema into the image, and a `docker-compose.yml` that builds from the repository root and runs it. See [research.md](research.md) for the decisions.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)
**Primary Dependencies**: existing (FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client) plus `jsonschema` (moved from dev to runtime) and `rfc3339-validator` (so `format: date-time` is enforced)
**Storage**: N/A (events are validated, logged and counted, never stored; no `db-migration.md`)
**Testing**: pytest, pytest-asyncio, FastAPI `TestClient`; `jsonschema` against the real schema for fixtures; container checks (`docker build`, `docker compose up`, curl) run as a scripted smoke test, not in unit CI
**Target Platform**: Linux container (`python:3.13-slim-trixie`); developed on macOS
**Project Type**: web-service (single project)
**Performance Goals**: acknowledge a valid event < 1 s (SC-003); sustain 100 events/s with `/health` and `/metrics` < 1 s (SC-004)
**Constraints**: plain HTTP only; default body cap 1 MiB; event `input`/`output` content never logged or echoed; no outbound calls from the handler; image has no secrets, `.env`, tests or dev dependencies
**Scale/Scope**: one instance; 1 new route, 2 new modules, 2 new metric series, 1 Dockerfile, 1 compose file

## Constitution Check

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Specs as source of truth | PASS | The plan follows spec.md FR-001 to FR-025. The schema file is consumed unchanged. |
| IV. Test-first quality gates | PASS | Every acceptance scenario in User Stories 1-4 maps to a unit or contract test written first. The container scenarios (User Story 5) map to a smoke script. |
| V. Structured documentation | PASS | Artifacts live in `specs/002-event-exporter-callback/`. The README and `docs/plans/ARCHITECTURE.md` updates are tasks. |
| VI. Security by default | PASS | Addresses OWASP A03 (injection: schema validation, log escaping), A04 (insecure design: body cap, media-type check), A09 (logging: no payload content). Plain HTTP is a spec requirement on a trusted network. Body cap, content-type and method checks are enforced. Free-form payloads are never logged or echoed in errors. Logged ids are escaped against log injection. The image runs as non-root, ships no secrets, and compose drops capabilities (`cap_drop` and `no-new-privileges` are low-cost hardening under this principle). |
| VII. Simplicity | PASS | One route and one validator reuse the existing app and registry. There is no queue, store or de-duplication. The Dockerfile mirrors the analytics API's pattern. The two analytics-API build secrets are dropped because this service has only public dependencies. |

Post-design re-check: PASS. No Complexity Tracking entries.

## Project Structure

### Documentation (this feature)

```text
specs/002-event-exporter-callback/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── callback-openapi.yaml   # POST /callback request and responses
│   └── container.md            # image and compose contract (ports, env, health check)
├── checklists/requirements.md
└── tasks.md                    # /speckit.tasks output
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── Dockerfile                      # new: multi-stage, build context = repo root
├── Dockerfile.dockerignore         # new: allow-list, excludes everything but what the build needs
├── docker-compose.yml              # new: builds from `..`, runs the service
├── pyproject.toml                  # jsonschema and rfc3339-validator become runtime deps
├── uv.lock                         # regenerated
├── .env.example                    # adds IOCCE_EVENT_SCHEMA_PATH, IOCCE_CALLBACK_PATH, IOCCE_MAX_BODY_BYTES
├── README.md                       # callback and container sections
├── src/ioc_ce_security_detections/
│   ├── config.py                   # + event_schema_path, callback_path, max_body_bytes
│   ├── events.py                   # new: EventValidator (load/compile schema, validate, safe errors)
│   ├── callback.py                 # new: POST handler (capped read, content-type, outcomes)
│   ├── metrics.py                  # + callback_events_total{type}, callback_rejected_total{reason}
│   ├── routes.py                   # registers the callback route
│   └── main.py                     # loads the validator at startup; exit 2 on schema failure
└── tests/
    ├── unit/                       # events validator, config, metrics, callback handler
    ├── contract/                   # /callback contract, every event type, every violation kind
    ├── integration/                # startup with bad schema, health during burst, shutdown
    └── fixtures/events/            # one valid sample per event type, plus invalid samples
ioc-ce-security-detections/scripts/
└── smoke-container.sh              # build, run compose, curl health/metrics/callback, check non-root
```

**Structure Decision**: Keep the single project from 001 and add two modules beside the existing ones. Container files sit next to the app, and the compose file builds with the repository root as its context. The `ioc-scaling-oxp` submodule is only read (one schema file copied into the image) and is never modified or imported.

## Complexity Tracking

No violations.
