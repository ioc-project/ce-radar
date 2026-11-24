# Data Model: Drop the ioc-scale-cf-deployment submodule

No persisted data and no schema change. The entities are files and paths.

| Entity | Path (before) | Path (after) | Notes |
|--------|---------------|--------------|-------|
| Platform source (compose) | `ioc-scale-cf-deployment/docker-compose.yml` | `cognition-fabric/deploy/docker-compose.yml` | submodule, read only |
| Platform settings file | `ioc-scale-cf-deployment/.env` | `cognition-fabric/.env` | untracked, git-ignored; created by `make stack-setup` |
| Platform settings template | `ioc-scale-cf-deployment/.env.example` | `cognition-fabric/.env.example` | tracked in the submodule |
| Secrets directory | `ioc-scale-cf-deployment/.secrets` | `cognition-fabric/deploy/.secrets` | created by setup, mounted read-only by the management service |
| Repo overrides | `deploy/docker-compose.cf-overrides.yml` | unchanged | paths resolve against the platform compose's directory |
| Repo settings | `.env` / `.env.example` | unchanged | read after the platform settings file, so it wins on a clash |

**Required keys** in the platform settings file (blank or placeholder = not filled): `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, `NEXTAUTH_SECRET`.
