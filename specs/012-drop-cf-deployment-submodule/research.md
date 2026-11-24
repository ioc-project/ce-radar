# Research: Drop the ioc-scale-cf-deployment submodule

All findings come from reading `cognition-fabric` at the pinned commit `f19aaa1` and the old submodule at `43cb684`. Nothing was started.

## R1: Where does the new platform read its settings?

- **Decision**: the platform settings file is `cognition-fabric/.env`, created from `cognition-fabric/.env.example`.
- **Evidence**: `deploy/docker-compose.yml` uses `env_file: ../.env` (the shared worker base, `oxp-api`, `noa-trip-planner`); its README says "Copy the root environment template … `cp .env.example .env`". The old compose used `.env` next to itself.
- **Rationale**: it is the location the platform itself documents and reads.
- **Alternatives**: keep a copy under `cognition-fabric/deploy/.env`: rejected, the compose does not read it.

## R2: Which keys must the developer fill in?

- **Decision**: unchanged: `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, `NEXTAUTH_SECRET`.
- **Evidence**: all four are in the new `.env.example` (lines 44, 69, 70, 79). Keys ship empty or with the placeholder `your_nextauth_secret_here`, both already treated as unfilled by `unfilled_settings`. The old placeholder values (`your-api-key-here`, the gateway URL placeholder) stay in the case list; they are harmless.
- **Note**: the new template also defines `IOC_SCALE_DB_*`, ports, image tags and `OXP_INFRA_PLATFORM`; defaults are usable as shipped.

## R3: Where is the secrets directory?

- **Decision**: `cognition-fabric/deploy/.secrets`.
- **Evidence**: `ioc-scale-cf-mgmt-svc` mounts `./.secrets:/home/app/.secrets:ro`, resolved against `deploy/`. `deploy/.gitignore` ignores `.secrets`.
- **Rationale**: if absent, Compose creates it as root; setup creates it first, as it does today.

## R4: Do service names, ports and profiles still match?

- **Decision**: keep `REQUIRED_SERVICES` and `DEFAULT_PORTS` as they are, and prove it with a rendered config.
- **Evidence**: the new compose defines `oxp-api`, `ioc-scale-db`, `ioc-scale-cfn-svc`, `ioc-scale-cf-mgmt-svc`, `ioc-scale-cf-mgmt-plane-ui`, `clickhouse-server`, `otel-collector`, `rabbitmq`, `neo4j`; `ioc-scale-cf-demo-ce` is still a service (the override's `profiles: ["demo-ce"]` still applies). A diff of the two compose files shows only: a top-level `name`, `.env` becoming `../.env`, `POSTGRES_PORT` quoted, one removed `depends_on` on `ioc-scale-db-init`.
- **Verified (T006, 2026-11-24)**: `docker compose --env-file .env.example config --format json` renders with a temporary copy of `cognition-fabric/.env.example` as `cognition-fabric/.env` (removed afterwards). Project name is `ioc-governance-security-detections-ce` (the included `name` does not override it). Every name in `REQUIRED_SERVICES` is present and every port in `DEFAULT_PORTS` is published by the stated service, so both lists stay unchanged. `ioc-scale-cf-demo-ce` is absent by default and present with `--profile demo-ce`. The CE's `IOCCE_CFN_URL` is `http://ioc-scale-cfn-svc:9002`. The management service's secrets mount resolves to `cognition-fabric/deploy/.secrets` (R3).
- **Env name clash (T007)**: the variable names in `.env.example` and `cognition-fabric/.env.example` share none, so this repo's `.env` cannot override a platform value.

## R5: Relative path and override behavior

- **Decision**: no change in mechanism. Paths in the override and included file resolve against `cognition-fabric/deploy/`, so `stack.sh` keeps exporting `EVENT_EXPORTER_CONFIG_FILE` and `OTEL_COLLECTOR_CONFIG_FILE` as absolute paths; only the comment names the new directory.

## R6: Removing a submodule safely

- **Decision**: deinit, `git rm`, delete `.git/modules/ioc-scale-cf-deployment`, last in the task order.
- **Evidence**: `git status` shows the old submodule as modified content (` m`), meaning untracked local files such as `.env` and `.secrets` exist in it. Deleting the directory discards them.
- **Mitigation**: tell the developer to copy their gateway values to `cognition-fabric/.env` before removal; scripts never copy credentials (spec edge case, FR-004).
