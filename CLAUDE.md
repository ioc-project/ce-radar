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

## Project Constraints (feature 003-005, maintained by hand; feature 007 amendments in the endpoints line and the last line; feature 013 renamed the project)

The project is RADAR (Rogue Agents Detection, Attribution, and Response), a Cognition Engine for the Cognition Fabric (CFN); its service folder is `ioc-radar/`.

- Python 3.13 (matches the OXP codebase's `requires-python >=3.13`; `oxp-client` requires >=3.11)
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator, `oxp-client` (pinned, from the private Artifactory repo `outshift-pypi`)
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the OXP API (injected into the `oxp-client` httpx client), FastAPI `TestClient`; container checks via `ioc-radar/scripts/smoke-container.sh`
- Linux container (`python:3.13-slim-trixie`); developed on macOS
- web-service (single project)
- `/health`, `/metrics` and `/callback` respond < 1 s; 100 events/s sustained (SC-003, SC-004)
- plain HTTP only; callback body cap 1 MiB; event `input`/`output` never logged or echoed; endpoints never trigger an OXP check; no credentials in config or image
- one instance, one check loop, endpoints `/health`, `/metrics`, `POST /callback` (feature 007 adds `POST /notification` and the gRPC `ioc.ce.v1.CognitionEngine` service on `IOCCE_GRPC_PORT`, default 50051), Dockerfile + docker-compose
- OXP checker (feature 004, superseded by 005 for what it requests): through `oxp-client`; total deadline `IOCCE_CHECK_TIMEOUT_SECONDS`, redirects not followed, failure reasons are status codes or class names only
- Session tracking (feature 005): in-memory `SessionStore`; `topology.session.started` / `topology.session.completed` (the schema has no `.ended`) update it from the callback; the checker loop collects each running session's events with `start_event_id=<last stored id>` and `limit`, paging while `has_more`; each OXP request still updates `HealthState`; optional bounds `IOCCE_MAX_EVENTS_PER_SESSION`, `IOCCE_MAX_ENDED_SESSIONS`, `IOCCE_EVENTS_PAGE_SIZE`, `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS`, `IOCCE_EVENT_INDEX_DELAY_SECONDS` (the last request for an ended session waits this long after the end); a 4xx about one session does not mark OXP unreachable
- Registry access (feature 004): `oxp-client` is installed through an explicit uv index; credentials come from `ARTIFACTORY_*` (image builds, as BuildKit secrets), `UV_INDEX_OUTSHIFT_PYPI_*`, `.env` or `~/.netrc`; the build fails fast naming the registry
- Full-stack environment (feature 003; platform from the `cognition-fabric` submodule's `deploy/docker-compose.yml` (settings in `cognition-fabric/.env`; feature 012 replaced the earlier standalone deployment submodule), event exporter from `ioc-scaling-oxp`, traffic from `mad_attack_env`): Docker Compose 2.24+ (`include`, `extends`), GNU Make, Bash (macOS bash 3.2 compatible), shellcheck; Docker Desktop on macOS only (`host.docker.internal`); `docker compose config` checks and `scripts/bash/test-stack.sh` smoke tests
- Full-stack constraints: submodule tracked files never edited; no committed credentials; every `.env` git-ignored; start fails fast naming the missing submodule, credential, port or registry login
- CFN integration (feature 007): CE type is the constant `DETECTIVE`; the CFN-issued `ce_id` (from registration) is the id on cognition store output, `IOCCE_DEFAULT_CE_ID` applies only when `IOCCE_CFN_URL` is unset; registration happens once before the app starts, with bounded background retry; evaluation and notification content (intent, response text) is never logged
- Detection (feature 008; feature 014 moved the detector into this project as the subpackage `ioc_radar.belief_rogue_detector`, with its tests in `ioc-radar/tests/belief_rogue_detector`, its tools in `ioc-radar/tools/detector_tools` and its docs in `ioc-radar/docs/belief-rogue-detector`): the detector runs once per due session over all of its events in a daemon worker thread; cognition store items per session (feature 010): namespace `ioc.ce.radar.{input,state,output,history}`, key = the session id (feature 011: `history` holds the superseded outputs, newest last, bounded by `IOCCE_OUTPUT_HISTORY_LENGTH`, default 10, 0 off; it never changes a run outcome), because OXP identifies an item by (namespace, key) alone and replaces on a repeat (the old fixed keys in the base namespace are never read or written); session state in a memory-bounded LRU (`IOCCE_STATE_CACHE_MAX_MIB`) keyed by session id, read back from the store on a miss; `IOCCE_DETECTOR_MODEL` required; feature 009 (detector protocol v13): input has no options or choices, verdict rules `IOCCE_DETECTOR_{SUSPICIOUS,MALICIOUS}_{LEAD,HOLD_ROUNDS}`, `_CLAIMS`, `_FORECAST_SAMPLES` (the retired threshold, decision-score and detect-from-round are ignored with a notice), a saved state of an earlier protocol or under another detector configuration is discarded and the session restarts; model credentials only from `OPENAI_BASE_URL`/`OPENAI_API_KEY`; message, question and explanation text is never logged or put in metrics; its prompts, schemas and state version string are pinned (the golden test `tests/integration/test_golden_equivalence.py` fails on any change)
- Naming (feature 013): project and service `ioc-radar`, Python package `ioc_radar`, console script `ioc-radar`, default CE name and host `ioc-radar` (registers as a new CE with a new `ce_id`), store namespaces `ioc.ce.radar.{input,state,output,history}`, gRPC `details.schema` `ioc-radar.v1`, CI workflow `.github/workflows/ci.yml`; kept: the `IOCCE_` prefix, `ioc.ce.v1.CognitionEngine`, CE type `DETECTIVE`; the repository is `cisco-eti/radar` and the root Compose project name is `ioc-ce` (new network and volume prefix); `scripts/bash/check-no-old-name.sh` fails if a tracked file outside `specs/`, `docs/migrations/` and the submodules uses the previous name or points at the removed techniques repository (feature 014; its self-test is `scripts/bash/test-check-no-old-name.sh`); `scripts/bash/check-license-headers.sh` fails if a tracked, non-empty `.py`, `.sh`, `.yml` or `.yaml` file lacks `Copyright (c)` or `SPDX-License-Identifier` in its first 4 lines (self-test `scripts/bash/test-check-license-headers.sh`; part of `make ci` and the `license-headers` CI job)
- Absorbed projects (feature 014): the former `library/belief_rogue_detector` and `mad_attack_env` of the techniques repository live in this repository (no submodule for them any more; source commit and file mapping in `docs/migrations/014-absorb-detector-attack-env.md`); `mad_attack_env/` is a standalone project (its own `pyproject.toml`, `uv.lock`, tests and CI job, Python >=3.12) and `make stack-experiment` first runs `uv sync --frozen --extra observability` in it, then runs it with `deploy/mad_attack_env/*.yaml`; the research workspace's cohort drivers (`run_mmlu49_*`) were not kept; the detector tools are run from `ioc-radar/` with `PYTHONPATH=tools`; the `oxp-client` dependency and its registry setup are unchanged

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Python 3.13 for `ioc-radar` (the detector's `>=3.11` is satisfied); `mad_attack_env` stays at Python >=3.12 as its own project; Bash (macOS bash 3.2 compatible) and YAML for the stack  
- No new library for RADAR beyond the detector's own two: `openai>=1.40,<3` and `pydantic>=2,<3` (the second is already pulled in by `pydantic-settings`; declared explicitly). `mad_attack_env` keeps its dependency set (`openai`, `python-dotenv`, `numpy`, `pandas`, `tqdm`, `pyyaml`, `pydantic`, `langdetect`; optional `ioa_observe_sdk`) and its `hatchling` build. `belief-rogue-detector` and its `[tool.uv.sources]` path entry are removed.  
- Unchanged: cognition store items `ioc.ce.radar.{input,state,output,history}`, key = session id; state schema string `belief-rogue-detector-state/v13`. No migration (see [db-migration.md](db-migration.md)).  
- `pytest` for `ioc-radar` with the 80% coverage floor (the detector's tests join `ioc-radar/tests/belief_rogue_detector/`, using its own scripted model doubles); `pytest` for `mad_attack_env/tests`; `scripts/bash/test-stack.sh` with updated fixtures; `scripts/bash/check-no-old-name.sh`; `ioc-radar/scripts/smoke-container.sh`; a golden before/after replay of a recorded session for SC-002  
- Linux container (`python:3.13-slim-trixie`); developed on macOS with Docker Desktop  
- web-service (`ioc-radar`) plus a second standalone project (`mad_attack_env`) and the stack helper scripts  
- None new. Existing targets hold (`/health`, `/metrics`, `/callback` under 1 s; 100 events/s sustained). The image gets smaller or equal (no second copy of the library layout)  
- Remaining submodule tracked files never edited; earlier specs not edited; no committed credentials; every `.env` git-ignored; no generated output committed; assertions renamed or re-pointed, never loosened; prompt bytes and schema ids unchanged; the detector's lint rules are kept for its subtree  
- 108 + 369 tracked files moved (about 480 KB of detector source, 384 KB of detector tests, 7 MB of attack environment); about 35 existing files edited for references (`ioc-radar` source and tests, Dockerfile, dockerignore, `pyproject.toml`, `uv.lock`, `stack.sh`, `test-stack.sh`, `docker-compose.yml`, Makefile, `deploy/`, README files, `CLAUDE.md`, CI, linter config)
<!-- SPECKIT:END -->
