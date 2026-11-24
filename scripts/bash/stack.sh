#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Full-stack local environment: setup, up, down, clean, experiment.
# See specs/003-full-stack-compose/contracts/make-targets.md. Bash 3.2 compatible.
#
#   stack.sh setup   create missing local settings files from their templates
#   stack.sh up      preflight checks, then start everything and wait until ready
#   stack.sh build-ce  build only the CE image (ioc-ce-security-detections) with the stack's compose config
#   stack.sh down    stop and remove containers and networks, keep stored data
#   stack.sh clean   like down, and also remove stored data (named volumes)
#   stack.sh experiment  run a mad_attack_env experiment against the running stack;
#                        EXPERIMENT_APP=colluding-hiddenbench|colluding-mmlupro picks it
#                        (runs from the techniques submodule)
#   stack.sh mas-onboard  send a MAS declaration to the management API (MAS_FILE, MGMT_URL, WORKSPACE_ID,
#                        MAS_UPDATE=1 updates an existing MAS of the same name)
#   stack.sh store-query  show the CE's stored item for SESSION_ID from the OXP cognition store
#                        (STORE_ITEM=input|state|output|history, default output)
#                        (OXP_URL, IOCCE_CE_ID optional: default is the id CFN issued to the running CE)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

MIN_COMPOSE="2.24"
WAIT_TIMEOUT=600
# The full stack (about 25 containers incl. Neo4j, ClickHouse, RabbitMQ, the OXP workers) had ClickHouse and RabbitMQ
# OOM-killed on a 2 GiB Docker VM. The exact minimum is not measured: this is a warning threshold.
RECOMMENDED_DOCKER_GIB=8

# Settings files: "<file>|<template>|<keys the developer must fill in>".
SETTINGS_FILES=".env|.env.example|
cognition-fabric/.env|cognition-fabric/.env.example|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET"

# Submodule files that must exist (FR-012): "<submodule path>|<file inside it>".
SUBMODULE_FILES="cognition-fabric|cognition-fabric/deploy/docker-compose.yml
ioc-scaling-oxp|ioc-scaling-oxp/event-exporter/Dockerfile"

# Services this repo depends on in the merged config; a submodule update could remove one.
REQUIRED_SERVICES="oxp-api ioc-scale-db ioc-scale-cfn-svc ioc-scale-cf-mgmt-svc clickhouse-server otel-collector event-exporter ioc-ce-security-detections"

# Published host ports and the service that publishes each (override with STACK_PORTS in tests).
DEFAULT_PORTS="4317:otel-collector 4318:otel-collector 8123:clickhouse-server 9009:clickhouse-server 8081:oxp-api 4417:event-exporter 5672:rabbitmq 15672:rabbitmq 7474:neo4j 7687:neo4j 5456:ioc-scale-db 9000:ioc-scale-cf-mgmt-svc 9001:ioc-scale-cf-mgmt-plane-ui 9002:ioc-scale-cfn-svc 9003:ioc-scale-cfn-svc 9100:ioc-ce-security-detections 50051:ioc-ce-security-detections"
PORTS="${STACK_PORTS:-$DEFAULT_PORTS}"

die() {
  echo "error: $*" >&2
  exit 1
}

# Compose resolves relative paths in an included file against that file's directory
# (cognition-fabric/deploy/ for the platform), so the
# rules and collector config paths must be absolute. Exported here so an .env value cannot make it relative.
export EVENT_EXPORTER_CONFIG_FILE="$ROOT/deploy/event-exporter-rules.yaml"
# Same for the collector config mounted into the CF collector (override file path).
export OTEL_COLLECTOR_CONFIG_FILE="$ROOT/deploy/otel-collector-config.yaml"

# Interpolation file: the developer's .env, or the template when none exists yet (e.g. `down`
# on a fresh clone).
env_file() {
  if [ -f .env ]; then echo .env; else echo .env.example; fi
}

compose() {
  docker compose --env-file "$(env_file)" "$@"
}

check_submodules() {
  local path file missing=""
  while IFS='|' read -r path file; do
    [ -n "$path" ] || continue
    [ -f "$file" ] || missing="$missing
  $path (expected $file)"
  done <<EOF
$SUBMODULE_FILES
EOF
  [ -z "$missing" ] ||
    die "required submodule(s) not checked out:$missing
Fetch them with: git submodule update --init --recursive"
}

