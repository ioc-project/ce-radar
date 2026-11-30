# Implementation Plan: Drop the ioc-scale-cf-deployment submodule

**Branch**: `feat/012-drop-cf-deployment-submodule` | **Date**: 2026-11-24 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/012-drop-cf-deployment-submodule/spec.md`

## Summary

The full-stack environment takes its platform compose from the `ioc-scale-cf-deployment` submodule. That compose now lives in `cognition-fabric/deploy/docker-compose.yml`. Re-point the root `docker-compose.yml`, the override file, `scripts/bash/stack.sh`, its smoke tests, the templates and the docs at the new submodule, then remove the old submodule. The CE service code is not touched.

Research ([research.md](research.md)) found three changes beyond a path swap:

1. The platform settings file is **`cognition-fabric/.env`** (template `cognition-fabric/.env.example`), one level above `deploy/`. The old one was `ioc-scale-cf-deployment/.env`. The new template is much larger (it serves all Cognition Fabric components), but the four keys that must be filled in are unchanged.
2. The management service mounts `./.secrets` relative to the compose file, so the directory to create is **`cognition-fabric/deploy/.secrets`**. It is git-ignored there.
3. Relative paths in the platform compose resolve against `cognition-fabric/deploy/`, so the override file's header and the absolute-path exports in `stack.sh` stay, with the new directory named.

Service names, host ports (9000-9003, 5456, 8081, 4317/4318, 8123, 5672 and so on) and the `demo-ce` profile are unchanged, so `REQUIRED_SERVICES` and `DEFAULT_PORTS` are expected to stay as they are. Verification confirms this (task T006).

## Technical Context

**Language/Version**: Bash (macOS bash 3.2 compatible) and YAML; Python 3.13 for the CE is unchanged  
**Primary Dependencies**: Docker Compose 2.24+ (`include`, `env_file`), git submodules, GNU Make, shellcheck. No new dependency.  
**Storage**: N/A (no persisted data; no `db-migration.md`)  
**Testing**: `scripts/bash/test-stack.sh` (fixture-based smoke tests, updated to the new layout) and `docker compose config` against the real submodule  
**Target Platform**: macOS with Docker Desktop (development), Linux containers  
**Project Type**: web-service (single project) plus the stack helper scripts  
**Performance Goals**: N/A; CE endpoint latency and throughput are unaffected  
**Constraints**: submodule tracked files never edited; no committed credentials; every `.env` git-ignored; start fails fast naming the missing submodule, file, credential or port; never print setting values  
**Scale/Scope**: touches `docker-compose.yml`, `deploy/docker-compose.cf-overrides.yml`, `scripts/bash/stack.sh`, `scripts/bash/test-stack.sh`, `.env.example`, `.gitmodules`, `README.md`, `CLAUDE.md`; removes one submodule

## Constitution Check

Checked against `docs/plans/CONSTITUTION.md` (linked from `.specify/memory/constitution.md`) and the gates in `docs/plans/TESTING.md`.

| Principle | Status |
|-----------|--------|
| I. Specifications as the source of truth | Pass: spec, plan and tasks exist before any change; earlier feature specs are left as history |
| II. Agentic-first development | Pass: no per-step human work except the credential confirmation before removal (T015) |
| III. Test-first quality gates | **Deviation**: the stack smoke tests are updated (T005, T009, T010) after the wiring changes (T002-T004, T008), not before, so no failing run was recorded first. Gate 2 (80% coverage) does not apply to bash; Gate 7 (quickstart) needs T018, the full stack start. To justify in the PR or reorder the tasks |
| IV. Structured documentation | Pass for this feature: README, `CLAUDE.md`, quickstart and contract are updated. `docs/plans/ARCHITECTURE.md` does not mention the full-stack platform or its submodule, so there is nothing in it to update |
| V. Security and compliance by default | Pass: no secrets in source, setup never writes values, `.env` files stay git-ignored. Gate 6 (secret scan) is not yet run |
| VI. Simplicity | Pass: no new source files; only paths, messages and docs change |

Re-checked after design: the one deviation is III above; no other violations.

## Project Structure

### Documentation (this feature)

```text
specs/012-drop-cf-deployment-submodule/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── stack-script.md
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks, not created here
```

### Source Code (repository root)

```text
docker-compose.yml                         # include path and env_file point at cognition-fabric
deploy/docker-compose.cf-overrides.yml     # header comment; paths resolve against cognition-fabric/deploy
scripts/bash/stack.sh                      # SETTINGS_FILES, SUBMODULE_FILES, .secrets directory
scripts/bash/test-stack.sh                 # fixture and assertions use the new layout
.env.example                               # comment names the new settings file
.gitmodules                                # entry removed
README.md, CLAUDE.md                       # description, settings location, migration steps
ioc-scale-cf-deployment/                   # removed (submodule)
```

**Structure Decision**: single project; no new files in the source tree. Only the stack wiring, its tests and docs change.

## Design decisions

- **Settings**: `SETTINGS_FILES` second entry becomes `cognition-fabric/.env|cognition-fabric/.env.example|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET`. The placeholder list in `unfilled_settings` already covers `your_nextauth_secret_here`. The new template ships empty values for the keys (`OPENAI_API_KEY=`), which the blank check catches.
- **Submodule check**: `SUBMODULE_FILES` first entry becomes `cognition-fabric|cognition-fabric/deploy/docker-compose.yml`. The message already tells the developer to run `git submodule update --init --recursive`.
- **Secrets directory**: `mkdir -p cognition-fabric/deploy/.secrets` in `cmd_setup`.
- **Include**: root compose includes `cognition-fabric/deploy/docker-compose.yml` plus `deploy/docker-compose.cf-overrides.yml`, with `env_file: cognition-fabric/.env` then `.env` (same precedence as today).
- **Env var overlap**: the new `.env.example` defines many more variables. This repo's `.env` is read last and wins, so it must not define names that clash with them. Task T007 compares the two templates and records any clash in `research.md`; fix it there before relying on this.
- **Removal**: `git submodule deinit -f ioc-scale-cf-deployment`, `git rm -f ioc-scale-cf-deployment`, remove `.git/modules/ioc-scale-cf-deployment`. Done last, after the stack renders and the tests pass, and only after the developer has moved any credentials out of `ioc-scale-cf-deployment/.env` (that file is untracked and would be deleted with the directory).
- **Docs**: README gets a short "Migrating from the old layout" section; historical specs are not edited.

## Complexity Tracking

No violations to justify.
