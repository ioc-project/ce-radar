# Research: RADAR documentation site

Source of the reference: `ioc-project/scope` at `main` (commit `6f7bab7df6e0f1f06fa9146b6d97b086f5435acc` when this plan was written): `mkdocs.yml`, `overrides/partials/{header,nav,source}.html`, `docs/assets/{extra.css,outshift-logo.svg}`, `.github/workflows/deploy-docs-multi.yml`. No `NEEDS CLARIFICATION` remained in the spec; the items below are the design decisions.

## R1: Site generator and theme

- **Decision**: MkDocs with the Material theme, configured as SCOPE's `mkdocs.yml` (slate palette, Inter and Roboto Mono, the same features list, markdown extensions and `custom_dir: overrides`).
- **Rationale**: "same style, tooling" is the request; the copied overrides and CSS only work with that stack and that Material version.
- **Alternatives considered**: Docusaurus, Sphinx: different look, no reuse of the copied assets.

## R2: What is copied from SCOPE and what is not

- **Decision**: Copy `overrides/partials/{header,nav,source}.html`, `docs/assets/extra.css` and `docs/assets/outshift-logo.svg` verbatim; copy `mkdocs.yml` and edit identity (name, description, `site_url`, `repo_url`, `repo_name`, `edit_uri`), nav and `extra` (drop `analytics` and `consent`, keep `ioc_home_url` and `repo_license`). Record the SCOPE commit and each file in `docs/assets/PROVENANCE.md`. Not copied: ontology generation (Widoco, WebVOWL, LODE, Java, Node, `ontologies.html`), the version step, tutorials and their screenshots, SCOPE diagrams.
- **Rationale**: Provenance lets a later feature re-sync when SCOPE changes; verbatim copies avoid style drift (SC-006). Ontology machinery has no RADAR counterpart.
- **Alternatives considered**: git submodule or a fetch at build time: the repository forbids submodules and a build-time fetch adds network and a moving target. A drift check against SCOPE `main` (as for the schema and compose files) is possible later; not needed now because the copies are not required to equal upstream, only to start from it.

## R3: Dependency pinning and local preview

- **Decision**: `docs/requirements.txt` pins `mkdocs` and `mkdocs-material` to exact versions (material 9.7.7, as the overrides' comments say; mkdocs a 1.x release compatible with it, chosen when writing the file and recorded in the same file). Local preview: `make docs-serve` runs `uv run --with-requirements docs/requirements.txt mkdocs serve`; CI runs the same `uv run --with-requirements` command (a deliberate difference from SCOPE's `pip install`: one mechanism locally and in CI). `exclude_docs` keeps `requirements.txt` out of the site.
- **Rationale**: One list for both (FR-013); `uv` is already a project prerequisite so contributors need no virtualenv step. SCOPE's workflow installs unpinned `mkdocs mkdocs-material`, which is the weaker choice, so RADAR pins.
- **Alternatives considered**: Adding the docs tools to `ioc-radar/pyproject.toml`: would put documentation tooling into the service's lock file and image inputs. A separate `docs/pyproject.toml` with its own `uv.lock`: heavier than a pinned list for two packages.

## R4: The detector's existing documents (one canonical copy)

- **Decision**: Leave `ioc-radar/docs/belief-rogue-detector/{README,ARCHITECTURE,PIPELINE}.md` in place (a test reads the README there, and `docs/migrations/014` cites the path). Add `docs/detection/detector/{README,ARCHITECTURE,PIPELINE}.md` (the stub is named `README.md`, which MkDocs treats as the folder index, so the canonical links to `README.md` resolve on the site), each a one-line page using the `pymdownx.snippets` include with `base_path` set to the repository root. The few relative links in the canonical files that point at source files (`../../src/...schema.json`) are rewritten to absolute repository URLs, which work on GitHub and in the site; the link between the three documents uses the same file names so it resolves in both places; the `index.html` link is rewritten to an absolute repository URL too (the page is an interactive standalone file, not site content). The check in the task list is that `mkdocs build --strict` finds no unresolved link.
- **Rationale**: FR-011 (one copy, reachable). Moving the files would break existing references; copying them would diverge.
- **Alternatives considered**: Move them under `docs/`: breaks the README-reading test and references, and needs a migration note. A build-time copy step: invisible to local preview unless wrapped. Link-out pages only: the architecture would not be readable inside the site.
- **Risk**: the rewritten absolute URLs name the repository path of the default branch, so they are only as stable as the repository address; they live in one small set of links and the strict build plus the old-name check cover them.

## R5: Configuration reference and its drift check

