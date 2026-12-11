# Contract: make targets

| Target | Proxy disabled | Proxy enabled (`IOCCE_ENFORCEMENT_PROXY=true`) |
|--------|----------------|--------------------------------|
| `stack-setup` | as before | also creates `identities.yaml` from the committed default; lists proxy values to fill |
| `stack-up` | as before | preflight (settings, images, identity file, `python3`, Docker, ports), platform up, launcher `up`, ready only when it reports qualified; non-zero exit and a named reason on any failure |
| `stack-down` | as before | launcher `down` first, data kept |
| `stack-clean` | as before | launcher `down`, then removes proxy volumes and `.ioc-runtime/` |
| `test-stack` | disabled cases | + enabled configuration cases (config level) |
| `stack-proxy-identities` | n/a | rewrites `identities.yaml`: MAS id from the management API, workloads from `WORKLOADS="service=agent_id[,service=mcp:server_id]"` (none: `workloads: []`); `MAS_NAME` when several MAS; `FORCE=1` overwrites a hand-edited file; `MGMT_URL`, `WORKSPACE_ID` optional; non-zero with a reason when no usable MAS or an unknown service or ID |

