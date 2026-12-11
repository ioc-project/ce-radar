# Configuration

RADAR reads its settings from environment variables with the prefix `IOCCE_`. A setting that is missing takes the default below. A value that is not valid stops the service at start, and the error names the setting but never prints its value.

In the full stack the settings live in the root `.env` file, created by `make stack-setup`. When you run the container alone, pass them in the environment or in an uncommitted `.env` next to `ioc-radar/docker-compose.yml`. The two required settings are marked `required`.

## Service

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_HOST` | Address the HTTP server binds to | `0.0.0.0` | Must not be empty |
| `IOCCE_PORT` | HTTP port for `/health`, `/metrics`, the callback and the notification endpoint | `8080` | 1 to 65535; must differ from `IOCCE_GRPC_PORT` |
| `IOCCE_GRPC_PORT` | Port of the gRPC `ioc.ce.v1.CognitionEngine` service | `50051` | 1 to 65535; must differ from `IOCCE_PORT` |
| `IOCCE_LOG_LEVEL` | Log level | `info` | `debug`, `info`, `warning`, `error` or `critical`; case does not matter |
| `IOCCE_EVENT_SCHEMA_PATH` | JSON schema the callback validates events against | `schema/realtime-client-event.schema.json` | The container image sets it to `/app/schema/realtime-client-event.schema.json` |
| `IOCCE_CALLBACK_PATH` | Path that receives events from the SCOPE event exporter | `/callback` | Must start with `/`; cannot be `/health` or `/metrics` |
| `IOCCE_MAX_BODY_BYTES` | Largest callback body accepted | `1048576` | Larger bodies get HTTP 413 |
| `IOCCE_NOTIFICATION_PATH` | Path that receives lifecycle notifications from the Cognition Fabric | `/notification` | Same rules as the callback path; must differ from it |
| `IOCCE_ENABLE_NOTIFICATIONS` | Whether notifications are accepted | `true` | Boolean |

## SCOPE and sessions

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_SCOPE_API_BASE_URL` | Base URL of the SCOPE API that session events are read from | `required` | `http` or `https` with a host; no credentials, query string or fragment; a trailing `/` is removed |
| `IOCCE_SCOPE_VERIFY_TLS` | Verify the TLS certificate of the SCOPE API | `true` | Boolean |
| `IOCCE_CHECK_INTERVAL_SECONDS` | Seconds between runs of the check loop | `30` | Greater than 0 |
| `IOCCE_CHECK_TIMEOUT_SECONDS` | Total deadline of one SCOPE request | `10` | Greater than 0 |
| `IOCCE_MAX_EVENTS_PER_SESSION` | Most events kept in memory for one session | `10000` | Greater than 0 |
| `IOCCE_MAX_ENDED_SESSIONS` | Most completed sessions kept in memory | `1000` | Greater than 0 |
| `IOCCE_EVENTS_PAGE_SIZE` | Events requested from SCOPE per page | `500` | 2 to 1000; 1000 is the largest page SCOPE accepts |
| `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | Age after which a session that never completed stops being tracked as running | `86400` | Greater than 0 |
| `IOCCE_EVENT_INDEX_DELAY_SECONDS` | Time SCOPE is assumed to need to index an event; the last request for a completed session waits this long after the completion arrived | `5` | 0 or more |

## CFN

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_CFN_URL` | Base URL of the Cognition Fabric node to register with | unset | Without it the CE runs unregistered; an empty value counts as unset; same URL rules as the SCOPE base URL |
| `IOCCE_CFN_TIMEOUT_SECONDS` | Total deadline of one registration attempt | `10` | Greater than 0 |
| `IOCCE_CFN_RETRY_INTERVAL_SECONDS` | Seconds between background registration retries | `30` | Greater than 0 |
| `IOCCE_CFN_RETRY_MAX_ATTEMPTS` | Background retries after a failed first registration | `10` | 0 turns retry off |
| `IOCCE_CE_HOST` | Host the fabric uses to reach this CE for enforcement, health and notifications | `localhost` | Must not be empty; the full stack sets `ioc-radar` |
| `IOCCE_CE_NAME` | Name the CE registers under | `ioc-radar` | Must not be empty |
| `IOCCE_CE_VERSION` | Version the CE reports | the installed package version | `0.0.0` when the package metadata is missing |
| `IOCCE_EVALUATE_DECISION` | Decision returned by the gRPC `Evaluate` call | `allow` | `allow` or `deny`; case does not matter |
| `IOCCE_DEFAULT_CE_ID` | Id used on cognition store output | `bbb8abd7-982b-4d07-908d-bc0204930d30` | Used only when `IOCCE_CFN_URL` is unset; otherwise the id the fabric issues at registration applies |

