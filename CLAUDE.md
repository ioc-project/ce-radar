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
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the OXP API, FastAPI `TestClient`
- Linux server / container; developed on macOS
- web-service (single project)
- `/health` and `/metrics` respond < 1 s (SC-002); in practice milliseconds since they read memory
- endpoints never trigger a check; checks never overlap; bounded memory during a 24 h outage (SC-005); no redirects followed; no credentials in config
- one instance, one check loop, 2 endpoints, 6 source modules
<!-- SPECKIT:END -->
