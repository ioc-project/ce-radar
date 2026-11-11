# Contract: `ioc.ce.v1.CognitionEngine` (inbound gRPC, port `IOCCE_GRPC_PORT`, default 50051)

Definition: `proto/ce.proto`, identical to `ioc-scale-cf-demo-ce/template-ce/proto/ce.proto`. Plain transport, reflection enabled.

- `Evaluate(EvaluateRequest) -> EvaluateResponse`: `outcome` per `IOCCE_EVALUATE_DECISION`, non-empty `reason`, `trace_id` echoed, `timestamp` ISO-8601 UTC, `details` Struct `{schema, configured_decision}`. Logs mas_id, agent ids, enums, trace/span/session ids only. Internal error → status `INTERNAL` with a fixed message.
- `GetInfo(GetInfoRequest) -> GetInfoResponse`: `ce_type` = `"DETECTIVE"` (constant), `version` from settings.
