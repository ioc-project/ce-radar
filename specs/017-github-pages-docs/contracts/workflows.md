# Contract: `.github/workflows/docs.yml`

Header: the repository's two license lines, as the other workflows.

## Triggers

| Event | Condition |
|-------|-----------|
| `pull_request` | base `main`; paths `docs/**`, `mkdocs.yml`, `overrides/**`, `scripts/docs/**`, `scripts/bash/*config-reference*`, `ioc-radar/src/ioc_radar/config.py`, `ioc-radar/docs/belief-rogue-detector/**`, `.github/workflows/docs.yml` |
| `push` | branch `main`, same paths |
| `workflow_dispatch` | none |

## Jobs

| Job | Runs on | Condition | Permissions | Steps |
|-----|---------|-----------|-------------|-------|
| `check` | the ARC runner group (`vars.DEFAULT_ARC_RUNNERS`), as `ci.yml` | `pull_request` | `contents: read` | checkout; setup `uv`; self-test and run the config-reference check; `uv run --no-project --python 3.13 --with-requirements docs/requirements.txt mkdocs build --strict -d site` (the same command as `make docs-build`, so local and CI use one mechanism) |
| `build` | `ubuntu-latest` | `push`, `workflow_dispatch` | `contents: read` | same steps as `check`, then `upload-pages-artifact` with path `site` |
| `deploy` | `ubuntu-latest` | `push`, `workflow_dispatch`; `needs: build` | `pages: write`, `id-token: write` | `deploy-pages`; environment `github-pages` with the page URL as the environment URL |

## Properties

- Workflow-level `permissions: contents: read`; the two Pages permissions exist only on `deploy`.
- `concurrency: group: pages, cancel-in-progress: true` on the push and dispatch path; the pull-request path uses `group: docs-${{ github.ref }}`.
- Every `uses:` is pinned to a full commit SHA with the version in a trailing comment.
- No secret is referenced; no step uses the network beyond the package index, the actions and the Pages API.
- A pull request can never reach `deploy` (job conditions on the event).
