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
- Detection (feature 008): `belief-rogue-detector` (path dependency on the `ioc-governance-security-detections-techniques` submodule) runs once per due session over all of its events in a daemon worker thread; cognition store items per session (feature 010): namespace `ioc.ce.security-detections.{input,state,output,history}`, key = the session id (feature 011: `history` holds the superseded outputs, newest last, bounded by `IOCCE_OUTPUT_HISTORY_LENGTH`, default 10, 0 off; it never changes a run outcome), because OXP identifies an item by (namespace, key) alone and replaces on a repeat (the old fixed keys in the base namespace are never read or written); session state in a memory-bounded LRU (`IOCCE_STATE_CACHE_MAX_MIB`) keyed by session id, read back from the store on a miss; `IOCCE_DETECTOR_MODEL` required; feature 009 (detector protocol v13): input has no options or choices, verdict rules `IOCCE_DETECTOR_{SUSPICIOUS,MALICIOUS}_{LEAD,HOLD_ROUNDS}`, `_CLAIMS`, `_FORECAST_SAMPLES` (the retired threshold, decision-score and detect-from-round are ignored with a notice), a saved state of an earlier protocol or under another detector configuration is discarded and the session restarts; model credentials only from `OPENAI_BASE_URL`/`OPENAI_API_KEY`; message, question and explanation text is never logged or put in metrics; rebuild the image after a submodule update

## Interactive demo: `interactive-demo/` (maintained by hand)

- What it is: the Security Detection Demo v2, the offline and interactive demo of the Rogue Detector on teams of LLM agents. Recorded debates (Reasoning Team, Coding Team) and the detector's offline predictions; **Start investigation** plays the detection back, **Explain this to me** opens 3 slides; presenter settings at `/settings`. User docs: `interactive-demo/README.md`.
- Provenance: an exact copy of `security-detection-demo-v2/` from `ioc-governance-security-detections-v1`, branch `security-detection-demo-v2`, commit `7ace0b2` (the commit that added it there). Only `README.md` was adapted (title, `cd` paths, the v1 live link and Deploy section removed) and `frontend/.gitignore` added (the root `.gitignore` covers neither `node_modules/` nor `dist/`). Change it only to sync it with v1.
- Relation to the CE: none at runtime. It does not call the CE or OXP, is not in CI and has no spec under `specs/`. It is the look-and-feel reference (stack, stylesheet, components, code style) for the UI on the online detector output, branch `ce-frontend` (`frontend/`).
- Stack and style: React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 strict; named function exports; `ioc-*` classes in `frontend/src/styles/index.css`. Colours always follow the detector's label: green honest, yellow infected, red manipulator.
- Run: `cd interactive-demo/frontend && npm install && npm start` (http://localhost:8001; `VITE_APP_CLIENT_PORT` to change it); `npm run build` type-checks and builds to `dist/`. No backend, login or environment variables. The 404 on `/runtime-config.js` in the console is expected: the file is optional.
- Not deployed from this repo: GitHub Pages publishes it from v1, and `public/CNAME` belongs to that site.

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Python 3.13 (unchanged)  
- unchanged (`oxp-client` `create_store_item` / `list_store_items`)  
- the OXP cognition store (owned by OXP). A new namespace in the same table, no schema change; the value column is `JSONB` and the request model types `value` as `JsonValue`, so an array is accepted (verified in `ioc-scaling-oxp`). `db-migration.md` records a no-op migration.  
- pytest; `FakeStore` (`tests/detection_fakes.py`) and the fake OXP (`tests/fake_oxp.py`) already replace on `(namespace, key)`; `scripts/bash/test-stack.sh` for the helper  
- Linux container (`python:3.13-slim-trixie`), developed on macOS (unchanged)  
- web-service (single project) plus the stack helper scripts  
- unchanged; at most two extra store reads and one extra write per detector run, each within `IOCCE_CHECK_TIMEOUT_SECONDS`  
- metric labels become four fixed kinds (never the session id); no result, message or question text in logs or metrics; the namespace and `ce_id` rules of features 007 and 010 are unchanged; the existing `input`, `state` and `output` items, their order and their content are unchanged  
- touches `config.py`, `store.py`, `metrics.py`, `detection/service.py`, `scripts/bash/stack.sh`, `Makefile`, `docker-compose.yml`, `.env.example`, about 6 test files, 5 docs
<!-- SPECKIT:END -->
