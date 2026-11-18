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

## Project Constraints (feature 003-005, maintained by hand; feature 007 amendments in the endpoints line and the last line)

- Python 3.13 (matches the OXP codebase's `requires-python >=3.13`; `oxp-client` requires >=3.11)
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator, `oxp-client` (pinned, from the private Artifactory repo `outshift-pypi`)
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the OXP API (injected into the `oxp-client` httpx client), FastAPI `TestClient`; container checks via `ioc-ce-security-detections/scripts/smoke-container.sh`
- Linux container (`python:3.13-slim-trixie`); developed on macOS
- web-service (single project)
- `/health`, `/metrics` and `/callback` respond < 1 s; 100 events/s sustained (SC-003, SC-004)
- plain HTTP only; callback body cap 1 MiB; event `input`/`output` never logged or echoed; endpoints never trigger an OXP check; no credentials in config or image
- one instance, one check loop, endpoints `/health`, `/metrics`, `POST /callback` (feature 007 adds `POST /notification` and the gRPC `ioc.ce.v1.CognitionEngine` service on `IOCCE_GRPC_PORT`, default 50051), Dockerfile + docker-compose
- OXP checker (feature 004, superseded by 005 for what it requests): through `oxp-client`; total deadline `IOCCE_CHECK_TIMEOUT_SECONDS`, redirects not followed, failure reasons are status codes or class names only
- Session tracking (feature 005): in-memory `SessionStore`; `topology.session.started` / `topology.session.completed` (the schema has no `.ended`) update it from the callback; the checker loop collects each running session's events with `start_event_id=<last stored id>` and `limit`, paging while `has_more`; each OXP request still updates `HealthState`; optional bounds `IOCCE_MAX_EVENTS_PER_SESSION`, `IOCCE_MAX_ENDED_SESSIONS`, `IOCCE_EVENTS_PAGE_SIZE`, `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS`, `IOCCE_EVENT_INDEX_DELAY_SECONDS` (the last request for an ended session waits this long after the end); a 4xx about one session does not mark OXP unreachable
- Registry access (feature 004): `oxp-client` is installed through an explicit uv index; credentials come from `ARTIFACTORY_*` (image builds, as BuildKit secrets), `UV_INDEX_OUTSHIFT_PYPI_*`, `.env` or `~/.netrc`; the build fails fast naming the registry
- Full-stack environment (feature 003; platform from the `ioc-scale-cf-deployment` submodule compose, event exporter from `ioc-scaling-oxp`, traffic from `mad_attack_env`): Docker Compose 2.24+ (`include`, `extends`), GNU Make, Bash (macOS bash 3.2 compatible), shellcheck; Docker Desktop on macOS only (`host.docker.internal`); `docker compose config` checks and `scripts/bash/test-stack.sh` smoke tests
- Full-stack constraints: submodule tracked files never edited; no committed credentials; every `.env` git-ignored; start fails fast naming the missing submodule, credential, port or registry login
- CFN integration (feature 007): CE type is the constant `DETECTIVE`; the CFN-issued `ce_id` (from registration) is the id on cognition store output, `IOCCE_DEFAULT_CE_ID` applies only when `IOCCE_CFN_URL` is unset; registration happens once before the app starts, with bounded background retry; evaluation and notification content (intent, response text) is never logged
- Detection (feature 008): `belief-rogue-detector` (path dependency on the `ioc-governance-security-detections-techniques` submodule) runs once per due session over all of its events in a daemon worker thread; cognition store keys `input`, `state`, `output`; session state in a memory-bounded LRU (`IOCCE_STATE_CACHE_MAX_MIB`) keyed by session id, read back from the store on a miss; `IOCCE_DETECTOR_MODEL` required; model credentials only from `OPENAI_BASE_URL`/`OPENAI_API_KEY`; message, question and explanation text is never logged or put in metrics; rebuild the image after a submodule update

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Python 3.13 (unchanged)  
- existing set plus `belief-rogue-detector` (path dependency on the `ioc-governance-security-detections-techniques/library` submodule; brings `openai>=1.40,<3` and `pydantic>=2`). No new third-party cache library.  
- OXP cognition store through `oxp-client` (`create_store_item`, `list_store_items`); in-process state cache. No database owned by the CE, so no `db-migration.md` (see research R7 for the store-item layout).  
- pytest, pytest-asyncio, `httpx.MockTransport` for OXP, a fake `Detector` (callable double) plus one test against the real library with its scripted model client (`library/tests/scripted.py` pattern), FastAPI `TestClient`  
- Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
- web-service (single project)  
- `/health`, `/metrics`, `/callback`, `/notification`, gRPC `Evaluate` stay < 1 s while a detector run is in progress (SC-006); 100 events/s callback throughput unchanged  
- `detect` is synchronous and calls an LLM (up to minutes), so it runs in a worker thread, never on the event loop; message, question, option and explanation text never logged or put in metrics; credentials (`OPENAI_API_KEY`) only from the environment, never in image or config files; per-session failure isolation  
- one instance, one loop, one `Detector`; sessions processed sequentially as today. Cache limit default 256 MiB.
<!-- SPECKIT:END -->
