# IoC CE RADAR

Workspace for RADAR (Rogue Agents Detection, Attribution, and Response), the Cognition Engine (CE) side of IoC governance security detections. Its service is `ioc-radar`. The workspace holds the service that receives runtime events from the SCOPE event exporter and watches the SCOPE API, plus the full-stack local environment that runs it with the Cognition Fabric platform.

## Repository layout

| Path | What it is |
|------|------------|
| [`ioc-radar/`](ioc-radar/README.md) | The application in this repo (its event schema, `schema/`, is copied from the SCOPE repository and checked against it in CI): a FastAPI service (Python 3.13, uv), including the rogue-agent detector (`ioc_radar.belief_rogue_detector`). Dockerfile and docker-compose included. |
| [`frontend/`](frontend/README.md) | Rogue Agent Detection: web UI for the online detector's responses (agent graph, classification, evidences, detection history). React, Vite. |
| [`mad_attack_env/`](mad_attack_env/README.md) | Multi-agent debate generator and attack runner (Python 3.12, uv). Produces the benign and attacked traffic the full stack feeds to the CE. A standalone project with its own tests. |
| `deploy/cognition-fabric`, `deploy/enforcement-proxy` (submodules) | Git submodules of the Cognition Fabric platform (compose file, the files it mounts or builds, its settings template) and of the enforcement proxy (launcher, runtime recipe, samples), pinned by commit. See [Platform and proxy submodules](#platform-and-proxy-submodules). |
| `docker-compose.yml`, `deploy/`, `.env.example`, `scripts/bash/stack.sh` | The [full-stack local environment](#full-stack-local-environment): root compose file, collector config and compose overrides, exporter rules, and the script behind `make stack-*`. |
| [`specs/`](specs/) | Feature specs (spec, plan, research, contracts, tasks) for each feature. |
| [`docs/plans/`](docs/plans/) | Living docs: [constitution](docs/plans/CONSTITUTION.md), [architecture](docs/plans/ARCHITECTURE.md), [testing](docs/plans/TESTING.md), [specs conventions](docs/plans/SPECS.md). |
| `.specify/`, `.claude/`, `.agents/`, `.cursor/` | Spec-kit templates and generated agent skills. |
| `.github/workflows/` | CI (see below). |

## The service

`ioc-radar` is a small HTTP service with three endpoints:

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Service liveness plus the latest SCOPE API check result (`reachable`, `unreachable` or `unknown`). |
| `GET /metrics` | Prometheus metrics. |
| `POST /callback` | Receives realtime client events from the SCOPE event exporter, validated against `realtime-client-event.schema.json`. Invalid bodies get a specific 400, 413, 415 or 422. Events are logged and counted, not stored. |

In the background it calls the SCOPE API's `/healthz` every 30 seconds by default. It is plain HTTP only, with no TLS and no `/docs`.

### Quick start

Local:

```bash
cd ioc-radar
cp .env.example .env        # set IOCCE_SCOPE_API_BASE_URL
uv sync
uv run ioc-radar
```

Container (builds from the repository root, so the schema is baked into the image):

```bash
cd ioc-radar
export IOCCE_SCOPE_API_BASE_URL=http://host.docker.internal:8000
docker compose up --build
```

The event exporter's shipped config posts to `http://localhost:9100/callback`, while the service listens on 8080 by default. Run with `IOCCE_PORT=9100` to receive its events without changing the exporter.

Configuration, status codes and container details are in the [service README](ioc-radar/README.md).

### Development

```bash
cd ioc-radar
uv run pytest --cov=ioc_radar
uv run ruff check . && uv run ruff format --check .
uv run mypy              # strict
./scripts/smoke-container.sh   # builds and exercises the container (needs Docker)
```

## The detection UI

`frontend/` shows the detector's verdicts and their history, read only, at `http://localhost:3000`: started by `make stack-up`, or as a dev server with `npm start` (see the [frontend README](frontend/README.md)).

## Full-stack local environment

One command starts the whole pipeline on your machine: the platform from `deploy/cognition-fabric/deploy/docker-compose.yml`, the Cognition Fabric compose file in a git submodule (CFN, management plane and UI, SCOPE API and workers, Postgres, RabbitMQ, Neo4j, ClickHouse, OTel collector), the SCOPE event exporter (a published image, part of the platform compose), the CE service, which registers with CFN, and the detection UI. Traffic comes from `mad_attack_env` (`make stack-experiment`), run from the host. Events flow experiment → collector → event exporter → `POST /callback` on the CE. The CF compose's demo CE (profile `demo-ce`, set in `deploy/docker-compose.cf-overrides.yml`) are not started. Service definitions come from their own compose files (see [the architecture notes](docs/plans/ARCHITECTURE.md)); the submodules are never edited here; they move only by updating the pinned commit.

**Prerequisites**

- Docker Desktop (or Colima) on macOS with Docker Compose 2.24 or newer. Linux is not supported: the CF workers reach the SCOPE API through `host.docker.internal`.
- **About 8 GiB of memory for Docker** (Docker Desktop > Settings > Resources; with Colima, `colima stop && colima start --cpu 4 --memory 8`, because its default VM is 2 GiB). On a 2 GiB VM, ClickHouse and RabbitMQ were OOM-killed shortly after a start that reported success. `make stack-up` prints a warning below 8 GiB; the threshold is a recommendation, not a measured minimum.
- Signed in to the image registry once: `docker login ghcr.io`.
- The CF images are prebuilt on GHCR; only the CE and the detection UI are built locally. Tags and platforms (`DOCKER_DEFAULT_PLATFORM`, `SCOPE_INFRA_PLATFORM`, `SCOPE_EVENT_EXPORTER_IMG_TAG`) are set in `.env`.
- A model gateway key and base URL, and a value for `NEXTAUTH_SECRET`, in `.env`. If the detector's model is not on api.openai.com, also set `OPENAI_BASE_URL`, a commented line in `.env`.
- `uv` and `make` for the experiments.

**Steps**

```bash
git clone --recurse-submodules https://github.com/ioc-project/ce-radar && cd ce-radar  # 1 (or: git submodule update --init)
make stack-setup                                                                # 2 creates .env, lists what is blank
$EDITOR .env                                                                     # 3 gateway keys and URL, NEXTAUTH_SECRET, and OPENAI_BASE_URL if not api.openai.com
make stack-up                                                                           # 4 waits until services are ready
curl -s localhost:9100/health                                                           # 5 CE health; "scope": "reachable" once the SCOPE API is up
open http://localhost:3000                                                              # 6 detection UI
```

`make stack-up` checks the platform submodule, settings, Compose version and free ports first and names whatever is missing. A first start downloads images and builds the CE and exporter images; later starts take under a minute.

| Target | What it does |
|--------|--------------|
| `make stack-setup` | Creates `.env` if absent: this repo's `.env.example` (the `IOCCE_*` settings) followed by the platform's own template from the submodule. Also creates the link `deploy/cognition-fabric/.env` to `.env` and `deploy/cognition-fabric/deploy/.secrets/`. Never overwrites, never writes credentials. |
| `make stack-up` | Starts everything and waits until ready; prints the endpoints. |
| `make stack-down` | Removes containers and networks; **keeps** stored data (the CF named volumes). |
| `make stack-clean` | Same as `stack-down`, and **deletes** the stored data. |
| `make stack-experiment` | Installs the project's `observability` extra (`uv sync --frozen --extra observability`), then runs the `mad_attack_env` project of this repo with the stack's copy of the colluding config (`deploy/mad_attack_env/`: tracing on, run names end in `-otel`, prompt and reply text captured because the CE builds the detector input from it) so every service, including the CE, receives events. `EXPERIMENT_APP=colluding-hiddenbench` (default) or `colluding-mmlupro`. Real LLM calls, long; needs `uv sync --extra observability` there; traces go to the stack's collector on 4318. Prompts and replies are stored in the traces. The run also registers its MAS declaration with the management API (`mgmt_url`, `mas_file` and `update_existing` under `observability:` in the stack config), so the app is known to the platform before its events arrive; a failed registration is only logged. |
| `make stack-store-query SESSION_ID=<id>` | Shows the item the CE stored in the SCOPE cognition store for that session (`GET /api/v1/cognition-store/store`; namespace `ioc.ce.radar.<kind>`, key = the session id). `STORE_ITEM=output` (default), `input`, `state`, `history` (the superseded results, newest last) or `config` picks the kind; every session has its own items, except `config`, which belongs to no session: it needs no `SESSION_ID` and shows the item with the key `STORE_KEY` (default `default`, or a MAS id). The `ce_id` is the one CFN issued to the running CE (read from its log), or `IOCCE_DEFAULT_CE_ID` when `IOCCE_CFN_URL` is empty; `IOCCE_CE_ID` overrides both. `SCOPE_URL` (default `http://localhost:8081`) picks the API. Nothing is returned until the session has ended and been collected. |
| `make stack-store-list` | Lists the sessions that have a non-empty item in the cognition store (`GET /api/v1/cognition-store/store` filtered on the namespace only): one line per session with its timestamp and the size of the value, never the value itself (`STORE_ITEM=config` lists the items by key with their tunables, which are only numbers). `STORE_ITEM` (default `output`), `IOCCE_CE_ID` and `SCOPE_URL` work as for `stack-store-query`; without a known `ce_id` the items of all CEs are listed. `LIST_FORMAT=json` prints the non-empty items in full. |
| `make stack-mas-onboard` | Registers a MAS declaration from `mad_attack_env/deploy/mas-onboarding/` with the management API (`ioc-scale-cf-mgmt-svc`, port 9000, no credentials needed locally). `MAS_FILE` picks the file (default: HiddenBench colluding), `MGMT_URL` and `WORKSPACE_ID` override the API and the workspace (default: the first one). A MAS with the same name already exists: the target fails unless `MAS_UPDATE=1`, which updates it. |
| `make test-stack` | Runs the smoke tests for the scripts and the compose wiring (no Docker containers needed). |

**Endpoints**: detection UI `http://localhost:3000`; CE health `http://localhost:9100/health` and metrics `/metrics`; SCOPE API `http://localhost:8081`; CF management UI `http://localhost:9001`; CFN API `http://localhost:9002`; RabbitMQ console `http://localhost:15672`; Neo4j browser `http://localhost:7474`; ClickHouse HTTP `http://localhost:8123`.

**Check that events reach the CE**

```bash
curl -s localhost:9100/metrics | grep '^callback_events_total'
make stack-experiment                                                # in another shell
curl -s localhost:9100/metrics | grep '^callback_events_total'       # counts per event type rise
```

**Troubleshooting**

- *CE stopped or unreachable*: everything else keeps running. The exporter logs `callback to http://ioc-radar:9100/callback failed: ... connection refused` (`docker compose logs event-exporter`) for each missed delivery.
- *Wrong or missing gateway credentials*: the platform, collector and CE still start; the SCOPE workers that call the model fail or restart. Fix the key and URL in `.env` and run `make stack-up` again.
- *Image pull denied*: run `docker login ghcr.io`.
- *`compose up` says `container ...-init exited (0)`*: Compose 5.x stops waiting when a one-shot init container (`ioc-scale-db-init`, `scope-clickhouse-init`, `scope-rabbitmq-init`) finishes. `make stack-up` tolerates a clean exit (code 0): it then waits until every other container is running and healthy, and fails on any other state, an exit with another code, or after `STACK_WAIT_TIMEOUT` seconds (default 600).
- *`ioc-analytics-api` (the SCOPE API) unreachable for a minute or two after start*: it waits for Neo4j, Postgres and ClickHouse; the CE health check turns `reachable` on its next 30 s cycle.
- *CE not listed in CFN*: registration retries in the background (`docker compose logs ioc-radar`); check that `ioc-scale-cfn-svc` is healthy.
- Containers disappearing after a start: check Docker's memory limit (see prerequisites).

### Platform and proxy submodules

The platform comes from the git submodule `deploy/cognition-fabric` ([`ioc-project/cognition-fabric`](https://github.com/ioc-project/cognition-fabric)); its compose file is `deploy/cognition-fabric/deploy/docker-compose.yml`, and the optional enforcement proxy comes from `deploy/enforcement-proxy` ([`ioc-project/enforcement-proxy`](https://github.com/ioc-project/enforcement-proxy)). Both are pinned to a commit and never edited here. The platform file's own `env_file: ../.env` reaches this repo's `.env` through the link `deploy/cognition-fabric/.env`, which `make stack-setup` creates (the platform repository ignores it, so the submodule stays clean).

Fetch them with `git clone --recurse-submodules`, or `git submodule update --init` in an existing clone; `make stack-up` stops and says so when one is missing. To move to a newer upstream commit: `git -C deploy/cognition-fabric fetch && git -C deploy/cognition-fabric checkout <commit>`, commit the changed pointer, run `scripts/bash/test-stack.sh`. Dependabot proposes these updates weekly. See [the migration note](docs/migrations/022-submodule-deploy-files.md).

## Upgrading from the previous project name

The project was renamed to `ioc-radar` (feature 013): folder, package, service, image, CE name, CI workflow and store namespaces (`ioc.ce.radar.*`). Stop the stack before updating, remove containers and images of the previous name, check that your `.env` does not still set `IOCCE_CE_HOST` or `IOCCE_CE_NAME` to it, and expect the CE to register under the new name with a new `ce_id`. Results stored under the previous namespaces are no longer read. The repository is now `ioc-project/ce-radar` and the Compose project is `ioc-ce`, so the network and the CF named volumes get new names: data stored under the old project prefix is not picked up (list leftovers with `docker volume ls`, remove with `docker volume rm`), and the old stack must be stopped with `make stack-down` before you update. Point your remote at the new URL with `git remote set-url origin https://github.com/ioc-project/ce-radar`. The steps are in [`specs/013-rename-to-ioc-radar/quickstart.md`](specs/013-rename-to-ioc-radar/quickstart.md).

## Features

| Spec | Summary |
|------|---------|
| [001-oxp-health-monitor](specs/001-oxp-health-monitor/spec.md) | `/health` and `/metrics`, with periodic SCOPE API checks. Merged. |
| [002-event-exporter-callback](specs/002-event-exporter-callback/spec.md) | `POST /callback` for exporter events, plus the Dockerfile and docker-compose packaging. In progress on `feat/002-event-exporter-callback`. |
| [003-full-stack-compose](specs/003-full-stack-compose/spec.md) | Root compose file and `make stack-*` targets that start the sample app, SCOPE, collector, ClickHouse and the CE together. In progress on `feat/003-full-stack-compose`. |

## Working in this repo

Features follow spec-driven development with [spec-kit](https://github.com/github/spec-kit). Run the steps in order from your AI tool (Claude Code, Cursor, and others):

```text
/speckit.specify <what you want to build>
/speckit.plan
/speckit.tasks
/speckit.implement
```

Optional: `/speckit.clarify`, `/speckit.analyze`, `/speckit.checklist`, `/speckit.constitution`. Specs are the source of truth; do not write feature code before the first three steps. See [CLAUDE.md](CLAUDE.md) and [AGENTS.md](AGENTS.md) for agent context.

Skill files under `.claude/skills/` and `.agents/skills/` are generated. Edit `.specify/templates/commands/` and run `make generate-agent-files`.

Conventions: [Conventional Commits](https://www.conventionalcommits.org/) with DCO sign-off, and branches named `<type>/<description>`. No secrets in source.

## CI

| Workflow | Purpose |
|----------|---------|
| `ci.yml` | Lint, type-check and test the service (coverage floor 80%) on changes under `ioc-radar/`. |
| `docs.yml` | Builds the documentation site strictly on pull requests; on `main` builds and deploys it to GitHub Pages. |
| `generate-agent-files.yml` | Regenerates agent skill files when the spec-kit command templates change. |
| `sync-template.yml`, `release.yml`, `verify-bootstrap.yml` | Template sync from `cisco-eti/repo-template`, tracked in `.specify/upstream.yml`. |

## Documentation

The documentation site (overview, getting started, detection, configuration, integration, operations, development) is built with MkDocs from `docs/` and `mkdocs.yml`, in the style of the SCOPE documentation, and published to GitHub Pages by `.github/workflows/docs.yml`.

```bash
make docs-serve   # preview at http://127.0.0.1:8000 (needs uv)
make docs-build   # strict build: broken links, anchors, includes and unlisted pages fail
make ci-docs      # the configuration page lists exactly the settings the service reads
```

See [Writing documentation](docs/development/writing-docs.md).

## Ownership

See [CODEOWNERS](CODEOWNERS).

## License

Licensed under the Apache License 2.0 — see [LICENSE](LICENSE.txt) for the full text.
