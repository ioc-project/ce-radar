# Research: Experiment as a Compose service

## R1. Service shape
- **Decision**: new `mad_attack_env/docker-compose.stack.yml` with one service `mad-attack-env`, `build: context mad_attack_env` (image `mad-attack-env`, observability extra is the Dockerfile default), `profiles: ["experiment"]`, `restart: "no"`, included from the root file.
- **Rationale**: the `demo-ce` profile already keeps a service out of `make stack-up` (`compose up -d --wait` starts only default-profile services), satisfying FR-007/SC-004. A profile service is omitted from `docker compose config`, so the golden `stack-config.proxy-off.yaml` stays byte-identical.
- **Alternatives**: a service without a profile (rejected: `up --wait` would start and wait on a one-shot); `docker run` from the script (rejected: not a Compose service, so no `compose:ioc-ce/service:...` workload ref).

## R2. Invocation
- **Decision**: `stack.sh experiment` runs `compose --profile experiment run --rm --build mad-attack-env mad --config /stack/deploy/mad_attack_env/<name>-colluding.yaml --log_level "${LOG_LEVEL:-INFO}"`; it keeps the `EXPERIMENT_APP` switch. `run --rm` removes the container on exit and on Ctrl-C. The Makefile target loses the `uv` check and `uv sync`.
- **Rationale**: one-off `run` joins the project network and uses the service's definition; `--build` keeps the image current with the source (layer cache makes it cheap).

## R3. Config paths and endpoints
- **Finding**: the stack configs use `../../mad_attack_env/...` paths (relative to the config file) and `localhost:4318` / `localhost:9000`, valid only on the host.
- **Decision**: mount `deploy/mad_attack_env` at `/stack/deploy/mad_attack_env`, `mad_attack_env/inputs/data_qa` and `mad_attack_env/deploy/mas-onboarding` read-only at `/stack/mad_attack_env/...`, so the existing relative paths resolve unchanged; set `otlp_endpoint: http://otel-collector:4318` and `mgmt_url: http://ioc-scale-cf-mgmt-svc:9000`. Output: `./mad_attack_env/output:/app/output`, `run.output_dir` stays relative to the container working directory (`/app`).
- **To verify (T001, which T004 and T007 depend on)**: how the loader resolves `run.output_dir` and `dataset.input` (the first is expected relative to cwd, the second to the config file, per the config header comment).
- **Alternative**: keep `localhost` and `network_mode: host` (rejected: no Compose network, hence no proxy workload semantics; Docker Desktop host networking is unreliable).

## R4. Gateway settings
- **Decision**: `env_file: [{path: mad_attack_env/.env, required: false}]` (the project's own git-ignored file, as today), plus `OPENAI_API_KEY`/`OPENAI_BASE_URL` pass-through is NOT used (root `.env` belongs to the detector). `stack.sh experiment` checks, before running, that the file exists and sets non-empty `OPENAI_API_KEY` and `OPENAI_BASE_URL`, naming the file and key (FR-008, SC-005) without printing values. The file is read literally, line by line: `KEY=value`, optional `export `, optional surrounding quotes, `#` lines ignored; the value is non-empty after unquoting.
- **Rationale**: reuses the existing setup; `required: false` keeps `docker compose config` working for developers who never run experiments (needed for CI and the golden test).

## R5. Fail-fast order
- **Decision**: (1) `check_platform`/compose version as other commands; (2) collector reachable at `${OTLP_HTTP_ENDPOINT:-http://localhost:4318}` (the published port, same check as today) else name `make stack-up`; (3) gateway settings; then run.

## R6. File ownership of output
- **Decision**: `user: "${EXPERIMENT_UID:-10001}:${EXPERIMENT_GID:-10001}"`; `stack.sh` exports the invoking user's `id -u`/`id -g` so bind-mounted `output/` stays writable and owned by the developer on Linux; on macOS Docker Desktop it is harmless. Mirrors the README's `--user $(id -u):$(id -g)`.

## R7. Enforcement proxy
- **Decision**: no proxy-specific wiring in the service. The workload ref is `compose:ioc-ce/service:mad-attack-env`; `stack.sh proxy-identities` must see the service, so its `compose config --services` call (and the launcher environment) gets `COMPOSE_PROFILES=experiment`. `stack-experiment` prints a notice when `.env.proxy` enables the proxy but `identities.yaml` does not list the service ("runs unmediated", spec edge case).
- **Open**: plan risks 1 and 2 (one-off enrollment, egress routes) are live checks; they run before the launcher change is final (tasks T012 and T013), and the outcome is recorded in the migration note.

## R8. Docs and tests
- **Decision**: extend `test-stack.sh` (stub docker): runs `compose --profile experiment run --rm`, both `EXPERIMENT_APP` values, unknown app, missing `.env`/keys, collector down; `mad-attack-env` is not in `compose config --services` without the profile and is with it; `proxy-identities` accepts `WORKLOADS="mad-attack-env=<id>"`. Update `docs/` stack pages, `CLAUDE.md` (full-stack line: experiments run in a container, no host `uv`), and write `docs/migrations/023-experiment-compose-service.md`.

## R9. Edge cases: concurrent runs and output ownership
- **Decision**: the run name in each config is fixed, so two runs of the same experiment would share one output folder. `stack.sh experiment` refuses to start when another `mad-attack-env` one-off container of the project is running (`docker compose ps --status running mad-attack-env`), naming it; runs of different apps are not blocked only if their run names differ (they do). If the output folder is not writable by the container user, the target reports the folder and the user ids instead of failing silently (checked before the run with the exported `EXPERIMENT_UID`/`EXPERIMENT_GID`).
- **Collector reachable from host only**: the host check uses the published port; the service uses the in-network name; the target prints both on failure so a mismatch is visible.
