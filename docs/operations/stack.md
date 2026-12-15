# The stack

The full stack runs RADAR with the Cognition Fabric platform, SCOPE and the event exporter on one machine, with Docker Compose. This page lists the commands that manage it. Getting it running the first time is in [Run the full stack](../getting-started/full-stack.md).

Run `make help` for the current list of targets. All commands run from the repository root. They need Docker Compose 2.24 or newer, GNU Make and Bash. On macOS they need Docker Desktop.

## Targets

| Target | What it does |
|--------|--------------|
| `make stack-setup` | Creates a missing `.env` (this repository's `.env.example` followed by the platform's own template from its submodule), the link from the platform to it, and lists the values you must fill in. It never overwrites an existing `.env`. It also creates `.env.proxy` and `identities.yaml` for the optional enforcement proxy. |
| `make stack-up` | Checks the settings, ports and Compose version, starts everything, the detection UI included (`http://localhost:3000`), and waits until it is ready. |
| `make ce-build` | Builds only the `ioc-radar` image with the stack's Compose config. |
| `make stack-down` | Stops the stack and keeps stored data. |
| `make stack-clean` | Stops the stack and deletes stored data (the named volumes). |
| `make stack-store-query` | Shows one session's item stored by the CE. |
| `make stack-store-list` | Lists the sessions that have a non-empty item in the cognition store. |
| `make stack-experiment` | Runs a traced experiment, as the one-off container `mad-attack-env`, to generate events. See [Attack experiments](experiments.md). |
| `make stack-mas-onboard` | Registers a MAS declaration with the management API. See [Attack experiments](experiments.md). |
| `make stack-proxy-identities` | Writes `identities.yaml` for the optional enforcement proxy. See [Enforcement proxy](#enforcement-proxy-optional). |
| `make test-stack` | Runs the full-stack environment smoke tests (`scripts/bash/test-stack.sh`). |

`make stack-up` fails fast and names what is missing: a submodule that is not fetched (`git submodule update --init`), the link to `.env`, an unfilled credential in `.env`, or a host port that is already in use. It warns when Docker has less memory than the recommended 8 GiB. The wait time is `STACK_WAIT_TIMEOUT` seconds (default 600).

### Reading the cognition store

Both store targets read the items that RADAR writes per session in the namespaces `ioc.ce.radar.input`, `ioc.ce.radar.state`, `ioc.ce.radar.output` and `ioc.ce.radar.history`.

| Variable | Used by | Meaning |
|----------|---------|---------|
| `SESSION_ID` | `stack-store-query` | Session to show. Required. |
| `STORE_ITEM` | both | `output` (default), `input`, `state` or `history` |
| `LIST_FORMAT` | `stack-store-list` | `table` (default) or `json`. The table never prints the values, since they hold model-derived text. |
| `SCOPE_URL` | both | SCOPE API address; default `http://localhost:8081` |
| `IOCCE_CE_ID` | both | The `ce_id` to query. Default: the id the Cognition Fabric issued to the running CE. |

```bash
make stack-store-list
make stack-store-query SESSION_ID=<session id> STORE_ITEM=history
```

## Enforcement proxy (optional)

The stack can also start the Cognition Fabric's enforcement proxy next to the platform: the Envoy adapter on Docker, from [`ioc-project/enforcement-proxy`](https://github.com/ioc-project/enforcement-proxy). It is off by default. With it off nothing about it is started, built, pulled or required, and the rendered stack is the same as without this feature.

Not supported here: the OpenShell adapter, Kubernetes, building the proxy images, and mediating the agents that `mad_attack_env` runs on the host (the proxy mediates containers of the same Docker daemon).

### Turn it on

1. `make stack-setup` creates `.env.proxy` (from `.env.proxy.example`) and `identities.yaml`. Both are git-ignored.
2. In `.env.proxy`, set `IOCCE_ENFORCEMENT_PROXY=true`. The file holds upstream's settings, then this stack's values: the enforcement endpoint is the stack's CFN (`ioc-scale-cfn-svc:9003`, plain HTTP on the stack network), and images are pulled (`RUNTIME_IMAGES=pull`).
3. `make stack-up`. After the platform is ready, the vendored upstream launcher (`deploy/enforcement-proxy/scripts/runtime/run-enforcement-proxy-runtime.sh`) starts the proxy with this stack as its application, and `stack-up` reports ready when the launcher reports it qualified.

The proxy settings are in their own file because every platform service reads all of `.env`: proxy keys there would reach every container.

`make stack-up` checks before it starts anything and names each missing item: a required proxy setting that is empty, the launcher, `python3`, `identities.yaml`, an OpenShell setting, an unknown `RUNTIME_IMAGES`, and, with `RUNTIME_IMAGES=local`, an image that is not built. Pulling needs access to `ghcr.io/ioc-project`. Upstream's launcher also pulls the third-party Envoy image when it is absent.

### Images

| `RUNTIME_IMAGES` | Meaning |
|------------------|---------|
| `pull` (default here) | The launcher pulls the published images. |
| `local` | Uses images you built yourself from a checkout of `ioc-project/enforcement-proxy` (tags `dev`). This stack never builds them. |

### Choose what it mediates

The proxy mediates only the workloads listed in `identities.yaml`, with the canonical IDs of an onboarded MAS. The file `make stack-setup` creates has `mas_id: ioc-ce` and no workloads: `stack-up` does not start the proxy and says so, because upstream's runtime becomes active only with at least one enrolled workload (with an empty list it would wait out its timeout). If a proxy was started earlier, `stack-up` retires it. (Upstream accepts any non-empty `mas_id`; this one is a placeholder the management plane does not know.)

To mediate containers of your own system:

```bash
make stack-mas-onboard MAS_FILE=<your MAS declaration>
make stack-proxy-identities WORKLOADS="my-agent=agent_1,my-tools=mcp:server_1"
make stack-up
```

`WORKLOADS` maps a Compose service of this stack to an agent ID, or to `mcp:` and an MCP server ID. The command takes the MAS ID from the management API, checks that every service is in the stack's Compose config and every ID is in the MAS, and writes the file only if all checks pass. `MAS_NAME` picks one of several MAS; `FORCE=1` replaces a file you edited by hand; `MGMT_URL` and `WORKSPACE_ID` are as for `stack-mas-onboard`. The MAS declarations of this repository name no Compose service, which is why the mapping is explicit.

### Stop and clean

`make stack-down` retires the proxy through the launcher first, then stops the stack; data is kept. `make stack-clean` also removes the proxy's controller, its volumes and the private state in `.ioc-runtime/`. Both also retire a proxy that was started earlier while the switch is now off.

### Proxy submodule

The proxy's files come from the git submodule `deploy/enforcement-proxy` ([`ioc-project/enforcement-proxy`](https://github.com/ioc-project/enforcement-proxy)), pinned by commit and never edited here: the launcher, its Python helper and image-policy library, the runtime Compose file and the samples. `make stack-setup` builds `.env.proxy` from `.env.proxy.example` with the submodule's `integration.env.sample` in place of the marker line, so this stack's values come last. See [the migration note](https://github.com/ioc-project/ce-radar/blob/main/docs/migrations/022-submodule-deploy-files.md).

## Platform submodule

The platform's Compose file and its supporting files come from the git submodule `deploy/cognition-fabric` ([`ioc-project/cognition-fabric`](https://github.com/ioc-project/cognition-fabric)); the compose file is `deploy/cognition-fabric/deploy/docker-compose.yml`. The submodule is pinned to a commit and never edited here. Fetch it with `git submodule update --init` (or `git clone --recurse-submodules`); `make stack-up` names the command when it is missing.

The platform file reads `../.env`, which from its own folder is `deploy/cognition-fabric/.env`: `make stack-setup` makes that a link to this repository's `.env` (the platform repository ignores it, so the submodule stays clean). RADAR's own overrides live in `deploy/docker-compose.cf-overrides.yml` and the root `docker-compose.yml`.

To update, move the submodule to a newer upstream commit (`git -C deploy/cognition-fabric fetch && git -C deploy/cognition-fabric checkout <commit>`), commit the pointer and run `scripts/bash/test-stack.sh`. Dependabot proposes these updates weekly.

## Drift check

One check compares a copy with the repository that owns it: `scripts/bash/check-schema-drift.sh` (`make ci-schema`) compares `ioc-radar/schema/realtime-client-event.schema.json` with `ioc-project/scope` `main`. It fails when they differ, needs the network, and runs twice a week in the `schema-drift` workflow; see [CI and drift checks](../development/ci.md).
