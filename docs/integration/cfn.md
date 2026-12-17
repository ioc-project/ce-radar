# Cognition Fabric registration

When `IOCCE_CFN_URL` is set, RADAR registers itself with the Cognition Fabric (CFN). Without it, RADAR runs unregistered.

## What is registered

RADAR sends `POST {IOCCE_CFN_URL}/api/cognition-engine` with:

- the name (`IOCCE_CE_NAME`, default `ioc-radar`) and version (`IOCCE_CE_VERSION`);
- the CE type, always `CASA` (CFN sends enforcement checks only to a CASA CE); it is not configurable;
- the gRPC address `IOCCE_CE_HOST:IOCCE_GRPC_PORT` and the endpoint `ioc.ce.v1.CognitionEngine` (see [gRPC service](grpc.md));
- the health address `http://IOCCE_CE_HOST:IOCCE_PORT` and the path `/health`;
- unless `IOCCE_ENABLE_NOTIFICATIONS` is `false`, the notification address and path (see [HTTP endpoints](http.md)).

`IOCCE_CE_HOST` (default `localhost`) is the host the fabric uses to reach RADAR, so set it to an address the fabric can resolve. If CFN answers 409 because the name and version are known, RADAR updates the existing record's addresses with a PATCH.

## When it happens

Registration runs once before the HTTP server starts. One attempt has a total deadline of `IOCCE_CFN_TIMEOUT_SECONDS` (default `10`), so an unreachable CFN delays startup by at most that long. Redirects are not followed.

If the first attempt fails, RADAR starts anyway and retries in the background every `IOCCE_CFN_RETRY_INTERVAL_SECONDS` (default `30`), at most `IOCCE_CFN_RETRY_MAX_ATTEMPTS` times (default `10`; `0` turns the retry off). If every attempt fails, it logs an error and stops trying until the next restart. Failure reasons are status codes or class names only, and request and response bodies are never logged.

## The CE id

CFN issues the `ce_id` at registration. It is the id on every [cognition store](../detection/store.md) item RADAR writes.

Until a registration succeeds, RADAR has no id and does not run the detector. It logs one warning, and sessions stay due, so the detector runs once registration succeeds. `IOCCE_DEFAULT_CE_ID` is used only when `IOCCE_CFN_URL` is unset, for testing and standalone runs. It never stands in for an id CFN has not yet issued.

The name `ioc-radar` registers as a new CE with a new `ce_id`.
