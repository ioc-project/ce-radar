# Implementation Plan: CFN Integration for the Security Detections CE

**Branch**: `feat/007-cfn-ce-integration` | **Date**: 2026-11-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `/specs/007-cfn-ce-integration/spec.md`

## Summary

Make the CE usable by the Cognition Fabric (CFN), following `ioc-scale-cf-demo-ce/template-ce`: serve the `ioc.ce.v1.CognitionEngine` gRPC service (`Evaluate` returns a configured fixed ALLOW/DENY, `GetInfo`), serve `POST /notification` (ack, then pull MAS details from CFN and log a summary), and register with CFN at startup (POST, or PATCH on 409; never fatal). The gRPC server runs in the app's asyncio loop (`grpc.aio`), registration runs once in `run()` before the app is created and its result (`ce_id`, `cfn_id`) initializes the app, and everything is configured through new `IOCCE_*` settings. No change to the existing callback, collection or metrics behavior.

## Technical Context

**Language/Version**: Python 3.13 (unchanged)
**Primary Dependencies**: existing set plus `grpcio`, `grpcio-reflection`, `protobuf` (runtime) and `grpcio-tools` (dev, to generate bindings). Template locks 1.84.0; use `>=1.60`.
**Storage**: N/A (no persistence), so no `db-migration.md`
**Testing**: pytest, pytest-asyncio, `httpx.MockTransport` for CFN, `grpc.aio` in-process server on an ephemeral port, FastAPI `TestClient`
**Target Platform**: Linux container, developed on macOS (unchanged)
**Project Type**: web-service (single project)
**Performance Goals**: `Evaluate` and `/notification` answer < 1 s (SC-003); callback throughput of 100 events/s unchanged (SC-006)
**Constraints**: intent and response text never logged; endpoints never trigger an OXP request; plain HTTP/gRPC; CFN lookup bounded (5 s); body cap shared with the callback; no credentials in config or image; registration and CFN lookup failures never fatal
**Scale/Scope**: one instance; one new HTTP route, one gRPC service (2 RPCs), one startup registration

## Constitution Check

| Principle | Status |
|-----------|--------|
| I. Specs as source of truth | Pass. Plan follows spec; proto is copied unchanged from the template. |
| IV. Test-first | Pass. Tasks put failing tests (registrar, servicer, notification, config, lifespan) before code. |
| V. Structured documentation | Pass. Research, data model, contracts, quickstart written; CLAUDE.md and README updated during implementation. |
| VI. Security by default | Pass. No credentials; content not logged; CFN URL validated like the OXP URL; error messages never echo values. |
| VII. Simplicity | Pass with note: three small modules, no new framework (`httpx` reused, no `aiohttp`). Retry/re-registration deliberately omitted (YAGNI). |

Post-design re-check: pass. Note that CLAUDE.md's "3 endpoints" constraint is superseded by this feature (adds `/notification` and the gRPC port); the doc is amended during implementation.

## Project Structure

### Documentation (this feature)

```text
specs/007-cfn-ce-integration/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── cfn-registration.md
│   ├── notification-endpoint.md
│   └── enforcement-grpc.md
├── checklists/requirements.md
└── tasks.md             # created by /speckit.tasks
```

### Source Code (repository root)

```text
ioc-ce-security-detections/
├── proto/ce.proto                              # NEW: copy of the template contract
├── scripts/generate_proto.py                   # NEW: regenerate / --check bindings
├── src/ioc_ce_security_detections/
│   ├── generated/{__init__,ce_pb2,ce_pb2_grpc}.py  # NEW: generated
│   ├── grpc_server.py      # NEW: servicer, start/stop with grpc.aio, reflection
│   ├── notification.py     # NEW: route, CFN lookup, format_mas_summary
│   ├── registration.py     # NEW: CeIdentity, register_ce() (POST / PATCH on 409), reregister_loop()
│   ├── config.py           # CHANGED: replace ce_id with default_ce_id (testing/standalone only), add cfn_timeout_seconds, cfn_retry_interval_seconds and cfn_retry_max_attempts; CE_TYPE = "DETECTIVE" constant; cfn_url, grpc_port, ce_host, ce_name, ce_version, evaluate_decision, enable_notifications, notification_path
│   ├── main.py             # CHANGED: run() registers first and passes CeIdentity to create_app; lifespan (AsyncExitStack) starts/stops the checker and gRPC independently, plus a bounded re-register task when the first registration failed
│   ├── routes.py           # CHANGED: register notification route
│   ├── store.py            # CHANGED: build_request takes ce_id (the CFN-issued id)
│   ├── checker.py          # CHANGED: OxpChecker takes a ce_id provider; skips store write when it returns None
│   ├── callback.py         # CHANGED: expose _is_json/_read_capped for reuse (rename without underscore)
│   └── metrics.py          # CHANGED: evaluate and notification counters
├── tests/{unit,integration,contract}/          # NEW tests per plan
├── pyproject.toml, uv.lock                     # CHANGED: grpc deps
├── Dockerfile, docker-compose.yml              # CHANGED: expose and pass new settings
└── scripts/smoke-container.sh                  # CHANGED: check the gRPC port
```

**Structure Decision**: extend the existing single project; one module per concern, matching `callback.py`/`sessions.py` granularity.

## Complexity Tracking

No violations.
