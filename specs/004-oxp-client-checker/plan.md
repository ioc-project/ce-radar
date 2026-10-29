# Implementation Plan: OXP Checker Uses the Official OXP Client

**Branch**: `feat/004-oxp-client-checker` | **Date**: 2026-10-28 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/004-oxp-client-checker/spec.md`

## Summary

Replace the hand-built `httpx` GET in `OxpChecker` with a call to the generated `oxp-client` package (health operation `health_check_healthz_get`, `GET /healthz`), installed from the Artifactory PyPI repo `outshift-pypi`. Add an explicit, pinned uv index in `pyproject.toml`, pass registry credentials to local installs and to the image build through uv index environment variables and BuildKit secrets (never baked in), and extend the stack preflight and docs. Behaviour of `/health`, `/metrics`, `/callback` and all settings is unchanged. See [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (`requires-python >=3.13`; `oxp-client` requires >=3.11)  
**Primary Dependencies**: FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator, **oxp-client (new, private registry, pinned)**  
**Storage**: N/A (stateless; no `db-migration.md`)  
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` injected into the client's httpx client, FastAPI `TestClient`; `scripts/smoke-container.sh`; `scripts/bash/test-stack.sh`  
**Target Platform**: Linux container (`python:3.13-slim-trixie`); developed on macOS  
**Project Type**: web-service (single project)  
**Performance Goals**: `/health`, `/metrics`, `/callback` < 1 s; 100 events/s sustained (unchanged)  
**Constraints**: total check deadline = `IOCCE_CHECK_TIMEOUT_SECONDS`; no redirects followed; failure reasons carry class names/status codes only; no credentials in repo or image; build fails fast naming the registry and credential  
**Scale/Scope**: one checker, one call per interval; touches `checker.py`, `pyproject.toml`, `uv.lock`, `Dockerfile`, compose/stack preflight, README, tests

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Spec as source of truth | Pass: spec 004 ratified before plan. |
| IV. Test-first | Pass: checker tests are rewritten first (red) against the client, then the checker changes (green). |
| V. Documentation | Pass: service README, `docs/plans/ARCHITECTURE.md` mention updated. |
| VI. Security by default | Pass: credentials via uv index env vars and BuildKit secrets only; pinned version; `.env` git-ignored. |
| VII. Simplicity | Pass: no wrapper layer, no new settings; one dependency added. |

Re-check after design: Pass (no violations; Complexity Tracking not needed).

## Project Structure

### Documentation (this feature)

```text
specs/004-oxp-client-checker/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── checker-behavior.md
├── checklists/requirements.md
└── tasks.md              # /speckit.tasks
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── pyproject.toml                 # + oxp-client pin, [[tool.uv.index]] outshift-pypi (explicit), [tool.uv.sources]
├── uv.lock                        # regenerated
├── Dockerfile                     # BuildKit secrets ARTIFACTORY_USERNAME/PASSWORD -> UV_INDEX_OUTSHIFT_PYPI_*
├── Dockerfile.dockerignore        # unchanged (allow-list)
├── docker-compose.yml             # build.secrets
├── .env.example                   # registry credential placeholders (blank)
├── scripts/smoke-container.sh     # fail early without credentials; pass them to the build
├── README.md                      # registry access section
├── src/ioc_ce_security_detections/
│   └── checker.py                 # use oxp_client Client + health_check_healthz_get
└── tests/unit, integration        # checker tests updated; new auth-missing/unexpected-error cases

scripts/bash/stack.sh              # preflight: export from .env, check credentials before build
.env.example (repo root)           # registry credential placeholders (blank)
scripts/bash/test-stack.sh         # test for the missing-credential message
.github/workflows/ioc-ce-security-detections.yml   # CI credential wiring
docs/plans/ARCHITECTURE.md
docs/plans/CHANGELOG.md
```

**Structure Decision**: Single project; changes are confined to the existing service and its build/stack plumbing.

## Complexity Tracking

None.
