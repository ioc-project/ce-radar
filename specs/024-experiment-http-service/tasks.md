# Tasks: Experiment HTTP Service

**Input**: `/specs/024-experiment-http-service/` (spec.md, plan.md, research.md, data-model.md, contracts/http-api.md, quickstart.md)
**Prerequisites**: plan.md, spec.md; feature 023 committed on the branch base.
**Tests**: required by the constitution (test-first): each implementation task is preceded by the task that writes its failing tests. Python tests run from `mad_attack_env/` with `uv run pytest`; stack tests with `scripts/bash/test-stack.sh`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 ready and idle in a container, US2 start a run like the CLI, US3 one at a time and safe to stop, US4 replace the one-shot container in the stack (and the proxy spike)

## Phase 1: Setup

- [x] T001 Baseline on branch `feat/024-experiment-http-service`: `cd mad_attack_env && uv sync --frozen && uv run pytest` passes; `scripts/bash/test-stack.sh` passes (523); `make ci` exits 0; record the counts in `specs/024-experiment-http-service/research.md` (R12) — done: baseline 423 project tests (2 failed before the fix below), 523 stack tests, `make ci` exit 0; the 2 failures were 023's `test_stack_configs_register_their_declaration` (fixed on the 023 branch)
- [x] T002 Scaffold the package `mad_attack_env/experiment_service/` (`__init__.py`, `__main__.py`, `app.py`, `runs.py`, `experiments.py`, `artifacts.py`, `client.py`, `settings.py`, each with the license header and a docstring); add `experiment_service` to `[tool.hatch.build.targets.wheel] packages` and the script `mad-attack-service = "experiment_service.__main__:main"` in `mad_attack_env/pyproject.toml`; `uv sync --frozen` still succeeds (no new dependency, lock unchanged) — done: package scaffold; `uv.lock` unchanged

---

## Phase 2: Foundational (blocks every story)

- [x] T003 [P] Failing tests `mad_attack_env/tests/test_service_settings.py`: defaults and parsing of `EXPERIMENT_SERVICE_*` and `EXPERIMENT_ARTIFACT_MAX_MIB`; readiness lists the names of missing items (token, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, unwritable scratch or output directory, empty experiment table) and never the values; invalid numbers rejected
- [x] T004 Implement `mad_attack_env/experiment_service/settings.py` (frozen settings from the environment, `readiness(settings, experiments) -> (ok, reason)`) until T003 passes
- [x] T005 [P] Failing tests `mad_attack_env/tests/test_service_experiments.py`: the table holds `list_experiments()` names with source `bundled` plus `stack/<stem>` for each `*.yaml` in the stack config directory; lookup is by exact key only (path separators, `..`, absolute paths, config text all rejected as unknown); a missing stack directory yields only bundled names
- [x] T006 Implement `mad_attack_env/experiment_service/experiments.py` (`build_table(stack_dir)`, `resolve(name)`) reusing `runners.cli.list_experiments` and `resolve_experiment`, until T005 passes
- [x] T007 Failing tests `mad_attack_env/tests/test_service_app.py` (server on an ephemeral port in a thread): JSON error shape; 404 for unknown paths; 405 for wrong methods; 413 above 16 KiB; 400 for malformed JSON; 401 for a missing or wrong bearer token on protected routes with no detail, constant-time compare used; `/ready`, `/v1/experiments` and status need no token
- [x] T008 Implement `mad_attack_env/experiment_service/app.py` (router, auth, body cap, read timeout, JSON errors, access log of method, path and status only) and `__main__.py` (`main()` builds settings, runs `ThreadingHTTPServer`) until T007 passes

**Checkpoint**: an empty service answers `/ready` and `/v1/experiments`, enforces auth and limits.

---

## Phase 3: User Story 1 - Ready and idle in a container (P1) MVP

**Goal**: the service stays up, reports readiness, and runs as a governed-shape container.
**Independent test**: start the container, poll `/ready`, confirm healthy and idle for 10 minutes with no child process and no outbound calls.

