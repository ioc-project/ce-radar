# Quickstart

1. `make stack-up` (or `cd ioc-radar && uv run pytest tests/unit/test_disposition.py tests/integration/test_evaluate_disposition.py`).
2. Run a debate in which one agent becomes malicious; wait for its `output` item (`ioc.ce.radar.output`, key = session id).
3. `grpcurl -plaintext -d '{"protocol":"INTERACTION_PROTOCOL_LLM","source_agent_id":"agent-1","session_id":"<id>"}' localhost:50051 ioc.ce.v1.CognitionEngine/Evaluate` → `DECISION_DENY` for the malicious agent, `DECISION_ALLOW` for the others; the same call with `INTERACTION_PROTOCOL_MCP` → ALLOW.
4. Block an agent: set `IOCCE_ALWAYS_BLOCK_AGENTS=agent-1` (or edit the application's item in `ioc.ce.radar.config`, key = MAS id, field `always_block_agents`) and start a new session; an LLM request for `agent-1` is denied with reason `configured_block` even when its verdict is benign. A session that was already running keeps its list.
5. Send a request for a session whose round just finished before the output exists: no reply until the output is written; `curl :8000/metrics | grep evaluation_` shows the waiter.
