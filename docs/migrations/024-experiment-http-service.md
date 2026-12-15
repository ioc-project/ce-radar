# 024: the experiment as a long-lived HTTP service

## What changed

- `mad_attack_env/experiment_service/` is a new package (standard library only, console script `mad-attack-service`, `python -m experiment_service`). It reports `/ready`, lists experiments and starts a run by name. Each run is the CLI itself (`python -m runners.cli mad ...`) in a child process, one at a time, so behaviour, artifacts and traces are the CLI's. Cancel is SIGINT, then SIGTERM after 10 s, then SIGKILL after 5 s more; stopping the service does the same and records `interrupted`. Start, cancel and artifact download need `EXPERIMENT_SERVICE_TOKEN`; readiness, the experiment list and run status are open. API: `specs/024-experiment-http-service/contracts/http-api.md`.
- `runners/cli.py` gains the public helper `run_id_for(config)`; nothing else of the CLI changed, and its image is unchanged except for the extra package (checked: entrypoint, cmd, user, workdir, env and ports are identical).
- The Dockerfile has stages `deps`, `runtime`, `service` and `cli` (the last, so the default target is the CLI image as before). `service` bakes the stack's experiment configs (the build context `stack-configs`, passed by Compose `additional_contexts`) under `/stack/deploy/mad_attack_env/`.
- `mad_attack_env/docker-compose.service.yml` replaces 023's `docker-compose.stack.yml`: the long-lived service `mad-attack-env` (profile `experiment`, not started by `make stack-up`; read-only, tmpfs `/tmp` and `/app/output`, no `volumes`, `cap_drop: [ALL]`, a readiness healthcheck, `stop_grace_period: 40s`, no `include`). The default rendering of the stack is unchanged (golden file).
- `make stack-experiment` starts the service on demand, starts the run through the in-container client (`compose exec`, no published port, the token passed by name), follows it, forwards Ctrl-C as a cancel, and copies the artifacts to `mad_attack_env/output` without overwriting any existing file. `EXPERIMENT_APP` also accepts `colluding-hiddenbench-smoke` (2 samples; `deploy/mad_attack_env/hiddenbench-colluding-smoke.yaml`).
- `make stack-setup` creates `mad_attack_env/.env` from its example when missing and generates `EXPERIMENT_SERVICE_TOKEN` there (never overwritten, never printed).
- Also fixed: 023 left the project's own test `test_stack_configs_register_their_declaration` expecting `localhost` endpoints (committed on the 023 branch).

## Live checks (2026-12-14, Docker Desktop on an arm64 Mac, stack up, real gateway credentials)

| Check | Result |
|---|---|
| Ready and idle (T013, SC-001) | healthy in about 5 s from the compose start; 10 minutes idle with no restart, one process (`mad-attack-service`, no child), and no outbound traffic (the container's TX counter did not move) |
| Governed shape (T012) | `docker inspect`: read-only root, no binds or mounts, tmpfs `/tmp` and `/app/output`, `cap_drop: [ALL]`, `no-new-privileges`, user 10001 |
| Run through the service (T023, T029, SC-003, SC-006) | `make stack-experiment EXPERIMENT_APP=colluding-hiddenbench-smoke`: exit 0, the artifacts copied and owned by the invoking user, the CE counted 2 sessions |
| Parity with the CLI (T023, SC-003) | the same config through the CLI container on the stack network: also 2 sessions at the CE (4 in total). The CLI wrote one more kind of file than the service first returned, `scratchpads/`; it was added to the download (the four folders the CLI writes), and the file sets are now the same. Event counts are not separable per run in the CE's counters, so they are not compared; the sessions match |
| Second start (T026, SC-004) | refused with `run_active` |
| Cancel (T026, SC-004) | first run: 21 s (the CLI does not leave on SIGINT while model calls are in flight, so the 20 s wait ran out and SIGTERM ended it); after shortening the wait to 10 s: 11 s |
| Container stop mid-run (T026, SC-005) | exited cleanly in 21 s (grace 40 s); the log records the run as `interrupted` |
| Container restart (T026) | the run history is empty (the run is reported not found), as specified: the governed form has no durable storage |
| Ctrl-C through `stack.sh` (T029) | the run is cancelled in the service, exit status 130 after 22 s (before the shorter wait), the partial artifacts are copied, the service stays up |

An incident to know about: the Ctrl-C check copied the partial artifacts of the full HiddenBench run into `mad_attack_env/output`, where an earlier partial run of the same name (from 11 December) already was. The first version of the copy-out overwrote `manifests/final_14102026-hiddenbench-colluding-combined58-otel/run.json` of that earlier run (its traces, labels, scratchpads and checkpoint were not touched). That file cannot be restored. The copy now never overwrites an existing file and says how many it kept (test `test_52`).

## The enforcement proxy (T030 to T032)

See below; the spike's design is recorded first and its result after it has run.

### Design (T030)

Feature 023 found four limits of the vendored operator: it needs a long-lived workload with a healthcheck, no `volumes`, and a Compose file without `include`. This feature removes the first three. The fourth, `include`, is in the root file of this stack. The NOA demo (`deploy/enforcement-proxy/demos/docker-compose/noa`) keeps the platform and the application in one project built from layered files with `extends` (`compose.platform.yaml`, `compose.yaml`, `compose.envoy.yaml`), passed to the launcher as the file list. Two ways to try, cheapest first:

1. **Flattened root project.** `docker compose --profile experiment config` resolves `include` into one model. Write it to a private, git-ignored file (it holds interpolated settings, so mode 0600, under `.ioc-runtime/`) and run the launcher with `COMPOSE_FILE` pointing at it, project `ioc-ce`, the workload `compose:ioc-ce/service:mad-attack-env`. Expected: the operator accepts the service (healthcheck, no volumes, read-only, no capabilities) and starts an Envoy gateway and a private network for it.
2. **Separate project** for the service alone (`mad_attack_env/docker-compose.service.yml` as the application file, its default network the stack's, an identities file of its own and a distinct `RUNTIME_INSTALLATION_ID`).

Open points either way: whether the operator creates or adopts the container; the routes for the service's three outbound calls, all taken from the original connections in its environment (the model gateway `OPENAI_BASE_URL`, the collector `http://otel-collector:4318`, the management service `http://ioc-scale-cf-mgmt-svc:9000`); and that the workload runs on an internal private network. Stop rule: stop at the first blocker that needs a change in the vendored proxy, and record it with its evidence. The spike changes the live stack (the proxy's controller containers, the identities file), so it runs only with the developer's go-ahead, with `identities.yaml` copied aside first and restored afterwards, and the stack left as it was.

### Result

Not run yet.
