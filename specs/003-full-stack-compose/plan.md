# Implementation Plan: Full-Stack Local Environment

**Branch**: `feat/003-full-stack-compose` | **Date**: 2026-10-27 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/003-full-stack-compose/spec.md`

## Summary

Add a root `docker-compose.yml` that composes the existing definitions instead of copying them: the OXP platform and the CE service via Compose `include`, the `deploy/` ClickHouse and OTel collector via `include` plus a small volume override (and a second one for Neo4j on the OXP include), and the `noa-trip-planner` sample app via `extends`. A thin `scripts/bash/stack.sh` backs four stack Makefile targets (`stack-setup`, `stack-up`, `stack-down`, `stack-clean`; plus a `test-stack` target for the smoke tests) that check submodules, credentials and ports, then run `docker compose up --wait`. The event exporter gets this repo's own rules file that posts to the CE on port 9100. Every hop between stacks uses the host-published ports (`host.docker.internal`), the same convention `deploy/` and the OXP compose already use, so no shared network is needed. No application code changes; the CE service is untouched. Findings are in [research.md](research.md).

## Technical Context

**Language/Version**: Docker Compose file format (Compose v2.24+; developed on v5.6.1), GNU Make, Bash (macOS bash 3.2 compatible); YAML rules file
**Primary Dependencies**: Docker Desktop (macOS), submodules `ioc-scaling-oxp`, `oxp-sample-apps`; images `clickhouse/clickhouse-server`, `otel/opentelemetry-collector-contrib`, GHCR OXP images (`ghcr.io/cisco-eti/oxp/container-images`, login required)
**Storage**: Named Docker volumes for ClickHouse and Neo4j data (new, via override). No schema owned by this repo, so no `db-migration.md` (N/A); the event exporter creates `normalized_events` itself.
**Testing**: `docker compose config` validation of the merged stack, `scripts/bash/test-stack.sh` shell smoke tests (setup idempotency, missing-submodule and missing-credential messages, port pre-check), `quickstart.md` run end to end for the live checks, the repository's Legit secret scan (PR check; `.legitignore` at the root) plus a local `gitleaks detect` when installed, for SC-007
**Target Platform**: Docker Desktop on macOS. Linux is documented as unsupported (OXP workers and the collector rely on `host.docker.internal` without `extra_hosts`).
**Project Type**: Infrastructure/tooling (compose files, Makefile, one shell script, docs). No new service.
**Performance Goals**: All services ready within 10 minutes excluding image pulls (SC-001); CE accepted-event count rises within 60 s of using the app (SC-003)
**Constraints**: Docker Desktop memory of about 8 GiB recommended (a 2 GiB VM OOM-killed ClickHouse and RabbitMQ; see research R12); submodule tracked files never edited (FR-013); no committed credentials (FR-011); plain HTTP; dev passwords only; start fails fast and names the cause (SC-005)
**Scale/Scope**: One developer machine (about 8 GiB for Docker), 17 containers (13 OXP services, the CE, the sample app, ClickHouse, the collector) and 13 published host ports

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Specs as source of truth | Pass | Work follows `spec.md`; plan and tasks precede any file creation. |
| IV. Test-first quality gates | Pass | Smoke tests and `compose config` assertions are written before the compose file and script; `quickstart.md` carries the live scenarios. Gates 2 and 3 (coverage, integration) do not apply: no Python or Go code is added. Gate 5 uses `shellcheck`; Gate 6 uses the repository's Legit secret scan and a local `gitleaks detect`. |
| V. Structured documentation | Pass | README gains a full-stack section (FR-014); `docs/plans/ARCHITECTURE.md` gains the stack diagram. |
| VI. Security by default | Pass | No secrets committed; local `.env` files git-ignored; setup never writes credentials. Dev passwords come from the submodules and `deploy/` and are accepted by the spec. |
| VII. Simplicity | Pass with notes | No shared network, no new services, no wrapper image. See Complexity Tracking. |

Post-design re-check: still passes. The design adds one script and three compose files, all required by an FR.

## Project Structure

### Documentation (this feature)

```text
specs/003-full-stack-compose/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── make-targets.md
│   └── local-settings.md
├── checklists/requirements.md
└── tasks.md             # created by /speckit.tasks
```

### Source Code (repository root)

```text
docker-compose.yml                    # root stack: includes + sample app via extends
.env.example                          # committed template for the root .env (no secrets)
Makefile                              # + stack-setup, stack-up, stack-down, stack-clean, test-stack
deploy/
├── docker-compose.overlay.yml        # existing; only the obsolete `version` line removed
├── docker-compose.volumes.yml        # new: ClickHouse named-volume override
├── docker-compose.neo4j-volumes.yml  # new: Neo4j named-volume override (merged into the OXP include)
├── otel-collector-config.yaml        # existing, unchanged
└── event-exporter-rules.yaml         # new: rules posting to host.docker.internal:9100
scripts/bash/
├── stack.sh                          # setup, preflight checks, up, down, clean
├── test-stack.sh                     # smoke tests for stack.sh
└── verify-events.sh                  # US2 check: CE event counter rises after one app request
README.md                             # + Full-stack environment section
.gitignore                            # + .env
```

**Structure Decision**: Infrastructure lives at the repository root and in `deploy/`, next to the files this feature builds on. Logic that is more than a one-liner goes in `scripts/bash/stack.sh` so it can be tested and linted; the Makefile only dispatches to it.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Untracked, git-ignored `.env` files created inside `ioc-scaling-oxp/` and `oxp-sample-apps/noa-trip-planner/` | Both submodule compose files declare a required `env_file: .env` in their own directory, and Compose appends rather than replaces `env_file` lists, so an override cannot remove it | Editing the submodule compose files breaks FR-013; copying the services into this repo breaks FR-002. The files are ignored by each submodule's `.gitignore`, so no tracked content changes. |
| Volume override files `deploy/docker-compose.volumes.yml` and `deploy/docker-compose.neo4j-volumes.yml` (an override only merges into the include entry it is attached to, so one file per include) | `deploy/` ClickHouse has no volume, so a normal stop would lose data (US4 scenario 1); Neo4j binds to `$HOME/neo4j`, which `clean` should not delete | Changing `deploy/docker-compose.overlay.yml` is allowed only for the `version` line (Assumptions); deleting `$HOME/neo4j` from `clean` is destructive outside the repo |