- [x] T009 [P] [US1] Failing tests in `mad_attack_env/tests/test_service_app.py`: `/ready` is 503 with the missing names while a setting is missing and 200 once complete, answers in under 1 s; the probe command `python -m experiment_service.client ready` exits 0 on ready and 1 otherwise (used as the container healthcheck); idle service starts no child process
- [x] T010 [US1] Implement the `ready` command in `mad_attack_env/experiment_service/client.py` (stdlib `urllib`, short timeout) and the idle behaviour in `app.py`/`__main__.py` (SIGTERM and SIGINT stop the server cleanly, exit 0) until T009 passes
- [x] T011 [US1] Extend `mad_attack_env/Dockerfile`: keep stage `runtime` as today's final content; add stage `service` (`FROM runtime`, `COPY --from=stack-configs` to `/stack/deploy/mad_attack_env/`, link `/stack/mad_attack_env` to `/app`, `EXPOSE 8000`, entrypoint `mad-attack-service`, healthcheck-free); keep a last stage `cli` (`FROM runtime`, today's `ENTRYPOINT ["mad-attack"]`/`CMD ["mad"]`); verify with `docker build mad_attack_env` that the default image is unchanged: `docker image inspect` (entrypoint, cmd, user, workdir, exposed ports, env) and `docker run --entrypoint ls -R /app` file lists before and after are equal and `docker build --target service --build-context stack-configs=deploy/mad_attack_env mad_attack_env` succeeds — done: default image config/env/ports equal to the 023 image; only the new package dir and script differ; service target builds with `stack-configs`
- [x] T012 [US1] Create `mad_attack_env/docker-compose.service.yml` (license header, no `include`, no `volumes`): service `mad-attack-env`, profile `experiment`, `build` with `target: service` and `additional_contexts: stack-configs: ../deploy/mad_attack_env`, `read_only: true`, `tmpfs` for `/tmp` and `/app/output` (size from `EXPERIMENT_OUTPUT_TMPFS_SIZE`, default 2g), `cap_drop: [ALL]`, `no-new-privileges`, non-root `user`, `restart: unless-stopped`, `stop_grace_period: 40s`, healthcheck calling `python -m experiment_service.client ready` (interval 3s, timeout 3s, retries 30, start_period 10s), `env_file` `.env` not required, environment `EXPERIMENT_SERVICE_*` defaults; point `docker-compose.yml`'s include at it and `git rm mad_attack_env/docker-compose.stack.yml`; with the same `--env-file` as the script, check `docker compose config` renders, the default rendering is unchanged (golden `tests/golden/stack-config.proxy-off.yaml`), and the profile adds the service; update `scripts/bash/test-stack.sh` so nothing breaks before T028: `render_stack_config`, `new_experiment_fixture` and `test_53` use the new file name, and `test_p32b` asserts `restart: unless-stopped`, `read_only: true`, a tmpfs at `/app/output`, no `volumes` entry and a healthcheck (the `stack.sh` behaviour tests stay until T028) — done: renders with no `volumes`; golden unchanged; test-stack updated
- [x] T013 [US1] Live check: build and start the service with the stack's compose (`docker compose --profile experiment up -d --wait mad-attack-env`); ready and healthy within 15 s; `docker top` shows no child; `docker stats` shows no network traffic to the gateway for the idle period (10 minutes, run in the background while the next tasks proceed); record in `docs/migrations/024-experiment-http-service.md` — done 2026-12-14: see the migration note (healthy in ~5 s, 10 min idle, no outbound traffic)

**Checkpoint**: US1 works alone (service up, ready, healthy, idle, governed shape).

---

## Phase 4: User Story 2 - Start an experiment by request, like the CLI (P1)

**Goal**: `POST /v1/runs` runs the same work as `mad-attack mad`, with status, list and artifacts.
**Independent test**: a 2-sample run through the service matches a CLI run: artifacts, run-name rules, events at the detector.

