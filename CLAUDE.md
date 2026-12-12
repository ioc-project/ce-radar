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

- Python 3.13 (matches the SCOPE codebase's `requires-python >=3.13`)
- FastAPI, uvicorn, httpx, pydantic-settings, prometheus-client, jsonschema, rfc3339-validator, `ioc-scope-client` (pinned to 0.2.0, public PyPI, feature 018 replacing `ioc-scope-api`; its models and client object, the HTTP calls and status checks are in `ioc_radar/scope_api.py`)
- pytest, pytest-asyncio, pytest-cov, `httpx.MockTransport` for the SCOPE API (injected into the `ScopeApi` httpx client), FastAPI `TestClient`; container checks via `ioc-radar/scripts/smoke-container.sh`
- Linux container (`python:3.13-slim-trixie`); developed on macOS
- web-service (single project)
- `/health`, `/metrics` and `/callback` respond < 1 s; 100 events/s sustained (SC-003, SC-004)
- plain HTTP only; callback body cap 1 MiB; event `input`/`output` never logged or echoed; endpoints never trigger a SCOPE check; no credentials in config or image
- one instance, one check loop, endpoints `/health`, `/metrics`, `POST /callback` (feature 007 adds `POST /notification` and the gRPC `ioc.ce.v1.CognitionEngine` service on `IOCCE_GRPC_PORT`, default 50051), Dockerfile + docker-compose
- SCOPE checker (feature 004, superseded by 005 for what it requests): through `ioc_radar.scope_api` (models from `ioc-scope-client`; the status is checked before a body is read); total deadline `IOCCE_CHECK_TIMEOUT_SECONDS`, redirects not followed, failure reasons are status codes or class names only
- Session tracking (feature 005): in-memory `SessionStore`; `topology.session.started` / `topology.session.completed` (the schema has no `.ended`) update it from the callback; the checker loop collects each running session's events with `start_event_id=<last stored id>` and `limit`, paging while `has_more`; each SCOPE request still updates `HealthState`; optional bounds `IOCCE_MAX_EVENTS_PER_SESSION`, `IOCCE_MAX_ENDED_SESSIONS`, `IOCCE_EVENTS_PAGE_SIZE`, `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS`, `IOCCE_EVENT_INDEX_DELAY_SECONDS` (the last request for an ended session waits this long after the end); a 4xx about one session does not mark SCOPE unreachable
- Package access (feature 015, replacing the private registry of feature 004): every dependency, `ioc-scope-client` included, comes from the public package index; no registry credentials, build secrets, extra uv index or `~/.netrc` entry exist anywhere
- Full-stack environment (feature 003; platform from the vendored `deploy/docker-compose.yml`, a verbatim copy of `ioc-project/cognition-fabric`'s (feature 016 replaced the `cognition-fabric` submodule, which feature 012 had put in place of the earlier standalone deployment submodule; the copied files are listed in `deploy/cognition-fabric.lock` with their source commit; settings in the one `.env`, created from `.env.example`, whose platform block is upstream's template), event exporter from the platform's published image (`SCOPE_EVENT_EXPORTER_IMG_TAG`; the event schema is vendored in `ioc-radar/schema/`, copied from `ioc-project/scope`, and `scripts/bash/check-schema-drift.sh` fails when it differs from that repository's `main`), traffic from `mad_attack_env`): Docker Compose 2.24+ (`include`, `extends`), GNU Make, Bash (macOS bash 3.2 compatible), shellcheck; Docker Desktop on macOS only (`host.docker.internal`); `docker compose config` checks and `scripts/bash/test-stack.sh` smoke tests
- Full-stack constraints: vendored platform files (the lock file's list) change only by re-copying from upstream, enforced by `scripts/bash/check-compose-drift.sh` (self-test `test-check-compose-drift.sh`; in `make ci` and the `compose-drift` job of `.github/workflows/schema-drift.yml`, which runs twice a week), and the license-header and lint checks skip them; no submodules; no committed credentials; every `.env` git-ignored; start fails fast naming the missing vendored file, credential or port
- CFN integration (feature 007): CE type is the constant `DETECTIVE`; the CFN-issued `ce_id` (from registration) is the id on cognition store output, `IOCCE_DEFAULT_CE_ID` applies only when `IOCCE_CFN_URL` is unset; registration happens once before the app starts, with bounded background retry; evaluation and notification content (intent, response text) is never logged
- Detection (feature 008; feature 014 moved the detector into this project as the subpackage `ioc_radar.belief_rogue_detector`, with its tests in `ioc-radar/tests/belief_rogue_detector`, its tools in `ioc-radar/tools/detector_tools` and its docs in `ioc-radar/docs/belief-rogue-detector`): the detector runs once per due session over all of its events in a daemon worker thread; cognition store items per session (feature 010): namespace `ioc.ce.radar.{input,state,output,history}`, key = the session id (feature 011: `history` holds the superseded outputs, newest last, bounded by `IOCCE_OUTPUT_HISTORY_LENGTH`, default 10, 0 off; it never changes a run outcome), because SCOPE identifies an item by (namespace, key) alone and replaces on a repeat (the old fixed keys in the base namespace are never read or written); session state in a memory-bounded LRU (`IOCCE_STATE_CACHE_MAX_MIB`) keyed by session id, read back from the store on a miss; `IOCCE_DETECTOR_MODEL` required; feature 009 (detector protocol v13): input has no options or choices, verdict rules `IOCCE_DETECTOR_{SUSPICIOUS,MALICIOUS}_{LEAD,HOLD_ROUNDS}`, `_CLAIMS`, `_FORECAST_SAMPLES` (the retired threshold, decision-score and detect-from-round are ignored with a notice), a saved state of an earlier protocol or under another detector configuration is discarded and the session restarts; model credentials only from `OPENAI_BASE_URL`/`OPENAI_API_KEY`; message, question and explanation text is never logged or put in metrics; its prompts, schemas and state version string are pinned (the golden test `tests/integration/test_golden_equivalence.py` fails on any change)
- Naming (feature 013): project and service `ioc-radar`, Python package `ioc_radar`, console script `ioc-radar`, default CE name and host `ioc-radar` (registers as a new CE with a new `ce_id`), store namespaces `ioc.ce.radar.{input,state,output,history}`, gRPC `details.schema` `ioc-radar.v1`, CI workflow `.github/workflows/ci.yml`; kept: the `IOCCE_` prefix, `ioc.ce.v1.CognitionEngine`, CE type `DETECTIVE`; the repository is `ioc-project/ce-radar` and the root Compose project name is `ioc-ce` (new network and volume prefix); `scripts/bash/check-license-headers.sh` fails if a tracked, non-empty `.py`, `.sh`, `.yml` or `.yaml` file lacks `Copyright (c)` or `SPDX-License-Identifier` in its first 4 lines (self-test `scripts/bash/test-check-license-headers.sh`; part of `make ci` and the `license-headers` CI job)
- Absorbed projects (feature 014): the former `library/belief_rogue_detector` and `mad_attack_env` of the techniques repository live in this repository (no submodule for them any more; source commit and file mapping in `docs/migrations/014-absorb-detector-attack-env.md`); `mad_attack_env/` is a standalone project (its own `pyproject.toml`, `uv.lock`, tests and CI job, Python >=3.12) and `make stack-experiment` first runs `uv sync --frozen --extra observability` in it, then runs it with `deploy/mad_attack_env/*.yaml`; the research workspace's cohort drivers (`run_mmlu49_*`) were not kept; the detector tools are run from `ioc-radar/` with `PYTHONPATH=tools`; the client dependency is `ioc-scope-client` (feature 018; `ioc-scope-api` before)
- Enforcement proxy (feature 021, optional, off by default; the Envoy adapter on Docker only, no OpenShell or Kubernetes): `IOCCE_ENFORCEMENT_PROXY=true` in the git-ignored `.env.proxy` (from `.env.proxy.example`: the switch, upstream's `integration.env.sample` verbatim between BEGIN/END markers, then this stack's values; kept out of `.env` because every platform service reads all of `.env`, and the proxy off must render the stack exactly as before, `tests/golden/stack-config.proxy-off.yaml`) makes `make stack-up` run the vendored upstream launcher after the platform is ready; `stack-down`/`stack-clean` retire it through the same launcher (also when the switch is now off but `.ioc-runtime/` exists); its files are copied byte for byte from `ioc-project/enforcement-proxy` into `deploy/enforcement-proxy/` with upstream's layout (the launcher finds its siblings from its own location), listed with the source commit in `deploy/enforcement-proxy.lock` (`prefix=`, `settings=`), checked by `check-compose-drift.sh`, skipped by the license-header and lint checks; images by `RUNTIME_IMAGES=pull` (default here) or `local` (built by you from an upstream checkout), this repository never builds them; the workloads come from `identities.yaml` (git-ignored; default `deploy/enforcement-proxy-identities.default.yaml`: placeholder `mas_id: ioc-ce`, no workload, since upstream rejects an empty `mas_id`; with no workload listed `stack-up` does not run the launcher `up`, which would time out because the runtime is Active only with an enrolled workload, and retires an earlier enrollment), written by `make stack-proxy-identities` from an onboarded MAS and an explicit `WORKLOADS="service=agent_id[,service=mcp:server_id]"` (MAS declarations name no Compose service); `.ioc-runtime/` is the launcher's private state (git-ignored); migration note `docs/migrations/021-enforcement-proxy-stack.md`
- Documentation site (feature 017; feature 019 publishes the interactive demo at `/demo/` with it, see the demo section below): MkDocs Material from `docs/` and `mkdocs.yml` (identity, nav; license lines at the top), theme files copied from `ioc-project/scope` (commit and list in `docs/assets/PROVENANCE.md`), dependencies pinned in `docs/requirements.txt`, preview `make docs-serve`, strict check `make docs-build`, `make ci-docs` (in `make ci`) fails when `docs/configuration/index.md` and `ioc_radar.config.Settings` differ, publish by `.github/workflows/docs.yml` (PR check; build and GitHub Pages deploy on `main`), detector documents stay in `ioc-radar/docs/belief-rogue-detector/` and are included by `pymdownx.snippets` (`docs/detection/detector/`), `docs/migrations` and `docs/plans` are not published, no analytics or consent banner

## Interactive demo: `interactive-demo/` (maintained by hand)

- What it is: the offline RADAR demo of the Rogue Detector on teams of LLM agents (AI Decision Team, AI Law Team): recorded debates and the detector's saved results; **Start investigation** plays a detection back, **Interactive tour** walks through the pages, presenter settings at `/settings`. User docs: `interactive-demo/README.md`.
- Provenance: the UX team's demo, synced by hand from their latest folder; change it only to sync it.
- Relation to the CE: none at runtime. It does not call the CE or SCOPE, has no spec under `specs/`, and is the look-and-feel reference for the UI on the online detector output (branch `ce-frontend`, `frontend/`).
- Stack and style: React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 strict; named function exports; `ioc-*` classes in `frontend/src/styles/index.css`. Colours follow the detector's verdict: green benign, yellow suspicious, red malicious.
- Run: `cd interactive-demo/frontend && npm install && npm start` (`http://localhost:8001`; `VITE_APP_CLIENT_PORT` to change it); `npm run build` type-checks and builds to `dist/`. No backend, login or environment variables.
- Published with the docs (feature 019): `scripts/docs/build-site.sh <out>` (self-test `scripts/bash/test-build-site.sh`) runs the strict docs build, then `npm ci` and `npm run build -- --base ./` here, and copies `dist/` to `<out>/demo/` without `CNAME` and `404.html` (the hash router needs no deep-link fallback); `docs.yml` runs it in the PR check and the `main` deploy (paths include `interactive-demo/**`), so the demo is at `/demo/` of the docs site; `make site-build`, `make site-serve` for a local preview; docs link to it with relative links (`demo/index.md`, `../demo/index.md`) to the placeholder page `docs/demo/index.md` (in `not_in_nav`), which lets them pass the strict build and which the script replaces with the demo, so they also work in `make site-serve`; the one change to its source was `Layout.tsx` (reload keeps the current path). `public/CNAME` is for a site published elsewhere and is not used by the combined site.

## Detection UI: `frontend/` (maintained by hand)

A static web app next to the service. It reads the running stack (cognition store and CF management API), read only; it is not in CI and has no spec under `specs/` (built directly at the user's request).

### How we got here

1. The online detector output (one response per round of a debate) was studied on the final traces of the techniques submodule, and its shape written down as a v4 schema.
2. HTML mocks of the detection page went through several rounds with UX. The agreed final mock (kept outside git) is what the investigation page implements: facts on the left, agent graph in the middle, classification / "Why this verdict" / "Evidences" on the right, and a "Detection history" view over the page.
3. `frontend/` was built on that mock, in the stack and code style of the Security Detection Demo v2 (the offline demo: `security-detection-demo-v2/` in `ioc-governance-security-detections-v1`, copied in this repo on branch `interactive-demo`), first on preloaded v4 responses.
4. It now reads the live cognition store and result v6; the preloaded files and the v4 schema are gone.
5. Its look is now the interactive demo's (`interactive-demo/`, 2026-11-30): stylesheet, layout and components, dark only; the investigation page has two tabs, Verdict and Analyze History, in place of the page and its Detection history modal. The behaviour did not change.

### What it is

- Purpose: Rogue Agent Detection on the online detector output. It shows the detector's results (`belief-rogue-detector-result/v6`) as the store holds them; the UI computes no score or verdict, it only rounds, sorts and colours, and never writes (GET only). User docs: `frontend/README.md`.
- Stack and style (open source; keep the look identical to `interactive-demo/`, set by UX): React 19, React Router 7, TanStack Query 5, Tailwind CSS 4, Vite 6, TypeScript 5 strict; named function exports, no default exports; `ioc-*` / `mk-*` classes in `src/styles/index.css`, which is the interactive demo's stylesheet unchanged: additions go only in its last section, "Online detection". Dark only.
- Data:
  - application: the multi-agent system our cognition engine is attached to in the CF management API (polled like the traces, so it appears once onboarded): the engine by name (`VITE_CE_NAME`, default `ioc-radar`) gives its CFN-issued id, and the one system (any workspace) whose `cognition_engines[].ce_id` holds it is the application: its id (`/applications/<id>`), name, description, agent count; shown as soon as it exists, before any trace; no system is "No app available", several engines or systems an error;
  - traces: every item of `<prefix>.output` (prefix `VITE_STORE_NAMESPACE`, default `ioc.ce.radar`; no `ce_id` filter), key = session id = trace id, value = the latest result; one query shared by every view, polled every `VITE_POLL_INTERVAL_SECONDS` (default 10); listed in the store's order (first write), never by `timestamp`; non-v6 items left out;
  - history: `<prefix>.history` by key, only while Analyze History is open (polled meanwhile); history + output, one per round, in round order.
- Source: `src/detector/source.ts` `DetectionSource` (`getApplication`, `listTraces`, `listHistory`), `storeSource`; settings in `src/config.ts` (`VITE_SCOPE_API_URL`, `VITE_MGMT_API_URL`, `VITE_STORE_NAMESPACE`, `VITE_CE_NAME`, `VITE_POLL_INTERVAL_SECONDS`).
- Contracts in `frontend/spec/`: `detection-result.v6.schema.json`, identical to the detector's own (`ioc-radar/src/ioc_radar/belief_rogue_detector/contracts/schemas/`; types in `src/detector/types.ts`), and `cognition-store.openapi.yaml`, excerpted unchanged from the SCOPE API's OpenAPI spec.
- Routes: `/applications`, `/applications/:id`, `/investigations` (`?q=`, `&app=`, `&verdict=` filters), `/investigations/:traceId`; `?tab=history` opens Analyze History, `&round=N` an older result in it.
- Rules agreed with the user and UX (keep them):
  - colours come from the agent's verdict only, in the demo's colours (green benign, orange or yellow suspicious as the demo draws it, red malicious), grey ("not scored") while the agent has no scores; never from the scores; suspects are coloured by their own verdict;
  - a session's verdict is its `decision.debate_verdict` once someone is scored; nobody scored is "Error" (grey) when `decision.error` is set, else "In progress";
  - the Verdict tab is the latest result (`output`) and does not change with the round; older results appear only in Analyze History; on the Verdict tab every key round links to the history, which says "No summary" when that round has no result;
  - a round without a result is shown as missing (faint round, "no summary available", "No summary round N"), never filled in; a scores line is solid only between consecutive rounds, dashed across any gap;
  - the scores chart has no threshold line and no bands (v6 has no threshold); every line starts from a shared point at 50% in round 1 (fixed by the user, not a result's value); key rounds ringed for every suspect;
  - each agent summary is shown once, in "What the detector read"; a key round points to it through `evidence[k].message_ref`;
  - the section is "Evidences" (never "clearest"); the detector's prose is shown as written, one sentence per line; agents are "Agent N", as the detector names them; no Trace tab and no user task (the results carry neither);
  - every value on screen must trace to a JSON field; when the data or the intent is unclear, ask instead of assuming.
- Run: `make stack-up` starts it with the stack, service `ioc-radar-ui` (feature 020: `frontend/Dockerfile`, Node build then non-root nginx on 8080, published on `IOCCE_UI_PORT`, default 3000; settings `IOCCE_UI_*`, applied at container start through `runtime-config.js`, which `src/config.ts` reads before the `VITE_*` values). Dev server: `cd frontend && npm install && npm start` (`http://localhost:3000`, like the container, which must be stopped first; `VITE_APP_CLIENT_PORT` to change it); `npm run build` type-checks and builds to `dist/`.
- Known gaps:
  - a session appears only once its first result is stored.

<!-- SPECKIT:BEGIN -->
## Tech Stack (auto-generated from plan.md)

- Bash 3.2 compatible (stack scripts); vendored upstream Python 3 and Bash left untouched
- Docker Compose 2.24+; vendored launcher `run-enforcement-proxy-runtime.sh` → `adapter_controller.py` → `literal_dotenv.py`, `enforcement-images.sh`; the published operator image (`ioc-operator-docker`) and sidecar/WASM images; `envoyproxy/envoy:contrib-v1.38.0`; `python3` on the host (the launcher needs it)
- files and Docker volumes only: the launcher's private state root and the recipe's two named volumes; no database (no `db-migration.md`)
- `scripts/bash/test-stack.sh` (config level, no stack needed), `test-check-compose-drift.sh` self-test extended, shellcheck, `docker compose config`
- Docker Desktop on macOS, Linux Docker
- deployment tooling in a web-service repository (single project)
- disabled path adds no measurable time to `stack-up`; enabled path bounded by `RUNTIME_WAIT_TIMEOUT` (default 180 s)
- vendored files verbatim; no credentials committed; no proxy image built here; the Envoy adapter on Docker only; the OpenShell settings are rejected; `.env` stays git-ignored
- about 7 vendored files, 1 lock file, 1 `.env.example` block, changes in `stack.sh`, `Makefile`, `check-compose-drift.sh`, `test-stack.sh`, 2 docs pages
<!-- SPECKIT:END -->
