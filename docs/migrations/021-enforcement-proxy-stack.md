# 021: optional enforcement proxy in the full-stack environment

Feature spec: [`specs/021-enforcement-proxy-stack/`](../../specs/021-enforcement-proxy-stack/spec.md).

## What changed

- New, off by default: `IOCCE_ENFORCEMENT_PROXY=true` in `.env.proxy` makes `make stack-up` start the enforcement
  proxy (Envoy adapter, Docker) from `ioc-project/enforcement-proxy` after the platform is ready; `make stack-down`
  and `make stack-clean` retire it. With it off the rendered stack is unchanged
  (`tests/golden/stack-config.proxy-off.yaml`, compared by `scripts/bash/test-stack.sh`).
- Vendored files, byte for byte, upstream layout kept under `deploy/enforcement-proxy/` (the launcher derives its
  root from its own location): `deployments/compose/enforcement-proxy-runtime/{compose.yaml,identities.yaml.sample,integration.env.sample}`,
  `scripts/lib/{enforcement-images.sh,literal_dotenv.py}`, `scripts/runtime/{run-enforcement-proxy-runtime.sh,adapter_controller.py}`.
  [`deploy/enforcement-proxy.lock`](../../deploy/enforcement-proxy.lock) records the source, the commit
  (`39d6e87fa8a9a988896a00ed19b3ae8ed460d84f`), the prefix, the file list and `settings=.env.proxy.example`.
- Settings: a separate git-ignored `.env.proxy`, from `.env.proxy.example` (switch, upstream's sample verbatim between
  `# BEGIN enforcement-proxy integration.env.sample` and `# END ...`, then this stack's values: CFN as the
  enforcement endpoint, plaintext, `RUNTIME_IMAGES=pull`). It is not in `.env` because the platform's `env_file: .env`
  gives every key to every platform service.
- Identities: `deploy/enforcement-proxy-identities.default.yaml` (placeholder `mas_id: ioc-ce`, no workloads; upstream
  rejects an empty `mas_id`, and its runtime is Active only with an enrolled workload, so `stack-up` does not start the proxy while none is listed) is copied by `make stack-setup` to the git-ignored `identities.yaml`;
  `make stack-proxy-identities` rewrites it from an onboarded MAS and an explicit `WORKLOADS` mapping.
- `scripts/bash/stack.sh`: preflight (`check_proxy`), start, retire and clean for the proxy; the `proxy-identities`
  subcommand. No proxy image is built or pulled by this repository's code; the launcher pulls by policy.
- `scripts/bash/check-compose-drift.sh` (and its self-test) also cover the proxy lock, files and settings block; the
  license-header, old-name and lint checks skip `deploy/enforcement-proxy/`; `schema-drift.yml` runs it.
- New git-ignored paths: `.env.proxy`, `identities.yaml`, `.ioc-runtime/`.

## Update the vendored proxy files

1. Copy each file listed in `deploy/enforcement-proxy.lock` from its upstream path in `ioc-project/enforcement-proxy`
   to `deploy/enforcement-proxy/<path>`.
2. Replace the lines between the BEGIN and END markers in `.env.proxy.example` with the upstream
   `integration.env.sample`.
3. Set `commit=` in the lock file.
4. Run `scripts/bash/check-compose-drift.sh` and `scripts/bash/test-stack.sh`.

## Not changed

The root `docker-compose.yml`, the platform files and the CE. Upstream's recipe is added to this stack's Compose
project by the launcher at run time, never by `include:`.

> Superseded in part by [022](022-submodule-deploy-files.md): the proxy files now come from a git submodule, and the lock file and drift check are gone.
