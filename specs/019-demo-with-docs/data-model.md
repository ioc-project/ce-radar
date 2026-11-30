# Data Model: Interactive demo published with the docs

No stored data. The feature has build-time artifacts only.

| Entity | Source | Output | Rules |
|--------|--------|--------|-------|
| Documentation site | `docs/`, `mkdocs.yml` | `<out>/` | built with `--strict`; root of the combined site |
| Interactive demo | `interactive-demo/frontend` | `<out>/demo/` | built with relative base; `CNAME` and `404.html` removed; no external script/link references |
| Combined site | both | one directory uploaded as the Pages artifact | `<out>/index.html` and `<out>/demo/index.html` both exist |
