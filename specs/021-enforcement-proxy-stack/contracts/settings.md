# Contract: settings

- `.env.proxy` (git-ignored, from `.env.proxy.example`): `IOCCE_ENFORCEMENT_PROXY=false` switch (a missing file is off), upstream's `integration.env.sample` verbatim between `# BEGIN enforcement-proxy integration.env.sample` and `# END ...`, then this stack's values.
- After the block (the last assignment wins): `CF_ENFORCEMENT_ADDRESS=ioc-scale-cfn-svc:9003`, `CF_ENFORCEMENT_ALLOW_PLAINTEXT=true`, `RUNTIME_IMAGES=pull`.
- Rejected: `RUNTIME_ADAPTER` other than `envoy`; any `OPENSHELL_*` value; `RUNTIME_IMAGES` other than `pull`/`local`.
- Preflight message form: `error: <what> ... <how to fix>`, one line per missing item, before anything starts.
