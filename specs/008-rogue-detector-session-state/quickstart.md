# Quickstart

```bash
cd ioc-ce-security-detections
export IOCCE_OXP_API_BASE_URL=http://localhost:8000
export IOCCE_DETECTOR_MODEL=<model name>
export OPENAI_BASE_URL=<endpoint> OPENAI_API_KEY=<key>   # environment only
export IOCCE_STATE_CACHE_MAX_MIB=64
uv run ioc-ce-security-detections
```

Verify:
1. Replay a debate session through the callback and OXP. After the second completed round, the store holds items under keys `input`, `state` and `output` for the session.
2. Restart the CE and replay a third round: the log shows one store read of `state` and no run from empty state.
3. Set `IOCCE_STATE_CACHE_MAX_MIB` very small: `/metrics` shows evictions and the run still succeeds.
4. Run `uv run pytest` and `uv run mypy` and `uv run ruff check`.
