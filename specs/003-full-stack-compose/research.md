# Research: Full-Stack Local Environment

No `NEEDS CLARIFICATION` markers remain. Items marked **Verify** are checked during implementation (listed in `quickstart.md`).

Experiments ran with Docker Compose v5.6.1 against the checked-out submodules.

## R1. How to compose the submodule definitions without copying

- **Decision**: Use Compose `include` for `ioc-scaling-oxp/docker-compose.yml`, `ioc-ce-security-detections/docker-compose.yml` and `deploy/docker-compose.overlay.yml`. Use `extends` for the single `noa-trip-planner` service.
- **Rationale**: `include` resolves each file's relative paths (build contexts, bind mounts) against its own directory, and the OXP compose uses `build: ./event-exporter` and `./mce_config.yaml`. Confirmed: the CE include resolves `build.context` to the repo root, as its Dockerfile expects. The sample app's compose file also defines `clickhouse-server` and `otel-collector`, which clash with `deploy/`, so it cannot be included whole. `extends` takes just its service and keeps its build context.
- **Alternatives**: Multiple `-f` files (relative paths resolve against the first file, breaking the OXP compose). Copying services into the root file (breaks FR-002).
- **Verified (T010)**: The real root file merges with no duplicate-service or undefined-network errors; each host port has one publisher.

## R2. `extends` drags in the sample app's network

