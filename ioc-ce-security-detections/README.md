# IoC CE Security Detections

A small FastAPI service. It tracks agent sessions from the events the OXP event exporter delivers, collects each running session's events from the OXP API, and exposes its own health and metrics (formerly named `oxp-health-monitor`).

- `GET /health` returns service liveness plus the outcome of the latest request made to OXP. The HTTP status is always 200 while the process runs; OXP availability is in the body (`reachable`, `unreachable` or `unknown`).
- `GET /metrics` returns Prometheus metrics.
- `POST /callback` receives realtime client events from the OXP event exporter (see below).
- `POST /notification` receives MAS lifecycle notifications from the Cognition Fabric (CFN) (see [CFN integration](#cfn-integration)).
- gRPC `ioc.ce.v1.CognitionEngine` (`Evaluate`, `GetInfo`) on `IOCCE_GRPC_PORT` (default 50051), the enforcement interface CFN dials.
- Nothing else is served (no `/docs`, no `/openapi.json`). Everything is plain HTTP and plain gRPC; there is no TLS and no redirect.

Sessions: a `topology.session.started` event delivered to the callback records the session as running; a `topology.session.completed` event marks it ended (OXP's event schema has no `topology.session.ended`). Every `IOCCE_CHECK_INTERVAL_SECONDS` a collection round visits each running session, plus ended sessions whose last pass is due (at least `IOCCE_EVENT_INDEX_DELAY_SECONDS` after the end was received, so OXP has had time to index the final events), and asks OXP through the `oxp-client` library for that session's events with `start_event_id=<last stored event id>` and `limit=IOCCE_EVENTS_PAGE_SIZE`, paging while OXP reports more. Only new events are transferred, and each is stored once, in order, under its session. With no sessions to visit no request is made. When an ended session has been fully collected, an example output (fixed for now) is written to the OXP cognition store (`POST /api/v1/cognition-store/store`, namespace `ioc.ce.security-detections`, key `output`) with `metadata.session_id` and, when the events carry one, `metadata.trace_id`. The event schema has no MAS id, so `mas_id` is not set. A failed write is logged and counted in `cognition_store_writes{outcome}`; it never fails collection. Each request has a total deadline of `IOCCE_CHECK_TIMEOUT_SECONDS`, and redirects are not followed.

**OXP status.** `/health` and `oxp_up` follow the latest request made during collection: success on a normal reply (including a 4xx about one session), failure on a connection error, a timeout, a 5xx or a redirect. A 404 or empty page for a session OXP has not indexed yet is "nothing yet", not a failure; any other 4xx fails that session only and it is retried next round. The status stays `unknown` until a request has been made and keeps its last value while no sessions are running, so read `last_check_at` for its age.

**Storage.** Sessions and events are held in memory only and are lost on restart; sessions that started earlier are learned again when their next event arrives. Events per session, ended sessions kept, and the idle age of a running session are bounded (see the settings below); a running session with no activity for `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` is marked ended (stale) and collected one last time. Drops are counted in `store_dropped_total`. If OXP no longer holds a session's last stored event, that session fails every round (reported per session) until it expires. Event `input` and `output` are held but never logged or returned. At `IOCCE_LOG_LEVEL=debug` each collected event is logged as one short line (`Event collected: session=... event_id=... type=... time=...`), identifiers only.

Requests use the published `oxp-client` package (pinned in `pyproject.toml`). The service has no other dependency on the OXP code.

## CFN integration

The CE takes part in a Cognition Fabric (CFN) in three ways. All of it is optional: without `IOCCE_CFN_URL` the CE runs unregistered, makes no CFN request, and serves everything else as before.

**Registration.** When `IOCCE_CFN_URL` is set, `run()` registers once before the HTTP server starts: `POST {IOCCE_CFN_URL}/api/cognition-engine` with the CE name, version, type (always `DETECTIVE`, not configurable), the gRPC address `IOCCE_CE_HOST:IOCCE_GRPC_PORT`, the health address (`http://IOCCE_CE_HOST:IOCCE_PORT` and `/health`) and, unless `IOCCE_ENABLE_NOTIFICATIONS=false`, the notification address and path. If CFN answers 409 (the name and version are known) the existing record's addresses are updated with a PATCH. One attempt is bounded by `IOCCE_CFN_TIMEOUT_SECONDS`, so an unreachable CFN delays startup by at most that long. The CE does not wait for CFN: it expects CFN to retry its first `/health` probe.

**Retry.** If the first attempt fails, a background task retries every `IOCCE_CFN_RETRY_INTERVAL_SECONDS`, at most `IOCCE_CFN_RETRY_MAX_ATTEMPTS` times (`0` disables it), stops at the first success and logs one error if it gives up. It never delays an endpoint and stops at shutdown. Failures are logged as status codes or class names only.

**CE id.** The `ce_id` CFN issues is the id written with each cognition store item, read at each write, so a later successful retry takes effect without a restart. While registration is enabled but has not succeeded, nothing is written (one warning is logged), and a session that ends in that time is not written afterwards. Without `IOCCE_CFN_URL` the item carries `IOCCE_DEFAULT_CE_ID`, which exists for testing and standalone runs.

**Enforcement (gRPC).** `Evaluate` returns the fixed decision set by `IOCCE_EVALUATE_DECISION` (`allow` by default), with a reason, the request's `trace_id` and a timestamp; `GetInfo` returns type `DETECTIVE` and the version. Only identifiers and enum names are logged: the intent, task, delegation and response text of a request is never logged or echoed. Server reflection is enabled, for example `grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo`. The service definition is `proto/ce.proto` (a copy of the template CE's); regenerate the bindings with `uv run python scripts/generate_proto.py` (`--check` fails if they are stale).

**Notifications.** `POST /notification` (path `IOCCE_NOTIFICATION_PATH`) takes a JSON object with `event_type`, `mas_id` and `timestamp`. It uses the callback's content-type and size checks (415, 413 and 400, same body shape) and answers `200 {"status":"received"}` at once. With a CFN URL and a string `mas_id`, the MAS details are then pulled (`GET /api/multi-agentic-systems/{mas_id}?metadata=true`, 5 s) in the background and a summary of agents, topology and tools is logged; a failed lookup is only a warning. `/metrics` counts `evaluate_decisions_total{outcome}` and `notifications_total`.

### Connecting to CFN

Set these for the stack (see `.env.example`):

| Variable | Value |
|----------|-------|
| `IOCCE_CFN_URL` | The CFN API as published on the host, for example `http://host.docker.internal:9002` |
| `IOCCE_CE_HOST` | A host CFN can reach: `host.docker.internal` when CFN runs in another Docker stack (the compose default), or this service's name on a shared network |
| `IOCCE_GRPC_PORT`, `IOCCE_PORT` | The published gRPC and HTTP ports; CFN is told these in the registration |

The compose file publishes both ports and passes every `IOCCE_CFN_*` and CE setting through with the defaults of the table above. The CE image and compose file carry no credentials.

## Registry access

`oxp-client` is not on the public package index. It is installed from the private registry `https://artifactory.devhub-cloud.cisco.com/` (repository `outshift-pypi`), declared as an explicit uv index so no other package resolves from it. Never commit credentials.

| Where | Credentials |
|-------|-------------|
| Local `uv sync` / `uv run` | `UV_INDEX_OUTSHIFT_PYPI_USERNAME` and `UV_INDEX_OUTSHIFT_PYPI_PASSWORD`, or a `~/.netrc` entry for the registry host |
| Image build, `docker compose build` | `ARTIFACTORY_USERNAME` and `ARTIFACTORY_PASSWORD` (shell or an uncommitted `.env`); passed as BuildKit secrets, so they are not stored in the image |
| `make stack-up`, `smoke-container.sh` | Any of: the `ARTIFACTORY_*` pair, the uv pair, or a `~/.netrc` entry for the registry host. The script maps what it finds to the `ARTIFACTORY_*` names and stops before building if none is set |

Without credentials the install fails with an authentication error from the registry.

## Run

```bash
cd ioc-ce-security-detections
cp .env.example .env     # set IOCCE_OXP_API_BASE_URL
uv sync                  # needs registry access, see above
uv run ioc-ce-security-detections
```

## Configuration

All settings are environment variables (or `.env`). Invalid configuration exits with code 2 and names the setting, never its value.

| Variable | Default | Notes |
|----------|---------|-------|
| `IOCCE_OXP_API_BASE_URL` | required | `http` or `https`, with a host. No credentials, query or fragment. A path prefix is allowed. |
| `IOCCE_OXP_VERIFY_TLS` | `true` | Verify the OXP API's TLS certificate |
| `IOCCE_CHECK_INTERVAL_SECONDS` | `30` | Pause between collection rounds; must be > 0 |
| `IOCCE_CHECK_TIMEOUT_SECONDS` | `10` | Total deadline per request to OXP; must be > 0. A value above the interval logs a warning. |
| `IOCCE_HOST` | `0.0.0.0` | Listen address |
| `IOCCE_PORT` | `8080` | Listen port, 1-65535 |
| `IOCCE_LOG_LEVEL` | `info` | `debug`, `info`, `warning`, `error` or `critical` (case-insensitive). Applies to the service and uvicorn logs. An invalid value exits with code 2. |
| `IOCCE_EVENT_SCHEMA_PATH` | `../ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json` | Event schema file. The service exits with code 2 if it cannot be loaded. The container sets it to `/app/schema/...`. |
| `IOCCE_CALLBACK_PATH` | `/callback` | Must start with `/` and not be `/health` or `/metrics` |
| `IOCCE_MAX_BODY_BYTES` | `1048576` | Largest accepted callback body; must be > 0 |
| `IOCCE_MAX_EVENTS_PER_SESSION` | `10000` | Events kept per session; the oldest are dropped first. Must be > 0. |
| `IOCCE_MAX_ENDED_SESSIONS` | `1000` | Ended sessions kept; the oldest ended are dropped first. Must be > 0. |
| `IOCCE_EVENTS_PAGE_SIZE` | `500` | Events requested per page, 2-1000 (1000 is OXP's maximum) |
| `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | `86400` | A running session with no activity for this long is ended as stale; must be > 0 |
| `IOCCE_EVENT_INDEX_DELAY_SECONDS` | `5` | Longest time OXP is assumed to need to index an event. The last request for an ended session is sent at least this long after the end was received (`0` = no wait); must be >= 0 |
| `IOCCE_DEFAULT_CE_ID` | `bbb8abd7-982b-4d07-908d-bc0204930d30` | `ce_id` written with each cognition store item when `IOCCE_CFN_URL` is **not** set (testing and standalone runs); must be a UUID. With a CFN URL the id CFN issued at registration is written, and nothing is written until registration succeeds. Replaces the removed `IOCCE_CE_ID`, which is now ignored. |
| `IOCCE_CFN_URL` | unset | CFN base URL (http or https, no credentials, query or fragment). Unset: the CE runs unregistered and makes no CFN request. |
| `IOCCE_CFN_TIMEOUT_SECONDS` | `10` | Total deadline of one registration attempt (the POST plus any PATCH); must be > 0 |
| `IOCCE_CFN_RETRY_INTERVAL_SECONDS` | `30` | Wait before each background registration retry; must be > 0 |
| `IOCCE_CFN_RETRY_MAX_ATTEMPTS` | `10` | Background retries after a failed first attempt; `0` disables retry |
| `IOCCE_CE_HOST` | `localhost` | Host CFN uses to reach this CE for enforcement, health and notifications |
| `IOCCE_CE_NAME` | `ioc-ce-security-detections` | Registered name; (name, version) is CFN's identity key |
| `IOCCE_CE_VERSION` | installed package version (`0.0.0` if unknown) | Registered version |
| `IOCCE_GRPC_PORT` | `50051` | Port of the `ioc.ce.v1.CognitionEngine` gRPC service, 1-65535; must differ from `IOCCE_PORT` |
| `IOCCE_EVALUATE_DECISION` | `allow` | Fixed decision returned by `Evaluate`: `allow` or `deny` |
| `IOCCE_ENABLE_NOTIFICATIONS` | `true` | Announce and serve the notification endpoint |
| `IOCCE_NOTIFICATION_PATH` | `/notification` | Must start with `/`, not be `/health`, `/metrics` or the callback path |

## Callback

`POST /callback` takes a JSON body that conforms to the event exporter's `realtime-client-event.schema.json` (owned by the `ioc-scaling-oxp` submodule, read as-is). The exporter's shipped configuration posts to `http://localhost:9100/callback`, so start the service with `IOCCE_PORT=9100` to receive its events without changing the exporter.

| Status | When |
|--------|------|
| 200 `{"status":"accepted"}` | The event conforms. It is logged (type, session id, source service) and counted. Session start and completion events update the session store; other events are only counted. Events are not forwarded. |
| 400 | Body is empty, not JSON, or not a JSON object |
| 405 | Any method other than POST (`Allow: POST`) |
| 413 | Body larger than `IOCCE_MAX_BODY_BYTES` |
| 415 | Content type is not JSON |
| 422 | Valid JSON that does not match the schema |

Rejections (400, 413, 415, 422) return `{"status":"rejected","reason":...,"errors":[{"path","keyword","detail"}]}`. The errors name the failing part but never contain submitted values, and event `input`/`output` content is never logged.

## Container

Build from the repository root (the schema lives in the submodule, so `git submodule update --init ioc-scaling-oxp` first). Compose does this for you:

```bash
cd ioc-ce-security-detections
export IOCCE_OXP_API_BASE_URL=http://host.docker.internal:8000   # or an uncommitted .env
export ARTIFACTORY_USERNAME=<user> ARTIFACTORY_PASSWORD=<token>   # build secrets for oxp-client
docker compose up --build
```

Compose takes every `IOCCE_*` setting from the environment (defaults match the table above) and publishes `IOCCE_PORT` and `IOCCE_GRPC_PORT` on the same host ports. `host.docker.internal` reaches an OXP API running on the host. The image runs as a non-root user, has an HTTP health check, and contains no `.env`, tests or dev dependencies. **Rebuild the image after updating the schema submodule**: the schema is copied in at build time.

`scripts/smoke-container.sh` builds the image under its own compose project and port (`SMOKE_PORT`, default 18080) and checks the container scenarios end to end.

## Metrics

| Series | Meaning |
|--------|---------|
| `oxp_checks_total{outcome="success\|failure"}` | OXP requests by outcome (both start at 0) |
| `oxp_check_duration_seconds` | Histogram of OXP request durations |
| `oxp_up` | 1 if the latest OXP request succeeded, else 0. Absent until the first request. |
| `oxp_last_success_timestamp_seconds` | Unix time of the last success. Absent until the first success. |
| `sessions_running`, `sessions_ended` | Sessions currently running, and ended sessions still held |
| `collection_rounds_total{outcome}` | Rounds by outcome: `ok`, `partial`, `failed`, `idle` (all start at 0) |
| `collected_events_total` | Events collected from OXP and stored |
| `collection_events_skipped_total` | Malformed events skipped during collection |
| `store_dropped_total{kind}` | Drops by bound: `events`, `sessions`, `stale` (all start at 0) |
| `callback_events_total{type}` | Accepted callback events by event type |
| `callback_rejected_total{reason}` | Rejected deliveries: `unsupported_media_type`, `payload_too_large`, `invalid_json`, `schema_violation` (all start at 0). Wrong-method requests are not counted. |

## Develop

```bash
uv run pytest --cov=ioc_ce_security_detections
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

Design documents: `specs/001-oxp-health-monitor/`, `specs/002-event-exporter-callback/` and `specs/005-session-event-tracking/`.
