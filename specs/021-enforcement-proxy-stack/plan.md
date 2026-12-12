# Implementation Plan: Optional enforcement proxy in the full-stack environment

**Branch**: `feat/021-enforcement-proxy-stack` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/021-enforcement-proxy-stack/spec.md`

## Summary

`make stack-up` gains an opt-in step that starts the `ioc-project/enforcement-proxy` runtime (Envoy adapter, Docker) next to the platform. The proxy's own files (launcher, controller helper, image-policy library, runtime Compose recipe, env and identity samples) are vendored verbatim into `deploy/enforcement-proxy/`, keeping upstream's relative layout so the launcher finds its siblings. `scripts/bash/stack.sh` calls upstream's launcher (`up` / `down`) only when `IOCCE_ENFORCEMENT_PROXY=true`; the root Compose project is the "application context" the controller enrolls. Images are pulled or pre-acquired, never built here. The drift check, the smoke tests and the docs are extended. Disabled, nothing changes.

## Technical Context

**Language/Version**: Bash 3.2 compatible (stack scripts); vendored upstream Python 3 and Bash left untouched
**Primary Dependencies**: Docker Compose 2.24+; vendored launcher `run-enforcement-proxy-runtime.sh` → `adapter_controller.py` → `literal_dotenv.py`, `enforcement-images.sh`; the published operator image (`ioc-operator-docker`) and sidecar/WASM images; `envoyproxy/envoy:contrib-v1.38.0`; `python3` on the host (the launcher needs it)
**Storage**: files and Docker volumes only: the launcher's private state root and the recipe's two named volumes; no database (no `db-migration.md`)
**Testing**: `scripts/bash/test-stack.sh` (config level, no stack needed), `test-check-compose-drift.sh` self-test extended, shellcheck, `docker compose config`
**Target Platform**: Docker Desktop on macOS, Linux Docker
**Project Type**: deployment tooling in a web-service repository (single project)
**Performance Goals**: disabled path adds no measurable time to `stack-up`; enabled path bounded by `RUNTIME_WAIT_TIMEOUT` (default 180 s)
**Constraints**: vendored files verbatim; no credentials committed; no proxy image built here; the Envoy adapter on Docker only; the OpenShell settings are rejected; `.env` stays git-ignored
**Scale/Scope**: about 7 vendored files, 1 lock file, 1 `.env.example` block, changes in `stack.sh`, `Makefile`, `check-compose-drift.sh`, `test-stack.sh`, 2 docs pages

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Specs as source of truth | Pass: spec 021 exists before any change; docs and `CLAUDE.md` constraints updated at implement time |
| III. Test-first | Pass: `test-stack.sh` and drift self-test cases are written first (tasks order), covering FR-002, FR-008, FR-011, FR-012 |
| IV. Structured documentation | Pass: docs pages and `docs/plans` references updated |
| V. Security by default | Pass: no secrets in source, the controller alone gets the Docker socket (upstream's design), protected state mode 0700, content never logged (FR-014) |
| VI. Simplicity | Pass with note: reuses upstream's launcher instead of reimplementing it (FR-015); the proxy block shares the stack's one settings file; no generated env file |

No violations; Complexity Tracking is empty. Re-checked after design: unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/021-enforcement-proxy-stack/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── make-targets.md
│   └── settings.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
deploy/
├── enforcement-proxy.lock                      # source, commit, file list (upstream relative paths)
└── enforcement-proxy/                          # verbatim copies, upstream layout kept
    ├── deployments/compose/enforcement-proxy-runtime/
    │   ├── compose.yaml
    │   ├── identities.yaml.sample
    │   └── integration.env.sample
    └── scripts/
        ├── lib/{enforcement-images.sh,literal_dotenv.py}
        └── runtime/{run-enforcement-proxy-runtime.sh,adapter_controller.py}
deploy/enforcement-proxy-identities.default.yaml  # committed stack default (no IDs)
.env.example                                    # + repo switch, + proxy block between BEGIN/END markers
scripts/bash/
├── stack.sh                                    # proxy up/down/clean, preflight, generated runtime env
├── stack-proxy-identities.sh                   # generates identities.yaml from the onboarded MAS
├── check-compose-drift.sh                      # also reads deploy/enforcement-proxy.lock
├── test-check-compose-drift.sh                 # new cases
└── test-stack.sh                               # disabled/enabled config cases
Makefile                                        # + stack-proxy-identities target
docs/                                           # stack guide + configuration reference
.gitignore                                      # identities.yaml, .ioc-runtime/
```

**Structure Decision**: single project; the vendored tree lives under `deploy/` like the platform files and keeps upstream's relative paths because the launcher derives its root from its own location (`scripts/runtime/../..`) and looks for the recipe at `deployments/compose/enforcement-proxy-runtime/compose.yaml`.

## Complexity Tracking

None.
