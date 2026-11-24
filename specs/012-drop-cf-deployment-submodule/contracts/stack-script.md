# Contract: stack script changes (extends feature 003)

[Feature 003's make targets](../../003-full-stack-compose/contracts/make-targets.md) and [local settings](../../003-full-stack-compose/contracts/local-settings.md) are unchanged except as listed. Target names, arguments and exit behavior stay the same.

| Command | Change |
|---------|--------|
| `make stack-setup` | Creates `.env` from `.env.example` (unchanged) and `cognition-fabric/.env` from `cognition-fabric/.env.example`; creates `cognition-fabric/deploy/.secrets`. Never overwrites, never writes values. Prints `kept` or `created` with the new path. |
| `make stack-up` | Fails before launching anything when `cognition-fabric/deploy/docker-compose.yml` is absent, naming `cognition-fabric` and `git submodule update --init --recursive`; when `cognition-fabric/.env` is absent (`Create them with: make stack-setup`); or when a required key is blank or a placeholder (`cognition-fabric/.env: <KEY>`, never the value). |
| `make stack-down`, `stack-clean`, `ce-build` | Use the new platform compose through the root `docker-compose.yml`; otherwise unchanged. |
| `stack-experiment`, `stack-store-query`, `stack-mas-onboard` | Unchanged. |

**Message wording**: every message that named `ioc-scale-cf-deployment/...` names `cognition-fabric/...` instead. No message names the old path.

**Stale old directory**: a leftover `ioc-scale-cf-deployment/` is never read, never checked and never reported.

**Unchanged on purpose**: `REQUIRED_SERVICES`, `DEFAULT_PORTS`, the endpoint list printed at the end of `up`, the `demo-ce` profile default.