- **Finding**: Extending `noa-trip-planner` fails with `refers to undefined network app_network`.
- **Decision**: Declare `app_network` at the root and attach the extended service to it. The service gets `OTLP_HTTP_ENDPOINT: http://host.docker.internal:4318` as an override (the extended value, `http://otel-collector:4318`, only resolves on the sample app's own network).
- **Rationale**: Smallest change that keeps the app's definition.

## R3. Cross-stack networking

- **Decision**: No shared network. Cross-stack hops use host-published ports via `host.docker.internal`.
- **Rationale**: The OXP compose already points workers, the exporter and ClickHouse access at `host.docker.internal`, and `deploy/otel-collector-config.yaml` exports to `host.docker.internal:4417`. The spec says to use `deploy/` as written and scopes the stack to Docker Desktop on macOS. A shared network would need an override per included file and would still leave the collector's hard-coded host address. Fewer moving parts wins (Principle VII).
- **Consequence**: Linux is unsupported and documented as such. CE and all published ports must be free on the host (port pre-check in `stack.sh`).
- **Alternatives**: One shared named network with service-name addressing (cleaner, works on Linux for new hops, but needs overrides on three included files and does not remove the collector's host dependency).

## R4. Hop-by-hop wiring

| Hop | Address | How it is set |
|-----|---------|---------------|
| Sample app → collector | `http://host.docker.internal:4318` | override in root `docker-compose.yml` |
| Collector → ClickHouse | `tcp://clickhouse-server:9000` | `deploy/` config, same network, unchanged |
| Collector → event exporter | `http://host.docker.internal:4417` | `deploy/` config, unchanged |
| Exporter → ClickHouse | `host.docker.internal:8123` | OXP default; `CLICKHOUSE_*` in root `.env` |
| Exporter → CE | `http://host.docker.internal:9100/callback` | `deploy/event-exporter-rules.yaml` via `EVENT_EXPORTER_CONFIG_FILE` (absolute, exported by `stack.sh`) |
| CE → OXP API | `http://host.docker.internal:8081` | `IOCCE_OXP_API_BASE_URL` in root `.env` (claris-api is published on 8081) |
| CE listen port | 9100 | `IOCCE_PORT=9100`; CE compose publishes `${IOCCE_PORT}:${IOCCE_PORT}` |

The CE checks `GET <base>/healthz`. **Verified (T018)**: with the stack up the CE reported `"oxp": {"status": "reachable"}` through `host.docker.internal:8081`, so `claris-api` answers `/healthz` on its published port. Collector → exporter delivery over `host.docker.internal:4417` also works (T020: events from the sample app reached the CE).

## R5. ClickHouse database name

- **Finding**: The collector writes to database `default`. The OXP compose defaults `CLICKHOUSE_DATABASE` to `claris` for the analytics API and exporter, and `deploy/` ClickHouse never creates `claris`. The exporter does not create databases and fails at startup if it is missing.
- **Decision**: Root `.env` sets `CLICKHOUSE_DATABASE=default`, so the collector, exporter and API share one database. The OXP `.env.template` also uses `default`.

## R6. Interpolation and env files

- **Finding**: `include` accepts a per-entry `env_file`, and variables from the invoking shell flow into included files. Both the OXP and sample app compose files require their own `.env` file in their directory (`docker compose config` fails with `env file .../ioc-scaling-oxp/.env not found`). Compose merges `env_file` lists by appending, so an override cannot drop them.
- **Decision**: `stack.sh setup` creates `.env` (root, from `.env.example`), `ioc-scaling-oxp/.env` (from `.env.template`) and `oxp-sample-apps/noa-trip-planner/.env` (from `.env.example`), never overwriting. Make targets call `docker compose --env-file .env`, so interpolation sees the root values in every included file. Both submodule `.gitignore` files already exclude `.env`.
- **Root `.env` also sets** `MLFLOW_HOST` and `MLFLOW_PORT` to placeholders: the OXP compose interpolates them with no default and warns 20 times otherwise.
- **Verified (T010)**: `docker compose --env-file .env config` feeds `.env` values into all included files: the exporter and API get `CLICKHOUSE_DATABASE=default` (their compose default is `claris`), and the CE gets `IOCCE_PORT=9100` and the OXP API address. The merged config prints no warnings once `MLFLOW_HOST` and `MLFLOW_PORT` are set.

## R7. Persistence and clean

- **Finding**: `deploy/` ClickHouse has no volume, so `docker compose down` would lose telemetry. The OXP Neo4j bind-mounts `$HOME/neo4j/{logs,config,data,plugins}`, so data sits outside the repo and `down -v` would not remove it.
- **Decision**: Two override files, because an override only merges into the `include` entry it is attached to (a service missing from that entry's base file is an error). `deploy/docker-compose.volumes.yml` goes with `deploy/docker-compose.overlay.yml` and mounts a named volume at `/var/lib/clickhouse`. `deploy/docker-compose.neo4j-volumes.yml` goes with the OXP compose file and replaces the four Neo4j mounts with named volumes at the same container paths (volumes merge by target path). `stack-down` runs `docker compose down`; `stack-clean` runs `down --volumes`.
- **Verified (T010)**: A first attempt put both services in one override on the `deploy/` include; `docker compose config` then still showed the four `$HOME/neo4j` bind mounts. With the Neo4j override on the OXP include the merged config has only `volume` mounts at `/data`, `/logs`, `/config`, `/plugins` (test `test_13_named_volumes`).

## R8. Readiness and failure reporting

- **Decision**: `docker compose up -d --wait --wait-timeout 600`. Compose waits for healthy where a healthcheck exists (ClickHouse, RabbitMQ, Redis, Neo4j, CE) and running otherwise. On failure, `stack.sh` runs `docker compose ps` and prints the services that are not running or healthy.
- **Preflight order (before any container starts)**: submodules, settings files exist, credentials filled, Compose version, required services present in the merged config, Docker memory warning, ports free. The first three are pure file checks, so they run before any `docker` call. Details: required submodule files exist (FR-012); required credentials in the OXP `.env` are non-empty (`OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`) and in the sample app `.env` (`AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`), with the example placeholder values counted as unset; each published host port is free (`nc -z` / `lsof`), naming the port and the service that publishes it.
- **Registry login**: pull failures from `ghcr.io` are caught and the message names the registry and `docker login ghcr.io`.
- **Alternatives**: Per-service polling in shell (duplicates what `--wait` does).

## R9. Exporter rules

- **Decision**: `deploy/event-exporter-rules.yaml` keeps the generic prefix rules (`type startsWith "tool."`, `type startsWith "llm."`, `data.protocol == "mcp"`, agent hand-off) and drops the exact-match duplicates and the `weather-agent`/`researcher` rules that belong to a different demo. Every `callback_url` is `http://host.docker.internal:9100/callback`.
- **Rationale**: The shipped file lists `tool.completed` and `llm.completed` as well as their prefix rules, so each completion event would POST to the CE twice. Selected through `EVENT_EXPORTER_CONFIG_FILE`, which `stack.sh` exports as an absolute path (a relative value would resolve against `ioc-scaling-oxp/`), so the submodule file is untouched.

## R10. Compose version

- **Decision**: Require Docker Compose 2.24 or newer (`include` needs 2.20, optional `env_file` entries in the OXP compose need 2.24). `stack.sh` checks `docker compose version` first.

## R11. Quality gates for infrastructure

- **Decision**: Gates 2–4 are replaced by `docker compose config` assertions and shell smoke tests; Gate 5 by `shellcheck` and `docker compose config -q`; Gate 6 by the repository's Legit secret scan (PR check) plus a local `gitleaks detect` when installed. No scanner step exists in `.github/workflows/`; Legit is inferred from the root `.legitignore` and the `# legit:ignore` markers in the OXP files. Record this in the PR as the per-feature application of `docs/plans/TESTING.md`.

## R12. Docker memory and what `--wait` can tell us

- **Finding (live run, 2026-10-27)**: Docker Desktop had 2 GiB RAM and 2 CPUs. The first `make stack-up` returned 0 with all 17 containers running. Within about a minute the Docker VM OOM-killed `clickhouse-server` (exit 137, `OOMKilled=true`) and `rabbitmq` (exit 137). `clickhouse-server` has no restart policy in `deploy/`, so it stayed down, and Neo4j (restart `always`) restarted 8 times in 17 minutes, so `claris-api` never answered.
- **Why `--wait` did not catch it**: `--wait` returns when containers with healthchecks are healthy and the rest are running. `claris-api` and the workers have no healthcheck, and the OOM kills came after the wait had returned. It also means `claris-api` can take minutes to answer after `up` returns; the CE turns `reachable` on its next 30 s check.
- **Decision**: `stack.sh up` prints a non-blocking warning when `docker info` reports less than 8 GiB (`RECOMMENDED_DOCKER_GIB`) and the README lists the memory as a prerequisite. 8 GiB is a recommendation derived from this failure and the idle sizes of the services, **not a measured minimum**; measure it on a larger VM and adjust.
- **What still worked at 2 GiB**: with the 8 workers stopped and ClickHouse restarted, the whole event path ran (sample app → collector → exporter → CE), because it does not need Neo4j, RabbitMQ or the workers.
- **Alternatives**: Fail instead of warn below the threshold (rejected: the threshold is unmeasured and the event path alone fits in less). Add restart policies or healthchecks to `deploy/` (rejected: `deploy/` is used as written; revisit if instability shows up at 8 GiB).
