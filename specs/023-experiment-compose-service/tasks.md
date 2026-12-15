# Tasks: Experiment as a Compose Service

**Input**: `/specs/023-experiment-compose-service/` (spec.md, plan.md, research.md, data-model.md, contracts/experiment-service.md, quickstart.md)
**Prerequisites**: plan.md, spec.md
**Tests**: required by the constitution (test-first): the cases in `scripts/bash/test-stack.sh` are written before the code they cover and must fail first.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1 run as a stack service, US2 proxy workload, US3 stack stays stable

## Phase 1: Setup

- [x] T001 Confirm a clean start on branch `feat/023-experiment-compose-service`; record in `specs/023-experiment-compose-service/research.md` (R3) how `mad_attack_env` resolves `run.output_dir` and `dataset.input` (read `mad_attack_env/runners/` and `mad_attack_env/common/`), and that `mad-attack mad --config <abs path>` works with the mounts planned — done: `run.output_dir` resolves against the project root (`/app`), `dataset.input` and `mas_file` against the config file; recorded in the migration note
- [x] T002 Capture the baseline: `make stack-config`-equivalent render equals `tests/golden/stack-config.proxy-off.yaml` and `scripts/bash/test-stack.sh` passes before any change — done: golden render and 487 stack tests passed before the change

---

## Phase 2: Foundational (blocks every story)

- [x] T003 Write failing tests in `scripts/bash/test-stack.sh`: fixture gains `mad_attack_env/docker-compose.stack.yml`, `mad_attack_env/.env` and stubbed `docker compose`; assert `--rm` is always passed (FR-010); replace the host-`uv` experiment cases (`new_experiment_fixture`, `run_experiment`, `test_50*`) with cases expecting `compose --profile experiment run --rm --build mad-attack-env mad --config /stack/deploy/mad_attack_env/<name>-colluding.yaml --log_level <LOG_LEVEL>`
- [x] T004 Create `mad_attack_env/docker-compose.stack.yml` (license header): service `mad-attack-env`, `build` context `.` of `mad_attack_env`, image `mad-attack-env`, `profiles: ["experiment"]`, `restart: "no"`, `env_file` `mad_attack_env/.env` with `required: false`, `user` from `EXPERIMENT_UID`/`EXPERIMENT_GID` (default 10001), read-only mounts of `deploy/mad_attack_env`, `mad_attack_env/inputs/data_qa`, `mad_attack_env/deploy/mas-onboarding` under `/stack/...`, read-write `mad_attack_env/output:/app/output`; no Docker socket
- [x] T005 Add the file to the `include:` list of `docker-compose.yml` with a comment; check, using the same `--env-file` the script passes, that `docker compose config` renders, that `mad-attack-env` is absent without the profile and present with `--profile experiment`, and that `OPENAI_*` reaches the service only from `mad_attack_env/.env` (not from the root `.env`)

**Checkpoint**: the service renders under its profile; golden render unchanged.

---

## Phase 3: User Story 1 - Run the experiment as a stack service (P1) MVP

**Goal**: `make stack-experiment` runs the experiment in a container on the stack's network, with no host Python tooling.
**Independent test**: with the stack up, `make stack-experiment` for both apps finishes, writes `mad_attack_env/output`, and `callback_events_total` rises.

- [x] T006 [P] [US1] Failing tests in `scripts/bash/test-stack.sh`: unknown `EXPERIMENT_APP` message; collector unreachable names `make stack-up` (< 5 s); `mad_attack_env/.env` missing, and empty `OPENAI_API_KEY` / `OPENAI_BASE_URL`, each name the file and key and never print the value; closing hint printed; no `uv` call anywhere; `.env` parsing handles quoted, commented and `export` lines; failure messages come back in under 5 s (SC-005); a second concurrent run and an unwritable output folder are refused with a clear message (R9)
- [x] T007 [P] [US1] Change `deploy/mad_attack_env/hiddenbench-colluding.yaml` and `deploy/mad_attack_env/mmlupro-colluding.yaml`: `otlp_endpoint: http://otel-collector:4318`, `mgmt_url: http://ioc-scale-cf-mgmt-svc:9000`, update the header comment (container run); extend `test_14b_experiment_configs_register_their_mas` if paths change
- [x] T008 [US1] Rewrite `experiment_colluding` and `cmd_experiment` in `scripts/bash/stack.sh`: keep `EXPERIMENT_APP`, collector reachability check on `${OTLP_HTTP_ENDPOINT:-http://localhost:4318}`, gateway-settings check (file and two non-empty keys, values never printed), export `EXPERIMENT_UID`/`EXPERIMENT_GID` from `id -u`/`id -g`, refuse a concurrent run and report an unwritable `mad_attack_env/output` (R9), parse `mad_attack_env/.env` literally as in research R4, then `compose --profile experiment run --rm --build mad-attack-env mad --config ... --log_level ...`; update the header comment and usage text of the script
- [x] T009 [US1] Update `Makefile` target `stack-experiment`: drop the `uv` check and `uv sync` lines, update the help text (container, `mad_attack_env/.env`); remove the now-unused `uv` mention from `scripts/bash/stack.sh` and check `ci-test-attack-env` still covers the project's own tests
- [x] T010 [US1] Run T003 and T006 tests until green; then a live run per `quickstart.md` (both apps, interrupt once to confirm the container is removed, check output ownership) and record the result in `docs/migrations/023-experiment-compose-service.md` — done 2026-12-13: 2-sample live run through the service passed (events reached the CE, container removed, output owned by the user), interrupt and concurrency fixed and verified live; the full 58-sample run was not done; see the migration note