# Value of KEY in a KEY=value file: last assignment wins; quotes and trailing comments removed.
setting_value() { # file key
  local line value
  line="$(grep -E "^[[:space:]]*$2=" "$1" 2>/dev/null | tail -n 1 || true)"
  value="${line#*=}"
  value="${value%%[[:space:]]#*}"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  value="${value#[\"\']}"
  value="${value%[\"\']}"
  printf '%s' "$value"
}

# Prints "file: KEY" for every required key that is empty or still a template placeholder.
# Never prints a value.
unfilled_settings() {
  local file template keys key value
  while IFS='|' read -r file template keys; do
    [ -f "$file" ] || continue
    for key in $keys; do
      value="$(setting_value "$file" "$key")"
      case "$value" in
        '' | your-api-key-here | your_nextauth_secret_here | https://your-ai-gateway-url.com/v1) echo "$file: $key" ;;
      esac
    done
  done <<EOF
$SETTINGS_FILES
EOF
}

check_settings() {
  local file template keys absent="" unfilled
  while IFS='|' read -r file template keys; do
    [ -f "$file" ] || absent="$absent
  $file"
  done <<EOF
$SETTINGS_FILES
EOF
  [ -z "$absent" ] || die "settings file(s) missing:$absent
Create them with: make stack-setup"
  unfilled="$(unfilled_settings)"
  [ -z "$unfilled" ] ||
    die "required settings are not filled in:
$(printf '%s\n' "$unfilled" | sed 's/^/  /')
Edit those files, then run make stack-up again."
}

# Prints "<login> <password>" for the registry host from ~/.netrc, or nothing. Handles the one-line
# and multi-line netrc layouts. Callers only capture the output; it is never shown.
netrc_registry_credentials() {
  local netrc="${NETRC:-$HOME/.netrc}"
  [ -r "$netrc" ] || return 0
  awk -v host="artifactory.devhub-cloud.cisco.com" '
    { for (i = 1; i <= NF; i++) t[++n] = $i }
    END {
      for (i = 1; i <= n; i++) {
        if (t[i] == "machine") on = (t[i + 1] == host)
        else if (on && t[i] == "login") login = t[i + 1]
        else if (on && t[i] == "password") pass = t[i + 1]
      }
      if (login != "" && pass != "") print login " " pass
    }' "$netrc"
}

# The CE image installs oxp-client from the private Artifactory repo outshift-pypi. Compose passes
# the credentials to the build as secrets read from the shell environment (not from --env-file),
# so values found in .env, under the uv index names or in ~/.netrc are exported here. Never printed.
check_registry_credentials() {
  local user="${ARTIFACTORY_USERNAME:-${UV_INDEX_OUTSHIFT_PYPI_USERNAME:-}}"
  local pass="${ARTIFACTORY_PASSWORD:-${UV_INDEX_OUTSHIFT_PYPI_PASSWORD:-}}"
  [ -n "$user" ] || user="$(setting_value .env ARTIFACTORY_USERNAME)"
  [ -n "$pass" ] || pass="$(setting_value .env ARTIFACTORY_PASSWORD)"
  if [ -z "$user" ] || [ -z "$pass" ]; then
    local netrc_user="" netrc_pass=""
    read -r netrc_user netrc_pass <<EOF || true
$(netrc_registry_credentials)
EOF
    [ -n "$user" ] || user="$netrc_user"
    [ -n "$pass" ] || pass="$netrc_pass"
  fi
  if [ -z "$user" ] || [ -z "$pass" ]; then
    die "registry credentials are missing: the CE image installs oxp-client from the private registry
artifactory.devhub-cloud.cisco.com (repository outshift-pypi).
Add a ~/.netrc entry for that host, or set ARTIFACTORY_USERNAME and ARTIFACTORY_PASSWORD in your shell or in .env, then run make stack-up again."
  fi
  export ARTIFACTORY_USERNAME="$user" ARTIFACTORY_PASSWORD="$pass"
}

