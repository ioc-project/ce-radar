# Implementation Plan: Vendor the Cognition Fabric platform definition

**Branch**: `feat/016-vendor-cognition-fabric-compose` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/016-vendor-cognition-fabric-compose/spec.md`

## Summary

Replace the `cognition-fabric` submodule with a byte-identical copy of the `deploy/` files the platform compose needs, placed flat in this repository's `deploy/` directory. Placing them there keeps upstream's own `env_file: ../.env` pointing at the repository-root `.env`, so the copy needs no edit and one settings file suffices. The two `.env.example` files are merged by appending upstream's template verbatim as a delimited block under the repo-local keys (no key overlaps). A lock file records source and commit; a new drift check compares every locked file and the template block with upstream `main` and runs as a second job in `schema-drift.yml`. See [research.md](research.md).

## Technical Context

**Language/Version**: Bash (macOS bash 3.2 compatible), YAML; no Python change
**Primary Dependencies**: `curl`, `cmp`, `diff`, `docker compose` 2.24+ (existing); no new tools
**Storage**: N/A (files only; no `db-migration.md`)
**Testing**: `scripts/bash/test-check-compose-drift.sh` (new, file:// upstream), `scripts/bash/test-stack.sh` (re-pointed, not loosened), `docker compose config` checks, shellcheck, `check-no-old-name.sh`, `check-license-headers.sh`
**Target Platform**: developed on macOS with Docker Desktop; CI on ubuntu runners
**Project Type**: stack scripts and configuration (no service code changes)
**Performance Goals**: N/A; drift check finishes in under 1 minute (about 20 small fetches)
**Constraints**: vendored files byte-identical to upstream (changed only by re-copying); no credentials in the template; never overwrite an existing `.env`; local commands need no network; `make ci` stays offline
**Scale/Scope**: about 25 vendored files (about 180 KB), about 10 files of scripts, docs and compose re-pointed

## Constitution Check

| Principle | Status |
|---|---|
| I. Specs as source of truth | Pass. Spec 016 first. The plan amends FR-009 (job goes in `schema-drift.yml`, the existing drift workflow, since `ci.yml` has no schedule). |
| II. Agentic-first | Pass. Mechanical copy and re-pointing. |
| III. Test-first gates | Pass. The drift-check self-test and the re-pointed stack tests are written before the scripts they cover. |
| IV. Structured documentation | Pass. Migration note under `docs/migrations/`, README, `CLAUDE.md`, `docs/plans/ARCHITECTURE.md`. |
| V. Security by default | Pass. No secrets in the template (blank or placeholder values); the copied compose carries upstream's `# legit:ignore` marks for dev-only passwords. |
| VI. Simplicity | Pass with one cost: copies about 180 KB the repository now owns. Rejected a patched copy (needs a patch drift mechanism) and a fetch-on-setup step (the user chose option 3). |

No violations; Complexity Tracking is empty. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/016-vendor-cognition-fabric-compose/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── check-compose-drift.md
│   └── lock-file.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
deploy/
├── docker-compose.yml                  # vendored (upstream deploy/docker-compose.yml)
├── clickhouse-rabbitmq-config.xml      # vendored
├── otel-collector-config.yaml          # vendored
├── event-exporter-config.yaml          # vendored
├── demo-ce/config/config.json          # vendored
├── docker-db/{Dockerfile,README.md,init-extensions.sql}   # vendored
├── scripts/*                           # vendored
├── cognition-fabric.lock               # new: source, commit, file list
├── docker-compose.cf-overrides.yml     # existing; header comment re-pointed
└── event-exporter-rules.yaml           # existing
.env.example                            # merged: repo-local keys + upstream block
docker-compose.yml                      # include path and env_file re-pointed
scripts/bash/
├── check-compose-drift.sh              # new
├── test-check-compose-drift.sh         # new
├── stack.sh                            # one settings file; no submodule check
└── test-stack.sh                       # re-pointed
.github/workflows/schema-drift.yml      # + compose-drift job, path filters
Makefile                                # + compose-drift target next to schema-drift
.gitmodules, cognition-fabric           # removed
.gitignore                              # + deploy/.secrets
```

**Structure Decision**: flat into `deploy/`, not a `platform/` subfolder, because upstream's `../.env` then resolves to the root `.env` and no vendored byte changes. Not vendored: upstream `deploy/Makefile`, `README.md`, `.gitignore`, `enforcement/` (the stack does not use them; `enforcement/` has its own compose files).

## Complexity Tracking

Empty.
