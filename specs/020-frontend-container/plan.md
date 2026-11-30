# Implementation Plan: Detection UI delivered as a container of the stack

**Branch**: `feat/020-frontend-container` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/020-frontend-container/spec.md`

## Summary

Package `frontend/` (React/Vite static app, branch `ce-frontend`) as an image and add it to the stack the way the
detector service is added: its own `frontend/docker-compose.yml`, included by the root `docker-compose.yml`, started
by `make stack-up`. A two-stage `frontend/Dockerfile` builds the app with Node and serves `dist/` with an unprivileged
nginx on container port 8080, published on host port `IOCCE_UI_PORT` (default 3000). Settings are read at container
start: an entrypoint script writes `runtime-config.js` from `IOCCE_UI_*` variables, which `index.html` loads before
the app; `src/config.ts` prefers those values over the build-time `VITE_*` ones, so the dev server is unchanged. The
browser keeps calling the SCOPE API and the management API at their published host ports. `stack.sh` checks the new
port and prints the UI endpoint; the stack smoke tests check the wiring.

## Technical Context

**Language/Version**: TypeScript 5 (existing app), POSIX sh (entrypoint), Dockerfile, Compose 2.24+
**Primary Dependencies**: `node:22-alpine` (build stage), `nginxinc/nginx-unprivileged:1.29-alpine` (runtime); both public
**Storage**: N/A (stateless static server; no `db-migration.md`)
**Testing**: `scripts/bash/test-stack.sh` (config-level tests, no stack needed) extended first; `npm run build`;
`docker build`; a live check with the running stack (headless Chrome, as for the UI)
**Target Platform**: Linux container, local Docker Desktop on macOS (the stack's platform)
**Project Type**: web-application static frontend, added as a service of the existing compose stack
**Performance Goals**: portfolio visible < 5 s after the stack reports ready (SC-001)
**Constraints**: public images only, no credentials, non-root, no source or settings files in the image (FR-007);
host port 3000 default, checked with the other ports (FR-003); no data proxied (FR-006); dev server unchanged (FR-008)
**Scale/Scope**: one service; touches `frontend/` (Dockerfile, ignore file, nginx conf, entrypoint, compose file,
`public/runtime-config.js`, `index.html`, `src/config.ts`), root `docker-compose.yml`, `scripts/bash/stack.sh`,
`scripts/bash/test-stack.sh`, `.env.example`, docs (`README.md`, `frontend/README.md`, `docs/operations/stack.md`,
`docs/getting-started/full-stack.md`, `CLAUDE.md`)

## Constitution Check

| Principle | Check |
| --- | --- |
| I. Specs as source of truth | Spec 020 written first; plan and tasks follow it |
| II. Agentic-first | Plan, tasks and quickstart let an agent implement and verify without guidance |
| III. Test-first gates | Stack config tests for the new service, port and healthcheck are added before the compose file and fail first; `npm run build` and the live check gate the end |
| IV. Structured documentation | README, UI README, `docs/operations/stack.md`, getting started and `CLAUDE.md` updated |
| V. Security by default | Public pinned images; non-root nginx; allow-list build context (no `.env`, no `node_modules`); no secrets (only public URLs and names); security headers on the static server |
| VI. Simplicity | One image, one service, one entrypoint script; no proxy, no extra config service; dev path untouched |

Gate: PASS (no violations, no complexity tracking needed). Re-checked after design: PASS.

## Project Structure

### Documentation (this feature)

```text
specs/020-frontend-container/
├── plan.md              # This file
├── research.md          # Phase 0
├── data-model.md        # Phase 1: the UI settings
├── quickstart.md        # Phase 1: build, start, check
├── contracts/
│   └── runtime-config.md  # Phase 1: settings → runtime-config.js → app
├── checklists/requirements.md
└── tasks.md             # /speckit.tasks
```

### Source Code (repository root)

```text
docker-compose.yml                # + include frontend/docker-compose.yml
.env.example                      # + IOCCE_UI_* block (commented defaults)
frontend/
├── Dockerfile                    # build (node) → runtime (nginx-unprivileged)
├── Dockerfile.dockerignore       # allow-list build context
├── docker-compose.yml            # service ioc-radar-ui
├── docker/
│   ├── nginx.conf                # SPA fallback, no-cache for runtime-config.js, headers
│   └── runtime-config.sh         # writes runtime-config.js from IOCCE_UI_* at start
├── public/runtime-config.js      # dev default: empty config
├── index.html                    # + <script src="/runtime-config.js">
└── src/config.ts                 # runtime values first, then VITE_*, then defaults
scripts/bash/
├── stack.sh                      # REQUIRED_SERVICES, DEFAULT_PORTS, endpoints
└── test-stack.sh                 # UI service, port, healthcheck, endpoint
```

**Structure Decision**: the UI joins the stack like `ioc-radar/` does: a compose file next to its source, included by
the root compose file, built from the repository by `make stack-up` (`compose up --build`).

## Complexity Tracking

None.