check_compose_version() {
  local installed major minor
  installed="$(docker compose version --short 2>/dev/null || true)"
  installed="${installed#v}"
  major="${installed%%.*}"
  minor="${installed#*.}"
  minor="${minor%%.*}"
  case "$major$minor" in
    '' | *[!0-9]*) die "cannot read the Docker Compose version (got '$installed'); Compose $MIN_COMPOSE or newer is required" ;;
  esac
  if [ "$major" -lt "${MIN_COMPOSE%%.*}" ] ||
    { [ "$major" -eq "${MIN_COMPOSE%%.*}" ] && [ "$minor" -lt "${MIN_COMPOSE#*.}" ]; }; then
    die "Docker Compose $MIN_COMPOSE or newer is required; installed version is $installed"
  fi
}

# A submodule update can rename or remove a service this repo relies on.
check_required_services() {
  local services err missing="" s
  err="$(mktemp "${TMPDIR:-/tmp}/stack-config.XXXXXX")"
  if ! services="$(compose config --services 2>"$err")"; then
    cat "$err" >&2
    rm -f "$err"
    die "docker compose config failed (see above); run 'make stack-setup' if settings files are missing"
  fi
  rm -f "$err"
  for s in $REQUIRED_SERVICES; do
    case "
$services
" in
      *"
$s
"*) ;;
      *) missing="$missing $s" ;;
    esac
  done
  [ -z "$missing" ] ||
    die "service(s) missing from the merged compose config:$missing. A submodule update probably removed or renamed them; check the submodule changes and update docker-compose.yml."
}

warn_low_docker_memory() {
  local bytes gib
  bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null || true)"
  case "$bytes" in '' | *[!0-9]*) return 0 ;; esac
  gib="$(awk -v b="$bytes" 'BEGIN { printf "%.1f", b / 1073741824 }')"
  if awk -v b="$bytes" -v r="$RECOMMENDED_DOCKER_GIB" 'BEGIN { exit !(b < r * 1073741824) }'; then
    echo "warning: Docker has $gib GiB of memory; the full stack is expected to need about $RECOMMENDED_DOCKER_GIB GiB." >&2
    echo "         With less, containers (Neo4j, ClickHouse, RabbitMQ) can be OOM-killed after start." >&2
    echo "         Raise it in Docker Desktop > Settings > Resources, or with Colima: colima stop && colima start --cpu 4 --memory 8" >&2
  fi
}

port_in_use() {
  if command -v lsof >/dev/null 2>&1; then
    [ -n "$(lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null || true)" ]
  else
    nc -z 127.0.0.1 "$1" >/dev/null 2>&1
  fi
}

# Skipped when the stack is already running: its own containers hold these ports.
check_ports_free() {
  local running entry port svc busy=""
  running="$(compose ps -q 2>/dev/null || true)"
  [ -z "$running" ] || return 0
  for entry in $PORTS; do
    port="${entry%%:*}"
    svc="${entry#*:}"
    if port_in_use "$port"; then
      busy="$busy
  port $port (needed by $svc)"
    fi
  done
  [ -z "$busy" ] || die "host port(s) already in use:$busy
Stop whatever is using them and run make stack-up again."
}

print_not_ready() {
  echo "Services that are not ready:" >&2
  compose ps --all --format '{{.Service}} {{.State}} {{.Health}}' 2>/dev/null |
    awk '$2 != "running" || $3 == "starting" || $3 == "unhealthy" { print "  " $0 }' >&2 || true
}

print_endpoints() {
  cat <<'ENDPOINTS'

Stack is ready. Endpoints:
  CE health         http://localhost:9100/health
  CE metrics        http://localhost:9100/metrics
  OXP API           http://localhost:8081
  CF management UI  http://localhost:9001
  CFN API           http://localhost:9002
  RabbitMQ console  http://localhost:15672
  Neo4j browser     http://localhost:7474
  ClickHouse HTTP   http://localhost:8123
ENDPOINTS
}

