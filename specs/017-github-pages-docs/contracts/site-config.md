# Contract: `mkdocs.yml`

The site configuration is the single definition of identity, theme, validation and navigation. It is a copy of SCOPE's with these differences.

## Identity (differs from SCOPE)

| Key | Value |
|-----|-------|
| `site_name` | `RADAR` |
| `site_description` | `Rogue Agents Detection, Attribution, and Response: a Cognition Engine for the Cognition Fabric.` |
| `site_url` | the repository's GitHub Pages address (the only place it is written); initially `https://cisco-eti.github.io/radar/`, confirmed against the `deploy` job's `page_url` once Pages is enabled |
| first lines | the repository's two license lines (the license-header check applies to `.yml`) |
| `repo_url`, `repo_name` | this repository (`cisco-eti/radar`) |
| `edit_uri` | `edit/main/docs/` |
| `extra.ioc_home_url` | `https://ioc-project.github.io/` (as SCOPE) |
| `extra.repo_license` | `Apache-2.0` (matches `LICENSE.txt`) |

## Same as SCOPE

`theme` (name `material`, `custom_dir: overrides`, language, fonts, logo, `fontawesome/brands/github` repo icon, the `features` list, the single slate palette with black primary and cyan accent), `markdown_extensions`, `plugins: [search]`, `extra_css: [assets/extra.css]`.

## Added or changed

- `exclude_docs`: `requirements.txt`, `assets/PROVENANCE.md`, `migrations/`, `plans/`.
- `markdown_extensions`: add `pymdownx.snippets` with `base_path: ['.']` and `check_paths: true`, so detector documents are included from the repository root and a missing include fails the build.
- `validation`: `omitted_files`, `absolute_links`, `unrecognized_links`, `anchors` stay `warn`; every build in this repository runs `mkdocs build --strict`, so each warning fails.
- Removed: `extra.analytics`, `extra.consent` (FR-019).

## Navigation

```yaml
nav:
  - Overview: index.md
  - Getting started:
      - getting-started/index.md
      - Run the container: getting-started/standalone.md
      - Run the full stack: getting-started/full-stack.md
  - Detection:
      - detection/index.md
      - Sessions and the check loop: detection/sessions.md
      - Verdicts: detection/verdicts.md
      - Cognition store: detection/store.md
      - Detector:
          - detection/detector/README.md
          - Architecture: detection/detector/ARCHITECTURE.md
          - Pipeline: detection/detector/PIPELINE.md
  - Configuration:
      - configuration/index.md
  - Integration:
      - integration/index.md
      - HTTP endpoints: integration/http.md
      - gRPC service: integration/grpc.md
      - Cognition Fabric registration: integration/cfn.md
      - SCOPE API use: integration/scope-api.md
  - Operations:
      - operations/index.md
      - Health and metrics: operations/health-and-metrics.md
      - The stack: operations/stack.md
      - Attack experiments: operations/experiments.md
  - Development:
      - development/index.md
      - Layout and tests: development/layout-and-tests.md
      - CI and drift checks: development/ci.md
      - Writing documentation: development/writing-docs.md
```

## Testable properties

1. `mkdocs build --strict -f mkdocs.yml -d <dir>` exits 0 on the branch and 1 when a link target, anchor or include is missing.
2. The built site contains no occurrence of SCOPE's analytics property id, `consent`, or the string `ioc-project/scope` as the repository link.
3. Every file in `docs/` outside `exclude_docs` is in `nav`.
