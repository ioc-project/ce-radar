# Research: 016

## R1. Where to put the copy
- **Decision**: flat into `deploy/`, byte-identical.
- **Rationale**: upstream `docker-compose.yml` has `env_file: ../.env` (lines 38, 313). From `deploy/` that is the root `.env`: one settings file with no edit to the copy, so the drift check is a plain `cmp`. Upstream's relative mounts (`./scripts`, `./clickhouse-rabbitmq-config.xml`, `./docker-db`) keep working. No name collides with `deploy/docker-compose.cf-overrides.yml`, `event-exporter-rules.yaml` or `mad_attack_env/`.
- **Alternatives**: `platform/deploy/` (then `../.env` is `platform/.env`: two settings files or a symlink); patching the copy (needs a patch-aware drift check).

## R2. What to vendor
- **Decision**: the compose file and everything it mounts or builds: `clickhouse-rabbitmq-config.xml`, `otel-collector-config.yaml`, `event-exporter-config.yaml`, `demo-ce/config/config.json`, `docker-db/*`, `scripts/*`. The full list is in the lock file, generated from `git ls-files deploy` minus the excluded ones.
- **Not vendored**: `Makefile`, `README.md`, `.gitignore` (this repo has its own), `enforcement/` (separate compose files, unused here).
- **Rationale**: demo-ce config is the default of `DEMO_CE_CONFIG_FILE` and compose resolves it even for a profile that is off. A small closed list is easy to compare.

## R3. Merging the templates
- **Decision**: the repo-local keys stay on top (they are `IOCCE_*`, no overlap with upstream: verified by a key comparison in the drift self-test); upstream's `.env.example` follows verbatim between `# BEGIN cognition-fabric .env.example` and `# END` lines.
- **Rationale**: keeps every key, comment and default of both; the drift check compares the block with upstream byte for byte; a re-copy is one replace. No duplicate keys. The repo-local value wins by being the only one.
- **Alternatives**: interleaving by topic (readable, but every upstream change needs a hand merge and a key-level drift check).
- **Credentials**: upstream's template has blank keys and placeholder values only; `stack.sh` keeps its check for blank or placeholder `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, `NEXTAUTH_SECRET`, now in `.env`.

## R4. Drift check
- **Decision**: `check-compose-drift.sh` reads `deploy/cognition-fabric.lock` (upstream repo, recorded commit, file list), fetches each file and the upstream `.env.example` from `raw.githubusercontent.com/ioc-project/cognition-fabric/main/...`, and compares. Exit codes as the schema check: 0 equal, 1 drifted (diff, how to update), 2 fetch failure. `COMPOSE_UPSTREAM_BASE` overrides the base URL (self-test uses `file://`).
- **Limit**: a file added upstream is not detected by name (that needs the GitHub API); the compose itself would then mount a file missing locally, which `stack.sh`'s `docker compose config` check catches, and the compose-file comparison fails at the same time.
- **Workflow**: second job `compose-drift` in `.github/workflows/schema-drift.yml`; add the new paths to its filters; rename not needed.
- **Local**: `make compose-drift` next to `make schema-drift`; not part of `make ci`.

## R5. Migration for existing checkouts
- `git pull`, then `git submodule deinit -f cognition-fabric` is not needed after the commit removes the gitlink, but a leftover `cognition-fabric/` directory (with the developer's `.env`) stays on disk, untracked. Notes say: copy the values from `cognition-fabric/.env` into `.env` (back it up first), then delete the directory. Tooling never reads or deletes it. `stack-setup` prints a notice when it exists.
