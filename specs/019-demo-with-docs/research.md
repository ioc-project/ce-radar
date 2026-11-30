# Research: Interactive demo published with the docs

## R1. How to serve the demo under `/demo`

- **Decision**: build the demo with a relative base (`vite build --base ./`) and copy `dist/` into the docs output at `demo/`.
- **Rationale**: the demo uses `HashRouter` and imports its data as bundled JSON (`src/content/*.json`), so there is no server-side routing and no runtime fetch. A relative base makes the build work under `/demo/`, under the project-pages prefix (`/radar/demo/`), on forks and in a local static server. Deep links and reloads work because the route lives after `#` (FR-003 needs no fallback). `/demo` without a slash: GitHub Pages redirects a directory to `/demo/` (FR-004).
- **Alternatives**: fixed base `/radar/demo/` (breaks local preview and forks); switching to a browser router (needs a 404 fallback, more change to hand-synced code); a second Pages site (violates "published along with the docs").

## R2. Demo source changes

- **Decision**: change only `Layout.tsx:110` (`window.location.replace("/#/applications")`), which points to the host root and would leave `/demo/`. Replace with the current path plus `#/applications`.
- **Rationale**: it is the only root-absolute navigation in `src/` (checked by search); `index.html`'s `/app-icon.svg` is rewritten by Vite from the base. FR-014 allows changes needed to serve under `/demo`.
- **Not touched**: `public/404.html` and `public/CNAME` stay in the source (the demo's own stand-alone use, FR-013). The merge script deletes both from the copied output, because `404.html` redirects to the host root and `CNAME` would claim the docs site's address.

## R3. Linking from the docs under `mkdocs build --strict`

- **Finding** (tested): `/radar/demo/` → "absolute link" warning; `../demo/index.html` → "target not found"; `demo/` → "unrecognized relative link". All three fail strict.
- **First decision (superseded)**: link with the full URL (external links are not validated) and have the script check it against `site_url`. Rejected later: the links then leave a local preview for the published demo.
- **Decision**: a placeholder page `docs/demo/index.md`, listed in `not_in_nav` (so the omitted-files check stays quiet), and relative links to it (`demo/index.md`, `../demo/index.md`). The strict build resolves them to the `demo/` URL, which works on Pages (the `/radar/` prefix is kept) and in `make site-serve`. `build-site.sh` removes `<out>/demo/` and copies the demo's `dist/` there, so the placeholder never ships; the self-test shows the demo replaces it and nothing of it is left. The `site_url` link check is dropped.
- **Alternatives**: raw HTML links (not validated, depend on page depth); relaxing `absolute_links`/`unrecognized_links` to `ignore` (weakens broken-link detection for all pages). With `make docs-serve` (docs only) the links open the placeholder, which says to use `make site-serve`.

## R4. Navigation entry

- **Decision**: a top-level nav item "Interactive demo" pointing to a new docs page `interactive-demo.md` (what it is, offline and recorded, difference from the attack-experiment demo, link to open it).
- **Rationale**: a page is searchable, gives the explanation FR-009 asks for, and avoids an external-URL nav item that leaves the site's header.

## R5. Where the merge runs, and CI

- **Decision**: `scripts/docs/build-site.sh <out-dir>`: `mkdocs build --strict`, `npm ci` and `npm run build -- --base ./` in `interactive-demo/frontend`, copy `dist/` to `<out>/demo/`, delete `CNAME` and `404.html` there, run the link check. `docs.yml` `check` and `build` jobs call it after `actions/setup-node`; the `deploy` job is unchanged. `paths:` gain `interactive-demo/**`.
- **Rationale**: one code path for CI and local use (FR-005, FR-006, FR-016); PR check builds but publishes nothing, as today.
- **Alternatives**: separate demo workflow (two artifacts cannot share one Pages deploy); building the demo inside MkDocs hooks (hides Node from the docs toolchain and couples them).

## R6. Local preview

- **Decision**: `make site-build` (build into `site/`, git-ignored) and `make site-serve` (build, then `python3 -m http.server` on 8000 from that directory). `make docs-serve` and `make docs-build` stay docs-only and fast; `make ci` unchanged (no Node, no network).

## R7. Node and action versions

- **Decision**: Node 22 LTS via `actions/setup-node` pinned by commit SHA (resolved with `gh api` during implementation); `npm ci` with the committed `package-lock.json`.
- **Rationale**: matches what the demo's dependencies support; no new dependency in the lock file.

## R8. Privacy and size

- **Finding**: no analytics, trackers or network calls found in `src/` or `index.html` (data is bundled). Output about 2–3 MB, far under Pages limits. The check script greps the built demo for `http(s)://` script/link references outside the page's own files and fails on any.

### Resolved during implementation (T002, T004)

- `actions/setup-node` v4.4.0 = commit `49933ea5288caeca8642d1e84afbd3f7d6820020` (resolved with `gh api`); the workflow sets `node-version: 22`.
- A search of `interactive-demo/frontend/src` and `index.html` found no other root-absolute navigation; the `/app-icon.svg` link is rewritten by Vite to `./app-icon.svg` with `--base ./` (checked in the built `index.html`).
