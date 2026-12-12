# 016: vendor the Cognition Fabric platform files, drop the submodule

Feature spec: [`specs/016-vendor-cognition-fabric-compose/`](../../specs/016-vendor-cognition-fabric-compose/spec.md).

## What changed

- The `cognition-fabric` submodule (`https://github.com/ioc-project/cognition-fabric`, pinned at
  `36ffa6d89c053cd07b3c87d1f6b729a114751d6f`) is removed from the index, with its `.gitmodules` entry.
  This repository now has no submodule.
- The files of the platform's `deploy/` folder that the full stack uses are copied byte for byte into
  this repository's `deploy/` folder, same relative paths. [`deploy/cognition-fabric.lock`](../../deploy/cognition-fabric.lock)
  lists them and records the source commit. Not copied: `deploy/Makefile`, `deploy/README.md`,
  `deploy/.gitignore`, `deploy/enforcement/` (not used by the stack).
- Settings: one file. `.env.example` holds this repo's `IOCCE_*` keys, then the platform's own
  `.env.example` verbatim between `# BEGIN cognition-fabric .env.example` and `# END cognition-fabric .env.example`.
  `make stack-setup` creates one `.env` from it. The vendored compose file's own `env_file: ../.env` resolves to this
  `.env` (it sits in `deploy/`), and the root `docker-compose.yml` passes the same file to the included platform.
- `scripts/bash/stack.sh`: no submodule check; it checks that `deploy/docker-compose.yml` exists
  (`git checkout -- deploy` restores it) and that the four required keys in `.env` are filled in. The
  secrets directory is `deploy/.secrets/` (git-ignored).
- New `scripts/bash/check-compose-drift.sh` (self-test `test-check-compose-drift.sh`): compares every locked
  file and the template block with upstream `main`; exit 1 on a difference, 2 when it cannot run. It runs in
  `make ci` (`ci-compose`) and as the `compose-drift` job of `.github/workflows/schema-drift.yml`
  (pull requests touching a copy, and twice a week).
- The license-header, old-name and lint checks skip the files listed in the lock file (verbatim upstream
  text: five of them have no license header, two mention the retired platform name). The old-name check no
  longer excludes a `cognition-fabric` path.
- The constraint "submodule tracked files are never edited" is replaced by "the vendored files change only
  by re-copying them from upstream; the drift check enforces it".

## Migrating an existing checkout

1. **Back up `cognition-fabric/.env`** (untracked, holds your gateway key and UI secret). Nothing in the
   tooling reads, changes or deletes the old directory.
2. Pull. `git submodule status` is empty afterwards. The directory `cognition-fabric/` stays on disk as an
   untracked leftover (and `.git/modules/cognition-fabric` stays inside `.git`); `make stack-setup` mentions it.
3. `make stack-setup`. With no `.env` it creates one from the merged template. If you already have a `.env`
   (the old one held only the `IOCCE_*` keys), it is kept: append the platform keys you need from
   `.env.example` (the block below the BEGIN line), at least `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`,
   `AI_GATEWAY_BASE_URL` and `NEXTAUTH_SECRET`.
4. Copy into `.env` only the values you changed in the backup (keys and values you left at the template
   default need no copy). Do not append the whole backup: the template already defines every key, and the last
   definition wins.
5. `make stack-up`. Then delete `cognition-fabric/` (`rm -rf cognition-fabric`) and, to reclaim the space,
   `rm -rf .git/modules/cognition-fabric`.

Other clones keep their own `.git/modules/cognition-fabric` until they delete it; it does no harm.

## Updating the copy later

When the drift check fails because upstream changed:

1. Copy each file listed in the lock file from `deploy/` of `ioc-project/cognition-fabric` over the local one
   (add or remove lines of the `files:` list if upstream added or removed files the compose file uses).
