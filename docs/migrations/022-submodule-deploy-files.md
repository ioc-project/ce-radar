# 022: platform and enforcement-proxy files from git submodules

Feature spec: [`specs/022-submodule-deploy-files/`](../../specs/022-submodule-deploy-files/spec.md). It reverses the
copy-and-drift approach of features 016 (platform) and 021 (proxy).

## What changed

- Two git submodules, pinned to the commits the copies were at:
  `deploy/cognition-fabric` (`https://github.com/ioc-project/cognition-fabric`, `7835cab42700434b0c9ffb747ee7e3c33ccc17e1`)
  and `deploy/enforcement-proxy` (`https://github.com/ioc-project/enforcement-proxy`,
  `39d6e87fa8a9a988896a00ed19b3ae8ed460d84f`). The platform's compose file is now
  `deploy/cognition-fabric/deploy/docker-compose.yml`.
- Removed from the repository: the copied platform files in `deploy/` (compose file, `docker-db/`, `demo-ce/`,
  `scripts/`, the collector, exporter and ClickHouse configs), the committed proxy tree, `deploy/cognition-fabric.lock`,
  `deploy/enforcement-proxy.lock`, `scripts/bash/check-compose-drift.sh` and its self-test, the `ci-compose` target
  and the `compose-drift` job.
- Kept in `deploy/`: `docker-compose.cf-overrides.yml`, `event-exporter-rules.yaml`, `mad_attack_env/`,
  `enforcement-proxy-identities.default.yaml`.
- Settings: the platform's `env_file: ../.env` reaches the one `.env` through the link
  `deploy/cognition-fabric/.env` -> `../../.env`, created by `make stack-setup` (the platform repository's own
  `.gitignore` ignores it). `.env.example` now holds only this repository's `IOCCE_*` keys; `make stack-setup`
  creates `.env` from it followed by `deploy/cognition-fabric/.env.example`. `.env.proxy.example` holds the switch,
  a marker line and this stack's values; setup replaces the marker with the submodule's `integration.env.sample`,
  so the stack's values stay last and win.
- `scripts/bash/stack.sh`: submodule paths, the link, the secrets directory
  `deploy/cognition-fabric/deploy/.secrets`, fail-fast messages naming `git submodule update --init`.
  `PYTHONDONTWRITEBYTECODE=1` for the launcher so the submodule stays clean.
- CI: Dependabot proposes submodule updates (`gitsubmodule`). No workflow job reads the submodule files, so no
  checkout needs `submodules: true` today; add it to a job that starts to.
- With the proxy off the rendered stack is the earlier one, except that the platform file paths now contain
  `deploy/cognition-fabric/deploy/` (eight lines of `tests/golden/stack-config.proxy-off.yaml`).

## Migrating an existing checkout

1. `git pull`. The old copies in `deploy/` are removed by the pull (any local edit to one of them is a conflict:
   they were never meant to be edited).
2. `git submodule update --init`. If `deploy/enforcement-proxy` was left as a directory with untracked files (for
   example `__pycache__`), delete them first.
3. `make stack-setup`. It keeps your `.env` and `.env.proxy`, creates the link and the secrets directory. An existing
   `.env` has the platform keys already; keys that a newer platform adds are in
   `deploy/cognition-fabric/.env.example`. Move `deploy/.secrets/` to `deploy/cognition-fabric/deploy/.secrets/` if
   you put files there.
4. `make stack-up`.
5. A directory `cognition-fabric/` at the repository root (from the submodule of feature 012) is unused and can be
   deleted.

## Update a submodule

```bash
git -C deploy/cognition-fabric fetch
git -C deploy/cognition-fabric checkout <commit>
git add deploy/cognition-fabric
bash scripts/bash/test-stack.sh
```

The same for `deploy/enforcement-proxy`. Dependabot opens a pull request for a new upstream commit; run the stack
tests on it.

## Not changed

The root `docker-compose.yml` (only the include path), the CE and the frontend.
