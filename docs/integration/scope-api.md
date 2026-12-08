# SCOPE API use

RADAR calls the SCOPE API over HTTP. `IOCCE_SCOPE_API_BASE_URL` is required and must be an `http` or `https` URL with a host, without credentials, a query string or a fragment.

The SCOPE API client package is `ioc-scope-client` (pinned to 0.2.0 in `ioc-radar/pyproject.toml`), installed from the public package index. RADAR uses its models for every request and response body and its client object to hold the HTTP client; the calls are made in `ioc-radar/src/ioc_radar/scope_api.py`, which checks the status before it reads a body. No credentials are set in the configuration or the container image, and no registry credentials are needed to build it.

## Calls RADAR makes

| Call | Used for |
|------|----------|
| `GET api/v1/realtime/sessions/{session_id}/events` with `limit` and `start_event_id` | Collecting a session's events (see [Sessions](../detection/sessions.md)). |
| `GET api/v1/cognition-store/store` with `ce_id`, `namespace`, `key` and `metadata.session_id` | Reading back a state, output or history item (see [Cognition store](../detection/store.md)). |
| `POST api/v1/cognition-store/store` | Writing an item. |

These calls are made by the check loop and the detection run only. The HTTP endpoints never cause one.

## Deadlines, redirects and TLS

Each request has a total deadline of `IOCCE_CHECK_TIMEOUT_SECONDS` (default `10`). Redirects are not followed. TLS is verified unless `IOCCE_SCOPE_VERIFY_TLS` is `false`.

For a read, only a 200 whose body parses is a success. A write is a success on a 200 and its response body is not read.

## Failure reasons

A failure reason is a status code (`HTTP 503`), a timeout (`timeout after 10s`) or a class name (`connection error: ConnectError`). It never holds a URL, a response body or a credential, because those can echo content or secrets.

A 4xx about one session does not mark SCOPE unreachable, because SCOPE answered. Timeouts and connection errors do, and `/health` then reports `unreachable`.

## What is never logged or echoed

- Event `input` and `output` are never logged or echoed. Logs hold identifiers, event types and times only.
- Evaluation content (intent, task, delegation and response text) and notification content are never logged or echoed.
- Message, question and explanation text from the detector is never logged and never put in metrics.
- Model credentials (`OPENAI_API_KEY`, `OPENAI_BASE_URL`) are read from the environment, never logged or stored.
- Store payloads are never logged.
