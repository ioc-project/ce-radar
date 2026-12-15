# Quickstart: Cognition Store Configuration

1. `make stack-up`, then start sessions so a MAS id is seen.
2. Read `default`: `GET <SCOPE>/store?namespace=ioc.ce.radar.config&key=default` shows the nine tunables with the values from `.env`.
3. Read `GET ...&key=<mas_id>`: seven tunables copied from `default`.
4. Edit `default` (write the same namespace/key with `check_interval_seconds: 5`), restart `ioc-radar` with `IOCCE_CHECK_INTERVAL_SECONDS=60`; the startup log shows `interval=5s`.
5. Stop SCOPE, restart `ioc-radar`; it starts with `.env` values and logs the unreachable store.
6. Tests: `cd ioc-radar && uv run pytest tests/unit/test_store_config.py tests/integration/test_store_config_startup.py`; `make ci`.
