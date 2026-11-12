# Architecture

## Overview

This repository is an Outshift project template configured for **agentic-era software development**. It provides the foundational structure, tool configurations, and institutional memory that enable AI coding agents (Claude Code, Cursor, Codex, etc.) to operate at high autonomy levels (Level 6+) without per-step human guidance.

The template is derived from [cisco-eti/repo-template](https://github.com/cisco-eti/repo-template) and initialized with [github/spec-kit](https://github.com/github/spec-kit) conventions.

## Repository Layout

```text
.
├── docs/
│   └── plans/                   # Living documentation (this directory)
│       ├── ARCHITECTURE.md      # This file
│       ├── CHANGELOG.md         # Version history
│       ├── CONSTITUTION.md      # Governing principles for AI development
│       ├── TESTING.md           # Quality gates and test strategy
│       ├── SKILLS.md            # Skills inventory and conventions
│       ├── SPECS.md             # Specs and plans conventions
│       └── VERSIONING.md        # How downstream repos track and apply updates
├── specs/                       # Per-feature specifications (spec-kit)
│   └── <###-feature-name>/
│       ├── spec.md              # Feature specification (PRD)
│       ├── plan.md              # Implementation plan
│       ├── research.md          # Technical research notes
│       ├── data-model.md        # Data model definitions
│       ├── contracts/           # API and interface contracts
│       ├── quickstart.md        # Validation scenarios
│       └── tasks.md             # Executable task list
│
├── .specify/                    # Spec-kit source of truth (edit here)
│   ├── memory/
│   │   └── constitution.md      # Symlink → docs/plans/CONSTITUTION.md
│   ├── templates/               # Spec-kit document templates
│   │   ├── constitution-template.md
│   │   ├── spec-template.md
│   │   ├── plan-template.md
│   │   ├── tasks-template.md
│   │   └── commands/            # ★ CANONICAL skill/command templates — edit ONLY here
│   │       ├── specify.md
│   │       ├── plan.md
│   │       ├── tasks.md
│   │       ├── implement.md
│   │       ├── constitution.md
│   │       └── sync-template.md
│   └── upstream.yml             # Downstream version tracking (for repos using this template)
│
│   ── GENERATED from .specify/templates/commands/ by generate-agent-files.yml ──
├── .claude/skills/              # Claude Code skills (each command = subdirectory/SKILL.md)
├── .agents/skills/              # Universal skills (Cursor, OpenCode, and other agents)
│   ── END GENERATED ──────────────────────────────────────────────────────────
│
├── scripts/
│   └── bash/
│       └── sync-template.sh     # Helper for /speckit.sync-template skill
├── .github/
│   └── workflows/
│       ├── generate-agent-files.yml  # Regenerates agent dirs on template changes
│       ├── release.yml               # Packages + publishes GitHub Release on tag
│       └── sync-template.yml         # Applies template files when Renovate bumps version
├── renovate.json                # Renovate config for downstream template tracking
└── CODEOWNERS                   # Code ownership definitions
```

> **Rule**: Never manually edit generated skill files (`.claude/skills/speckit.*/`, `.agents/skills/speckit.*/`). Edit `.specify/templates/commands/*.md` instead. The `generate-agent-files.yml` workflow regenerates both skills directories automatically on every push to `main` that touches those templates.

## Key Architectural Decisions

### 1. Specification-First (Spec-Driven Development)

Specifications live in `specs/<###-feature-name>/` and are the source of truth. Code is the output — not the source. This follows the [Spec-Driven Development](https://github.com/github/spec-kit/blob/main/spec-driven.md) methodology from GitHub's spec-kit.

**Implication**: Before any code is written, a `spec.md` must exist. Before implementation begins, a `plan.md` and `tasks.md` must exist.

### 2. Tool-Agnostic AI Configuration (Generate, Don't Copy)

Agent configurations are provided for all major AI tools from a **single source of truth**: `.specify/templates/commands/*.md`.

The `generate-agent-files.yml` GHA runs `make generate-agent-files` to produce two skills directories from the shared templates:

| Directory | Consumer | Format |
|-----------|----------|--------|
| `.claude/skills/` | Claude Code | `<name>/SKILL.md` |
| `.agents/skills/` | Cursor, OpenCode, and any agent that reads `.agents/skills/` | `<name>/SKILL.md` |

`.agents/skills/` is the universal discovery path — agents that don't have a dedicated integration can discover skills here. This prevents vendor lock-in and eliminates manual duplication — adding a new command means editing one `.specify/templates/commands/` file, not N agent directories.

### 3. Institutional Memory in `docs/plans/`

The `docs/plans/` directory is the persistent memory of the project. It is maintained by both humans and AI agents. Key properties:

- Always reflects the current state of architecture and decisions
- Referenced by agent tool configurations to load context on demand
- Version-controlled alongside code

### 4. Skills as Reusable Institutional Knowledge

Skills (in `.claude/skills/` and `.agents/skills/`) encode workflows that agents execute repeatedly. They bundle:

- Step-by-step procedures (e.g., `/speckit.specify`, `/speckit.plan`)
- Organizational standards (e.g., commit conventions, branch naming)
- Tool integrations (e.g., MCP server usage patterns)

Skills implement the [agentskills.io specification](https://agentskills.io/specification).

### 5. Progressive Autonomy

The architecture is designed to scale from Level 1 (Tab Complete) to Level 7 (Background Agents) without restructuring, following [The 8 Levels of Agentic Engineering](https://www.bassimeledath.com/blog/levels-of-agentic-engineering) by Bassim Eledath and [Harness Engineering](https://openai.com/index/harness-engineering/) by OpenAI. Each level adds capability without removing human oversight mechanisms:

- **Levels 1–3** (Tab Complete, Agent IDE, Context Engineering): Humans review all code; agents assist
- **Levels 4–5** (Compounding Engineering, MCP and Skills): Agents generate; humans review outputs and architecture
- **Levels 6–7** (Harness Engineering, Background Agents): Agents complete work units; humans define outcomes and approve work

## Data Flow: Spec to Code

```text
Engineer/PM idea
      │
      ▼
/speckit.specify <description>
      │ creates
      ▼
specs/<###>/spec.md  ←── constitution + skills provide constraints
      │
      ▼
/speckit.plan <tech choices>
      │ creates
      ▼
specs/<###>/plan.md
specs/<###>/research.md
specs/<###>/data-model.md
specs/<###>/contracts/
      │
      ▼
/speckit.tasks
      │ creates
      ▼
specs/<###>/tasks.md  ──► parallelizable task groups marked [P]
      │
      ▼
/speckit.implement
      │ executes
      ▼
Source code + tests  ──► CI quality gates (TESTING.md)
      │ passes
      ▼
Pull Request  ──► Engineer review against spec acceptance criteria
```

## Services

### ioc-ce-security-detections

A FastAPI service (`ioc-ce-security-detections/`, spec in `specs/001-oxp-health-monitor/`) that tracks sessions from event exporter callbacks, collects their events from the OXP API on an interval, and exposes `GET /health`, `GET /metrics`, the callback and notification endpoints, and a gRPC enforcement service. It was created as `oxp-health-monitor` and renamed because it is intended to grow beyond health monitoring. A single asyncio task runs collection rounds (spec `specs/005-session-event-tracking/`): each round asks the OXP API, through the `oxp-client` package (installed from the private Artifactory repo `outshift-pypi`), for the new events of every running session (`start_event_id` = last stored event, paged by `limit`) and stores them in an in-memory per-session store (`sessions.py`, bounded; lost on restart). The outcome of the latest OXP request and the Prometheus metrics are kept in memory and the endpoints only read them. It imports no OXP code other than that client package. The old `GET /healthz` liveness check was removed: OXP status now follows the collection requests (a 4xx about one session does not count as unreachable). See `ioc-ce-security-detections/README.md` for configuration.

Spec `specs/002-event-exporter-callback/` adds two components:

- **Callback endpoint** (`POST /callback`, `callback.py` and `events.py`): receives realtime client events from the `ioc-scaling-oxp` event exporter. Each body is validated against the exporter's `realtime-client-event.schema.json`, which is read from the submodule and never copied into the source tree. Valid events are acknowledged with 200, logged (type, session id, source service; never the free-form `input`/`output`) and counted in Prometheus. Invalid ones get a 4xx whose error names the failing JSON path and keyword but never echoes submitted values. The body is size-capped and the content type checked. `topology.session.started` and `topology.session.completed` events update the session store (the schema has no `topology.session.ended`); other events are only counted, and nothing is forwarded.
- **Container packaging** (`Dockerfile`, `Dockerfile.dockerignore`, `docker-compose.yml`): a multi-stage image modeled on the analytics API's, built from the repository root so the schema file can be baked in at `/app/schema/`. It runs as a non-root user with an HTTP health check. Rebuild the image after updating the submodule. `scripts/smoke-container.sh` checks the container scenarios end to end.

Spec `specs/007-cfn-ce-integration/` lets the CE take part in a Cognition Fabric (CFN), modeled on `ioc-scale-cf-demo-ce/template-ce`:

- **Enforcement** (`grpc_server.py`, `proto/ce.proto`, generated bindings in `generated/`): a `grpc.aio` server on `IOCCE_GRPC_PORT` (default 50051) implements `ioc.ce.v1.CognitionEngine`. `Evaluate` returns the fixed decision set by `IOCCE_EVALUATE_DECISION`; `GetInfo` returns type `DETECTIVE` and the version. Only identifiers and enum names are logged, never intent or response text.
- **Notifications** (`notification.py`): `POST /notification` acknowledges a MAS lifecycle ping at once, then pulls the MAS details from CFN in a tracked background task and logs a summary. It shares the callback's content-type and size checks and never triggers an OXP request.
- **Registration** (`registration.py`): `run()` registers once before the app is built (POST `/api/cognition-engine`, PATCH on a 409) and passes the returned `ce_id` and `cfn_id` to `create_app`, which keeps them in `app.state.ce_identity`. If the first attempt fails, a bounded background loop retries and replaces the identity on success. The app's `ce_id` provider feeds the checker, so cognition store output carries the CFN-issued id (or `IOCCE_DEFAULT_CE_ID` when no CFN URL is set, and nothing while registration is pending). `/health`, `/metrics` and `/callback` are unchanged.
- **Lifespan**: an `AsyncExitStack` starts and stops the collection loop, the gRPC server, the retry task and the notification lookups independently, in reverse order.

### Full-stack local environment

Spec `specs/003-full-stack-compose/` adds a root `docker-compose.yml` and `make stack-setup | stack-up | stack-down | stack-clean | stack-experiment` (backed by `scripts/bash/stack.sh`) that start the whole pipeline on Docker Desktop for macOS. Service definitions are composed from their owners, not copied: the OXP platform and the CE service by Compose `include`, `deploy/` (OTel collector and ClickHouse) by `include` with a volume override, and the `noa-trip-planner-a2a` sample app (`trip-planner`, `slim`, `mcp-server`) by `include` with a small override (OTLP endpoint, arm64 OpenSSL workaround). `make stack-experiment` still drives it with the experiment CLI from `noa-trip-planner/experiments`. Submodule tracked files are never edited.

```text
trip-planner :8000 (a2a app; also slim :46357, mcp-server :8001)
      │ OTLP/HTTP  host.docker.internal:4318
      ▼
otel-collector :4317/:4318 ──► clickhouse-server :8123/:9000   (database "default")
      │ OTLP/gRPC  host.docker.internal:4417
      ▼
event-exporter :4417 ──► clickhouse-server (normalized_events)
      │ POST host.docker.internal:9100/callback   (rules: deploy/event-exporter-rules.yaml)
      ▼
ioc-ce-security-detections :9100 ──► GET host.docker.internal:8081/api/v1/realtime/sessions/{id}/events (claris-api)
```

Hops between stacks use host-published ports through `host.docker.internal`, the convention `deploy/` and the OXP compose already follow, so no shared network is needed. The consequence is that Linux is unsupported. The exporter's rules file lives in `deploy/` and is selected through `EVENT_EXPORTER_CONFIG_FILE`, which `stack.sh` exports as an absolute path (a relative path would resolve against the submodule). ClickHouse and Neo4j data live in named volumes: `stack-down` keeps them and `stack-clean` removes them.

## Quality Gates

See [TESTING.md](./TESTING.md) for the complete quality gate definitions. At minimum:

- All tests defined in `specs/<###>/quickstart.md` pass
- Code coverage meets thresholds defined in TESTING.md
- Linting passes per language rules in `.claude/skills/` (Python, Go, TypeScript)
- No secrets detected in committed code

## Related Documents

- [CONSTITUTION.md](./CONSTITUTION.md) — Governing principles
- [TESTING.md](./TESTING.md) — Quality gates
- [SKILLS.md](./SKILLS.md) — Skills inventory
- [SPECS.md](./SPECS.md) — Specs and plans conventions
- [GitHub Spec Kit](https://github.com/github/spec-kit) — Upstream SDD framework
- [agentskills.io](https://agentskills.io/specification) — Skills standard
