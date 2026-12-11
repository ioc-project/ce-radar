# Quickstart

1. `make stack-setup` — creates `.env` and `identities.yaml`.
2. In `.env`: `IOCCE_ENFORCEMENT_PROXY=true`; fill the platform values and any proxy value the command lists.
3. Onboard a MAS (`make stack-mas-onboard`), then `make stack-proxy-identities` to fill `identities.yaml`; with the default (no workload) `stack-up` does not start the proxy.
4. `make stack-up` — the proxy is pulled (default `RUNTIME_IMAGES=pull`) or taken from local images (`local`, built by you from an upstream checkout), then started and qualified.
5. `make stack-down` stops it, `make stack-clean` also deletes its state.
Checks: `scripts/bash/test-stack.sh`, `scripts/bash/check-compose-drift.sh`.
