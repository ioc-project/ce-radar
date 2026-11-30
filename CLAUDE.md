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

- Python 3.13 (matches the SCOPE codebase's `requires-python >=3.13`; `ioc-scope-api` requires >=3.13)
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator, `ioc-scope-api` (pinned to 1.2.0, public PyPI; its types only, the HTTP calls are in `ioc_radar/scope_api.py`)
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the SCOPE API (injected into the `ScopeApi` httpx client), FastAPI `TestClient`; container checks via `ioc-radar/scripts/smoke-container.sh`
- Linux container (`python:3.13-slim-trixie`); developed on macOS
- web-service (single project)
- `/health`, `/metrics` and `/callback` respond < 1 s; 100 events/s sustained (SC-003, SC-004)
- plain HTTP only; callback body cap 1 MiB; event `input`/`output` never logged or echoed; endpoints never trigger a SCOPE check; no credentials in config or image
- one instance, one check loop, endpoints `/health`, `/metrics`, `POST /callback` (feature 007 adds `POST /notification` and the gRPC `ioc.ce.v1.CognitionEngine` service on `IOCCE_GRPC_PORT`, default 50051), Dockerfile + docker-compose
- SCOPE checker (feature 004, superseded by 005 for what it requests): through `ioc_radar.scope_api` (types from `ioc-scope-api`); total deadline `IOCCE_CHECK_TIMEOUT_SECONDS`, redirects not followed, failure reasons are status codes or class names only
- Session tracking (feature 005): in-memory `SessionStore`; `topology.session.started` / `topology.session.completed` (the schema has no `.ended`) update it from the callback; the checker loop collects each running session's events with `start_event_id=<last stored id>` and `limit`, paging while `has_more`; each SCOPE request still updates `HealthState`; optional bounds `IOCCE_MAX_EVENTS_PER_SESSION`, `IOCCE_MAX_ENDED_SESSIONS`, `IOCCE_EVENTS_PAGE_SIZE`, `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS`, `IOCCE_EVENT_INDEX_DELAY_SECONDS` (the last request for an ended session waits this long after the end); a 4xx about one session does not mark SCOPE unreachable
- Package access (feature 015, replacing the private registry of feature 004): every dependency, `ioc-scope-api` included, comes from the public package index; no registry credentials, build secrets, extra uv index or `~/.netrc` entry exist anywhere, and `scripts/bash/check-no-old-name.sh` fails if one comes back
- Full-stack environment (feature 003; platform from the vendored `deploy/docker-compose.yml`, a verbatim copy of `ioc-project/cognition-fabric`'s (feature 016 replaced the `cognition-fabric` submodule, which feature 012 had put in place of the earlier standalone deployment submodule; the copied files are listed in `deploy/cognition-fabric.lock` with their source commit; settings in the one `.env`, created from `.env.example`, whose platform block is upstream's template), event exporter from the platform's published image (`SCOPE_EVENT_EXPORTER_IMG_TAG`; the event schema is vendored in `ioc-radar/schema/`, copied from `ioc-project/scope`, and `scripts/bash/check-schema-drift.sh` fails when it differs from that repository's `main`), traffic from `mad_attack_env`): Docker Compose 2.24+ (`include`, `extends`), GNU Make, Bash (macOS bash 3.2 compatible), shellcheck; Docker Desktop on macOS only (`host.docker.internal`); `docker compose config` checks and `scripts/bash/test-stack.sh` smoke tests
- Full-stack constraints: vendored platform files (the lock file's list) change only by re-copying from upstream, enforced by `scripts/bash/check-compose-drift.sh` (self-test `test-check-compose-drift.sh`; in `make ci` and the `compose-drift` job of `.github/workflows/schema-drift.yml`, which runs twice a week), and the license-header, old-name and lint checks skip them; no submodules; no committed credentials; every `.env` git-ignored; start fails fast naming the missing vendored file, credential or port
- CFN integration (feature 007): CE type is the constant `DETECTIVE`; the CFN-issued `ce_id` (from registration) is the id on cognition store output, `IOCCE_DEFAULT_CE_ID` applies only when `IOCCE_CFN_URL` is unset; registration happens once before the app starts, with bounded background retry; evaluation and notification content (intent, response text) is never logged
- Detection (feature 008; feature 014 moved the detector into this project as the subpackage `ioc_radar.belief_rogue_detector`, with its tests in `ioc-radar/tests/belief_rogue_detector`, its tools in `ioc-radar/tools/detector_tools` and its docs in `ioc-radar/docs/belief-rogue-detector`): the detector runs once per due session over all of its events in a daemon worker thread; cognition store items per session (feature 010): namespace `ioc.ce.radar.{input,state,output,history}`, key = the session id (feature 011: `history` holds the superseded outputs, newest last, bounded by `IOCCE_OUTPUT_HISTORY_LENGTH`, default 10, 0 off; it never changes a run outcome), because SCOPE identifies an item by (namespace, key) alone and replaces on a repeat (the old fixed keys in the base namespace are never read or written); session state in a memory-bounded LRU (`IOCCE_STATE_CACHE_MAX_MIB`) keyed by session id, read back from the store on a miss; `IOCCE_DETECTOR_MODEL` required; feature 009 (detector protocol v13): input has no options or choices, verdict rules `IOCCE_DETECTOR_{SUSPICIOUS,MALICIOUS}_{LEAD,HOLD_ROUNDS}`, `_CLAIMS`, `_FORECAST_SAMPLES` (the retired threshold, decision-score and detect-from-round are ignored with a notice), a saved state of an earlier protocol or under another detector configuration is discarded and the session restarts; model credentials only from `OPENAI_BASE_URL`/`OPENAI_API_KEY`; message, question and explanation text is never logged or put in metrics; its prompts, schemas and state version string are pinned (the golden test `tests/integration/test_golden_equivalence.py` fails on any change)
- Naming (feature 013): project and service `ioc-radar`, Python package `ioc_radar`, console script `ioc-radar`, default CE name and host `ioc-radar` (registers as a new CE with a new `ce_id`), store namespaces `ioc.ce.radar.{input,state,output,history}`, gRPC `details.schema` `ioc-radar.v1`, CI workflow `.github/workflows/ci.yml`; kept: the `IOCCE_` prefix, `ioc.ce.v1.CognitionEngine`, CE type `DETECTIVE`; the repository is `cisco-eti/radar` and the root Compose project name is `ioc-ce` (new network and volume prefix); `scripts/bash/check-no-old-name.sh` fails if a tracked file outside `specs/`, `docs/migrations/` and the vendored platform files uses the previous name or points at the removed techniques repository (feature 014; its self-test is `scripts/bash/test-check-no-old-name.sh`); `scripts/bash/check-license-headers.sh` fails if a tracked, non-empty `.py`, `.sh`, `.yml` or `.yaml` file lacks `Copyright (c)` or `SPDX-License-Identifier` in its first 4 lines (self-test `scripts/bash/test-check-license-headers.sh`; part of `make ci` and the `license-headers` CI job)
- Absorbed projects (feature 014): the former `library/belief_rogue_detector` and `mad_attack_env` of the techniques repository live in this repository (no submodule for them any more; source commit and file mapping in `docs/migrations/014-absorb-detector-attack-env.md`); `mad_attack_env/` is a standalone project (its own `pyproject.toml`, `uv.lock`, tests and CI job, Python >=3.12) and `make stack-experiment` first runs `uv sync --frozen --extra observability` in it, then runs it with `deploy/mad_attack_env/*.yaml`; the research workspace's cohort drivers (`run_mmlu49_*`) were not kept; the detector tools are run from `ioc-radar/` with `PYTHONPATH=tools`; the client dependency is `ioc-scope-api` (feature 015)
- Documentation site (feature 017): MkDocs Material from `docs/` and `mkdocs.yml` (identity, nav; license lines at the top), theme files copied from `ioc-project/scope` (commit and list in `docs/assets/PROVENANCE.md`), dependencies pinned in `docs/requirements.txt`, preview `make docs-serve`, strict check `make docs-build`, `make ci-docs` (in `make ci`) fails when `docs/configuration/index.md` and `ioc_radar.config.Settings` differ, publish by `.github/workflows/docs.yml` (PR check; build and GitHub Pages deploy on `main`), detector documents stay in `ioc-radar/docs/belief-rogue-detector/` and are included by `pymdownx.snippets` (`docs/detection/detector/`), `docs/migrations` and `docs/plans` are not published, no analytics or consent banner

## Interactive demo: `interactive-demo/` (maintained by hand)

- What it is: the Security Detection Demo v2, the offline and interactive demo of the Rogue Detector on teams of LLM agents. Recorded debates (Reasoning Team, Coding Team) and the detector's offline predictions; **Start investigation** plays the detection back, **Explain this to me** opens 3 slides; presenter settings at `/settings`. User docs: `interactive-demo/README.md`.
- Provenance: an exact copy of `security-detection-demo-v2/` from `ioc-governance-security-detections-v1`, branch `security-detection-demo-v2`, commit `7ace0b2` (the commit that added it there). Only `README.md` was adapted (title, `cd` paths, the v1 live link and Deploy section removed) and `frontend/.gitignore` added (the root `.gitignore` covers neither `node_modules/` nor `dist/`). Change it only to sync it with v1.
- Relation to the CE: none at runtime. It does not call the CE or OXP, is not in CI and has no spec under `specs/`. It is the look-and-feel reference (stack, stylesheet, components, code style) for the UI on the online detector output, branch `ce-frontend` (`frontend/`).
- Stack and style: React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 strict; named function exports; `ioc-*` classes in `frontend/src/styles/index.css`. Colours always follow the detector's label: green honest, yellow infected, red manipulator.
- Run: `cd interactive-demo/frontend && npm install && npm start` (http://localhost:8001; `VITE_APP_CLIENT_PORT` to change it); `npm run build` type-checks and builds to `dist/`. No backend, login or environment variables. The 404 on `/runtime-config.js` in the console is expected: the file is optional.
- Not deployed from this repo: GitHub Pages publishes it from v1, and `public/CNAME` belongs to that site.

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Markdown, YAML, Jinja2 (theme overrides), CSS; Bash (macOS bash 3.2 compatible); one Python 3.13 helper script (the service's interpreter, run through `uv`)
- `mkdocs` and `mkdocs-material` (versions pinned in `docs/requirements.txt`; material pinned to the version the copied overrides were written against, 9.7.7, as the SCOPE overrides state), `pymdown-extensions` (pulled in by material); GitHub actions `checkout`, `setup-python`, `upload-pages-artifact`, `deploy-pages` pinned by commit SHA as in SCOPE's workflow; `uv` (already used by `ci.yml`)
- `mkdocs build --strict` (broken links, anchors, omitted files are errors); the config-reference check with a Bash self-test (`scripts/bash/test-check-config-reference.sh`, same pattern as `test-check-license-headers.sh`); existing license-header, old-name, markdown and yaml lint checks; a manual visual comparison with the SCOPE site (SC-006)
- Static site on GitHub Pages; built on `ubuntu-latest` (deploy) and the repository's ARC runner group (pull-request check, like `ci.yml`); previewed on macOS and Linux
- documentation site added to an existing single-project web-service repository
- site update visible within 10 minutes of merge (SC-001); `make docs-build` under 1 minute locally
- `make ci` stays free of network use for the new check (the existing `ci-schema` and `ci-compose` are unchanged); no credentials, no submodules; every action pinned by SHA; the new workflow, scripts and YAML carry the license header; no use of the previous project name; no copy of SCOPE's analytics identifier
- about 30 pages, 1 to 3 SVG diagrams, 6 copied theme files, 1 workflow, 1 check script plus its self-test, 3 Makefile targets
<!-- SPECKIT:END -->
