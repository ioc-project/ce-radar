# Health and metrics

RADAR exposes two read-only endpoints for operators: `GET /health` and `GET /metrics`. Both answer from stored state. Neither starts a request to SCOPE.

## Health

`GET /health` always answers `200` while the service runs. The body has this shape:

```json
{
  "status": "alive",
  "scope": {
    "status": "reachable",
    "last_check_at": "2026-01-01T00:00:00Z",
    "reason": null
  }
}
```

`status` is the service's own liveness and is always `alive`. The `scope` object reports the outcome of the latest request RADAR made to SCOPE:

| Field | Meaning |
|-------|---------|
| `scope.status` | `reachable` if the latest SCOPE request succeeded, `unreachable` if it failed, `unknown` if none has been made yet |
| `scope.last_check_at` | time of the latest SCOPE request, or `null` before the first |
| `scope.reason` | why the latest request failed (a status code or an exception class name), or `null` |

An `unreachable` SCOPE does not make `/health` fail: the service is still alive and keeps accepting callback events. A client error about one session does not mark SCOPE unreachable.

The container health check in `ioc-radar/docker-compose.yml` calls `/health` every 15 seconds with a 5 second timeout and three retries.

## Metrics

`GET /metrics` returns the Prometheus text format. Counters carry the usual `_total` suffix. Metric names are:

| Area | Metrics |
|------|---------|
| SCOPE requests | `scope_checks_total` (label `outcome`), `scope_check_duration_seconds`, `scope_up`, `scope_last_success_timestamp_seconds` |
| Callback | `callback_events_total` (label `type`), `callback_rejected_total` (label `reason`) |
| Collection | `collection_rounds_total` (label `outcome`), `collected_events_total`, `collection_events_skipped_total`, `store_dropped_total` (label `kind`) |
| Sessions | `sessions_running`, `sessions_ended` |
| Cognition store | `cognition_store_writes_total` (labels `key`, `outcome`) |
| Detector | `detector_runs_total` (label `outcome`), `detector_verdicts_total` (label `verdict`), `detector_state_discards_total` (label `reason`), `detection_failures_total` (label `stage`) |
| State cache | `state_cache_bytes`, `state_cache_entries`, `state_cache_evictions_total` |
| CFN | `evaluate_decisions_total` (label `outcome`), `evaluation_reasons_total` (label `reason`, a fixed list), `evaluations_waiting`, `evaluation_wait_seconds`, `span_lookups_total` (label `result`: `hit`, `miss_ok`, `miss_failed`), `notifications_total` |

`scope_up` and `scope_last_success_timestamp_seconds` have no sample until a SCOPE request has been made, so a missing value is not read as zero. Counters with fixed label values show zero before the first event.

Message, question and explanation text is never put in metrics, logs or `/health`.

## Targets

- `/health`, `/metrics` and `POST /callback` respond in under one second.
- The callback endpoint takes 100 events per second sustained while health and metrics stay responsive. The test `ioc-radar/tests/integration/test_callback_burst.py` checks this.

## Container smoke check

`ioc-radar/scripts/smoke-container.sh` builds the image with `ioc-radar/docker-compose.yml` and checks the container scenarios against a real container. It needs Docker and uses its own Compose project (`iocce-smoke`) and ports (`SMOKE_PORT`, default 18080, and `SMOKE_GRPC_PORT`, default 18051), so it does not touch a running deployment. Among other things it checks that:

- the container is healthy within 60 seconds and `/health`, `/metrics` and `/callback` work over plain HTTP;
- `/notification` answers 200, 415 and 405 as specified, and the gRPC `GetInfo` and `Evaluate` calls answer;
- the service runs as a non-root user and the image holds no `.env` file, test code, development tools or credential patterns;
- the container restarts after the service exits, and a health check against a port with no service fails;
- an invalid `IOCCE_SCOPE_API_BASE_URL` stops the service with exit code 2, names the setting and does not print its value.

Run it from the repository root:

```bash
ioc-radar/scripts/smoke-container.sh
```

For the endpoint contracts see [HTTP endpoints](../integration/http.md).