cmd_setup() {
  check_submodules
  local file template keys unfilled
  while IFS='|' read -r file template keys; do
    if [ -f "$file" ]; then
      echo "kept     $file (already exists)"
    else
      [ -f "$template" ] || die "template $template is missing"
      (umask 077 && cp "$template" "$file")
      echo "created  $file (from $template)"
    fi
  done <<EOF
$SETTINGS_FILES
EOF
  # The CF management service mounts this directory read-only; compose would otherwise create it as root.
  mkdir -p cognition-fabric/deploy/.secrets
  unfilled="$(unfilled_settings)"
  echo
  if [ -n "$unfilled" ]; then
    echo "Values you still have to fill in (model gateway credentials, UI secret):"
    printf '%s\n' "$unfilled" | sed 's/^/  /'
    echo "Then run: make stack-up"
  else
    echo "All required values are set. Run: make stack-up"
  fi
  echo
  echo "Registry access: a ~/.netrc entry for artifactory.devhub-cloud.cisco.com, or ARTIFACTORY_USERNAME and"
  echo "ARTIFACTORY_PASSWORD (shell or .env). The CE image installs"
  echo "oxp-client from the private registry artifactory.devhub-cloud.cisco.com (outshift-pypi)."
}

cmd_up() {
  check_submodules
  check_settings
  check_registry_credentials
  check_compose_version
  check_required_services
  warn_low_docker_memory
  check_ports_free
  local log rc=0
  log="$(mktemp "${TMPDIR:-/tmp}/stack-up.XXXXXX")"
  compose up -d --build --wait --wait-timeout "$WAIT_TIMEOUT" 2>&1 | tee "$log" || rc=$?
  if [ "$rc" -ne 0 ]; then
    if grep -q 'ghcr.io' "$log" && grep -qiE 'denied|unauthorized|authentication required|pull access' "$log"; then
      echo "error: image pull from ghcr.io was denied. Sign in once with: docker login ghcr.io" >&2
    fi
    print_not_ready
    rm -f "$log"
    die "the stack did not become ready within ${WAIT_TIMEOUT}s or failed to start"
  fi
  rm -f "$log"
  print_endpoints
}

# Runs a traced colluding experiment: the techniques submodule's app with this repo's copy of its
# config (deploy/mad_attack_env/, observability on and content captured). Traces go to the stack's
# OTel collector (published on 4318); the submodule's own Makefile is not used because its otel-up
# would start a second collector and ClickHouse on the same ports and its configs record no content.
experiment_colluding() { # hiddenbench|mmlupro
  local name="$1"
  local env_dir="ioc-governance-security-detections-techniques/mad_attack_env"
  local config="deploy/mad_attack_env/$name-colluding.yaml"
  local otlp="${OTLP_HTTP_ENDPOINT:-http://localhost:4318}"
  [ -f "$env_dir/pyproject.toml" ] ||
    die "$env_dir not found. Fetch the submodule with: git submodule update --init --recursive"
  [ -f "$config" ] || die "$config not found; it is the experiment's config for the stack"
  command -v uv >/dev/null 2>&1 || die "uv is required to run the experiments; install it from https://docs.astral.sh/uv/"
  curl -sS -o /dev/null --max-time 10 "$otlp" >/dev/null 2>&1 ||
    die "the OTel collector is not reachable at $otlp (stack not running?); start the stack with: make stack-up"
  uv run --project "$env_dir" python -c "import ioa_observe" >/dev/null 2>&1 ||
    die "ioa_observe is missing: run 'uv sync --extra observability' in $env_dir"
  # These make real LLM calls through the gateway and take a long time.
  uv run --project "$env_dir" mad-attack mad --config "$PWD/$config" --log_level "${LOG_LEVEL:-INFO}"
  cat <<MSG

Experiment finished. Traces were sent to $otlp; output is under $env_dir/output (run names end in -otel).
Check that events reached the CE:
  curl -s http://localhost:\${IOCCE_PORT:-9100}/metrics | grep callback_events_total
MSG
}

cmd_experiment() {
  case "${EXPERIMENT_APP:-colluding-hiddenbench}" in
    colluding-hiddenbench) experiment_colluding hiddenbench ;;
    colluding-mmlupro) experiment_colluding mmlupro ;;
    *) die "unknown EXPERIMENT_APP '$EXPERIMENT_APP'; valid: colluding-hiddenbench, colluding-mmlupro" ;;
  esac
}