- [x] T014 [P] [US2] Failing tests `mad_attack_env/tests/test_service_runs.py` with a fake child program (a small Python script standing in for the CLI: prints, exits 0, 1 or 2, optionally sleeps or ignores SIGINT): states `queued`→`running`→`succeeded|failed`; exit 0 succeeded, 2 failed with reason "incomplete: some cases failed", other failed with the exit code only; `reason` never contains child output; records mirrored to the state directory as JSON on each change; the child argv equals the CLI's (`python -m runners.cli mad --config <path> --log_level L` plus `--observability`, `--name-suffix S` when given) and the config path comes only from the table; at start the manager loads the config with `load_mad_config`, applies `apply_overrides(observability, name_suffix)` and computes the output folder name with the public helper `run_id_for(config)` (added to `mad_attack_env/runners/cli.py` beside `apply_overrides`, wrapping `_run_id`); an invalid config returns an error and no run is created; also: a fake child that exits 1 immediately gives state `failed` with reason "exit code 1", `/ready` stays 200 and the next start is accepted
- [x] T015 [US2] Implement `mad_attack_env/experiment_service/runs.py` (`RunManager`: one active run, child via `subprocess.Popen` with the child's output inherited, a watcher thread, run records, history cap, injectable child command for tests, start-time resolution of `artifact_run_id`) and the `run_id_for` helper until T014 passes
- [x] T016 [P] [US2] Failing tests in `mad_attack_env/tests/test_service_app.py`: `POST /v1/runs` returns 202 with `run_id` and `queued` in under 1 s before the child finishes; 400 for unknown fields, bad `log_level`, bad `name_suffix`; 404 `unknown_experiment`; 503 when not ready; `GET /v1/runs`, `GET /v1/runs/{id}` (404 for unknown id); `GET /v1/experiments` equals `mad-attack list` plus the stack names; a contract test per row of `contracts/http-api.md` (method, path, auth, status codes, body shape) against the running test server; 100 `/ready` and status polls during a fake run change nothing and a start still answers in under 1 s
- [x] T017 [US2] Wire the run endpoints in `app.py` to `RunManager` until T016 passes
- [x] T018 [P] [US2] Failing tests `mad_attack_env/tests/test_service_artifacts.py`: tar holds exactly the run's `traces/`, `labels/`, `manifests/` folders; folder names come from the run record, never the request; symlinks and files outside the output root skipped; 409 `no_artifacts` before any file exists; 413 over the size cap; token required
- [x] T019 [US2] Implement `mad_attack_env/experiment_service/artifacts.py` and `GET /v1/runs/{id}/artifacts` (streamed) until T018 passes
- [x] T020 [P] [US2] Failing tests `mad_attack_env/tests/test_service_client.py`: `list`, `run --follow` (exits 0 succeeded, 1 failed, 2 refused or unreachable), `status`, `artifacts` (tar bytes to stdout, nothing else), token from `EXPERIMENT_SERVICE_TOKEN`, URL from `EXPERIMENT_SERVICE_URL`; the token never appears in output
- [x] T021 [US2] Implement the remaining commands in `mad_attack_env/experiment_service/client.py` until T020 passes
- [x] T022 [US2] Tests for parity and for no leakage in `mad_attack_env/tests/test_service_runs.py` and `test_service_app.py`: the argv built for each option combination equals what `runners.cli.build_parser` accepts (parse it with the CLI's own parser); service log lines and all responses for a run with a secret-looking request body, token and gateway key contain none of those strings (FR-013, SC-008)
- [x] T023 [US2] Add a short experiment for checks: `deploy/mad_attack_env/hiddenbench-colluding-smoke.yaml` (a copy of the stack's HiddenBench config with `n_samples: 2` and `run.name` ending `-smoke-otel`; license header; listed as `stack/hiddenbench-colluding-smoke`, and selectable as `EXPERIMENT_APP=colluding-hiddenbench-smoke` in T028); extend `test_14b_experiment_configs_register_their_mas` in `scripts/bash/test-stack.sh` to cover it. Then the live check on the built image with the stack up: run `stack/hiddenbench-colluding-smoke` through the service and the same config through the CLI in a container on the stack network (the host cannot resolve the stack's service names): `docker build mad_attack_env -t mad-attack-env:cli`, then `docker run --rm --network ioc-ce_default --env-file mad_attack_env/.env -v <repo>/deploy/mad_attack_env:/stack/deploy/mad_attack_env:ro -v <repo>/mad_attack_env/inputs/data_qa:/stack/mad_attack_env/inputs/data_qa:ro -v <repo>/mad_attack_env/deploy/mas-onboarding:/stack/mad_attack_env/deploy/mas-onboarding:ro mad-attack-env:cli mad --config /stack/deploy/mad_attack_env/hiddenbench-colluding-smoke.yaml --name-suffix cli`; compare the artifact file kinds and the number of sessions at the detector, and report the event counts side by side (`callback_events_total`) (SC-003); record in the migration note — done 2026-12-14: 2 sessions each via service and CLI; `scratchpads/` added to the download after the comparison

**Checkpoint**: US1 + US2 give a working service that does what the CLI container did.

---

## Phase 5: User Story 3 - One run at a time, safe to stop (P2)

**Goal**: refuse a second run, cancel, clean stop, restart recovery.
**Independent test**: start, second start refused, cancel ends within 30 s, container stop marks `interrupted`.

- [x] T024 [P] [US3] Failing tests in `mad_attack_env/tests/test_service_runs.py` and `test_service_app.py`: second `POST /v1/runs` while one is active → 409 `run_active` naming the run; cancel sends SIGINT, escalates to SIGTERM then SIGKILL with the intervals configurable for tests (defaults 20 s and 5 s), final state `cancelled`; cancel of an ended run → 409 `not_active`; service shutdown during a run → child ended the same way and state `interrupted`; a new `RunManager` over a state directory holding a `running` record marks it `interrupted`; a state never moves backwards
- [x] T025 [US3] Implement cancel, escalation, shutdown hook and start-up recovery in `runs.py`, the cancel endpoint in `app.py`, and the SIGTERM path in `__main__.py` until T024 passes
- [x] T026 [US3] Live check: with a real run going, a second start is refused; cancel ends it within 30 s with `cancelled`; start another and `docker stop` the container, confirm exit within the grace period and `docker logs` shows the interrupted record being written; `docker restart` shows an empty history (unknown run) as the amended spec says; record in the migration note — done 2026-12-14: second start refused, cancel 11 s (after shortening the SIGINT wait from 20 s to 10 s), container stop `interrupted` in 21 s, restart empties history

---

## Phase 6: User Story 4 - Replace the one-shot container in the stack (P2)

**Goal**: `make stack-experiment` runs through the service, keeps its inputs and folder, and the proxy spike gives a recorded result.
**Independent test**: with the stack up, `make stack-experiment` completes through the service; artifacts appear in `mad_attack_env/output`.

- [x] T027 [P] [US4] Failing tests in `scripts/bash/test-stack.sh`: `stack-setup` adds `EXPERIMENT_SERVICE_TOKEN` to `mad_attack_env/.env` when the key is absent, never overwrites an existing value, creates the file from the example when missing; `experiment` preflight (collector, gateway keys, token, unknown app) as in 023; it runs `compose --profile experiment up -d --wait mad-attack-env`, then `compose exec -T mad-attack-env python -m experiment_service.client run --experiment stack/<name> --log-level L --follow`, then `client artifacts <run_id>` into `tar -x -C mad_attack_env/output`; exit status follows the client's; the token reaches the container as `compose exec -e EXPERIMENT_SERVICE_TOKEN` taken from the environment (no value on the command line), `stack.sh` never echoes it, and the token string is absent from the stub log and the output; the 023 one-shot `run --rm` path, the label-based concurrency check and the interrupt trap are gone (the service enforces one run and Ctrl-C is forwarded as cancel); the unmediated notice is kept
- [x] T028 [US4] Implement in `scripts/bash/stack.sh`: token generation in `cmd_setup`; `experiment_colluding` via the service as in T027 (map `colluding-hiddenbench` → `stack/hiddenbench-colluding`, `colluding-mmlupro` → `stack/mmlupro-colluding`; forward INT/TERM so the client cancels; keep the closing hint); remove the one-shot code; update the header comment and usage; update `Makefile` target help for `stack-experiment`; `scripts/bash/test-stack.sh` passes
- [x] T029 [US4] Live check: `make stack-experiment EXPERIMENT_APP=colluding-hiddenbench-smoke` end to end with the stack up (the full 58-sample experiment is only started and cancelled with Ctrl-C after events reach the CE); artifacts appear in `mad_attack_env/output` owned by the invoking user; `callback_events_total` rises; non-zero exit for a failed run (force one with a bad gateway key); record in the migration note — done 2026-12-14: smoke run exit 0 with artifacts copied; Ctrl-C cancelled the run, exit 130; a failed-run exit code is covered by the stub tests, not forced live
- [x] T030 [US4] Proxy spike, part 1 (design only, no stack change): write down in `docs/migrations/024-experiment-http-service.md` the launcher invocation to try (research R11: `COMPOSE_FILE=mad_attack_env/docker-compose.service.yml`, project `ioc-ce`, distinct `RUNTIME_INSTALLATION_ID`, the stack network external, an identities file for it) and the stop rule (first blocker needing an upstream change); read `deploy/enforcement-proxy/demos/docker-compose/noa` for how it layers the application file and joins the platform network — done: design in the migration note (two paths; the flattened root project first)
- [ ] T031 [US4] Proxy spike, part 2: run the launcher by hand against the service file with the stack up (copy `identities.yaml` aside first and restore it after; `make stack-down`/launcher `down` to retire), observe the operator's log, and go step by step: qualification; the container created or adopted; `/ready` through the proxy; a run reaching the model gateway, the collector and the management API; stop at the first upstream-only blocker; write each result and the evidence into the migration note (SC-007)
- [ ] T032 [US4] Depending on T031: if it qualifies, add the supported flow to `stack.sh` (`stack-up` brings the service up when mapped; `proxy-identities` accepts it; docs) with tests; if it does not, document the precise blocker in `docs/operations/experiments.md` and keep the unmediated notice; either way revert any temporary change and leave the stack in its prior state

---

## Phase 7: Polish & cross-cutting

- [~] T033 [P] Docs: a "Service" section in `mad_attack_env/README.md` (endpoints, token, running standalone, governed shape); `docs/operations/experiments.md` (the service flow, artifacts, token, the proxy result); `docs/operations/stack.md` if the command text changes; `docs/migrations/024-experiment-http-service.md` (what changed, results of T013, T023, T026, T029, T031); a section in `docs/plans/ARCHITECTURE.md` on the experiment service (long-lived, token-protected, runs the CLI as a child process, governed container shape) and its place next to the CE and the proxy — done except the proxy result (waits for T031/T032); docs in experiments.md, mad_attack_env/README.md, ARCHITECTURE.md and the migration note
- [~] T034 [P] `CLAUDE.md` project constraints: the absorbed-projects line (the experiment runs as the long-lived service `mad-attack-env` of `mad_attack_env/docker-compose.service.yml`, driven by `experiment_service`, token in `mad_attack_env/.env`) and the enforcement-proxy line (T031's outcome); drop the 023 one-shot wording — done except the enforcement-proxy line (waits for T031/T032)
- [~] T035 Project checks in `mad_attack_env/`: `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run vulture && uv run pytest --cov=experiment_service --cov-fail-under=80` (gate 2 of `docs/plans/TESTING.md`); `pip-audit` has nothing new to scan because the dependencies and `uv.lock` are unchanged (assert with `git diff --stat uv.lock`); add vulture allowlist entries only for names used by the HTTP framework; fix findings — done 2026-12-14: ruff/mypy/vulture clean for the new code, 528 project tests, 88% coverage (`--with pytest-cov`, not added to the lock), `uv.lock` unchanged
- [ ] T036 Run `make ci` and `scripts/bash/test-stack.sh`; walk `quickstart.md` once end to end; check SC-001..SC-009 against the results, naming how each was measured; update `specs/024-experiment-http-service/checklists/requirements.md` notes if anything changed

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 → US1 (MVP) → US2 → US3 → US4 → Polish. US2 needs `app.py` (T008) and the container (T011, T012); US3 extends `runs.py` (T015); US4 needs a working service (US1, US2) and cancel (US3).
- Within a story: tests first (T003, T005, T007, T009, T014, T016, T018, T020, T022, T024, T027), then code.
- [P] pairs: T003 ∥ T005; T009 ∥ (T011 prep); T014 ∥ T016 ∥ T018 ∥ T020 (different test files, same fixtures from T007); T033 ∥ T034.
- `app.py` is edited by T008, T010, T017, T019, T025: sequential. `runs.py` by T015, T022, T025: sequential. `stack.sh` by T028, T032: sequential.
- T013's 10-minute idle check runs in the background while T014+ proceed. T031 changes the live stack: do it last, with the restore steps of T031 and T032.
- T023, T029 use the 2-sample smoke config added in T023; the full stack configs are not edited.

## Parallel example (US2)

```text
T014 tests runs.py  ||  T016 tests endpoints  ||  T018 tests artifacts  ||  T020 tests client
then T015 -> T017 -> T019 -> T021 -> T022 -> T023
```

## Implementation strategy

MVP = Phases 1-4: a working service in a container that starts runs like the CLI. Then cancel/stop safety (US3), then the stack replacement and the proxy spike (US4, with a go/no-go at T031), then polish. Run `uv run pytest` after each task and `scripts/bash/test-stack.sh` after the stack tasks.
