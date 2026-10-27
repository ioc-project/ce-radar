# Quickstart: Callback Endpoint and Container

Prerequisite: submodules checked out (`git submodule update --init ioc-scaling-oxp`).

## Run in a container

```bash
cd ioc-ce-security-detections
export IOCCE_OXP_API_BASE_URL=http://host.docker.internal:8000   # or put it in an uncommitted .env
docker compose up --build
```

Without `IOCCE_OXP_API_BASE_URL`, compose stops with a message naming the variable.

## Check it

```bash
curl -s localhost:8080/health
curl -s localhost:8080/metrics | grep callback_

# a valid event (session started)
curl -s -i -X POST localhost:8080/callback \
  -H 'content-type: application/json' \
  -d '{"type":"topology.session.started","time":"2026-10-23T12:00:00Z",
       "session":{"id":"s-1","sequence":1},"source":{"service_name":"demo"},
       "correlation":{},"data":{}}'
# -> 200 {"status":"accepted"}

# an invalid one (missing "source")
curl -s -i -X POST localhost:8080/callback -H 'content-type: application/json' \
  -d '{"type":"topology.session.started"}'
# -> 422 with errors[] naming the missing properties

curl -s -i localhost:8080/callback        # -> 405, Allow: POST
```

Then `curl -s localhost:8080/metrics | grep callback_` shows `callback_events_total{type="topology.session.started"} 1.0` and `callback_rejected_total{reason="schema_violation"} 1.0`.

## Point the exporter at it

The exporter's shipped config posts to `http://localhost:9100/callback`. Start the service with `IOCCE_PORT=9100` and no exporter change is needed (the service's own default is 8080). Rebuild the image after updating the submodule so the baked-in schema stays current.

## Verify the image

```bash
docker compose exec ioc-ce-security-detections id -u            # not 0
docker compose ps                                                # health: healthy
docker compose exec ioc-ce-security-detections ls /app/schema
```

`ioc-ce-security-detections/scripts/smoke-container.sh` runs these checks end to end.

## Without a container

```bash
cd ioc-ce-security-detections
uv sync
IOCCE_OXP_API_BASE_URL=http://localhost:8000 uv run ioc-ce-security-detections
```

The default schema path points at the submodule from this directory.
