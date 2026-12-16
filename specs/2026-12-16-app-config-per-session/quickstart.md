# Quickstart: Per-Application Settings for New Sessions

1. `make stack-up`; run a first session of an application so its item exists (`ioc.ce.radar.config`, key = MAS id).
2. Edit that item: write the same namespace/key with `max_events_per_session: 50` and `events_page_size: 10`.
3. Run a new session of that application. `GET /metrics` shows `session_settings_total{source="application",reason="item"}` incremented; the session's first request uses the server-wide page size, the next ones ask for 10 events, and it keeps at most 50.
4. Run a session of another application: `source="server"` (`reason="no_item"` on its first session).
5. Put `"events_page_size": "x"` in the item: next new session logs `reason=invalid_value fields=events_page_size`, uses the server-wide page size and the item's other values.
6. Stop SCOPE's store, start a session: `reason=store_unreachable`, session still collected.
7. Tests: `cd ioc-radar && uv run pytest tests/unit/test_session_settings.py tests/integration/test_app_settings_per_session.py`; `make ci`.