2. Replace the lines between the BEGIN and END markers in `.env.example` with upstream's `.env.example`.
3. Set `commit=` in the lock file.
4. Run `scripts/bash/check-compose-drift.sh`, `scripts/bash/test-stack.sh` and `make ci`.

A file added upstream is not noticed by name (that would need the GitHub API); if the compose file mounts it,
the compose-file comparison fails at the same time.

## Update: 2026-11-30, `36ffa6d` to `9f123d3`

Upstream `main` moved six commits and the drift check failed, so the copy was updated as described above.

- Source commit in `deploy/cognition-fabric.lock`: `9f123d366b5bf455ecb8e6e2ba3752f944d4b8bf`.
- Two things differed and were re-copied: `deploy/scripts/run-stack.sh` (new `STACK_CE` selection, an optional `ce/compose.yaml` overlay, a project-ownership check, `down --remove-orphans=false`) and the platform block of `.env.example` (the NOA gateway comment and an empty `NOA_LLM_MODEL=`, new `DEPLOY_CE` and `DEPLOY_PULL` comments, one removed `make -C deploy up` comment). The other 15 locked files were identical, `deploy/docker-compose.yml` included.
- Upstream added `deploy/ce/compose.yaml`, which the new `run-stack.sh` includes for `down`, `status` and `logs`. It is not copied, like `deploy/enforcement/`: nothing here runs `run-stack.sh` (the stack starts through `scripts/bash/stack.sh` and the root `docker-compose.yml`) and the platform compose file does not mount it. The lock file's list is unchanged.
- Checked: `scripts/bash/check-compose-drift.sh` exit 0, its self-test, `scripts/bash/test-stack.sh` (294 passed, 0 failed), `docker compose --env-file .env.example config --services` (15 services).

## Update: 2026-11-30, `9f123d3` to `d42f88e`

Upstream's two newer commits (`014aa5e`, `d42f88e`) changed `deploy/docker-compose.yml` (image-link
comments now point to `ioc-project`), `deploy/docker-db/README.md` and `deploy/scripts/README.md`.
These were re-copied and `commit=` in `deploy/cognition-fabric.lock` is `d42f88e`. The platform block
of `.env.example` did not change. `ce/compose.yaml` is still not copied.

## Rollback

Revert the commit: it restores `.gitmodules`, the gitlink and the old scripts. Run
`git submodule update --init` and put your values back into `cognition-fabric/.env`.

## Verification

| Check | Result |
|---|---|
| Copied files vs the submodule | `cmp` on each of the 16 listed files and on the template block: identical |
| `scripts/bash/check-compose-drift.sh` against upstream `main` | exit 0 (upstream `main` was still `36ffa6d`) |
| Self-tests | compose drift, license headers (new locked-file case), old name (new locked-file case; the former-submodule-path case re-pointed to fail), schema drift: all pass |
| `scripts/bash/test-stack.sh` | 282 passed, 0 failed (assertions re-pointed to the vendored file and the one `.env`; one new case for a leftover `cognition-fabric/` directory; the collector-mount assertion now requires the vendored `otel-collector-config.yaml` to be the only file of `deploy/` mounted) |
| `docker compose --env-file .env.example config --services` | 15 services, including every service in `REQUIRED_SERVICES` |
| `make ci` (markdown, yaml, python, json, license headers, schema drift, compose drift) | passes |
| `shellcheck -S warning` | clean for the files of this feature (the three spec-kit scripts' existing SC2034 warnings are unchanged) |
| Fresh copy of the tracked files, no submodule (no `.env`, no `cognition-fabric/`) | `make stack-setup` creates `.env` and lists the four keys; `docker compose config` resolves 15 services; `git submodule status` is empty; the drift check passes |
| Not done | `make stack-up` with real credentials and a traced `make stack-experiment` (they need a model gateway key and the images); the author's local `.env` still needs the platform keys migrated (steps above) |

> Superseded in part by [022](022-submodule-deploy-files.md): the platform files now come from a git submodule again.