# Default ce_id without CFN: the same as the IOCCE_DEFAULT_CE_ID default in ioc-ce-security-detections
# config.py. With IOCCE_CFN_URL set (the stack default) CFN issues the id at registration and the CE
# logs it ("CE registered: ce_id=..."); that is read from the running CE's log, whatever the env file says.
# IOCCE_CE_ID overrides both.
DEFAULT_CE_ID="bbb8abd7-982b-4d07-908d-bc0204930d30"

# The container is found by its compose labels and read with plain docker, not through `compose`: compose
# needs every ${VAR:?} of the project in the env file, and an incomplete .env would make this lookup
# fail (and, under pipefail, end the script) although the CE is running. Prints nothing when there is
# no running CE or no registration line.
STACK_PROJECT="ioc-governance-security-detections-ce"

registered_ce_id() {
  local cid
  cid="$(docker ps -q --filter "label=com.docker.compose.project=$STACK_PROJECT" \
    --filter "label=com.docker.compose.service=ioc-ce-security-detections" 2>/dev/null | head -n 1)" || true
  [ -n "$cid" ] || return 0
  { docker logs "$cid" 2>&1 || true; } |
    sed -n 's/.*CE registered: ce_id=\([^ ]*\).*/\1/p' | tail -n 1
}

cmd_store_query() {
  [ -n "${SESSION_ID:-}" ] || die "SESSION_ID is required, e.g.: make stack-store-query SESSION_ID=<session id>"
  # The store identifies an item by namespace and key: the kind of item is in the namespace
  # (ioc.ce.security-detections.<kind>) and the key is the session id.
  local item="${STORE_ITEM:-output}"
  case "$item" in
    input | state | output | history) ;;
    *) die "STORE_ITEM must be input, state, output or history (got '$item')" ;;
  esac
  local namespace="ioc.ce.security-detections.$item"
  local oxp_url="${OXP_URL:-http://localhost:8081}"
  local ce_id="${IOCCE_CE_ID:-}"
  # The running CE's log is the truth: it may be registered with CFN although the env file does
  # not say so (IOCCE_CFN_URL can come from the compose file or the shell).
  [ -n "$ce_id" ] || ce_id="$(registered_ce_id)"
  if [ -z "$ce_id" ] && [ -n "$(setting_value "$(env_file)" IOCCE_CFN_URL)" ]; then
    die "no CFN-issued ce_id found in the CE log (not registered yet?); wait and retry, or set IOCCE_CE_ID"
  fi
  [ -n "$ce_id" ] || ce_id="$(setting_value "$(env_file)" IOCCE_DEFAULT_CE_ID)"
  ce_id="${ce_id:-$DEFAULT_CE_ID}"
  local body
  local url="$oxp_url/api/v1/cognition-store/store" status
  body="$(curl -sS --max-time 10 -G "$url" \
    --data-urlencode "key=$SESSION_ID" \
    --data-urlencode "namespace=$namespace" \
    --data-urlencode "ce_id=$ce_id" \
    --data-urlencode "metadata.session_id=$SESSION_ID" \
    -w '\n%{http_code}')" ||
    die "could not reach OXP at $oxp_url (not running, or still starting); start the stack with: make stack-up"
  status="${body##*$'\n'}"
  body="${body%$'\n'*}"
  case "$status" in
    2??) ;;
    404) die "OXP at $oxp_url has no $url endpoint: the running claris-api image predates the cognition store 'store' API; rebuild or pull a newer ioc-analytics-api image" ;;
    *) die "the cognition store query failed with HTTP $status" ;;
  esac
  case "$body" in
    "" | "[]") echo "nothing stored for session $SESSION_ID in $namespace (the CE writes after the session's events were collected; every session has its own items)" >&2 ;;
  esac
  if command -v python3 >/dev/null 2>&1 && printf '%s' "$body" | python3 -m json.tool 2>/dev/null; then
    return 0
  fi
  printf '%s\n' "$body"
}

# JSON field of a document on stdin: json_get <python expression over d>. Prints nothing on any error.
json_get() {
  python3 -I -c 'import json, sys
try:
    d = json.load(sys.stdin)
    v = eval(sys.argv[1])
    print(v if v is not None else "")
except Exception:
    pass' "$1"
}

