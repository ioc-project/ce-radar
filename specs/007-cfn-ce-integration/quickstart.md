# Quickstart

```bash
cd ioc-ce-security-detections
export IOCCE_OXP_API_BASE_URL=http://localhost:8000
export IOCCE_CFN_URL=http://localhost:9002        # omit to run unregistered
export IOCCE_CE_HOST=localhost IOCCE_EVALUATE_DECISION=allow
uv run ioc-ce-security-detections
```

Checks:
- Registration: look for `CE registered: ce_id=...` in the log; restart and look for the update message.
- gRPC: `grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo`
- Notification: `curl -XPOST localhost:8080/notification -H 'content-type: application/json' -d '{"event_type":"mas.updated","mas_id":"abc"}'`
- Tests: `uv run pytest && uv run ruff check && uv run mypy && python scripts/generate_proto.py --check`
