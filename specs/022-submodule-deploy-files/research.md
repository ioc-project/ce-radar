# Research: feature 022

## R1: Does the platform render from a submodule layout with one `.env`? 
- **Decision**: yes. Include `deploy/cognition-fabric/deploy/docker-compose.yml`; link `deploy/cognition-fabric/.env` -> `../../.env` (relative to the link's own directory).
- **Evidence**: a scratch tree with the pinned platform commit, the link, and the repository's compose files rendered with `docker compose config`; the diff to the golden rendering is eight `source:` path lines (config files, scripts, `.secrets`). The submodule's `git status` was clean.
- **Rationale**: the platform file has `env_file: ../.env` (twice); the link makes it resolve to the root `.env`, with no edit of an upstream file.
- **Env file**: the first render used the old `.env.example`. With the platform block removed (R3), the env file is composed first (this repository's keys, then `deploy/cognition-fabric/.env.example`); a second scratch render with that composed file was identical to the first (no diff), so the path-only diff holds.
- **Alternatives**: a compose override with `!override` for `env_file` (rejected: must mirror every upstream entry); a second `.env` (rejected: the two-file setup feature 016 removed).

## R2: Same files as today at the pin
- **Decision**: pin `7835cab4...` and `39d6e87f...`.
- **Evidence**: every file in `deploy/cognition-fabric.lock` is byte-identical to the pinned commit; the pinned tree adds files the lock never listed (`check-ports.py`, `enforcement/`, `ce/`, the Makefile), which nothing in this repository uses.

## R3: Settings templates
- **Decision**: generate at setup. `.env` = `.env.example` (this repository's keys) followed by `deploy/cognition-fabric/.env.example`. `.env.proxy.example` holds the switch, a marker line `# @@ENFORCEMENT-PROXY-SAMPLE@@`, then this stack's values; setup replaces the marker line with the proxy submodule's `integration.env.sample`, so the stack's values come last and win (upstream's launcher and `setting_value` read the last assignment).
- **Rationale**: nothing to keep in step; the drift check for the block goes away.
- **Alternatives**: a committed merged block plus a check (rejected by the user).

## R4: Secrets directory
- **Decision**: `deploy/cognition-fabric/deploy/.secrets` (the platform file mounts `./.secrets`); `stack-setup` creates it; the platform's `.gitignore` ignores it. The golden rendering shows this path.

## R5: Fail-fast checks
- **Decision**: replace the vendored-compose-file check with: submodule directory has the compose file, else "run: git submodule update --init"; the `.env` link exists, else "run: make stack-setup". Proxy checks use the proxy submodule path and run only when the proxy is on.

## R6: CI and updates
- **Decision**: `submodules: true` on the checkout steps of jobs that run stack tests, lint and docs checks that read the platform files; `gitsubmodule` ecosystem in Dependabot. Files inside submodules are not listed by the parent's `git ls-files`, so the lint and license-header skips for them can be dropped (confirm in the tasks that remove them and record the answer).
- **Alternatives**: shallow submodules (rejected: a pinned commit must stay reachable).

## R7: Test fixtures
- `render_stack_config` copies tracked files into a temp tree; it must now also provide the submodule content (copy from the working tree). Tests using the vendored proxy tree read the submodule path.

## R8: Files that stay and files that go
- Stay in `deploy/`: `docker-compose.cf-overrides.yml`, `event-exporter-rules.yaml`, `mad_attack_env/`, `enforcement-proxy-identities.default.yaml`.
- Removed: every file listed in the old `deploy/cognition-fabric.lock` (compose file, `docker-db/`, `demo-ce/`, `scripts/`, `clickhouse-rabbitmq-config.xml`, `event-exporter-config.yaml`, `otel-collector-config.yaml`), the committed `deploy/enforcement-proxy/` tree, both lock files.
- The proxy submodule holds far more Python than the stack runs (`scripts/**`, tests, demos); the import check in `test_p30b` covers only `scripts/runtime/` and `scripts/lib/`.
- Found while implementing: the launcher's Python would leave `__pycache__` in the submodule; upstream ignores it, and `run_proxy` also sets `PYTHONDONTWRITEBYTECODE=1`.
