# Data Model: RADAR documentation site

No persisted data. These are the files and rules the site is made of.

## Topic

A top-level navigation tab. Fixed set, in this order:

| Tab | Folder | Index page | Purpose |
|-----|--------|------------|---------|
| Overview | `docs/` | `index.md` | What RADAR is, where it sits, diagram, reading guide |
| Getting started | `docs/getting-started/` | `index.md` | Prerequisites, standalone container, full stack, first health check |
| Detection | `docs/detection/` | `index.md` | Sessions, check loop, detector, verdicts, store namespaces, output history; `detector/` holds the included detector documents |
| Configuration | `docs/configuration/` | `index.md` | The settings reference |
| Integration | `docs/integration/` | `index.md` | HTTP endpoints, gRPC service, CFN registration, SCOPE API use, what is never logged |
| Operations | `docs/operations/` | `index.md` | Health and metrics, stack make targets and smoke tests, the attack-environment experiment, store inspection |
| Development | `docs/development/` | `index.md` | Layout, tests, CI and drift checks, license and naming rules, writing documentation |

**Rules**: every topic folder has an `index.md`; every page is in `mkdocs.yml` `nav`; a page not in `nav` or a nav entry without a file fails the strict build (`validation.omitted_files` is `warn` and `--strict` turns warnings into errors).

## Page

| Field | Rule |
|-------|------|
| Path | under `docs/<topic>/`, lower-case, hyphenated; the included detector pages keep the canonical upper-case file names (`README.md`, `ARCHITECTURE.md`, `PIPELINE.md`; `README.md` is the folder index) so links between them resolve both on GitHub and in the site |
| Title | first `# ` heading; used in nav and search |
| Source link | `edit_uri: edit/main/docs/` plus the path; included detector pages link to the stub, not the canonical file |
| Content rules | every command, setting, endpoint, path and file name exists in the repository as written (FR-012); no credential, token or personal address; no previous project name; no event or response content examples taken from real sessions |
| Excluded from the site | `requirements.txt`, `assets/PROVENANCE.md`, `migrations/`, `plans/` (`exclude_docs`) |

## Navigation

One `nav:` list in `mkdocs.yml`; shape in [contracts/site-config.md](contracts/site-config.md). Depth at most three, so any page is within three clicks of the landing page (SC-005).

## Setting row (configuration reference)

A row of a table in `docs/configuration/index.md`.

| Column | Content |
|--------|---------|
| Setting | the environment variable in backticks, `IOCCE_<NAME>` |
| Meaning | one sentence, no implementation detail beyond behaviour |
| Default | the value the service uses when unset, or `required` |
| Notes | optional: units, valid range, related settings, feature that introduced it |

**Relationship**: the set of "Setting" cells outside the "Retired settings" table MUST equal the set `{ENV_PREFIX + field.upper() for field in Settings.model_fields}` (rule R5 of research.md). Retired settings appear only under the heading `Retired settings`, with the notice the service prints.

**Validation**: the check names every missing and every unknown setting and exits 1; with equal sets it exits 0.

## Shared visual assets

| Asset | Source (SCOPE `main`) | Local path |
|-------|----------------------|------------|
| Header override | `overrides/partials/header.html` | `overrides/partials/header.html` |
| Navigation override | `overrides/partials/nav.html` | `overrides/partials/nav.html` |
| Source widget override | `overrides/partials/source.html` | `overrides/partials/source.html` |
| Stylesheet | `docs/assets/extra.css` | `docs/assets/extra.css` |
| Wordmark | `docs/assets/outshift-logo.svg` | `docs/assets/outshift-logo.svg` |

`docs/assets/PROVENANCE.md` records the SCOPE commit and these paths, the pinned Material version the overrides target, and the font-loading note.

## Workflow run (state)

`docs.yml` jobs: pull request: `check` (pass or fail, never publishes). Main or manual: `build` then `deploy`; a newer run cancels an older one still in progress (`concurrency: pages`).
