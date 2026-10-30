#!/usr/bin/env bash
# Full-stack local environment: setup, up, down, clean, experiment.
# See specs/003-full-stack-compose/contracts/make-targets.md. Bash 3.2 compatible.
#
#   stack.sh setup   create missing local settings files from their templates
#   stack.sh up      preflight checks, then start everything and wait until ready
#   stack.sh down    stop and remove containers and networks, keep stored data
#   stack.sh clean   like down, and also remove stored data (named volumes)
#   stack.sh experiment  run the sample app's experiments against the running stack
#                        (APP_URL, EXPERIMENT_COALITION=<name>|all, EXPERIMENT_ARGS)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

MIN_COMPOSE="2.24"
WAIT_TIMEOUT=600
# The full stack (17 containers incl. Neo4j, ClickHouse, RabbitMQ) had ClickHouse and RabbitMQ
# OOM-killed on a 2 GiB Docker VM. The exact minimum is not measured: this is a warning threshold.
RECOMMENDED_DOCKER_GIB=8

# Settings files: "<file>|<template>|<keys the developer must fill in>".
SETTINGS_FILES=".env|.env.example|
ioc-scaling-oxp/.env|ioc-scaling-oxp/.env.template|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL
oxp-sample-apps/noa-trip-planner-a2a/.env|oxp-sample-apps/noa-trip-planner-a2a/.env.example|AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL"

# Submodule files that must exist (FR-012): "<submodule path>|<file inside it>".
SUBMODULE_FILES="ioc-scaling-oxp|ioc-scaling-oxp/docker-compose.yml
oxp-sample-apps|oxp-sample-apps/noa-trip-planner-a2a/docker-compose.yml"

# Services this repo depends on in the merged config; a submodule update could remove one.
REQUIRED_SERVICES="claris-api event-exporter otel-collector clickhouse-server trip-planner slim mcp-server ioc-ce-security-detections"

# Published host ports and the service that publishes each (override with STACK_PORTS in tests).
DEFAULT_PORTS="8000:trip-planner 8001:mcp-server 46357:slim 4317:otel-collector 4318:otel-collector 8123:clickhouse-server 9000:clickhouse-server 8081:claris-api 4417:event-exporter 5672:rabbitmq 15672:rabbitmq 6379:redis 7474:neo4j 7687:neo4j 9100:ioc-ce-security-detections"
PORTS="${STACK_PORTS:-$DEFAULT_PORTS}"

die() {
  echo "error: $*" >&2
  exit 1
}

# Compose resolves relative paths in an included file against that file's directory, so the
# rules file path must be absolute. Exported here so an .env value cannot make it relative.
export EVENT_EXPORTER_CONFIG_FILE="$ROOT/deploy/event-exporter-rules.yaml"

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
        '' | your-api-key-here | https://your-ai-gateway-url.com/v1) echo "$file: $key" ;;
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
  Sample app        http://localhost:8000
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
  unfilled="$(unfilled_settings)"
  echo
  if [ -n "$unfilled" ]; then
    echo "Values you still have to fill in (model gateway credentials):"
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

# Drives the running sample app with its experiment questions so the whole pipeline (OTel
# collector, event exporter, ClickHouse, the CE) receives traffic. Never starts the stack.
cmd_experiment() {
  local app_url="${APP_URL:-http://localhost:8000}"
  local app_dir="oxp-sample-apps/noa-trip-planner"
  local runner="$app_dir/experiments/run_experiment_http.py"
  local coalition="${EXPERIMENT_COALITION:-all_agents}"
  local args=() extra=()
  check_submodules
  [ -f "$runner" ] ||
    die "$runner not found. The checked-out oxp-sample-apps commit does not include the HTTP experiment runner; update the submodule to a commit that does."
  command -v uv >/dev/null 2>&1 || die "uv is required to run the experiments; install it from https://docs.astral.sh/uv/"
  curl -fsS --max-time 10 "$app_url/ready" >/dev/null 2>&1 ||
    die "the sample app is not ready at $app_url/ready (not running, or still starting); start the stack with: make stack-up, or wait and retry"
  args=(--base-url "$app_url")
  [ "$coalition" = "all" ] || args+=(--coalition "$coalition")
  if [ -n "${EXPERIMENT_ARGS:-}" ]; then
    read -r -a extra <<<"$EXPERIMENT_ARGS"
    args+=("${extra[@]}")
  fi
  # --frozen: use the submodule's uv.lock as is, never rewrite it.
  (cd "$app_dir" && uv run --frozen --group experiments -m experiments.run_experiment_http "${args[@]}")
  cat <<EOF

Experiments finished. Results: $app_dir/experiments/results/ (git-ignored)
Check that events reached the CE:
  curl -s http://localhost:\${IOCCE_PORT:-9100}/metrics | grep callback_events_total
EOF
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
  down) cmd_down ;;
  clean) cmd_clean ;;
  experiment) cmd_experiment ;;
  *) die "usage: stack.sh {setup|up|down|clean|experiment}" ;;
esac