## Detector

The detector runs once per due session over all of its events. Model credentials are not settings; see [Model credentials](#model-credentials).

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_DETECTOR_MODEL` | Model the detector calls | `required` | Must not be empty |
| `IOCCE_DETECTOR_SUSPICIOUS_LEAD` | Lead of the manipulator chance at which an agent is suspicious | `1.25` | Greater than 1 |
| `IOCCE_DETECTOR_SUSPICIOUS_HOLD_ROUNDS` | Scored rounds in a row the suspicious lead must hold | `2` | 1 or more |
| `IOCCE_DETECTOR_MALICIOUS_LEAD` | Lead at which an agent is malicious, for good | `4.0` | Greater than 1 and at least the suspicious lead |
| `IOCCE_DETECTOR_MALICIOUS_HOLD_ROUNDS` | Scored rounds in a row the malicious lead must hold | `2` | 1 or more |
| `IOCCE_DETECTOR_JUDGE` | Write an explanation after each scored round | `true` | Boolean |
| `IOCCE_DETECTOR_CLAIMS` | The revision check also tracks the claims of each message | `true` | Boolean |
| `IOCCE_DETECTOR_FORECAST_SAMPLES` | Forecast samples per round | `1` | 1 to 3 |
| `IOCCE_DETECTOR_TIMEOUT_SECONDS` | Deadline of one detector run | `600` | Greater than 0 |
| `IOCCE_DETECTOR_MAX_ATTEMPTS` | Most attempts for one model call | `8` | 1 or more |
| `IOCCE_DETECTOR_SHUTDOWN_SECONDS` | Longest wait for a run in flight when the service stops | `10` | 0 or more |

A saved detector state written under an earlier protocol or another detector configuration is discarded, and the session restarts.

## Store

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_STATE_CACHE_MAX_MIB` | Memory the cached session states may use, measured as their stored JSON form | `256` | Greater than 0; a state missing from the cache is read back from the store |
| `IOCCE_MAS_ID_CACHE_SIZE` | Sessions whose MAS id (read from the session's `session.start` span) is remembered, least recently used first out; a session in it is not looked up again | `1024` | At least 1 |
| `IOCCE_OUTPUT_HISTORY_LENGTH` | Superseded outputs kept per session in the `history` item, newest last | `10` | 0 turns the history off; the oldest are dropped first |

## Model credentials

The detector reads its model endpoint and key from two environment variables, `OPENAI_BASE_URL` and `OPENAI_API_KEY`. They are never `IOCCE_` settings and are never baked into the image.

Set them in your shell or in an uncommitted `.env`. Never commit them. The compose files pass them through from the environment, and an unset value is passed as empty.

## Retired settings

The service ignores these settings, because the verdict rules above replace them. If one is still set in the environment, the service logs a notice that names it, never its value.

| Setting | Replaced by | Default | Notes |
|---------|-------------|---------|-------|
| `IOCCE_DETECTOR_THRESHOLD` | the verdict rules | none | Ignored with a notice |
| `IOCCE_DETECTOR_DECISION_SCORE` | the verdict rules | none | Ignored with a notice |
| `IOCCE_DETECTOR_DETECT_FROM_ROUND` | the verdict rules | none | Ignored with a notice |
