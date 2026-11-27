# Contract: scripts/bash/check-compose-drift.sh

| | |
|---|---|
| Usage | `scripts/bash/check-compose-drift.sh` |
| Exit 0 | every locked file and the template block equal upstream `main` |
| Exit 1 | at least one differs: prints `diff -u` per file and how to update |
| Exit 2 | lock file missing or malformed, a vendored file missing, or an upstream file cannot be fetched or is empty |
| Env | `COMPOSE_UPSTREAM_BASE` (default `https://raw.githubusercontent.com/ioc-project/cognition-fabric/main`), `COMPOSE_LOCK` (default `deploy/cognition-fabric.lock`), `TEMPLATE_LOCAL` (default `.env.example`) |
| Properties | Bash 3.2; read-only; license header; shellcheck clean |
