# Contract: Make targets

All targets live in the root `Makefile`, appear in `make help`, and delegate to `scripts/bash/stack.sh`. Exit code 0 means success; any non-zero exit means the message on stderr names the cause. Targets never print credential values.

| Target | `make help` text | Behaviour |
|--------|------------------|-----------|
| `stack-setup` | Create missing local settings files and list values to fill in | Checks required submodules (FR-012). Creates `.env`, `ioc-scaling-oxp/.env` and `oxp-sample-apps/noa-trip-planner-a2a/.env` from their templates only if absent (mode 0600). Prints each created or kept file and the keys that are still blank. Idempotent: a second run changes nothing. |
| `stack-up` | Start the full stack and wait until ready | Preflight in this order, stopping at the first failure: submodules, settings files exist, required credentials set (these three need no Docker), Compose version, required services present in the merged config. Then a non-blocking warning if Docker has less than 8 GiB, then host ports free (skipped when the stack is already running). Then `docker compose --env-file .env up -d --build --wait --wait-timeout 600`. On success prints the endpoint table. On failure prints the services that are not ready and exits non-zero. |
| `stack-down` | Stop the full stack and keep stored data | `docker compose down --remove-orphans`. Containers and networks removed; named volumes kept. Safe to run when nothing is running. |
| `stack-clean` | Stop the full stack and delete stored data | `docker compose down --remove-orphans --volumes`. Never touches paths outside Docker. |
| `stack-experiment` | Run sample-app experiments to generate events for the stack | Checks submodules, that `oxp-sample-apps/noa-trip-planner/experiments/run_experiment_http.py` exists, that `uv` is installed and that `$APP_URL/ready` (default `http://localhost:8000`) returns success; the a2a app answers 503 there until its runtime is up. Then `uv run --frozen --group experiments -m experiments.run_experiment_http --base-url $APP_URL --coalition ${EXPERIMENT_COALITION:-all_agents}` from the sample app directory (`all` omits `--coalition`; `EXPERIMENT_ARGS` is appended). Never starts the stack. |
| `test-stack` | Run the full-stack environment smoke tests | Runs `scripts/bash/test-stack.sh`: `docker compose config` assertions, rules-file contract, and `stack.sh` behaviour against a stubbed `docker`. Starts no containers. |

## Failure messages (SC-005)

| Cause | Message names |
|-------|---------------|
| Missing submodule | the submodule path and `git submodule update --init --recursive` |
| Missing settings file | the file and `make stack-setup` |
| Missing credential | the file and the key, e.g. `ioc-scaling-oxp/.env: OPENAI_API_KEY` (values are never printed) |
| Occupied port | the port and the service that publishes it |
| Registry pull denied | `ghcr.io` and `docker login ghcr.io` |
| Service not ready within 600 s | the service name and its status |
| Compose too old | the required and installed version |
| Required service missing from the merged config | the service name; says a submodule update probably removed it |
| `stack-experiment`: runner missing, `uv` missing, sample app not ready | the runner path; `uv is required`; the `/ready` URL and `make stack-up` |
| Docker memory below 8 GiB (warning only) | the detected size and the recommended size |

## Endpoints printed by `stack-up` (FR-008)

| Endpoint | URL |
|----------|-----|
| CE health | `http://localhost:9100/health` |
| CE metrics | `http://localhost:9100/metrics` |
| OXP API | `http://localhost:8081` |
| Sample app | `http://localhost:8000` |
| RabbitMQ console | `http://localhost:15672` |
| Neo4j browser | `http://localhost:7474` |
| ClickHouse HTTP | `http://localhost:8123` |
