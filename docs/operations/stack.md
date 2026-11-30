# The stack

The full stack runs RADAR with the Cognition Fabric platform, SCOPE and the event exporter on one machine, with Docker Compose. This page lists the commands that manage it. Getting it running the first time is in [Run the full stack](../getting-started/full-stack.md).

Run `make help` for the current list of targets. All commands run from the repository root. They need Docker Compose 2.24 or newer, GNU Make and Bash. On macOS they need Docker Desktop.

## Targets

| Target | What it does |
|--------|--------------|
| `make stack-setup` | Creates a missing `.env` from `.env.example` and lists the values you must fill in. It never overwrites an existing `.env`. |
| `make stack-up` | Checks the settings, ports and Compose version, starts everything, the detection UI included (`http://localhost:3000`), and waits until it is ready. |
| `make ce-build` | Builds only the `ioc-radar` image with the stack's Compose config. |
| `make stack-down` | Stops the stack and keeps stored data. |
| `make stack-clean` | Stops the stack and deletes stored data (the named volumes). |
| `make stack-store-query` | Shows one session's item stored by the CE. |
| `make stack-store-list` | Lists the sessions that have a non-empty item in the cognition store. |
| `make stack-experiment` | Runs a traced experiment to generate events. See [Attack experiments](experiments.md). |
| `make stack-mas-onboard` | Registers a MAS declaration with the management API. See [Attack experiments](experiments.md). |
| `make test-stack` | Runs the full-stack environment smoke tests (`scripts/bash/test-stack.sh`). |

`make stack-up` fails fast and names what is missing: the vendored platform file, an unfilled credential in `.env`, or a host port that is already in use. It warns when Docker has less memory than the recommended 8 GiB. The wait time is `STACK_WAIT_TIMEOUT` seconds (default 600).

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

## Vendored platform files

The platform's Compose file and its supporting files are copied into `deploy/` from `ioc-project/cognition-fabric`. The file `deploy/cognition-fabric.lock` records the source repository, the source commit and the list of copied files. The platform block of `.env.example` is copied the same way.

These files change only by re-copying from upstream. The license-header, old-name and lint checks skip them. RADAR's own overrides live beside them, for example in `deploy/docker-compose.cf-overrides.yml` and the root `docker-compose.yml`.

## Drift checks

Two checks compare a copy with the repository that owns it. Both fail when they differ, and neither passes silently when the upstream file cannot be fetched.

| Check | Make target | Compares |
|-------|-------------|----------|
| `scripts/bash/check-compose-drift.sh` | `make ci-compose` | the files in `deploy/cognition-fabric.lock` and the `.env.example` platform block, against `ioc-project/cognition-fabric` `main` |
| `scripts/bash/check-schema-drift.sh` | `make ci-schema` | `ioc-radar/schema/realtime-client-event.schema.json`, against `ioc-project/scope` `main` |

Each make target runs the check's self-test first (`scripts/bash/test-check-compose-drift.sh`, `scripts/bash/test-check-schema-drift.sh`). Both need the network. The `schema-drift` workflow runs them twice a week; see [CI and drift checks](../development/ci.md).
