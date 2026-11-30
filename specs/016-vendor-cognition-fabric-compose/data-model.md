# Data model: 016

- **Lock file** `deploy/cognition-fabric.lock`: line format `key=value` header (`source`, `commit`, `template`) then one relative path per line under `files:`. Paths are relative to the upstream `deploy/` and to this repository's `deploy/` (identical).
- **Settings template** `.env.example`: repo-local keys, then the block between the BEGIN/END markers, equal to upstream `.env.example`.
- **Drift report**: stderr text; exit code 0, 1 or 2.
