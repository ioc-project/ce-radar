# IoC Governance — Security Detections (CE)

Workspace for the Cognition Engine (CE) side of IoC governance security detections. It holds the service that receives runtime events from the OXP event exporter and watches the OXP API, plus the OXP and detection-research code it builds on, pulled in as git submodules.

## Repository layout

| Path | What it is |
|------|------------|
| [`ioc-ce-security-detections/`](ioc-ce-security-detections/README.md) | The application in this repo: a FastAPI service (Python 3.13, uv). Dockerfile and docker-compose included. |
| `ioc-scaling-oxp/` | Submodule: OXP (Observability & Explainability Platform). Supplies the event schema this service validates against and the Dockerfile it is modeled on. Read only; not modified here. |
| `ioc-governance-security-detections-techniques/` | Submodule: research workspace for multi-agent debates, adversarial-participant detection and detector evaluation. |
| `oxp-sample-apps/` | Submodule: sample multi-agent apps for OXP. |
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

## Features

| Spec | Summary |
|------|---------|
| [001-oxp-health-monitor](specs/001-oxp-health-monitor/spec.md) | `/health` and `/metrics`, with periodic OXP API checks. Merged. |
| [002-event-exporter-callback](specs/002-event-exporter-callback/spec.md) | `POST /callback` for exporter events, plus the Dockerfile and docker-compose packaging. In progress on `feat/002-event-exporter-callback`. |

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
