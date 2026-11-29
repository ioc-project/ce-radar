# Integration

RADAR receives calls from the event exporter and the Cognition Fabric and makes calls to the Cognition Fabric and the SCOPE API. This table lists every interface.

| Interface | Direction | Page |
|-----------|-----------|------|
| `GET /health` | In: probes, and the Cognition Fabric's health check | [HTTP endpoints](http.md) |
| `GET /metrics` | In: Prometheus scrapes | [HTTP endpoints](http.md) |
| `POST /callback` | In: realtime client events from the event exporter | [HTTP endpoints](http.md) |
| `POST /notification` | In: notifications from the Cognition Fabric | [HTTP endpoints](http.md) |
| `ioc.ce.v1.CognitionEngine` (gRPC) | In: enforcement calls from the Cognition Fabric | [gRPC service](grpc.md) |
| `POST /api/cognition-engine` (and `PATCH`) | Out: registration with the Cognition Fabric | [Cognition Fabric registration](cfn.md) |
| `GET /api/multi-agentic-systems/{id}` | Out: lookup after a notification | [HTTP endpoints](http.md) |
| SCOPE realtime events API | Out: collecting a session's events | [SCOPE API use](scope-api.md) |
| SCOPE cognition store API | Out: reading and writing items | [SCOPE API use](scope-api.md) |
