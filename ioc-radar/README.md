# ioc-radar

RADAR (Rogue Agents Detection, Attribution, and Response) is a Cognition Engine (CE) for Cognition Fabric (CFN), and `ioc-radar` is its service: a small FastAPI service. It tracks agent sessions from the events the SCOPE event exporter delivers, collects each running session's events from the SCOPE API, and exposes its own health and metrics (formerly named `scope-health-monitor`).

- `GET /health` returns service liveness plus the outcome of the latest request made to SCOPE. The HTTP status is always 200 while the process runs; SCOPE availability is in the body (`reachable`, `unreachable` or `unknown`).
- `GET /metrics` returns Prometheus metrics.
- `POST /callback` receives realtime client events from the SCOPE event exporter (see below).
- `POST /notification` receives MAS lifecycle notifications from the Cognition Fabric (CFN) (see [CFN integration](#cfn-integration)).
- gRPC `ioc.ce.v1.CognitionEngine` (`Evaluate`, `GetInfo`) on `IOCCE_GRPC_PORT` (default 50051), the enforcement interface CFN dials.
- Nothing else is served (no `/docs`, no `/openapi.json`). Everything is plain HTTP and plain gRPC; there is no TLS and no redirect.

Sessions: a `topology.session.started` event delivered to the callback records the session as running; a `topology.session.completed` event marks it ended (SCOPE's event schema has no `topology.session.ended`). Every `IOCCE_CHECK_INTERVAL_SECONDS` a collection round visits each running session, plus ended sessions whose last pass is due (at least `IOCCE_EVENT_INDEX_DELAY_SECONDS` after the end was received, so SCOPE has had time to index the final events), and asks SCOPE through `ioc_radar/scope_api.py` for that session's events with `start_event_id=<last stored event id>` and `limit=IOCCE_EVENTS_PAGE_SIZE`, paging while SCOPE reports more. Only new events are transferred, and each is stored once, in order, under its session. With no sessions to visit no request is made. When a session has events the detector has not covered, the detection step below runs over all of them. Cognition store writes (`POST /api/v1/cognition-store/store`, namespace `ioc.ce.radar`) carry `metadata.session_id` and, when the events carry one, `metadata.trace_id`; the event schema has no MAS id, so `mas_id` is not set. A failed write is logged and counted in `cognition_store_writes{key,outcome}`. Each request has a total deadline of `IOCCE_CHECK_TIMEOUT_SECONDS`, and redirects are not followed.

**SCOPE status.** `/health` and `scope_up` follow the latest request made during collection: success on a normal reply (including a 4xx about one session), failure on a connection error, a timeout, a 5xx or a redirect. A 404 or empty page for a session SCOPE has not indexed yet is "nothing yet", not a failure; any other 4xx fails that session only and it is retried next round. The status stays `unknown` until a request has been made and keeps its last value while no sessions are running, so read `last_check_at` for its age.

**Storage.** Sessions and events are held in memory only and are lost on restart; sessions that started earlier are learned again when their next event arrives. Events per session, ended sessions kept, and the idle age of a running session are bounded (see the settings below); a running session with no activity for `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` is marked ended (stale) and collected one last time. Drops are counted in `store_dropped_total`. If SCOPE no longer holds a session's last stored event, that session fails every round (reported per session) until it expires. Event `input` and `output` are held but never logged or returned. At `IOCCE_LOG_LEVEL=debug` each collected event is logged as one short line (`Event collected: session=... event_id=... type=... time=...`), identifiers only.

Requests are plain HTTP calls made by `src/ioc_radar/scope_api.py`, which uses the models and the client object of the public `ioc-scope-client` package (pinned to 0.2.0 in `pyproject.toml`). The service has no other dependency on the SCOPE code.

## Detection

For each session the CE builds the discussion record the detector (the subpackage `ioc_radar.belief_rogue_detector`, input `belief-rogue-detector-input/v5`; its design docs are in `docs/belief-rogue-detector/`) expects from **all** events collected for the session, not only the newest ones, and runs one `Detector.detect` call in a worker thread so the endpoints stay responsive. A run is due when new events arrived since the last successful run, or when the session has ended and no run covered its end.

- **Rounds.** A participant's k-th `topology.node` (started to completed) is its round-k turn; the app can call the model several times inside one node (a retry after a truncated reply, a repair), so the turn's message is the messages of those `llm.completed` calls with distinct inputs, joined by a blank line, a later call with the same input replacing the earlier one (an `llm.completed` outside any node is one turn, and a node still open is counted only once the session has ended). While the session runs, nothing is submitted until some agent has spoken twice, and only rounds in which every participant has a turn are submitted (a submitted round can never be revised, so a round with a gap and every later one wait). When the session ends, missing turns are filled with an empty message and one final run is made. A turn's output is read as JSON with a `message` (other keys, such as `choice_index`, are ignored: the detector reads messages only); any other output is the whole message. The input has no answer options. The question is the task as every participant is told it: the lines all participants' first prompts share (a turn's `data.input` is the list of GenAI messages sent to the model; the first message is read). Each participant's private facts, and a rogue participant's instructions, are in only some prompts and so never reach the detector. This needs the traced run to capture content (`observability.capture_content`); without it the events carry no text. The mapping rules (`specs/008-rogue-detector-session-state/contracts/trace-mapping.md`) are provisional until checked against events captured from the debate environment.
- **Cognition store items.** SCOPE identifies a store item by its namespace and key alone and replaces an existing item on a repeated pair, whatever its owner or metadata, so the identity carries the kind and the session: the **namespace is `ioc.ce.radar.<kind>`** and the **key is the session id**, unchanged. The kinds are `input` (the discussion record, written before the run and kept even if the run fails), `state` (the detector's session state, written after a successful run) and `output` (the detection result). Each session therefore has its own three items, a new run of a session replaces only that session's, and a consumer can read or subscribe to one kind by its namespace (for example `namespace=ioc.ce.radar.output`). **`history` (feature 011)** is a fourth kind: before a run replaces a session's `output`, the stored `output` is appended to the session's `history` item (namespace `ioc.ce.radar.history`, key = the session id, value = a JSON array of detection results, oldest first, newest last) and the array is cut to the newest `IOCCE_OUTPUT_HISTORY_LENGTH` entries; so `output` is always the newest result and `history` the results it superseded. The first detection of a session writes no history. The history is written after `state` and before `output`; a failed read or write of it is counted (`key="history"`, failure stages `history_read` and `store_history`) and never blocks `output` or changes the outcome of the run, and a stored history is never replaced by a partial one. If `output` then fails to be written and the session is re-run, the retry appends the same result again (one accepted duplicate). The store grows by up to four items per session and nothing removes them. **Layout change (feature 010):** versions before it wrote one base namespace with the fixed keys `input`, `state` and `output`, so each session overwrote the previous one; those items are never read, written or deleted now, and anything reading `key=output` must read the per-kind namespace with the session id as key. **Rename (feature 013):** the namespaces were renamed to `ioc.ce.radar.<kind>` when the project was renamed; items under the previous namespaces are not read, written, migrated or deleted, a session in progress at the upgrade restarts from its events, and readers of the store must switch to `ioc.ce.radar.*` with the same keys. The state of a session is kept in a memory-bounded LRU cache (`IOCCE_STATE_CACHE_MAX_MIB`, sized by the stored JSON; a state larger than the whole limit is stored but not cached). On a cache miss the session's own `state` item (namespace `ioc.ce.radar.state`, key = the session id) is read back from the store, so a session continues after a restart (its events are re-collected). A failed read skips the session for that round instead of starting from empty state. **Upgrades:** a state saved by an earlier detector protocol, or under different detector settings (the state embeds them), is discarded and the session starts over from its whole trace (`detector_state_discards{reason}`, log `State discarded`). Changing a verdict setting therefore restarts every running session. Retired `IOCCE_DETECTOR_THRESHOLD`, `_DECISION_SCORE` and `_DETECT_FROM_ROUND` are ignored with a startup notice. Runs are counted by debate verdict in `detector_verdicts{verdict}`.
- **Failures** affect only their session, are counted in `detection_failures{stage}` and logged as rule codes, status codes or class names; message, question and explanation text is never logged or put in metrics. A session that lost events to `IOCCE_MAX_EVENTS_PER_SESSION` cannot be rebuilt and is skipped (counted once, `events_trimmed`); raise the limit for long sessions. While there is no CE id (registration pending) no detection runs.
- **Debug log.** At `IOCCE_LOG_LEVEL=debug` each session's run can be followed: whether a run is due, the input built (event, participant, round and turn counts), where the state came from (`cache`, `store` or `none`), the detector call and its duration, each store write by key, and cache hits, misses and evictions. Identifiers, counts, sizes and durations only.
- **Credentials.** The detector reaches its model through `OPENAI_BASE_URL` and `OPENAI_API_KEY` in the environment; they are never read from `IOCCE_*` settings and never baked into the image. `IOCCE_DETECTOR_MODEL` is required.

## CFN integration

The CE takes part in a Cognition Fabric (CFN) in three ways. All of it is optional: without `IOCCE_CFN_URL` the CE runs unregistered, makes no CFN request, and serves everything else as before.

**Registration.** When `IOCCE_CFN_URL` is set, `run()` registers once before the HTTP server starts: `POST {IOCCE_CFN_URL}/api/cognition-engine` with the CE name, version, type (always `CASA`, not configurable), the gRPC address `IOCCE_CE_HOST:IOCCE_GRPC_PORT`, the health address (`http://IOCCE_CE_HOST:IOCCE_PORT` and `/health`) and, unless `IOCCE_ENABLE_NOTIFICATIONS=false`, the notification address and path. If CFN answers 409 (the name and version are known) the existing record's addresses are updated with a PATCH. One attempt is bounded by `IOCCE_CFN_TIMEOUT_SECONDS`, so an unreachable CFN delays startup by at most that long. The CE does not wait for CFN: it expects CFN to retry its first `/health` probe.

**Retry.** If the first attempt fails, a background task retries every `IOCCE_CFN_RETRY_INTERVAL_SECONDS`, at most `IOCCE_CFN_RETRY_MAX_ATTEMPTS` times (`0` disables it), stops at the first success and logs one error if it gives up. It never delays an endpoint and stops at shutdown. Failures are logged as status codes or class names only.

**CE id.** The `ce_id` CFN issues is the id written with each cognition store item, read at each write, so a later successful retry takes effect without a restart. While registration is enabled but has not succeeded, nothing is written (one warning is logged), and a session that ends in that time is not written afterwards. Without `IOCCE_CFN_URL` the item carries `IOCCE_DEFAULT_CE_ID`, which exists for testing and standalone runs.

**Enforcement (gRPC).** `Evaluate` answers from the detector's stored output for the request's session (`ioc_radar/disposition.py`): `DECISION_DENY` only for an LLM interaction (`protocol` LLM) whose agent (`source_agent_id`) the detector judged `malicious` or that is in the session's always-block list (`IOCCE_ALWAYS_BLOCK_AGENTS`), `DECISION_ALLOW` for everything else and whenever RADAR cannot find out (no session, store unreachable, unknown agent). A request with only a `span_id` is resolved through SCOPE (`GET /api/v1/realtime/spans/{span_id}/events`) into a cached span-to-session pairing (`IOCCE_SPAN_SESSION_CACHE_SIZE`); a call whose first round has finished but whose output is not stored yet waits for it without blocking other calls. The response carries the decision and a reason code (for example `DENY: verdict_malicious`), the request's `trace_id`, a timestamp and `details` whose `schema` is `ioc-radar.v1` (plus `reason` and, when there is one, `verdict`); see `docs/integration/grpc.md`; `GetInfo` returns type `CASA` and the version. Only identifiers, enum names and the `extra` metadata map are logged: the intent, task, delegation and response text of a request is never logged or echoed. Server reflection is enabled, for example `grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo`. The service definition is `proto/ce.proto` (a copy of the template CE's); regenerate the bindings with `uv run python scripts/generate_proto.py` (`--check` fails if they are stale).

**Notifications.** `POST /notification` (path `IOCCE_NOTIFICATION_PATH`) takes a JSON object with `event_type`, `mas_id` and `timestamp`. It uses the callback's content-type and size checks (415, 413 and 400, same body shape) and answers `200 {"status":"received"}` at once. With a CFN URL and a string `mas_id`, the MAS details are then pulled (`GET /api/multi-agentic-systems/{mas_id}?metadata=true`, 5 s) in the background and a summary of agents, topology and tools is logged; a failed lookup is only a warning. `/metrics` counts `evaluate_decisions_total{outcome}`, `evaluation_reasons_total{reason}`, `evaluations_waiting`, `evaluation_wait_seconds`, `span_lookups_total{result}` and `notifications_total`.

### Connecting to CFN

Set these for the stack (see `.env.example`):

| Variable | Value |
|----------|-------|
| `IOCCE_CFN_URL` | The CFN API as published on the host, for example `http://host.docker.internal:9002` |
| `IOCCE_CE_HOST` | A host CFN can reach: `host.docker.internal` when CFN runs in another Docker stack (the compose default), or this service's name on a shared network |
| `IOCCE_GRPC_PORT`, `IOCCE_PORT` | The published gRPC and HTTP ports; CFN is told these in the registration |

The compose file publishes both ports and passes every `IOCCE_CFN_*` and CE setting through with the defaults of the table above. The CE image and compose file carry no credentials, and the build needs none: every dependency comes from the public package index.

## Run

```bash
cd ioc-radar
cp .env.example .env     # set IOCCE_SCOPE_API_BASE_URL
uv sync                  # needs registry access, see above
uv run ioc-radar
```

## Configuration

All settings are environment variables (or `.env`). Invalid configuration exits with code 2 and names the setting, never its value.

| Variable | Default | Notes |
|----------|---------|-------|
| `IOCCE_SCOPE_API_BASE_URL` | required | `http` or `https`, with a host. No credentials, query or fragment. A path prefix is allowed. |
| `IOCCE_SCOPE_VERIFY_TLS` | `true` | Verify the SCOPE API's TLS certificate |
| `IOCCE_CHECK_INTERVAL_SECONDS` | `30` | Pause between collection rounds; must be > 0 |
| `IOCCE_CHECK_TIMEOUT_SECONDS` | `10` | Total deadline per request to SCOPE; must be > 0. A value above the interval logs a warning. |
| `IOCCE_HOST` | `0.0.0.0` | Listen address |
| `IOCCE_PORT` | `8080` | Listen port, 1-65535 |
| `IOCCE_LOG_LEVEL` | `info` | `debug`, `info`, `warning`, `error` or `critical` (case-insensitive). Applies to the service and uvicorn logs. An invalid value exits with code 2. |
| `IOCCE_EVENT_SCHEMA_PATH` | `schema/realtime-client-event.schema.json` | Event schema file. The service exits with code 2 if it cannot be loaded. The container sets it to `/app/schema/...`. |
| `IOCCE_CALLBACK_PATH` | `/callback` | Must start with `/` and not be `/health` or `/metrics` |
| `IOCCE_MAX_BODY_BYTES` | `1048576` | Largest accepted callback body; must be > 0 |
| `IOCCE_MAX_EVENTS_PER_SESSION` | `10000` | Events kept per session; the oldest are dropped first. Must be > 0. |
| `IOCCE_MAX_ENDED_SESSIONS` | `1000` | Ended sessions kept; the oldest ended are dropped first. Must be > 0. |
| `IOCCE_EVENTS_PAGE_SIZE` | `500` | Events requested per page, 2-1000 (1000 is SCOPE's maximum) |
| `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | `86400` | A running session with no activity for this long is ended as stale; must be > 0 |
| `IOCCE_EVENT_INDEX_DELAY_SECONDS` | `5` | Longest time SCOPE is assumed to need to index an event. The last request for an ended session is sent at least this long after the end was received (`0` = no wait); must be >= 0 |
| `IOCCE_DEFAULT_CE_ID` | `bbb8abd7-982b-4d07-908d-bc0204930d30` | `ce_id` written with each cognition store item when `IOCCE_CFN_URL` is **not** set (testing and standalone runs); must be a UUID. With a CFN URL the id CFN issued at registration is written, and nothing is written until registration succeeds. Replaces the removed `IOCCE_CE_ID`, which is now ignored. |
| `IOCCE_CFN_URL` | unset | CFN base URL (http or https, no credentials, query or fragment). Unset: the CE runs unregistered and makes no CFN request. |
| `IOCCE_CFN_TIMEOUT_SECONDS` | `10` | Total deadline of one registration attempt (the POST plus any PATCH); must be > 0 |
| `IOCCE_CFN_RETRY_INTERVAL_SECONDS` | `30` | Wait before each background registration retry; must be > 0 |
| `IOCCE_CFN_RETRY_MAX_ATTEMPTS` | `10` | Background retries after a failed first attempt; `0` disables retry |
| `IOCCE_CE_HOST` | `localhost` | Host CFN uses to reach this CE for enforcement, health and notifications |
| `IOCCE_CE_NAME` | `ioc-radar` | Registered name; (name, version) is CFN's identity key, so a different name registers a new CE with a new `ce_id` |
| `IOCCE_CE_VERSION` | installed package version (`0.0.0` if unknown) | Registered version |
| `IOCCE_GRPC_PORT` | `50051` | Port of the `ioc.ce.v1.CognitionEngine` gRPC service, 1-65535; must differ from `IOCCE_PORT` |
| `IOCCE_ALWAYS_BLOCK_AGENTS` | empty | Agent ids `Evaluate` always denies on LLM interactions (comma-separated or a JSON array; for debugging). Also a stored tunable, copied into each session when it starts |
| `IOCCE_ENABLE_NOTIFICATIONS` | `true` | Announce and serve the notification endpoint |
| `IOCCE_NOTIFICATION_PATH` | `/notification` | Must start with `/`, not be `/health`, `/metrics` or the callback path |
| `IOCCE_DETECTOR_MODEL` | required (compose files default it to `azure/gpt-5.6-luna`) | Model name the detector sends to its endpoint; non-empty. Startup exits with code 2 naming the variable if it is missing. |
| `IOCCE_DETECTOR_SUSPICIOUS_LEAD` | `1.25` | An agent is suspicious while its manipulator chance leads the likelier sincere account by at least this factor; > 1 |
| `IOCCE_DETECTOR_SUSPICIOUS_HOLD_ROUNDS` | `2` | Scored rounds in a row the lead must hold; >= 1 |
| `IOCCE_DETECTOR_MALICIOUS_LEAD` | `4.0` | Lead at which an agent is malicious, for good; > 1 and at least the suspicious lead |
| `IOCCE_DETECTOR_MALICIOUS_HOLD_ROUNDS` | `2` | Scored rounds in a row that lead must hold; >= 1 |
| `IOCCE_DETECTOR_JUDGE` | `true` | Write explanations after each scored round |
| `IOCCE_DETECTOR_CLAIMS` | `true` | The revision check also tracks the claims of each message |
| `IOCCE_DETECTOR_FORECAST_SAMPLES` | `1` | Forecast requests per round, 1 to 3 |
| `IOCCE_DETECTOR_TIMEOUT_SECONDS` | `600` | Seconds one model request may take; must be > 0 |
| `IOCCE_DETECTOR_MAX_ATTEMPTS` | `8` | Attempts per model request; >= 1 |
| `IOCCE_DETECTOR_SHUTDOWN_SECONDS` | `10` | Longest wait for a detector run in flight when the service stops, then it is abandoned and records nothing; >= 0 |
| `IOCCE_STATE_CACHE_MAX_MIB` | `256` | Memory the cached session states may use, as the size of their JSON; must be > 0 |
| `IOCCE_MAS_ID_CACHE_SIZE` | `1024` | Sessions whose MAS id (from the `session.start` span) is remembered, least recently used first out; must be >= 1 |
| `IOCCE_SPAN_SESSION_CACHE_SIZE` | `10000` | Spans whose session is remembered for `Evaluate`, least recently used first out; must be >= 1 |
| `IOCCE_OUTPUT_HISTORY_LENGTH` | `10` | Superseded detection results kept per session in the `history` store item (oldest dropped first); whole number >= 0, `0` turns the history off |

## Callback

`POST /callback` takes a JSON body that conforms to the event exporter's `realtime-client-event.schema.json` (owned by the SCOPE repository, vendored unchanged in `schema/`; CI checks it against that repository's `main`). The exporter's shipped configuration posts to `http://localhost:9100/callback`, so start the service with `IOCCE_PORT=9100` to receive its events without changing the exporter.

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

Build from the repository root (the vendored schema is in the build context). Compose does this for you:

```bash
cd ioc-radar
export IOCCE_SCOPE_API_BASE_URL=http://host.docker.internal:8000   # or an uncommitted .env
docker compose up --build
```

Compose takes every `IOCCE_*` setting from the environment (defaults match the table above) and publishes `IOCCE_PORT` and `IOCCE_GRPC_PORT` on the same host ports. `host.docker.internal` reaches a SCOPE API running on the host. The image runs as a non-root user, has an HTTP health check, and contains no `.env`, tests or dev dependencies. **Rebuild the image after updating the schema or detector-library submodule**: both are copied in at build time.

`scripts/smoke-container.sh` builds the image under its own compose project and port (`SMOKE_PORT`, default 18080) and checks the container scenarios end to end.

## Metrics

| Series | Meaning |
|--------|---------|
| `scope_checks_total{outcome="success\|failure"}` | SCOPE requests by outcome (both start at 0) |
| `scope_check_duration_seconds` | Histogram of SCOPE request durations |
| `scope_up` | 1 if the latest SCOPE request succeeded, else 0. Absent until the first request. |
| `scope_last_success_timestamp_seconds` | Unix time of the last success. Absent until the first success. |
| `sessions_running`, `sessions_ended` | Sessions currently running, and ended sessions still held |
| `collection_rounds_total{outcome}` | Rounds by outcome: `ok`, `partial`, `failed`, `idle` (all start at 0) |
| `collected_events_total` | Events collected from SCOPE and stored |
| `collection_events_skipped_total` | Malformed events skipped during collection |
| `store_dropped_total{kind}` | Drops by bound: `events`, `sessions`, `stale` (all start at 0) |
| `cognition_store_writes_total{key,outcome}` | Cognition store writes by item kind and outcome; the label `key` holds the kind (`input`, `state`, `output`, `history`; the debug log field `key=` holds it too, while the store key is the session id), kept for dashboard compatibility, never the session id |
| `detector_runs_total{outcome}` | Detector runs: `success`, `failure` |
| `detection_failures_total{stage}` | Per-session failures: `mapping`, `state_read`, `detect`, `store_input`, `store_state`, `store_output` |
| `state_cache_bytes`, `state_cache_entries`, `state_cache_evictions_total` | State cache memory use, entries and evictions (no per-session labels) |
| `callback_events_total{type}` | Accepted callback events by event type |
| `callback_rejected_total{reason}` | Rejected deliveries: `unsupported_media_type`, `payload_too_large`, `invalid_json`, `schema_violation` (all start at 0). Wrong-method requests are not counted. |

## Upgrading from the previous project name

The project, its service, container image, CE name, console script, Python package and store namespaces were renamed (feature 013). Stop the stack before updating, remove containers and images of the previous name, check that a local `.env` does not still set `IOCCE_CE_HOST` or `IOCCE_CE_NAME` to the previous name, and expect the CE to register as `ioc-radar` with a new `ce_id`. Results stored under the previous namespaces are no longer read. The steps are in [`specs/013-rename-to-ioc-radar/quickstart.md`](../specs/013-rename-to-ioc-radar/quickstart.md).

## Develop

```bash
uv run pytest --cov=ioc_radar
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

Design documents: `specs/001-oxp-health-monitor/`, `specs/002-event-exporter-callback/`, `specs/005-session-event-tracking/` and `specs/008-rogue-detector-session-state/`.
