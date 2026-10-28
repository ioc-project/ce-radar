# Project Context

## Speckit Workflow

This project uses **Spec-Driven Development**. For all feature work, always use these commands in order:

| Step | Command | Purpose |
|------|---------|---------|
| 1. Specify | `/speckit.specify <description>` | Create feature spec from natural language |
| 2. Plan | `/speckit.plan` | Generate implementation plan from spec |
| 3. Tasks | `/speckit.tasks` | Break plan into executable tasks |
| 4. Implement | `/speckit.implement` | Execute tasks to produce code |

Additional commands:

- `/speckit.clarify` — Identify underspecified areas in the spec
- `/speckit.analyze` — Cross-artifact consistency and quality check
- `/speckit.checklist` — Generate a custom quality checklist
- `/speckit.constitution` — View or update the project constitution
- `/speckit.sync-template` — Apply upstream template updates
- `/skills` — Browse and install skills from the Grid catalog

**Never write code for a new feature without completing steps 1–3 above.**

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Python 3.13 (matches the OXP codebase's `requires-python >=3.13`)
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the OXP API, FastAPI `TestClient`; container checks via `ioc-ce-security-detections/scripts/smoke-container.sh`
- Linux container (`python:3.13-slim-trixie`); developed on macOS
- web-service (single project)
- `/health`, `/metrics` and `/callback` respond < 1 s; 100 events/s sustained (SC-003, SC-004)
- plain HTTP only; callback body cap 1 MiB; event `input`/`output` never logged or echoed; endpoints never trigger an OXP check; no credentials in config or image
- one instance, one check loop, 3 endpoints (`/health`, `/metrics`, `POST /callback`), Dockerfile + docker-compose
- Full-stack environment (feature 003): Docker Compose 2.24+ (`include`, `extends`), GNU Make, Bash (macOS bash 3.2 compatible), shellcheck; Docker Desktop on macOS only (`host.docker.internal`); `docker compose config` checks and `scripts/bash/test-stack.sh` smoke tests
- Full-stack constraints: submodule tracked files never edited; no committed credentials; every `.env` git-ignored; start fails fast naming the missing submodule, credential, port or registry login
<!-- SPECKIT:END -->
