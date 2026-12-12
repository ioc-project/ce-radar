# Contract: setup and start checks

## `make stack-setup`
- Creates `.env` when absent (this repository's keys, then `deploy/cognition-fabric/.env.example`); prints the values to fill in. Never overwrites.
- Creates `.env.proxy` when absent (the switch, then `deploy/enforcement-proxy/deployments/compose/enforcement-proxy-runtime/integration.env.sample` in place of the marker line `# @@ENFORCEMENT-PROXY-SAMPLE@@` of `.env.proxy.example`, then the stack's values). If the proxy submodule is absent, the marker line is dropped and setup says the sample is missing; rerun after fetching the submodule with the file removed.
- Creates `identities.yaml` when absent (unchanged).
- Creates the link `deploy/cognition-fabric/.env` -> `../../.env`; creates `deploy/cognition-fabric/deploy/.secrets`.
- Fails with `git submodule update --init` when the platform submodule is not fetched.

## `make stack-up` checks (before anything starts)
| Condition | Result |
|-----------|--------|
| platform compose file missing | exit non-zero; names the file and `git submodule update --init` |
| `.env` link missing | exit non-zero; names it and `make stack-setup` |
| proxy on, launcher missing | exit non-zero; names it and `git submodule update --init` |
| proxy off, proxy submodule missing | no effect |

Exit codes and messages for the other checks (credentials, ports, proxy settings) are unchanged.
