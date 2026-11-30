# Tasks: Detection UI delivered as a container of the stack

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/runtime-config.md](contracts/runtime-config.md), [quickstart.md](quickstart.md)

Format: `- [ ] T### [P] [US#] description (file)`; [P] = can run in parallel.

## Phase 1: Tests first (fail before implementation)

- [x] T001 [US1] Stack config tests: service `ioc-radar-ui` present; publishes host 3000 → 8080; has a healthcheck;
  each host port has one publisher (`scripts/bash/test-stack.sh`, `test_11_config_wiring`, `config_facts`)
- [x] T002 [US1] Stack up tests: the endpoint table lists `http://localhost:3000` (`scripts/bash/test-stack.sh`,
  `test_22_up_free_ports_start_stack`)
- [x] T003 Run `scripts/bash/test-stack.sh` config tests and confirm T001 fails

## Phase 2: User Story 1 — start the stack and open the UI (P1)

- [x] T004 [P] [US1] Allow-list build context (`frontend/Dockerfile.dockerignore`)
- [x] T005 [P] [US1] nginx server: port 8080, SPA fallback, `no-store` for `index.html` and `runtime-config.js`,
  long cache for `/assets/`, security headers (`frontend/docker/nginx.conf`)
- [x] T006 [US1] Two-stage image: `node:22-alpine` build (`npm ci`, `npm run build`) → `nginxinc/nginx-unprivileged:1.31-alpine`;
  web root writable by `nginx` for `runtime-config.js` only (`frontend/Dockerfile`)
- [x] T007 [US1] Service `ioc-radar-ui`: build context, `IOCCE_UI_*` env with defaults, port
  `${IOCCE_UI_PORT:-3000}:8080`, healthcheck, `restart`, `cap_drop: ALL`, `no-new-privileges`
  (`frontend/docker-compose.yml`)
- [x] T008 [US1] Include the UI compose file (`docker-compose.yml`)
- [x] T009 [US1] `REQUIRED_SERVICES` + `ioc-radar-ui`, `DEFAULT_PORTS` + `3000:ioc-radar-ui`, endpoints table
  (`scripts/bash/stack.sh`)

## Phase 3: User Story 2 — settings at start (P2)

- [x] T010 [US2] Entrypoint writing `runtime-config.js` from `IOCCE_UI_*` as JSON strings
  (`frontend/docker/runtime-config.sh`)
- [x] T011 [P] [US2] Dev default `window.__RADAR_CONFIG__ = {};` (`frontend/public/runtime-config.js`) and its
  `<script>` before the app (`frontend/index.html`)
- [x] T012 [US2] Runtime values first, then `VITE_*`, then defaults (`frontend/src/config.ts`,
  `frontend/src/vite-env.d.ts` global type)
- [x] T013 [US2] `IOCCE_UI_*` block with defaults, commented (`.env.example`)

## Phase 4: User Story 3 — dev server alongside (P3)

- [x] T014 [US3] Check `npm start` (3000 since the user's follow-up; 8001 when written) runs with the container (3000) and loads the empty runtime config

## Phase 5: Docs and verification

- [x] T015 [P] Docs: `README.md` (endpoints, Web UI note), `frontend/README.md` (container, settings table),
  `docs/operations/stack.md`, `docs/getting-started/full-stack.md`, `CLAUDE.md` (Detection UI section)
- [x] T016 `npm run build`; `docker build`; `scripts/bash/test-stack.sh` config tests pass; license headers check
- [x] T017 Live: `docker compose up -d --build ioc-radar-ui`; every page and reload in headless Chrome with no
  console error; a changed setting applies after `docker compose up -d ioc-radar-ui` with the same image
  ([quickstart.md](quickstart.md))

## Dependencies

T001–T003 before T004–T009; T010–T012 before T017; T015 after T009 and T013. T004, T005, T011 parallel.
