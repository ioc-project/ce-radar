# Quickstart: RADAR documentation site

Commands available once the feature is implemented.

## Preview locally

```bash
make docs-serve        # serves http://127.0.0.1:8000 with live reload; needs uv
```

`make docs-serve` runs `uv run --with-requirements docs/requirements.txt mkdocs serve`, so it installs exactly what CI installs.

## Build and check as CI does

```bash
make docs-build        # mkdocs build --strict into a temporary directory; fails on broken links, anchors, includes
make ci-docs           # config-reference self-test, then the check against the service's settings
make ci                # all checks, including ci-docs
```

## Add or change a page

1. Edit or add the Markdown file under `docs/<topic>/`.
2. Add new pages to `nav` in `mkdocs.yml`.
3. If a setting changed in `ioc-radar/src/ioc_radar/config.py`, update `docs/configuration/index.md` (`make ci-docs` tells you what differs).
4. `make docs-build`, then `make docs-serve` to look at it.
5. Open a pull request: the `docs` workflow runs the same strict build.

## Publish

Merging to `main` runs the `docs` workflow: build, then deploy to GitHub Pages. A maintainer can also start it by hand from the Actions tab.

**One-time setup (repository settings, by a maintainer)**: Settings, Pages, Source: *GitHub Actions*. Until then the `deploy` job fails with GitHub's own message; the build and the pull-request checks work without it.

## Verify the feature

- Open the published address: the landing page shows the header with *Internet of Cognition / RADAR*, the dark theme and the topic tabs.
- Search for `detector`: pages from the Detection topic are suggested.
- Add `[x](nope.md)` to a page on a branch: `make docs-build` and the pull-request check fail naming it.
- Remove one `IOCCE_` row from the configuration page: `make ci-docs` fails naming it.
