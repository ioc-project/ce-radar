# Run the container

This path runs the `ioc-radar` image on its own with Docker Compose. RADAR then reads session events from a SCOPE API that you provide.

## Prerequisites

- Docker with Compose.
- The base URL of a SCOPE API. When it runs on your host, use `http://host.docker.internal:8000`; the compose file maps that name to the host.
- A model name, and an endpoint and key for it, for the detector.

## Build and run

Run the commands from `ioc-radar/`. The compose file builds the image from the repository root, because the vendored event schema is in the build context.

```bash
cd ioc-radar
export IOCCE_SCOPE_API_BASE_URL=http://host.docker.internal:8000
export IOCCE_DETECTOR_MODEL=<model name>
export OPENAI_BASE_URL=<model endpoint>
export OPENAI_API_KEY=<your key>
docker compose up --build
```

Instead of exporting values you can put them in an uncommitted `.env` in `ioc-radar/`; `ioc-radar/.env.example` lists the settings. Never commit the key, and never bake it into the image.

`IOCCE_SCOPE_API_BASE_URL` is required, and compose stops with a message if it is not set. `IOCCE_DETECTOR_MODEL` is required by the service. The credentials are described in [Model credentials](../configuration/index.md#model-credentials).

The image runs as a non-root user and contains no `.env`, tests or development dependencies. Rebuild it after you change the vendored schema, because the schema is copied in at build time.

## Check that it runs

The container publishes the HTTP port (`8080` by default) and the gRPC port (`50051`).

```bash
curl http://localhost:8080/health
```

`/health` answers HTTP 200 while the process runs. The body reports the outcome of the latest request made to SCOPE as `reachable`, `unreachable` or `unknown`; it is `unknown` until the first check completes.

`/metrics` serves Prometheus metrics on the same port. Without `IOCCE_CFN_URL` the CE runs unregistered, which is expected here.

## Container smoke test

`ioc-radar/scripts/smoke-container.sh` builds the image under its own compose project and port (`SMOKE_PORT`, default 18080) and checks the container scenarios end to end.

## Next

To see RADAR registered with the fabric and fed by real traffic, use the [full stack](full-stack.md). Every setting is listed in [Configuration](../configuration/index.md).
