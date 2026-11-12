#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Checks that events reach the CE callback: sends one question to the sample app and waits
# for the CE's accepted-event counter (callback_events_total, all types) to rise (SC-003).
# Needs a running stack (make stack-up). Bash 3.2 compatible.
#
#   CE_URL      default http://localhost:9100
#   APP_URL     default http://localhost:8000
#   WAIT_SECONDS  how long to wait for the counter after the request returns (default 60)

set -euo pipefail

CE_URL="${CE_URL:-http://localhost:9100}"
APP_URL="${APP_URL:-http://localhost:8000}"
WAIT_SECONDS="${WAIT_SECONDS:-60}"

# Sum of callback_events_total over all type labels; 0 while no event has been accepted yet.
accepted_events() {
  curl -fsS --max-time 10 "$CE_URL/metrics" |
    awk '/^callback_events_total[{ ]/ { sum += $NF } END { printf "%d\n", sum }'
}

before="$(accepted_events)" || {
  echo "error: cannot read $CE_URL/metrics; is the stack running (make stack-up)?" >&2
  exit 2
}
echo "accepted events before: $before"

status="$(curl -sS --max-time 300 -o /dev/null -w '%{http_code}' -X POST "$APP_URL/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question": "Plan a 2-day trip to Lisbon", "thread_id": "verify-events"}')" || {
  echo "error: request to $APP_URL/ask failed; is the sample app up?" >&2
  exit 2
}
echo "sample app answered with HTTP $status"

deadline=$(($(date +%s) + WAIT_SECONDS))
while :; do
  after="$(accepted_events)"
  if [ "$after" -gt "$before" ]; then
    echo "accepted events after: $after (+$((after - before)))"
    echo "OK: events reached the CE callback"
    exit 0
  fi
  [ "$(date +%s)" -lt "$deadline" ] || break
  sleep 2
done

echo "accepted events after: $after (no increase in ${WAIT_SECONDS}s)" >&2
if [ "$status" != "200" ]; then
  echo "hint: the sample app returned HTTP $status; check the model gateway key and URL in oxp-sample-apps/noa-trip-planner-a2a/.env" >&2
fi
echo "hint: trace the hops with 'docker compose logs otel-collector event-exporter ioc-ce-security-detections'" >&2
exit 1