# curl wrapper: sets HTTP_STATUS and HTTP_BODY. Never prints the request or response.
http_call() { # method url [curl args...]
  local method="$1" url="$2" out
  shift 2
  out="$(curl -sS --max-time 30 -X "$method" -H 'Content-Type: application/json' "$@" "$url" -w '\n%{http_code}')" || return 1
  HTTP_STATUS="${out##*$'\n'}"
  HTTP_BODY="${out%$'\n'*}"
}

# Registers a MAS declaration through the management API (ioc-scale-cf-mgmt-svc, which needs no
# credentials locally). The workspace is WORKSPACE_ID or the first one the API lists.
cmd_mas_onboard() {
  local file="${MAS_FILE:-deploy/mas-onboarding/mad-attack-hiddenbench-colluding-mas.json}"
  local mgmt="${MGMT_URL:-http://localhost:9000}" ws="${WORKSPACE_ID:-}" name base id
  [ -f "$file" ] || die "MAS_FILE $file not found"
  python3 -m json.tool "$file" >/dev/null 2>&1 || die "MAS_FILE $file is not valid JSON"
  name="$(json_get 'd["name"]' <"$file")"
  [ -n "$name" ] || die "MAS_FILE $file has no name"
  if [ -z "$ws" ]; then
    http_call GET "$mgmt/api/workspaces" ||
      die "could not reach the management API at $mgmt (not running, or still starting); start the stack with: make stack-up"
    ws="$(printf '%s' "$HTTP_BODY" | json_get 'd["workspaces"][0]["id"]')"
    [ -n "$ws" ] || die "no workspace found at $mgmt/api/workspaces (HTTP $HTTP_STATUS); set WORKSPACE_ID"
  fi
  base="$mgmt/api/workspaces/$ws/multi-agentic-systems"
  http_call POST "$base" --data-binary "@$file" ||
    die "could not reach the management API at $mgmt (not running, or still starting); start the stack with: make stack-up"
  case "$HTTP_STATUS" in
    2??)
      echo "created MAS '$name' (id $(printf '%s' "$HTTP_BODY" | json_get 'd["id"]')) in workspace $ws"
      return 0
      ;;
    409)
      [ -n "${MAS_UPDATE:-}" ] ||
        die "a MAS named '$name' already exists in workspace $ws; rerun with MAS_UPDATE=1 to update it"
      http_call GET "$base" || die "could not list the MAS in workspace $ws"
      id="$(printf '%s' "$HTTP_BODY" | NAME="$name" json_get '[s["id"] for s in d["systems"] if s["name"] == __import__("os").environ["NAME"]][0]')"
      [ -n "$id" ] || die "no MAS named '$name' found in workspace $ws (HTTP $HTTP_STATUS)"
      http_call PUT "$base/$id" --data-binary "@$file" || die "could not update MAS $id"
      case "$HTTP_STATUS" in
        2??) echo "updated MAS '$name' (id $id) in workspace $ws" ;;
        *) die "updating MAS $id failed with HTTP $HTTP_STATUS: $(printf '%s' "$HTTP_BODY" | json_get 'd["detail"]')" ;;
      esac
      ;;
    *)
      die "creating the MAS failed with HTTP $HTTP_STATUS: $(printf '%s' "$HTTP_BODY" | json_get 'd["detail"]')"
      ;;
  esac
}

cmd_build_ce() {
  check_submodules
  check_registry_credentials
  check_compose_version
  compose build ioc-ce-security-detections
}

cmd_down() {
  compose down --remove-orphans
}

cmd_clean() {
  compose down --remove-orphans --volumes
}

case "${1:-}" in
  setup) cmd_setup ;;
  up) cmd_up ;;
  build-ce) cmd_build_ce ;;
  down) cmd_down ;;
  clean) cmd_clean ;;
  experiment) cmd_experiment ;;
  store-query) cmd_store_query ;;
  mas-onboard) cmd_mas_onboard ;;
  *) die "usage: stack.sh {setup|up|build-ce|down|clean|experiment|store-query|mas-onboard}" ;;
esac
