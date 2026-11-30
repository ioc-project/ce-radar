# gRPC service

RADAR serves `ioc.ce.v1.CognitionEngine`, the enforcement interface the Cognition Fabric dials. It listens on `IOCCE_GRPC_PORT` (default `50051`), which must differ from `IOCCE_PORT`. The transport is plain (no TLS). Server reflection is enabled, so for example:

```sh
grpcurl -plaintext localhost:50051 ioc.ce.v1.CognitionEngine/GetInfo
```

The service definition is `ioc-radar/proto/ce.proto`. If the port cannot be bound, the service stops at start and the message names `IOCCE_GRPC_PORT`.

## Evaluate

`Evaluate` returns a fixed decision set by `IOCCE_EVALUATE_DECISION`: `allow` (the default) or `deny`. The next release of the detector is planned to include support for the evaluate decision. At the moment, the response carries:

- `outcome`: `DECISION_ALLOW` or `DECISION_DENY`.
- `reason`: `Configured policy: ALLOW` or `Configured policy: DENY`.
- `trace_id`: echoed from the request.
- `timestamp`: the time of the decision.
- `details`: a struct whose `schema` is `ioc-radar.v1` and whose `configured_decision` is the configured value.

RADAR's detection does not feed this decision. Detection results go to the [cognition store](../detection/store.md).

Only identifiers and enum names are logged for a request. The intent, task, delegation and response text is never logged or echoed. If a request fails, the caller gets an `INTERNAL` error with the text `internal error`, and only the exception class is logged.

## GetInfo

`GetInfo` returns the CE type `DETECTIVE` and the CE version (`IOCCE_CE_VERSION`, by default the installed package version).
