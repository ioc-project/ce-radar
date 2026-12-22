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
| `IOCCE_SPAN_SESSION_CACHE_SIZE` | Spans whose session is remembered for the gRPC `Evaluate` call, least recently used first out; a span in it is not looked up in SCOPE again | `10000` | At least 1 |
| `IOCCE_OUTPUT_HISTORY_LENGTH` | Superseded outputs kept per session in the `history` item, newest last | `10` | 0 turns the history off; the oldest are dropped first |

## Evaluate

| Setting | Meaning | Default | Notes |
|---------|---------|---------|-------|
| `IOCCE_ALWAYS_BLOCK_AGENTS` | Agents the gRPC `Evaluate` call always denies on LLM interactions, whatever the detector says; for debugging and containment | empty | Comma-separated agent ids (as the fabric sends them in `source_agent_id`, for example `agent-1,agent-2`) or a JSON array; whitespace is trimmed, empty entries and duplicates are dropped; at most 1000 ids of at most 256 characters each. Also kept in the cognition store (below); a session copies it when it starts |


Ten of the settings above can also be kept in the cognition store, in the namespace `ioc.ce.radar.config` (the `IOCCE_` settings do not change it). A value kept there outranks the environment: the order is stored value, then environment variable (or `.env`), then built-in default.