- **Decision**: `docs/configuration/index.md` holds one table per group of settings; each row's first cell is the setting name in backticks. `scripts/docs/check-config-reference.py` imports `ioc_radar.config.Settings`, derives `IOCCE_<FIELD>` for every field (the prefix is `ENV_PREFIX` in the module), reads every backticked `IOCCE_*` token in the first column of the page's tables, and exits non-zero naming missing and unknown settings. Retired settings the service still tolerates (the detector's old threshold, decision-score and detect-from-round, per the project notes) are listed in a separate "Retired settings" table the check skips by heading. `scripts/bash/check-config-reference.sh` runs it with `uv run --project ioc-radar`; `make ci-docs` calls the self-test, then the check; `ci` gains `ci-docs`.
- **Rationale**: Reusing `Settings` is exact where parsing `config.py` or `.env.example` would guess. It runs offline once the project is locked. Model-credential variables (`OPENAI_BASE_URL`, `OPENAI_API_KEY`) are not `IOCCE_` fields and are documented in prose.
- **Alternatives considered**: Generate the page from `Settings`: would make prose hard to write and the output stale-looking in review. Compare against `.env.example`: covers only the settings someone remembered to put there.

## R6: CI and publishing workflow

- **Decision**: One workflow `.github/workflows/docs.yml`, licensed header, `name: docs`.
  - `pull_request` to `main` with paths `docs/**`, `mkdocs.yml`, `overrides/**`, `scripts/docs/**`, `scripts/bash/*config-reference*`, `ioc-radar/src/ioc_radar/config.py`, `ioc-radar/docs/belief-rogue-detector/**`, `.github/workflows/docs.yml`: job `check` (ARC runner group like `ci.yml`, `contents: read`) runs the config-reference self-test and check, then `mkdocs build --strict`. No deploy step is reachable.
  - `push` to `main` (same paths) and `workflow_dispatch`: job `build` (ubuntu-latest) runs the same strict build and `upload-pages-artifact`; job `deploy` (`needs: build`, `environment: github-pages`) runs `deploy-pages`. Permissions at job level: `build` `contents: read`; `deploy` `pages: write`, `id-token: write`. Concurrency group `pages`, `cancel-in-progress: true`, as in SCOPE.
  - Actions pinned by commit SHA (SCOPE's SHAs for checkout, setup-python, upload-pages-artifact and deploy-pages are the starting point; re-verified to still resolve when writing the file).
- **Rationale**: The PR check is the `--strict` gate SCOPE's own config comment wishes for ("builds without --strict, so warnings would otherwise go unnoticed"); permissions are narrower than SCOPE's workflow-wide `pages: write`.
- **Alternatives considered**: Add a job to `ci.yml`: its path filter and runner setup are service-focused and it would deploy nothing. Keep `validation:` at `warn` without `--strict`, as SCOPE does: lets broken links merge, against SC-004.

## R7: Privacy, fonts, analytics

- **Decision**: Remove `extra.analytics` and `extra.consent` (SCOPE's property id is not RADAR's to use). Keep Material's default Google Fonts loading as in SCOPE; record it in `docs/assets/PROVENANCE.md` so a maintainer who must self-host can set `theme.font: false`.
- **Rationale**: FR-019; same look as SCOPE (SC-006).
- **Alternatives considered**: Self-host fonts now: changes the look pipeline and adds binary assets for no stated requirement.

## R8: Linters on the new Markdown

- **Decision**: The repository's markdown and yaml linters (`make ci-md`, `ci-yaml`, super-linter) will see the new pages and the workflow. Pages are written to pass them; where MkDocs syntax (admonitions `!!!`, content tabs `===`, `--8<--` includes, attribute lists) conflicts with a rule, the rule is relaxed for `docs/**` in `.github/linters/.markdownlint.yml` for that rule only, with a comment, rather than avoiding the features SCOPE uses (FR-002). `docs/assets/PROVENANCE.md` and `docs/requirements.txt` are excluded from the site, not from linting. The copied `extra.css`, the overrides and the SVG are excluded from super-linter filters only if they fail, and the exclusion goes in `FILTER_REGEX_EXCLUDE` with the lint workflow's existing comment style.
- **Rationale**: Keeps one linting regime; no silent bypass.
- **Alternatives considered**: Exclude all of `docs/` from linting: loses checks the repository already applies to its other documents.

## R9: Diagram

- **Decision**: One hand-written SVG, `docs/assets/diagrams/radar-architecture.svg`, in the style and color code of SCOPE's `scope-architecture.svg` (subsystem family colors are defined in `extra.css`): SCOPE (events, sessions, store) and CFN around the RADAR service (endpoints, check loop, session store, detector, store writer). Text alternative on the landing page. Further diagrams only if a page needs one.
- **Rationale**: FR-005; static SVG needs no build tooling.
- **Alternatives considered**: Mermaid: needs another extension and script; not part of SCOPE's setup.

## R10: Pages enablement

- **Decision**: Enabling GitHub Pages with source "GitHub Actions" is a one-time repository setting that code cannot make; `quickstart.md` and `docs/development/writing-docs.md` document it, and the `deploy` job fails with GitHub's own message until it is done. The site address is set only in `mkdocs.yml` `site_url` (single place, edge case in the spec).
- **Rationale**: Honest about what the feature can deliver from the repository.
- **Alternatives considered**: Manage it with `.github/settings.yml` (SCOPE has one): the repository has no such file, and its effect depends on an app not known to be installed here.
