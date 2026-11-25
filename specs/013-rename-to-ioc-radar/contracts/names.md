# Contract: names that other systems and operators see

The rename changes some names that people, scripts or other services depend on. This contract lists them, so a reader can tell what moves and what does not. All other behaviour is unchanged (spec FR-009).

## Changed

| Surface | Old | New | Who is affected |
|---------|-----|-----|-----------------|
| Cognition store namespace | `ioc.ce.security-detections.<kind>` | `ioc.ce.radar.<kind>` | Readers of the store, `make stack-store-query`, anyone subscribed to a namespace. Kinds: `input`, `state`, `output`, `history`. Key unchanged. |
| Service DNS name and callback URL | `http://ioc-ce-security-detections:9100/callback` | `http://ioc-radar:9100/callback` | The event exporter rules in `deploy/event-exporter-rules.yaml`; the platform reaching the CE |
| Default CE name sent at registration | `ioc-ce-security-detections` | `ioc-radar` | The platform's CE list |
| Compose service, image and container | `ioc-ce-security-detections` | `ioc-radar` | `docker compose` and `docker` commands, log filters |
| Console script | `ioc-ce-security-detections` | `ioc-radar` | `uv run ioc-radar`, the image `CMD` |
| CI workflow file and check name | `ioc-ce-security-detections` | `ci` (file `ci.yml`) | Required status checks in repository settings |
| gRPC `details.schema` | `ioc-ce-security-detections.v1` | `ioc-radar.v1` | Any consumer that matches the schema string. No compatibility with the old value is kept. |
| Project folder | `ioc-ce-security-detections/` | `ioc-radar/` | Paths in scripts, docs and local shells |

## Unchanged

| Surface | Value |
|---------|-------|
| Settings prefix | `IOCCE_` (every setting keeps its name) |
| gRPC service | `ioc.ce.v1.CognitionEngine`, port `IOCCE_GRPC_PORT` (default 50051) |
| CE type | `DETECTIVE` |
| HTTP endpoints | `GET /health`, `GET /metrics`, `POST /callback`, `POST /notification` |
| Metric names and labels | unchanged |
| Ports | unchanged (callback and health on `IOCCE_PORT`, default 9100) |
| Store key | the session id |

## Stack script surface

| Command | Change |
|---------|--------|
| `make stack-up`, `stack-down`, `stack-clean`, `stack-setup`, `test-stack`, `stack-experiment`, `stack-mas-onboard` | none in name or arguments |
| `make ce-build` and `stack.sh build-ce` | same names; they build the `ioc-radar` service |
| `make stack-store-query` | same arguments; queries `ioc.ce.radar.<kind>` |
| `REQUIRED_SERVICES` in `stack.sh` | lists `ioc-radar` in place of the old service |