- At start, once the CE id is known, RADAR reads the item with the key `default`. If there is none, it writes one from its startup settings. If there is one, each usable value takes effect and a missing tunable is filled in; an item with an unusable value (or not an object) is left as it is and the startup value is used for that tunable. The log names the tunable, never the value.
- Stored values are read at start only. Edit `default` in the store, then restart the service. If the store cannot be reached at start, RADAR runs with its startup settings and retries in the background: it publishes a missing `default`, and a `default` that already exists applies at the next start.
- The first time a detection run resolves a MAS id, RADAR creates an item with that MAS id as the key, copied from the stored `default`. An existing item is never changed by the service. A new session of that application is then collected with five of the item's values (see below): four limits and the list of agents to always block. The key `default` is reserved and is never used for an application.
- Both kinds of item also hold the blocking rule `enforcement` that the detection UI edits (see [Blocking rule](#blocking-rule-enforcement)).
- Nothing else is stored: no credential, URL, model name or event content.

### Server entry (`default`)

| Stored tunable | Setting | Notes |
|----------------|---------|-------|
| `check_interval_seconds` | `IOCCE_CHECK_INTERVAL_SECONDS` | Same limits as the setting |
| `check_timeout_seconds` | `IOCCE_CHECK_TIMEOUT_SECONDS` | Same limits as the setting |
| `max_events_per_session` | `IOCCE_MAX_EVENTS_PER_SESSION` | Same limits as the setting |
| `max_ended_sessions` | `IOCCE_MAX_ENDED_SESSIONS` | Same limits as the setting |
| `events_page_size` | `IOCCE_EVENTS_PAGE_SIZE` | Same limits as the setting |
| `event_index_delay_seconds` | `IOCCE_EVENT_INDEX_DELAY_SECONDS` | Same limits as the setting |
| `running_session_max_age_seconds` | `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | Same limits as the setting |
| `always_block_agents` | `IOCCE_ALWAYS_BLOCK_AGENTS` | A JSON array of strings with the same limits as the setting (a comma-separated string is not usable here) |
| `mas_id_cache_size` | `IOCCE_MAS_ID_CACHE_SIZE` | Same limits as the setting |
| `state_cache_max_mib` | `IOCCE_STATE_CACHE_MAX_MIB` | Same limits as the setting |

A stored numeric value must be a JSON number of the right kind; a string or a boolean is not usable.

### Application entries (key = MAS id)

| Stored tunable | Setting | Notes |
|----------------|---------|-------|
| `check_interval_seconds` | `IOCCE_CHECK_INTERVAL_SECONDS` | Copied from `default`; the server as a whole uses the `default` value, so this one is not read per application |
| `check_timeout_seconds` | `IOCCE_CHECK_TIMEOUT_SECONDS` | Copied from `default`; the server as a whole uses the `default` value, so this one is not read per application |
| `max_events_per_session` | `IOCCE_MAX_EVENTS_PER_SESSION` | Copied from `default`; used by each new session of the application |
| `max_ended_sessions` | `IOCCE_MAX_ENDED_SESSIONS` | Copied from `default`; the server as a whole uses the `default` value, so this one is not read per application |
| `events_page_size` | `IOCCE_EVENTS_PAGE_SIZE` | Copied from `default`; used by each new session of the application |
| `event_index_delay_seconds` | `IOCCE_EVENT_INDEX_DELAY_SECONDS` | Copied from `default`; used by each new session of the application |
| `running_session_max_age_seconds` | `IOCCE_RUNNING_SESSION_MAX_AGE_SECONDS` | Copied from `default`; used by each new session of the application |
| `always_block_agents` | `IOCCE_ALWAYS_BLOCK_AGENTS` | Copied from `default`; copied into each new session of the application and used by `Evaluate` for it |

#### How a new session uses its application's entry

- The same read also fixes the session's blocking rule: `enforcement.block_verdicts` of the entry (the detection UI writes it) or, when the entry has none, of `default`; `["malicious"]` when neither has one. RADAR applies it when it stores a result, so an edit affects only sessions that start afterwards (see [Evaluate](../integration/grpc.md#evaluate)).
- When a session is first collected, RADAR learns its MAS id from the session's start span, reads the entry for that id and fixes the settings marked "used by each new session" for that session. Edits to an entry apply to sessions first collected afterwards; a running session keeps the values it started with. The first page of a session is requested with the server-wide page size, because the id is only known once its first events are in.
- For each of the five settings the entry's value is used when it is usable, otherwise the server-wide value. A field the entry lacks takes the server-wide value; an unusable one does too, and the entry's other fields still apply. The entry is only read: RADAR never rewrites it.
- A session whose application is unknown, whose id is `default`, whose application has no entry yet (its first session), or when the store cannot be read, uses the server-wide values and is collected and detected as usual. A failed lookup of the application is retried in the next collection round.
- The metric `session_settings_total{source,reason}` counts sessions by where their values came from: `source` is `application`, `mixed` or `server`; `reason` is `item`, `invalid_value`, `no_application`, `no_ce_id`, `no_item`, `invalid_item` or `store_unreachable`. Every session that does not use all four values of its entry also logs one line, `Session settings: session=… application=… source=… reason=…`, with the names of unusable fields and never their values.

### Blocking rule (`enforcement`)

The detection UI's blocking rules are kept in the same items, as `"enforcement": {"block_verdicts": [...]}`: the verdicts that block an agent, any of `suspicious` and `malicious`; `[]` blocks nothing. The contract of both item kinds, tunables included, is `frontend/spec/radar-config.schema.yaml`.

- `default` holds the general rule. RADAR writes `{"block_verdicts": ["malicious"]}` when the rule is absent: with a new `default`, or when it completes one. A stored rule is never changed by RADAR; an unusable one is left as it is, the item is not rewritten, and the log names `enforcement`, never the value.
- An application entry holds the application's own rule. When RADAR creates the entry, the rule is a copy of the usable rule in `default` at that moment (else `{"block_verdicts": ["malicious"]}`), so a later change of the general rule reaches only applications created afterwards. An entry written before RADAR wrote the rule has none, and the UI shows that application under the general rule.
- After that the rules are changed from the UI's Blocking rules page, which writes an explicit rule for an application and never removes one.
- RADAR does not act on the rule yet: evaluation answers, collection and detection do not depend on it.

## Model credentials

The detector reads its model endpoint and key from two environment variables, `OPENAI_BASE_URL` and `OPENAI_API_KEY`. They are never `IOCCE_` settings and are never baked into the image.

Set them in your shell or in an uncommitted `.env`. Never commit them. The compose files pass them through from the environment, and an unset value is passed as empty.

## Retired settings

The service ignores these settings. If one is still set in the environment, the service logs a notice that names it, never its value.

| Setting | Replaced by | Default | Notes |
|---------|-------------|---------|-------|
| `IOCCE_DETECTOR_THRESHOLD` | the verdict rules | none | Ignored with a notice |
| `IOCCE_DETECTOR_DECISION_SCORE` | the verdict rules | none | Ignored with a notice |
| `IOCCE_DETECTOR_DETECT_FROM_ROUND` | the verdict rules | none | Ignored with a notice |
