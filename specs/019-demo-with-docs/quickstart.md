# Quickstart: Interactive demo published with the docs

## Build and preview the combined site

```bash
make site-serve        # builds the docs and the demo into site/, serves http://127.0.0.1:8000
```

Open `http://127.0.0.1:8000/` (docs) and `http://127.0.0.1:8000/demo/` (demo). Docs links to the demo go to the published address (see research R3); use the nav-independent path above to see your local build.

## Check as CI does

```bash
make site-build        # same script the docs workflow runs; fails on any broken step
scripts/bash/test-build-site.sh
```

## Verify the demo (SC-001)

1. Open `/demo/`; the Applications page shows.
2. Start an investigation, then the interactive tour; both play.
3. Open `/demo/#/settings` in a new tab, reload it; it stays on Settings.
4. In `site/demo/`, confirm no `CNAME` or `404.html`.

## Demo on its own (unchanged, FR-013)

```bash
cd interactive-demo/frontend && npm install && npm start    # http://localhost:8001
```
