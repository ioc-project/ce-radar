# IoC Governance — Security Detections (CE)

Workspace for the Cognition Engine (CE) side of IoC governance security detections. It holds the service that receives runtime events from the OXP event exporter and watches the OXP API, plus the OXP and detection-research code it builds on, pulled in as git submodules.

## Repository layout

| Path | What it is |
|------|------------|
| [`ioc-ce-security-detections/`](ioc-ce-security-detections/README.md) | The application in this repo: a FastAPI service (Python 3.13, uv). Dockerfile and docker-compose included. |
| `ioc-scaling-oxp/` | Submodule: OXP (Observability & Explainability Platform). Supplies the event schema this service validates against and the Dockerfile it is modeled on. Read only; not modified here. |
| `ioc-governance-security-detections-techniques/` | Submodule: research workspace for multi-agent debates, adversarial-participant detection and detector evaluation. |
| `oxp-sample-apps/` | Submodule: sample multi-agent apps for OXP. |
| `docker-compose.yml`, `deploy/`, `.env.example`, `scripts/bash/stack.sh` | The [full-stack local environment](#full-stack-local-environment): root compose file, collector and ClickHouse definitions, exporter rules, and the script behind `make stack-*`. |
| [`specs/`](specs/) | Feature specs (spec, plan, research, contracts, tasks) for each feature. |
| [`docs/plans/`](docs/plans/) | Living docs: [constitution](docs/plans/CONSTITUTION.md), [architecture](docs/plans/ARCHITECTURE.md), [testing](docs/plans/TESTING.md), [specs conventions](docs/plans/SPECS.md). |
| `.specify/`, `.claude/`, `.agents/`, `.cursor/` | Spec-kit templates and generated agent skills. |
| `.github/workflows/` | CI (see below). |

Clone with submodules, or initialise them afterwards:

```bash
git clone --recurse-submodules <repo-url>
# or, in an existing clone
git submodule update --init
```

The container build needs at least `ioc-scaling-oxp` checked out.

## The service

`ioc-ce-security-detections` is a small HTTP service with three endpoints:

| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Service liveness plus the latest OXP API check result (`reachable`, `unreachable` or `unknown`). |
| `GET /metrics` | Prometheus metrics. |
| `POST /callback` | Receives realtime client events from the OXP event exporter, validated against `realtime-client-event.schema.json`. Invalid bodies get a specific 400, 413, 415 or 422. Events are logged and counted, not stored. |

In the background it calls the OXP API's `/healthz` every 30 seconds by default. It is plain HTTP only, with no TLS and no `/docs`.

### Quick start

Local:

```bash
cd ioc-ce-security-detections
cp .env.example .env        # set IOCCE_OXP_API_BASE_URL
uv sync
uv run ioc-ce-security-detections
```

Container (builds from the repository root, so the schema is baked into the image):

```bash
cd ioc-ce-security-detections
export IOCCE_OXP_API_BASE_URL=http://host.docker.internal:8000
docker compose up --build
```

The event exporter's shipped config posts to `http://localhost:9100/callback`, while the service listens on 8080 by default. Run with `IOCCE_PORT=9100` to receive its events without changing the exporter.

Configuration, status codes and container details are in the [service README](ioc-ce-security-detections/README.md).

### Development

```bash
cd ioc-ce-security-detections
uv run pytest --cov=ioc_ce_security_detections
uv run ruff check . && uv run ruff format --check .
uv run mypy              # strict
./scripts/smoke-container.sh   # builds and exercises the container (needs Docker)
```

## Full-stack local environment

One command starts the whole pipeline on your machine: the `noa-trip-planner-a2a` sample app (trip planner, SLIM and MCP server containers), the OXP platform (API, workers, RabbitMQ, Redis, Neo4j), the OTel collector and ClickHouse from `deploy/`, the OXP event exporter, and the CE service. Events flow sample app → collector → event exporter → `POST /callback` on the CE. Service definitions come from their own compose files (see [the architecture notes](docs/plans/ARCHITECTURE.md)); the submodules are not modified.

**Prerequisites**

- Docker Desktop (or Colima) on macOS with Docker Compose 2.24 or newer. Linux is not supported: the stack reaches other containers through `host.docker.internal`.
- **About 8 GiB of memory for Docker** (Docker Desktop > Settings > Resources; with Colima, `colima stop && colima start --cpu 4 --memory 8`, because its default VM is 2 GiB). On a 2 GiB VM, ClickHouse and RabbitMQ were OOM-killed shortly after a start that reported success. `make stack-up` prints a warning below 8 GiB; the threshold is a recommendation, not a measured minimum.
- Signed in to the OXP image registry once: `docker login ghcr.io`.
- `claris-api` is built from the `ioc-scaling-oxp` submodule source (`deploy/docker-compose.local-build.yml`), so the first `make stack-up` takes longer and the API always matches the checked-out commit. The OXP workers still use the prebuilt GHCR images, because the submodule has no worker Dockerfiles. The API's cognition store needs PostgreSQL, so the same override adds a `postgres` service (internal only; data in a named volume that `make stack-clean` removes; `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` override the local-development defaults).
- A model gateway key and base URL.

**Steps**

```bash
git clone --recurse-submodules <repo-url> && cd ioc-governance-security-detections-ce   # 1
make stack-setup                                                                        # 2 creates the settings files, lists what is blank
$EDITOR ioc-scaling-oxp/.env oxp-sample-apps/noa-trip-planner-a2a/.env                  # 3 gateway key and URL (the same gateway in both)
make stack-up                                                                           # 4 waits until services are ready
curl -s localhost:9100/health                                                           # 5 CE health; "oxp": "reachable" once the OXP API is up
```

`make stack-up` checks submodules, settings, Compose version and free ports first and names whatever is missing. A first start downloads images and builds the OXP images and the sample app image; later starts take under a minute.

| Target | What it does |
|--------|--------------|
| `make stack-setup` | Creates `.env`, `ioc-scaling-oxp/.env` and `oxp-sample-apps/noa-trip-planner-a2a/.env` from their templates if absent, never overwrites, never writes credentials. |
| `make stack-up` | Starts everything and waits until ready; prints the endpoints. |
| `make stack-down` | Removes containers and networks; **keeps** stored data (ClickHouse, Neo4j named volumes). |
| `make stack-clean` | Same as `stack-down`, and **deletes** the stored data. |
| `make stack-experiment` | Runs the sample app's `experiments/run_experiment_http.py` against the running stack so every service, including the CE, receives events. Defaults to the `all_agents` coalition; `EXPERIMENT_COALITION=all` runs all of them, `APP_URL` and `EXPERIMENT_ARGS` (e.g. `"--retries 2"`) are passed through. Needs `uv`; results go to the git-ignored `experiments/results/`. `EXPERIMENT_APP=colluding-hiddenbench` or `colluding-mmlupro` instead runs the traced `colluding-*-otel` target of `ioc-governance-security-detections-techniques/mad_attack_env` (real LLM calls, long; needs `uv sync --extra observability` there; traces go to the stack's collector on 4318). |
| `make stack-store-query SESSION_ID=<id>` | Shows the `output` item the CE stored in the OXP cognition store for that session (`GET /api/v1/cognition-store/store`, namespace `ioc.ce.security-detections`), for the default CE id (`IOCCE_CE_ID` in the environment or `.env` overrides it). `OXP_URL` (default `http://localhost:8081`) picks the API. Nothing is returned until the session has ended and been collected. |
| `make test-stack` | Runs the smoke tests for the scripts and the compose wiring (no Docker containers needed). |