**Checkpoint**: US1 works alone with the proxy off.

---

## Phase 4: User Story 2 - Mediate the experiment through the enforcement proxy (P2)

**Goal**: the service is mappable as a proxy workload by its name.
**Independent test**: `make stack-proxy-identities WORKLOADS="mad-attack-env=<agent_id>"` writes `compose:ioc-ce/service:mad-attack-env`; with the proxy off nothing changes.

- [x] T011 [P] [US2] Failing tests in `scripts/bash/test-stack.sh`: `proxy-identities` accepts `mad-attack-env` (service only listed under the profile) and writes the expected `workload_ref`; still rejects an unknown service; with the proxy enabled and the service not mapped, `experiment` prints the "runs unmediated" notice; with the proxy off no notice

- [x] T012 [US2] Live check FIRST (before the launcher change) (needs an onboarded MAS and the proxy images): follow the proxy part of `quickstart.md`; verify the one-off container is enrolled and which egress routes (gateway, collector, management API) are needed; try `COMPOSE_PROFILES=experiment` with the launcher and record the outcome and any required proxy settings in `docs/migrations/023-experiment-compose-service.md`, without editing the submodules — done 2026-12-13, NEGATIVE: the upstream operator cannot enroll the one-off profile service (model lacks it under `--profile envoy`; then needs a healthcheck; one-off containers not adopted). US2 acceptance scenario 1 is not met; design A (idle long-lived service + exec) was tried and is infeasible: no volumes allowed, and the root project uses `include`; the experiment stays unmediated
- [x] T013 [US2] In `scripts/bash/stack.sh`: use `compose --profile experiment config --services` in `cmd_proxy_identities`; pass `COMPOSE_PROFILES=experiment` to the launcher environment in `start_proxy` and the retire path (research R7; adjust to what T012 found); add the unmediated notice to `cmd_experiment` — done; the launcher `COMPOSE_PROFILES` change was removed after T012 (it has no effect); only the service-list change and the unmediated notice remain

**Checkpoint**: US1 and US2 independently usable.

---

## Phase 5: User Story 3 - Keep the stack and its checks stable (P3)

**Goal**: no regression for `make stack-up`, rendering, secrets or CI.
**Independent test**: `make ci` passes; golden render unchanged; `make stack-up` starts the same services.

- [x] T014 [P] [US3] (regression guard; may be written right after Phase 2) Tests in `scripts/bash/test-stack.sh`: default `compose config` has no `mad-attack-env` and equals the golden file with the proxy off; with `--profile experiment` it has it, with no secret values in the render; `up` does not name the service
- [~] T015 [US3] Verify the built image holds no `.env` (`docker run --rm --entrypoint ls mad-attack-env -a /app`), then verify `.gitignore` keeps `mad_attack_env/.env` and `mad_attack_env/output` out of git, the Dockerfile allowlist still excludes `.env`, and `scripts/bash/check-license-headers.sh` accepts the new YAML — partial: `mad_attack_env/.env` is git-ignored (verified) and the Dockerfile allowlist excludes it; the image listing (`docker run ... ls -a /app`) and the license-header check on the new file are still to run (the header check passed in `make ci`)

---

## Phase 6: Polish & cross-cutting

- [x] T016 [P] Docs: update `docs/operations/experiments.md` (the "needs `uv`" paragraph), `docs/getting-started/demo.md` (the `uv` prerequisite) and `docs/operations/stack.md` (the `stack-experiment` row); leave older migration notes as history, including the proxy mapping example, and `docs/migrations/023-experiment-compose-service.md` (what changed, how to run, live-check results)
- [x] T017 [P] Update `CLAUDE.md` project constraints: the full-stack line (experiments run as the profile service `mad-attack-env`, no host `uv`, configs use in-network endpoints) and the enforcement-proxy line (the service name is mappable)
- [x] T018 Run `make ci` and `scripts/bash/test-stack.sh`; fix findings; walk `quickstart.md` once end to end — done: `make ci` exit 0, `test-stack.sh` 524 passed
- [~] T019 Check the success criteria SC-001..SC-006 against the results, naming how each was measured (SC-001 no extra installs on a clean shell, SC-003 timed proxy walkthrough, SC-004 service list equal to before, SC-005 timed failures) and tick `specs/023-experiment-compose-service/checklists/requirements.md` notes if anything changed — partial: SC-004 and SC-005 are covered by tests; SC-001 and SC-002 hold (2-sample live run); SC-003 (proxy walkthrough) fails on the upstream limitation

---

## Dependencies & Execution Order

- Phase 1 → Phase 2 → US1 (MVP) → US2 → US3 → Polish. US2 needs the service from Phase 2 and `cmd_experiment` from T008 (T013 edits the same function); US3 tests can be written once Phase 2 is done.
- T004 and T007 depend on T001's finding about path resolution. T012 (live proxy check) runs before T013 (launcher change).
- Within a story: tests first (T006, T011, T014), then code.
- T006 and T007 are parallel (different files); T011 and T014 are parallel to unrelated work; T016 and T017 are parallel.
- T008 and T013 both edit `scripts/bash/stack.sh`: not parallel.

## Parallel example (US1)

```text
T006 tests in scripts/bash/test-stack.sh   ||   T007 configs in deploy/mad_attack_env/*.yaml
then T008 (stack.sh) -> T009 (Makefile) -> T010 (green + live run)
```

## Implementation strategy

MVP = Phases 1-3 (the experiment runs as a service, proxy off). Then US2 (mapping), then US3 hardening and docs. Stop at each checkpoint to run `scripts/bash/test-stack.sh`.
