# Run the full stack

This path starts the Cognition Fabric platform, SCOPE and RADAR together. The platform files are copied from `ioc-project/cognition-fabric` into `deploy/`; you do not edit them.

## Prerequisites

- Docker with Compose 2.24 or newer. `make stack-up` checks the version and stops with a message if it is older.
- GNU Make and Bash.
- About 8 GiB of memory for Docker. With less, Neo4j, ClickHouse and RabbitMQ can be killed after start; `make stack-up` warns when memory is low.
- Free host ports. The start fails fast and names a port that is in use. RADAR is published on `9100` (HTTP) and `50051` (gRPC), the detection UI on `3000`.
- Model gateway credentials for the platform and the detector.

On macOS use Docker Desktop. The stack reaches host services through `host.docker.internal`, which Docker Desktop provides.

## Set up

```bash
make stack-setup
```

This creates `.env` if it is missing (this repository's `.env.example` followed by the platform's own template, from the `deploy/cognition-fabric` submodule) and keeps an existing `.env`. It also links the platform to that file. If it says a submodule is missing, run `git submodule update --init` first. It then lists the values you still have to fill in: `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL` and `NEXTAUTH_SECRET`. Edit `.env` and set them. The file is git-ignored; never commit credentials.

RADAR's own settings (`IOCCE_*`) are in the same file. See [Configuration](../configuration/index.md).

## Start

```bash
make stack-up
```

The target runs the preflight checks, starts everything and waits until the services are ready. If it stops waiting at a one-shot container that exited with code 0, it says so; that is expected.

If an image pull from `ghcr.io` is denied, sign in once with `docker login ghcr.io` and run it again.

## First health check

```bash
curl http://localhost:9100/health
```

The endpoint answers HTTP 200 while RADAR runs, and its body reports whether SCOPE is reachable. `make stack-up` prints the other service addresses when it is ready; the detection UI is at `http://localhost:3000`.

To generate traffic, run `make stack-experiment`; it needs `uv`. The `make help` output lists every target and its options.

## Stop

```bash
make stack-down
```

stops the containers and keeps stored data.

```bash
make stack-clean
```

stops them and also deletes stored data (the named volumes).

## Optional: enforcement proxy

The stack can also start the Cognition Fabric's enforcement proxy next to the platform. It is off by default; see [Enforcement proxy](../operations/stack.md#enforcement-proxy-optional).
