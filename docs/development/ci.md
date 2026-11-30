# CI and drift checks

## Workflows

The workflows are in `.github/workflows/`.

| Workflow | When it runs | What fails it |
|----------|--------------|---------------|
| `ci.yml` | Pull requests that touch the service, `mad_attack_env/`, scripts, YAML, Python or shell files; manually | Any job below |
| `lint.yml` | Pushes to `main` and pull requests | The super-linter on markdown, YAML, JSON and Python (ruff) |
| `schema-drift.yml` | Pull requests that touch a copied file or its check; Mondays and Thursdays; manually | A vendored copy differs from its upstream |
| `docs.yml` | Pull requests, and pushes to `main`, that touch `docs/`, `mkdocs.yml`, `overrides/`, the documentation scripts, `interactive-demo/`, `ioc-radar/src/ioc_radar/config.py` or the detector documents; manually | The strict site build, the interactive demo build or the configuration-reference check fails |
| `stale.yml` | Saturdays; manually | Does not gate changes; marks inactive issues and pull requests stale |

The jobs of `ci.yml`:

| Job | What it runs | Fails when |
|-----|--------------|------------|
| `test` | In `ioc-radar/`: `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy`, `pytest --cov=ioc_radar --cov-fail-under=80` | A lint, format, type or test failure, or coverage below 80 percent |
| `reference-check` | `scripts/bash/test-check-no-old-name.sh`, then `scripts/bash/check-no-old-name.sh` | A tracked file uses a retired name |
| `license-headers` | `scripts/bash/test-check-license-headers.sh`, then `scripts/bash/check-license-headers.sh` | A source file lacks the license header |
| `attack-env` | In `mad_attack_env/`: `uv sync --frozen`, `ruff check`, `pytest` | A lint or test failure |
| `security` | `pip-audit` over the service's locked dependencies, and `gitleaks` | A known vulnerability or a committed secret |

The jobs of `docs.yml`:

| Job | Runs on | What it does | Fails when |
|-----|---------|--------------|------------|
| `check` | pull requests only | Sets up Node 22, runs the configuration-reference and combined-site self-tests and the configuration-reference check, then `scripts/docs/build-site.sh site`: the strict docs build, the demo build and the merge; nothing is published | A setting and the configuration page differ, the docs build finds a broken link, unknown anchor, missing include or unlisted page, or the demo does not build |
| `build` | pushes to `main` and manual starts | The same checks and build, then uploads the site (docs at `/`, demo at `/demo/`) as the Pages artifact | The same |
| `deploy` | after `build` | Publishes the artifact to GitHub Pages; the only job with `pages: write` | Pages is not enabled (Settings, Pages, Source: GitHub Actions) |

A newer run replaces an older one in progress.

The jobs of `schema-drift.yml` are `schema-drift` and `compose-drift`.

## Header and name checks

`scripts/bash/check-license-headers.sh` fails if a tracked, non-empty `.py`, `.sh`, `.yml` or `.yaml` file lacks `Copyright (c)` or `SPDX-License-Identifier` in its first four lines. It prints each gap. The vendored platform files are skipped. Its self-test is `scripts/bash/test-check-license-headers.sh`.

`scripts/bash/check-no-old-name.sh` fails if a tracked file uses a retired name: the project's previous name, the name of a repository that was absorbed into this one, and the retired private-registry names. Matching is case-insensitive, and it prints `file:line` for each match. It skips `specs/`, `docs/migrations/`, the vendored platform files, and the script and its test. Its self-test is `scripts/bash/test-check-no-old-name.sh`.

## Drift checks

`scripts/bash/check-schema-drift.sh` compares the vendored event schema with the one in `ioc-project/scope`. `scripts/bash/check-compose-drift.sh` compares the platform files listed in `deploy/cognition-fabric.lock`, and the platform block of `.env.example`, with `ioc-project/cognition-fabric`. Both exit 1 and print a diff when a copy has drifted, and exit 2 when the check could not run. Self-tests: `scripts/bash/test-check-schema-drift.sh` and `scripts/bash/test-check-compose-drift.sh`. To fix a drift, re-copy the files from upstream and, for the platform files, update the commit in the lock file. See [The stack](../operations/stack.md).

## make ci

`make ci` runs the lint checks locally with the same linter versions and configuration as the `lint.yml` workflow (`.github/linters/`). It needs `npx` and `uvx`; nothing is installed globally. It runs every target below, reports the ones that failed, and exits non-zero if any did.

| Target | Checks |
|--------|--------|
| `ci-md` | markdown (markdownlint) |
| `ci-yaml` | YAML (yamllint) |
| `ci-py` | Python (ruff) |
| `ci-json` | JSON (eslint with jsonc) |
| `ci-license` | the license-header self-test and check |
| `ci-schema` | the schema-drift self-test and check |
| `ci-compose` | the compose-drift self-test and check |
| `ci-docs` | the configuration-reference self-test and check; see [Writing documentation](writing-docs.md) |

`ci-schema` and `ci-compose` fetch upstream files, so they need the network.

- `make ci CHANGED=1` limits the file checks to files changed against `origin/main`, which is what the action checks on a pull request.
- `make ci-fix` auto-fixes what the linters can fix, then re-runs `make ci`.
- The service tests and the old-name check are not part of `make ci`; run them as shown in [Layout and tests](layout-and-tests.md) and with `scripts/bash/check-no-old-name.sh`.
