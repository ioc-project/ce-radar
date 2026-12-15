# Research: Experiment HTTP service

## R1. Run the experiment in-process or as a child process
- **Finding**: `BatchDebateRunner.run()` has no cancel hook; it initializes OpenTelemetry globally (`init_observability` / `shutdown_observability`) and the CLI `main` prints its own summary and returns an exit code (0 complete, 2 incomplete). A `finally` already shuts tracing down on `KeyboardInterrupt`.
- **Decision**: each run is a child process `python -m runners.cli mad --config <path> --log_level <L> [--observability] [--name-suffix S]`, started by the service. Cancel = SIGINT (clean tracing shutdown), then SIGTERM after 10 s (was 20 s; the live check in T026 showed the CLI does not leave on SIGINT while model calls are in flight, so a cancel took 21 s), then SIGKILL after 5 s more (inside the 30 s of SC-004); stop of the service does the same and records `interrupted`. Exit code 0 → `succeeded`, 2 → `failed` (reason "incomplete: some cases failed"), other → `failed` with the exit code; cancelled and interrupted are set by the service.
- **Rationale**: identical to the CLI by construction (FR-004, SC-003), no change to the runner, no global-state problems across runs, real cancellation. The CLI stays the single entry point.
- **Alternatives**: import and call `BatchDebateRunner` in a thread (rejected: no cancel, global tracing state, divergence risk); refactor the runner for cooperative cancel (rejected: scope, and the project's runner is a research codebase).

## R2. HTTP server
- **Decision**: standard library `http.server.ThreadingHTTPServer` with a small router; request body cap 16 KiB, read timeout 10 s, JSON errors `{ "error": code, "message": ... }`, no framework.
- **Rationale**: six endpoints; no new dependency means no lock change, no supply-chain review, a smaller image (constitution V, VI). The existing CE uses FastAPI, but that project already carries it.
- **Alternatives**: FastAPI + uvicorn as an optional extra (rejected: dependency and lock churn for six routes; revisit if the API grows).

## R3. Experiment names
- **Decision**: names are `list_experiments()` of the bundled configs (e.g. `final_14102026/hiddenbench-colluding`) plus `stack/<stem>` for the stack's configs baked into the image at `/stack/deploy/mad_attack_env/`. Lookup is a dictionary built at start from those two directories; a caller string is only ever a key. `stack.sh` maps `EXPERIMENT_APP=colluding-hiddenbench` to `stack/hiddenbench-colluding`.
- **Baking the stack configs**: the configs live outside the project's build context (`deploy/mad_attack_env/` at the repository root) and reference `../../mad_attack_env/inputs/...`. Compose `additional_contexts` supplies them to the `service` stage (`COPY --from=stack-configs`), the image places them at `/stack/deploy/mad_attack_env/` and links `/stack/mad_attack_env` to `/app` so the relative paths resolve unchanged. The default (`cli`) stage never references that context, so a standalone `docker build` is unaffected.
- **Alternatives**: copy the configs into the project (rejected: drift); mount them (rejected: governed form has no volumes).

## R4. Authentication
- **Decision**: `Authorization: Bearer <token>` compared with `hmac.compare_digest` against `EXPERIMENT_SERVICE_TOKEN`; required for `POST /v1/runs`, `POST /v1/runs/{id}/cancel` and `GET /v1/runs/{id}/artifacts`. `GET /ready`, `/v1/experiments`, `/v1/runs`, `/v1/runs/{id}` are open. If the token is unset the service is not ready ("EXPERIMENT_SERVICE_TOKEN is not set") and refuses protected calls, so it can never run open by accident.
- **Token source**: `make stack-setup` appends a generated token to the git-ignored `mad_attack_env/.env` when the key is absent (never overwrites); `stack.sh` reads it for the client.

## R5. Readiness
- **Decision**: `GET /ready` → 200 `{"status":"ready"}` only when: token set, `OPENAI_API_KEY` and `OPENAI_BASE_URL` set (non-empty; values never shown), scratch directory writable, output directory writable, experiment table non-empty. Otherwise 503 `{"status":"not_ready","reason":"<names only>"}`. The container healthcheck calls the same URL with the interpreter (`python -c ...`; no curl in the slim image). It does not call the gateway (no spend, no external dependency in the probe).

## R6. Governed container shape (NOA reference)
- **Decision**: `service` stage: non-root user, `read_only: true`, `tmpfs: [/tmp, /app/output]` (sized), `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, no `volumes`, `restart: unless-stopped`, `stop_grace_period: 40s`, healthcheck (interval 3 s, retries 30, start period 10 s), entrypoint `mad-attack-service`. Settings from environment (`env_file` `mad_attack_env/.env`, non-required) plus `EXPERIMENT_SERVICE_*`.
- **Consequence**: artifacts live on tmpfs and vanish with the container; they are fetched through the API (R7). A bigger tmpfs (`EXPERIMENT_OUTPUT_TMPFS_SIZE`, default 2g) is a setting.

## R7. Artifact retrieval
- **Decision**: `GET /v1/runs/{id}/artifacts` streams a `tar` of that run's `traces/<run_id>/`, `labels/<run_id>/`, `manifests/<run_id>/`, `scratchpads/<run_id>/` (the four folders the CLI writes; found in the live comparison, T023; paths from the run record, never from the request; symlinks skipped; size cap `EXPERIMENT_ARTIFACT_MAX_MIB`, default 512). The in-container client writes it to stdout; `stack.sh` extracts it into `mad_attack_env/output` after a run, so the developer's flow and folder are unchanged.
- **Alternatives**: bind-mount output (rejected for the governed form; kept out of the stack default for one consistent path); `docker cp` (rejected: works only with a local engine and bypasses the token).

## R8. Stack flow
- **Decision**: `stack.sh experiment`: preflight as in 023 (collector reachable, gateway keys, token), `compose --profile experiment up -d --wait mad-attack-env` (on demand), then `compose exec -T mad-attack-env python -m experiment_service.client run --experiment <name> --log-level L --follow`, which POSTs, polls status, forwards cancel on Ctrl-C and exits 0/1/2 by status; then `client artifacts <run_id>` piped to `tar -x -C mad_attack_env/output`. `exec` needs no published port and works for a workload on a private network. The service is left running (idle) after a run; `make stack-down` removes it. The 023 one-shot service definition and its concurrency/interrupt code are removed.
- **Not started by `make stack-up`** by default (profile `experiment`); when the proxy is on and the service is mapped, `stack.sh up` includes the profile (provisional until the spike, T031/T032).

## R9. Records and restart
- **Decision**: the active and recent runs are in memory and mirrored to `/tmp/experiment-service/runs/<id>.json` on every state change; at start the service reads them and turns any `running`/`queued` into `interrupted`. In the governed form `/tmp` is a tmpfs: a process restart inside the container keeps them, a container restart clears them (spec amended).

## R10. Logging
- **Decision**: the service logs method, path, status and run id/state only. Child output goes to the container's stdout/stderr unchanged (as the CLI container does today). Tests assert that no response or service log line carries the request body or settings values.

## R11. Spike design (proxy)
- **Hypothesis**: the service file is the application for a second launcher run: `COMPOSE_FILE=mad_attack_env/docker-compose.service.yml`, `COMPOSE_PROJECT_NAME=ioc-ce`, workload `compose:ioc-ce/service:mad-attack-env`, `RUNTIME_INSTALLATION_ID` distinct from the root one, the stack network external. Success = the operator qualifies it and a run works through Envoy; stop at the first upstream-only blocker and record it. Per feature 023 the operator already rejected `volumes`, `include` in the root project and a missing healthcheck; this design avoids all three.

## R12. Failure reasons and the unreachable-gateway case
- **Decision**: a run that cannot reach the model gateway or collector fails inside the child; the service reports state `failed` with the reason "exit code N" only (child output is in the container log, not the API). The service itself stays ready and accepts the next run; the child's own retry settings decide how fast it fails. (Analysis C6.)
