#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Builds and runs the service with docker compose and checks the container scenarios of
# specs/002-event-exporter-callback (User Story 5). Needs Docker and the scope submodule.
# Uses its own compose project and port so it never touches a deployment you are running.
set -euo pipefail

APP="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="$(dirname "$APP")"
SCHEMA="$ROOT/scope/integrations/cognition-fabric/event-exporter/internal/otlp/realtime-client-event.schema.json"
EVENTS="$APP/tests/fixtures/events"
SVC=ioc-radar
PORT="${SMOKE_PORT:-18080}"
GRPC_PORT="${SMOKE_GRPC_PORT:-18051}"
URL="http://127.0.0.1:$PORT"

export IOCCE_PORT="$PORT"
export IOCCE_GRPC_PORT="$GRPC_PORT"
export IOCCE_DETECTOR_MODEL="${IOCCE_DETECTOR_MODEL:-smoke-model}"
export IOCCE_SCOPE_API_BASE_URL="${IOCCE_SCOPE_API_BASE_URL:-http://host.docker.internal:9}"
COMPOSE=(docker compose -f "$APP/docker-compose.yml" -p iocce-smoke)

pass() { echo "ok   - $1"; }
fail() { echo "FAIL - $1" >&2; exit 1; }
cleanup() { "${COMPOSE[@]}" down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

status() { # status <expected> <curl args...>
  local expected="$1"; shift
  local got
  got="$(curl -s -o /dev/null -w '%{http_code}' "$@")"
  [ "$got" = "$expected" ] || fail "expected HTTP $expected, got $got ($*)"
}

health_state() {
  docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' \
    "$("${COMPOSE[@]}" ps -q "$SVC")"
}

wait_for() { # wait_for <state> <timeout seconds>; prints elapsed seconds
  local want="$1" limit="$2" start=$SECONDS
  while [ "$(health_state)" != "$want" ]; do
    [ $((SECONDS - start)) -lt "$limit" ] || fail "container not $want within ${limit}s"
    sleep 2
  done
  echo $((SECONDS - start))
}

[ -f "$SCHEMA" ] || fail "event schema missing: run 'git submodule update --init scope'"
pass "event schema present"

out="$(env -u IOCCE_SCOPE_API_BASE_URL docker compose -f "$APP/docker-compose.yml" --env-file /dev/null config 2>&1)" \
  && fail "compose accepted a missing IOCCE_SCOPE_API_BASE_URL"
grep -q IOCCE_SCOPE_API_BASE_URL <<<"$out" || fail "missing-variable error does not name the variable"
pass "compose fails fast naming IOCCE_SCOPE_API_BASE_URL when it is unset"

"${COMPOSE[@]}" up --build -d
elapsed="$(wait_for healthy 60)"
pass "container healthy after ${elapsed}s (limit 60s)"

status 200 "$URL/health"
status 200 "$URL/metrics"
status 200 -X POST -H 'content-type: application/json' --data-binary "@$EVENTS/valid/tool.started.json" "$URL/callback"
status 422 -X POST -H 'content-type: application/json' --data-binary "@$EVENTS/invalid/schema_violation__missing-session.json" "$URL/callback"
status 405 "$URL/callback"
curl -s "$URL/metrics" | grep -q 'callback_events_total{type="tool.started"} 1' || fail "metrics missing the received event"
pass "health, metrics and callback work over plain HTTP"

# CFN integration (feature 007): the notification endpoint, the gRPC service, and no registration
# without a CFN URL.
status 200 -X POST -H 'content-type: application/json' \
  --data '{"event_type":"mas.updated","mas_id":"smoke-mas"}' "$URL/notification"
status 415 -X POST -H 'content-type: text/plain' --data 'x' "$URL/notification"
status 405 "$URL/notification"
pass "notification endpoint answers 200, 415 and 405 as specified"

info="$("${COMPOSE[@]}" exec -T "$SVC" /app/bin/python -c "
import grpc
from ioc_radar.generated import ce_pb2, ce_pb2_grpc
with grpc.insecure_channel('127.0.0.1:$GRPC_PORT') as channel:
    stub = ce_pb2_grpc.CognitionEngineStub(channel)
    print(stub.GetInfo(ce_pb2.GetInfoRequest(), timeout=5).ce_type)
    print(ce_pb2.Decision.Name(stub.Evaluate(ce_pb2.EvaluateRequest(trace_id='t'), timeout=5).outcome))
")" || fail "gRPC calls failed inside the container"
[ "$info" = "$(printf 'DETECTIVE\nDECISION_ALLOW')" ] || fail "unexpected gRPC answers: $info"
(echo > "/dev/tcp/127.0.0.1/$GRPC_PORT") 2>/dev/null || fail "gRPC port $GRPC_PORT is not published"
pass "gRPC GetInfo and Evaluate answer inside the container and the port is published"

logs="$("${COMPOSE[@]}" logs "$SVC" 2>&1)"
grep -q "running unregistered" <<<"$logs" || fail "no 'running unregistered' log without IOCCE_CFN_URL"
pass "without IOCCE_CFN_URL the CE logs that it runs unregistered"

uid="$("${COMPOSE[@]}" exec -T "$SVC" id -u)"
[ "$uid" != 0 ] || fail "service runs as root"
pass "service runs as uid $uid"

"${COMPOSE[@]}" exec -T "$SVC" test -f /app/schema/realtime-client-event.schema.json || fail "schema not in image"
pass "schema is in the image"

image="$(docker inspect -f '{{.Image}}' "$("${COMPOSE[@]}" ps -q "$SVC")")"
docker run --rm --entrypoint /bin/sh "$image" -c '
  ! find / -xdev \( -name ".env" -o -name ".env.*" \) -not -path "/proc/*" 2>/dev/null | grep -q . &&
  [ ! -e /app/bin/pytest ] && [ ! -e /app/bin/ruff ] && [ ! -e /src ] &&
  [ ! -d /app/lib/python3.13/site-packages/ioc_radar/tests ] &&
  ! grep -rIlE "-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}" \
      /app/lib/python3.13/site-packages/ioc_radar /app/schema /home 2>/dev/null | grep -q .
' || fail "image contains .env, tests, dev tools or credential patterns"
docker image inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$image" \
  | grep -iE 'password|secret|token' && fail "image environment holds a credential-like value"
pass "image has no .env files, tests, dev tools or credentials"

# `docker kill` counts as a manual stop and is never restarted, so end the service from inside.
"${COMPOSE[@]}" exec -T "$SVC" /app/bin/python -c 'import os, signal; os.kill(1, signal.SIGTERM)'
sleep 5
wait_for healthy 90 >/dev/null
restarts="$(docker inspect -f '{{.RestartCount}}' "$("${COMPOSE[@]}" ps -q "$SVC")")"
[ "$restarts" -ge 1 ] || fail "container was not restarted after the service exited"
pass "container restarts after the service exits unexpectedly"

# `docker pause` marks a container unhealthy at once, which says nothing about our check. Instead run
# the real health check command against a port nothing listens on, and bound the detection time.
cid="$("${COMPOSE[@]}" ps -q "$SVC")"
probe="$(docker inspect -f '{{index .Config.Healthcheck.Test 3}}' "$cid")"
if "${COMPOSE[@]}" exec -T -e IOCCE_PORT=1 "$SVC" /app/bin/python -c "$probe" >/dev/null 2>&1; then
  fail "health check passed against a port with no service"
fi
read -r interval timeout retries < <(docker inspect -f \
  '{{printf "%.0f" .Config.Healthcheck.Interval.Seconds}} {{printf "%.0f" .Config.Healthcheck.Timeout.Seconds}} {{.Config.Healthcheck.Retries}}' "$cid")
worst=$(( retries * (interval + timeout) ))
[ "$worst" -le 180 ] || fail "an unresponsive service takes up to ${worst}s to be reported unhealthy (limit 180s)"
pass "health check fails when the service does not answer; worst-case detection ${worst}s (limit 180s)"

set +e
bad="$("${COMPOSE[@]}" run --rm -T -e IOCCE_SCOPE_API_BASE_URL=http://user:SmokeSecret@scope.test "$SVC" 2>&1)"
code=$?
set -e
[ "$code" = 2 ] || fail "invalid URL exited $code, expected 2"
grep -q IOCCE_SCOPE_API_BASE_URL <<<"$bad" || fail "config error does not name the setting"
! grep -q SmokeSecret <<<"$bad" || fail "config error leaked the value"
pass "invalid configuration exits 2 naming only the setting"

"${COMPOSE[@]}" stop -t 30 "$SVC" >/dev/null
exit_code="$(docker inspect -f '{{.State.ExitCode}}' "$("${COMPOSE[@]}" ps -aq "$SVC")")"
[ "$exit_code" = 0 ] || fail "container exited $exit_code on stop, expected 0"
pass "container stops cleanly"

echo "All container checks passed."