**Endpoints**: CE health `http://localhost:9100/health` and metrics `/metrics`; OXP API `http://localhost:8081`; sample app `http://localhost:8000` (`POST /ask` answers 503 until `GET /ready` succeeds; SLIM `:46357` and MCP server `:8001` are also published); RabbitMQ console `http://localhost:15672`; Neo4j browser `http://localhost:7474`; ClickHouse HTTP `http://localhost:8123`.

**Check that events reach the CE**

```bash
scripts/bash/verify-events.sh          # asks the sample app one question, waits for the CE counter to rise
# by hand:
curl -s localhost:9100/metrics | grep '^callback_events_total'
curl -s -X POST localhost:8000/ask -H 'Content-Type: application/json' \
  -d '{"question": "Plan a 2-day trip to Lisbon", "thread_id": "demo"}'
curl -s localhost:9100/metrics | grep '^callback_events_total'      # counts per event type rise within seconds
```

**Troubleshooting**

- *CE stopped or unreachable*: everything else keeps running. The exporter logs `callback to http://host.docker.internal:9100/callback failed: ... connection refused` (`docker compose logs event-exporter`) for each missed delivery.
- *Wrong or missing gateway credentials*: the platform, collector and CE still start. The sample app answers `POST /ask` with HTTP 200 and an empty `final_answer`, and logs `APIConnectionError: Connection error.` (`docker compose logs trip-planner`). Fix the key and URL in the two `.env` files and run `make stack-up` again.
- *Image pull denied*: run `docker login ghcr.io`.
- *`mcp-server` exits with code 132 and `trip-planner` keeps restarting*: SIGILL from OpenSSL on arm64 Docker VMs. `deploy/docker-compose.a2a-overrides.yml` sets `OPENSSL_armcap=0` for both; if you changed that file, restore it and run `make stack-up`.
- *`claris-api` unreachable for a minute or two after start*: it waits for Neo4j; the CE health check turns `reachable` on its next 30 s cycle.
- Containers disappearing after a start: check Docker's memory limit (see prerequisites).

## Features

| Spec | Summary |
|------|---------|
| [001-oxp-health-monitor](specs/001-oxp-health-monitor/spec.md) | `/health` and `/metrics`, with periodic OXP API checks. Merged. |
| [002-event-exporter-callback](specs/002-event-exporter-callback/spec.md) | `POST /callback` for exporter events, plus the Dockerfile and docker-compose packaging. In progress on `feat/002-event-exporter-callback`. |
| [003-full-stack-compose](specs/003-full-stack-compose/spec.md) | Root compose file and `make stack-*` targets that start the sample app, OXP, collector, ClickHouse and the CE together. In progress on `feat/003-full-stack-compose`. |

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
| `ioc-ce-security-detections.yml` | Lint, type-check and test the service (coverage floor 80%) on changes under `ioc-ce-security-detections/`. |
| `generate-agent-files.yml` | Regenerates agent skill files when the spec-kit command templates change. |
| `sync-template.yml`, `release.yml`, `verify-bootstrap.yml` | Template sync from `cisco-eti/repo-template`, tracked in `.specify/upstream.yml`. |
| `ci.yaml` | Placeholder; its jobs are disabled. |

## Ownership

See [CODEOWNERS](CODEOWNERS).

## License

Licensed under the Apache License 2.0 — see [LICENSE](LICENSE.txt) for the full text.
