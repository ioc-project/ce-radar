# Implementation Plan: Platform and enforcement-proxy files from git submodules

**Branch**: `feat/022-submodule-deploy-files` | **Date**: 2026-12-12 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/022-submodule-deploy-files/spec.md`

## Summary

Replace the byte-for-byte copies of `ioc-project/cognition-fabric` (feature 016) and `ioc-project/enforcement-proxy` (feature 021) with git submodules at `deploy/cognition-fabric` and `deploy/enforcement-proxy`, pinned to the commits the lock files record today. The root `docker-compose.yml` includes the platform file from the submodule; a link from `deploy/cognition-fabric/.env` to the root `.env` keeps one settings file; `.env` and `.env.proxy` are generated at setup from this repository's keys plus the submodules' own templates. The lock files, the copy drift check and `ci-compose` go away; CI fetches submodules and Dependabot bumps them. A scratch experiment (research R1) already rendered the stack this way: the only differences from the golden rendering are the platform file paths.

## Technical Context

**Language/Version**: Bash 3.2-compatible shell (`scripts/bash/stack.sh`), Docker Compose 2.24+ YAML, GitHub Actions YAML
**Primary Dependencies**: git submodules, Docker Compose `include`, GNU Make; no new tool
**Storage**: N/A (files only; `.env`, `.env.proxy` stay git-ignored)
**Testing**: `scripts/bash/test-stack.sh` (stub docker, golden rendering), `make ci`-level lint and license checks
**Target Platform**: macOS developer machines (Docker Desktop) and Linux CI
**Project Type**: deployment tooling in a web-service repository
**Performance Goals**: fail-fast check for a missing submodule before any docker command (SC-004)
**Constraints**: upstream files are never edited; submodule working tree stays clean; proxy off renders as before, paths aside; existing `.env`/`.env.proxy` kept
**Scale/Scope**: two submodules; about 30 copied files and 2 lock files removed; one script (`stack.sh`) and its tests, Makefile, three workflows, docs

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Specs as source of truth | Pass: spec 022 exists before any change; `CLAUDE.md` constraints and docs updated at implement time |
| III. Test-first | Pass: tests in `test-stack.sh` change first (tasks order) |
| IV. Structured documentation | Pass: stack docs, CI docs, migration note 022 |
| V. Security by default | Pass: both upstreams are public; no credential needed; `.env` link stays git-ignored; no secret committed |
| VI. Simplicity | Pass: removes a custom drift mechanism and two lock files in favour of git's own pinning |

Rule change to record: feature 016's "no submodules" becomes "two submodules, both under `deploy/`". Complexity Tracking is empty. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/022-submodule-deploy-files/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/setup-and-checks.md
└── tasks.md          # by /speckit.tasks
```

### Source Code (repository root)

```text
.gitmodules                          # new: two submodules
deploy/
├── cognition-fabric/                # submodule (platform repo; compose file at deploy/cognition-fabric/deploy/docker-compose.yml)
├── enforcement-proxy/               # submodule (proxy repo; launcher at scripts/runtime/...)
├── docker-compose.cf-overrides.yml  # kept
├── event-exporter-rules.yaml        # kept
├── mad_attack_env/                  # kept
└── enforcement-proxy-identities.default.yaml   # kept
# removed: deploy/{docker-compose.yml,clickhouse-rabbitmq-config.xml,otel-collector-config.yaml,event-exporter-config.yaml,
#          docker-db,demo-ce,scripts}, deploy/cognition-fabric.lock, deploy/enforcement-proxy.lock
docker-compose.yml                   # include path
.env.example, .env.proxy.example     # this repository's keys only
scripts/bash/stack.sh                # paths, setup generation, link, checks
scripts/bash/test-stack.sh           # tests first
scripts/bash/check-compose-drift.sh, test-check-compose-drift.sh   # removed
scripts/bash/check-license-headers.sh (+ test)   # lock-file skips removed
Makefile, .github/workflows/{ci,lint,schema-drift}.yml, .github/dependabot.yml
tests/golden/stack-config.proxy-off.yaml        # regenerated (path lines only)
docs/, README.md, CLAUDE.md, docs/migrations/022-submodule-deploy-files.md
```

**Structure Decision**: submodule paths as the user specified (`deploy/cognition-fabric`, `deploy/enforcement-proxy`). The platform's own `deploy/` folder ends up one level down, so every upstream relative path keeps resolving inside the submodule.
