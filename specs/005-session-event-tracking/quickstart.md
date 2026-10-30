# Quickstart: Session Tracking and Incremental Event Collection

Run from `ioc-ce-security-detections/`.

## Test

```bash
uv run pytest                      # unit, contract, integration (OXP simulated with httpx.MockTransport)
uv run pytest tests/unit/test_sessions.py tests/unit/test_collector.py
```

## Manual check against a running service

```bash
export IOCCE_OXP_API_BASE_URL=http://localhost:8000   # your OXP API
uv run python -m ioc_ce_security_detections.main
```

1. Start a session by posting a valid `topology.session.started` fixture:

   ```bash
   curl -s -X POST localhost:8080/callback -H 'content-type: application/json' \
     --data @tests/fixtures/events/valid/topology.session.started.json
   curl -s localhost:8080/metrics | grep -E '^sessions_(running|ended)'
   ```

   Expect `sessions_running 1.0`.
2. Within one `IOCCE_CHECK_INTERVAL_SECONDS`, `collection_rounds_total{outcome="ok"}` and `collected_events_total` rise (if OXP holds events for that session id), and `/health` shows `oxp.status` `reachable`.
3. Post `tests/fixtures/events/valid/topology.session.completed.json` for the same session id. Expect `sessions_running 0.0`, `sessions_ended 1.0`; one last collection happens, then none.
4. With no running sessions, no requests reach OXP and `/health` keeps the last OXP status.

## Verifying incremental requests

`tests/unit/test_collector.py` asserts the query of each request: the first has `limit` only, later ones add `start_event_id=<last stored id>`, and a boundary duplicate is stored once.
