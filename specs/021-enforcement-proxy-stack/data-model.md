# Data Model

No persisted application data. Configuration entities only.

| Entity | Fields | Rules |
|--------|--------|-------|
| Proxy switch | `IOCCE_ENFORCEMENT_PROXY` (`true`/`false`, default `false`) | anything else fails preflight |
| Proxy settings | upstream sample keys: `RUNTIME_ADAPTER` (must be `envoy`), `RUNTIME_IMAGES` (`pull` default, `local`), `CF_ENFORCEMENT_*`, `MAX_MEDIATED_BODY_BYTES`, `AUDIT_*`, `RUNTIME_IDENTITY_FILE` | required ones non-empty after defaults; `OPENSHELL_*` set → rejected |
| Identity default | `deploy/enforcement-proxy-identities.default.yaml` (committed) | placeholder `mas_id: ioc-ce`, no workloads, no `REPLACE_*`; copied by `stack-setup` |
| Identity file | `identities.yaml` (git-ignored): workspace `default`, `mas_id`, workloads | default = starts, nothing enrolled; generated entries only from management-plane IDs; hand edits kept without `FORCE=1` |
| Vendored set | `deploy/enforcement-proxy.lock` + files | changes only by re-copy; drift check compares bytes with upstream main |
| Controller state | `.ioc-runtime/` + two named volumes | kept by `down`, deleted by `clean` |
