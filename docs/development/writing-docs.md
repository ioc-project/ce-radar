# Writing documentation

This site is built with MkDocs Material from the `docs/` directory. `mkdocs.yml` at the repository root defines the site's identity, theme, validation and navigation. The commands need `uv`.

## Preview and build

```bash
make docs-serve
make docs-build
```

`make docs-serve` serves the site at `http://127.0.0.1:8000` with live reload. It installs exactly what CI installs, from `docs/requirements.txt`.

`make docs-build` runs `mkdocs build --strict` into a temporary directory. Broken links, missing anchors, missing includes and pages missing from the navigation fail it.

## Preview the docs together with the interactive demo

```bash
make site-serve
```

`make site-serve` builds the docs and the interactive demo into `site/` with `scripts/docs/build-site.sh` (needs `uv` and Node 22 with `npm`), then serves it at `http://127.0.0.1:8000`: the docs at `/`, the demo at `/demo/`. `make site-build` only builds. This is what the `docs.yml` workflow runs; `site/` is git-ignored.

Link to the demo with a relative link to its placeholder page, as in [Interactive demo](../interactive-demo.md): `[demo](demo/index.md)` from the docs root, `[demo](../demo/index.md)` from a folder. `docs/demo/index.md` is a placeholder (it is in `not_in_nav` in `mkdocs.yml`) that makes the link a valid page link for the strict build; `scripts/docs/build-site.sh` replaces `demo/` in the output with the demo's build. The links therefore work on the published site and in `make site-serve`. With `make docs-serve` (docs only) they open the placeholder, which says so.

## Add or change a page

1. Edit the Markdown file under `docs/<topic>/`, or add a new one.
2. Add a new page to `nav` in `mkdocs.yml`. A page in `docs/` that is not in `nav` fails the strict build, unless `exclude_docs` lists it.
3. If a setting changed in `ioc-radar/src/ioc_radar/config.py`, update `docs/configuration/index.md`.
4. Run `make docs-build`, then `make docs-serve` to look at the result.
5. Open a pull request.

Link to other pages with relative `.md` paths, for example `[The stack](../operations/stack.md)`. Write plain, short paragraphs. Do not put real event content, credentials or tokens in a page.

The markdown linter configuration is `.github/linters/.markdownlint.yml`; `make ci-md` applies it.

## The configuration reference check

```bash
make ci-docs
```

This runs the check's self-test, then compares the settings the service reads (`ioc_radar.config.Settings`) with the rows in `docs/configuration/index.md`. It fails and names the setting when they differ, for example when a row is removed or a setting is added without one. `make ci` includes it. It reads the service's settings, so run `uv sync` in `ioc-radar/` first.

## Publish

The site is published to GitHub Pages. A maintainer enables this once in the repository settings: Settings, Pages, Source: GitHub Actions. The publishing workflow, `.github/workflows/docs.yml`, is described in [CI and drift checks](ci.md).

## Copied site assets

The look of the site is copied from the SCOPE documentation site so that the two read as one family. `docs/assets/PROVENANCE.md` records the source repository and commit, the copied files (the three partials in `overrides/partials/`, `docs/assets/extra.css` and `docs/assets/outshift-logo.svg`) and the theme version they target. It is not part of the published site.

To re-sync, fetch the files from the SCOPE commit you want, replace the local copies, record the new commit in `docs/assets/PROVENANCE.md`, and compare the result in `make docs-serve`. The command for fetching a file is in that document. When you raise the `mkdocs-material` version in `docs/requirements.txt`, re-copy the upstream partials too.
