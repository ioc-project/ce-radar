# IoC CE Security Detections

A small FastAPI service. It tracks agent sessions from the events the OXP event exporter delivers, collects each running session's events from the OXP API, and exposes its own health and metrics (formerly named `oxp-health-monitor`).

- `GET /health` returns service liveness plus the outcome of the latest request made to OXP. The HTTP status is always 200 while the process runs; OXP availability is in the body (`reachable`, `unreachable` or `unknown`).
- `GET /metrics` returns Prometheus metrics.
- `POST /callback` receives realtime client events from the OXP event exporter (see below).
- Nothing else is served (no `/docs`, no `/openapi.json`). Everything is plain HTTP; there is no TLS and no redirect.

Sessions: a `topology.session.started` event delivered to the callback records the session as running; a `topology.session.completed` event marks it ended (OXP's event schema has no `topology.session.ended`). Every `IOCCE_CHECK_INTERVAL_SECONDS` a collection round visits each running session, plus ended sessions whose last pass is due (at least `IOCCE_EVENT_INDEX_DELAY_SECONDS` after the end was received, so OXP has had time to index the final events), and asks OXP through the `oxp-client` library for that session's events with `start_event_id=<last stored event id>` and `limit=IOCCE_EVENTS_PAGE_SIZE`, paging while OXP reports more. Only new events are transferred, and each is stored once, in order, under its session. With no sessions to visit no request is made. When an ended session has been fully collected, an example output (fixed for now) is written to the OXP cognition store (`POST /api/v1/cognition-store/store`, namespace `ioc.ce.security-detections`, key `output`) with `metadata.session_id` and, when the events carry one, `metadata.trace_id`. The event schema has no MAS id, so `mas_id` is not set. A failed write is logged and counted in `cognition_store_writes{outcome}`; it never fails collection. Each request has a total deadline of `IOCCE_CHECK_TIMEOUT_SECONDS`, and redirects are not followed.

**OXP status.** `/health` and `oxp_up` follow the latest request made during collection: success on a normal reply (including a 4xx about one session), failure on a connection error, a timeout, a 5xx or a redirect. A 404 or empty page for a session OXP has not indexed yet is "nothing yet", not a failure; any other 4xx fails that session only and it is retried next round. The status stays `unknown` until a request has been made and keeps its last value while no sessions are running, so read `last_check_at` for its age.

**Storage.** Sessions and events are held in memory only and are lost on restart; sessions that started earlier are learned again when their next event arrives. Events per session, ended sessions kept, and the idle age of a running session are bounded (see the settings below); a running session with no activity for `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` is marked ended (stale) and collected one last time. Drops are counted in `store_dropped_total`. If OXP no longer holds a session's last stored event, that session fails every round (reported per session) until it expires. Event `input` and `output` are held but never logged or returned. At `IOCCE_LOG_LEVEL=debug` each collected event is logged as one short line (`Event collected: session=... event_id=... type=... time=...`), identifiers only.

Requests use the published `oxp-client` package (pinned in `pyproject.toml`). The service has no other dependency on the OXP code.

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
| `IOCCE_CE_ID` | fixed UUID | `ce_id` written with each cognition store item; must be a UUID |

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

Compose takes every `IOCCE_*` setting from the environment (defaults match the table above) and publishes `IOCCE_PORT` on the same host port. `host.docker.internal` reaches an OXP API running on the host. The image runs as a non-root user, has an HTTP health check, and contains no `.env`, tests or dev dependencies. **Rebuild the image after updating the schema submodule**: the schema is copied in at build time.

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
