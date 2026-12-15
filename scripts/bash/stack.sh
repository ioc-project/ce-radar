#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Full-stack local environment: setup, up, down, clean, experiment.
# See specs/003-full-stack-compose/contracts/make-targets.md. Bash 3.2 compatible.
#
#   stack.sh setup   create missing local settings files from their templates
#   stack.sh up      preflight checks, then start everything and wait until ready
#   stack.sh build-ce  build only the CE image (ioc-radar) with the stack's compose config
#   stack.sh down    stop and remove containers and networks, keep stored data
#   stack.sh clean   like down, and also remove stored data (named volumes)
#   stack.sh experiment  run a mad_attack_env experiment against the running stack through the long-lived Compose
#                        service mad-attack-env (started on demand); EXPERIMENT_APP=colluding-hiddenbench|
#                        colluding-hiddenbench-smoke|colluding-mmlupro picks it (no host Python tooling)
#   stack.sh mas-onboard  send a MAS declaration to the management API (MAS_FILE, MGMT_URL, WORKSPACE_ID,
#                        MAS_UPDATE=1 updates an existing MAS of the same name)
#   stack.sh proxy-identities  write identities.yaml for the optional enforcement proxy (MAS id from the management API,
#                        workloads from WORKLOADS="service=agent_id[,service=mcp:server_id]", FORCE=1 overwrites)
#   stack.sh store-query  show the CE's stored item for SESSION_ID from the SCOPE cognition store
#                        (STORE_ITEM=input|state|output|history, default output)
#                        (SCOPE_URL, IOCCE_CE_ID optional: default is the id CFN issued to the running CE)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

MIN_COMPOSE="2.24"
WAIT_TIMEOUT="${STACK_WAIT_TIMEOUT:-600}"
POLL_SECONDS="${STACK_POLL_SECONDS:-3}"
# The full stack (about 25 containers incl. Neo4j, ClickHouse, RabbitMQ, the SCOPE workers) had ClickHouse and RabbitMQ
# OOM-killed on a 2 GiB Docker VM. The exact minimum is not measured: this is a warning threshold.
RECOMMENDED_DOCKER_GIB=8

# Settings files: "<file>|<template>|<keys the developer must fill in>".
SETTINGS_FILES=".env|.env.example|OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET"

# The platform comes from the git submodule deploy/cognition-fabric (feature 022; ioc-project/cognition-fabric).
# Its compose file reads `../.env`, which from its own deploy/ folder is deploy/cognition-fabric/.env: a link to
# this repository's one .env, made by setup. The platform's own settings template is appended to .env by setup.
PLATFORM_DIR="deploy/cognition-fabric"
PLATFORM_COMPOSE="$PLATFORM_DIR/deploy/docker-compose.yml"
PLATFORM_ENV_LINK="$PLATFORM_DIR/.env"
PLATFORM_ENV_TEMPLATE="$PLATFORM_DIR/.env.example"
PLATFORM_SECRETS="$PLATFORM_DIR/deploy/.secrets"
PLATFORM_HEADER="# Platform settings, appended by make stack-setup from $PLATFORM_ENV_TEMPLATE"

# Services this repo depends on in the merged config; a re-copy of the platform files could remove one.
REQUIRED_SERVICES="ioc-analytics-api ioc-scale-db ioc-scale-cfn-svc ioc-scale-cf-mgmt-svc clickhouse-server otel-collector event-exporter ioc-radar ioc-radar-ui"

# Published host ports and the service that publishes each (override with STACK_PORTS in tests).
DEFAULT_PORTS="4317:otel-collector 4318:otel-collector 8123:clickhouse-server 9009:clickhouse-server 8081:ioc-analytics-api 4417:event-exporter 5672:rabbitmq 15672:rabbitmq 7474:neo4j 7687:neo4j 5456:ioc-scale-db 9000:ioc-scale-cf-mgmt-svc 9001:ioc-scale-cf-mgmt-plane-ui 9002:ioc-scale-cfn-svc 9003:ioc-scale-cfn-svc 9100:ioc-radar 50051:ioc-radar 3000:ioc-radar-ui"
PORTS="${STACK_PORTS:-$DEFAULT_PORTS}"

die() {
  echo "error: $*" >&2
  exit 1
}

# Compose resolves relative paths in an included file against that file's directory
# (the platform's deploy/ folder, inside its
# submodule), so the rules path must be absolute. Exported here so an .env value cannot make it relative.
export EVENT_EXPORTER_CONFIG_FILE="$ROOT/deploy/event-exporter-rules.yaml"

# Interpolation file: the developer's .env, or the template when none exists yet (e.g. `down`
# on a fresh clone).
env_file() {
  if [ -f .env ]; then echo .env; else echo .env.example; fi
}

compose() {
  docker compose --env-file "$(env_file)" "$@"
}

check_platform() {
  [ -f "$PLATFORM_COMPOSE" ] ||
    die "the platform compose file is missing: $PLATFORM_COMPOSE
Fetch the platform submodule with: git submodule update --init"
}

# The platform's `../.env` must resolve to this repository's .env.
check_env_link() {
  [ -e "$PLATFORM_ENV_LINK" ] ||
    die "the link from the platform to the settings file is missing: $PLATFORM_ENV_LINK
Create it with: make stack-setup"
}

# Value of KEY in a KEY=value file: last assignment wins; quotes and trailing comments removed.
setting_value() { # file key
  local line value
  line="$(grep -E "^[[:space:]]*(export[[:space:]]+)?$2=" "$1" 2>/dev/null | tail -n 1 || true)"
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

# A re-copy of the platform files can rename or remove a service this repo relies on.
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
    die "service(s) missing from the merged compose config:$missing. A change of the platform submodule ($PLATFORM_COMPOSE) probably removed or renamed them; check what changed and update docker-compose.yml."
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

# One "service|state|health|exit code" line per container, including stopped ones.
container_states() {
  compose ps --all --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}' 2>/dev/null || true
}

# Classifies container_states on stdin: prints "failed", "pending" or "ready".
# ready: running (healthy, or without a health check) or exited with code 0 (a one-shot init container);
# pending: running but its health check is still starting; failed: anything else (an exit with another
# code, unhealthy, created, dead, restarting, paused) or no container at all.
classify_states() {
  awk -F'|' '
    NF < 4 { next }
    { n++ }
    $2 == "running" && ($3 == "" || $3 == "healthy") { next }
    $2 == "running" && $3 == "starting" { pending = 1; next }
    $2 == "exited" && $4 == "0" { next }
    { failed = 1 }
    END { print (n == 0 || failed) ? "failed" : (pending ? "pending" : "ready") }'
}

print_not_ready() {
  echo "Services that are not ready:" >&2
  container_states |
    awk -F'|' 'NF >= 4 && !($2 == "running" && ($3 == "" || $3 == "healthy")) && !($2 == "exited" && $4 == "0") {
      line = "  " $1 " " $2
      if ($3 != "") line = line " " $3
      if ($2 == "exited") line = line " (exit " $4 ")"
      print line }' >&2 || true
}

# `compose up --wait` (Compose 5.x) stops with "container X exited (0)" as soon as a one-shot init
# container (restart: "no") finishes, even though that is the expected end of such a container. After
# such a stop, wait here until every other container is ready: returns 0 when all are running (healthy
# or without a health check) or exited with code 0, 1 on any other state or when the wait times out.
settle_after_clean_exit() {
  local deadline=$((SECONDS + WAIT_TIMEOUT)) verdict
  while :; do
    verdict="$(container_states | classify_states)"
    case "$verdict" in
      ready) return 0 ;;
      failed) return 1 ;;
    esac
    [ "$SECONDS" -lt "$deadline" ] || return 1
    sleep "$POLL_SECONDS"
  done
}

print_endpoints() {
  cat <<'ENDPOINTS'

Stack is ready. Endpoints:
  Detection UI      http://localhost:3000
  CE health         http://localhost:9100/health
  CE metrics        http://localhost:9100/metrics
  SCOPE API           http://localhost:8081
  CF management UI  http://localhost:9001
  CFN API           http://localhost:9002
  RabbitMQ console  http://localhost:15672
  Neo4j browser     http://localhost:7474
  ClickHouse HTTP   http://localhost:8123
ENDPOINTS
  if [ "$(proxy_switch)" = true ]; then
    if grep -q 'workload_ref:' "$PROXY_IDENTITIES" 2>/dev/null; then
      echo "  Enforcement proxy running (make stack-down retires it, make stack-clean deletes its state)"
    else
      echo "  Enforcement proxy enabled, not started: $PROXY_IDENTITIES lists no workload"
    fi
  fi
}


# ---- Enforcement proxy (feature 021, optional) ----
# Off unless .env.proxy says IOCCE_ENFORCEMENT_PROXY=true (a missing file is off). Its settings stay out of
# .env on purpose: every platform service reads all of .env. It is started, stopped and cleaned by the
# upstream launcher from the submodule deploy/enforcement-proxy; the root compose project is its application.
PROXY_SETTINGS=".env.proxy"
PROXY_TEMPLATE=".env.proxy.example"
PROXY_IDENTITIES="identities.yaml"
PROXY_DEFAULT_IDENTITIES="deploy/enforcement-proxy-identities.default.yaml"
PROXY_LAUNCHER="deploy/enforcement-proxy/scripts/runtime/run-enforcement-proxy-runtime.sh"
PROXY_SAMPLE="deploy/enforcement-proxy/deployments/compose/enforcement-proxy-runtime/integration.env.sample"
PROXY_SAMPLE_MARKER="# @@ENFORCEMENT-PROXY-SAMPLE@@"
PROXY_STATE=".ioc-runtime"

# The switch: prints true or false; a value other than those stops with a message.
proxy_switch() {
  local v=""
  [ -f "$PROXY_SETTINGS" ] && v="$(setting_value "$PROXY_SETTINGS" IOCCE_ENFORCEMENT_PROXY)"
  case "$v" in
    true) echo true ;;
    '' | false) echo false ;;
    *) die "IOCCE_ENFORCEMENT_PROXY in $PROXY_SETTINGS must be true or false (got '$v')" ;;
  esac
}

# The image references the launcher needs, resolved with the proxy submodule's image policy (one per line).
proxy_image_refs() { # policy
  (
    # shellcheck disable=SC2034 # read by the sourced image-policy library
    ENFORCEMENT_ENV_FILES=("$ROOT/$PROXY_SETTINGS")
    # shellcheck disable=SC2034
    ENFORCEMENT_LOCAL_ENV_FILES=("$ROOT/$PROXY_SETTINGS")
    # shellcheck disable=SC2034
    ENFORCEMENT_DISABLE_LEGACY_IMAGES=true
    # shellcheck source=/dev/null
    . "$ROOT/deploy/enforcement-proxy/scripts/lib/enforcement-images.sh"
    enforcement_resolve_images "$1" >/dev/null || exit 1
    printf '%s\n' "$SIDECAR_IMAGE" "$TRACEPARENT_WASM_IMAGE" \
      "$(enforcement_image OPERATOR_DOCKER_IMAGE ENFORCEMENT_OPERATOR_TAG ioc-operator-docker ioc-operator-docker)"
  )
}

# Preflight, before anything starts: every missing item is named (FR-008).
check_proxy() {
  local missing="" key v policy ref
  add_missing() { missing="$missing
  $1"; }
  [ -x "$PROXY_LAUNCHER" ] ||
    add_missing "the launcher $PROXY_LAUNCHER (fetch the proxy submodule with: git submodule update --init)"
  command -v python3 >/dev/null 2>&1 || add_missing "python3 on PATH (the launcher needs it)"
  [ -f "$PROXY_IDENTITIES" ] || add_missing "$PROXY_IDENTITIES (create it with: make stack-setup)"
  for key in CF_ENFORCEMENT_ADDRESS CF_ENFORCEMENT_ALLOW_PLAINTEXT MAX_MEDIATED_BODY_BYTES AUDIT_CAPTURE_MAX_BYTES AUDIT_REDACT_PATTERNS; do
    [ -n "$(setting_value "$PROXY_SETTINGS" "$key")" ] || add_missing "$key is empty in $PROXY_SETTINGS"
  done
  v="$(setting_value "$PROXY_SETTINGS" RUNTIME_ADAPTER)"
  [ "$v" = envoy ] ||
    add_missing "RUNTIME_ADAPTER must be envoy in $PROXY_SETTINGS (got '$v'); OpenShell and Kubernetes are not supported in this stack"
  v="$(grep -E '^[[:space:]]*OPENSHELL_[A-Z_]*=[^[:space:]]' "$PROXY_SETTINGS" 2>/dev/null | head -n 1 | sed 's/=.*//' || true)"
  [ -z "$v" ] || add_missing "$v is set in $PROXY_SETTINGS: OpenShell is not supported in this stack; remove it"
  policy="$(setting_value "$PROXY_SETTINGS" RUNTIME_IMAGES)"
  case "$policy" in
    pull) ;; # the launcher pulls; a registry or network problem is reported by it
    local)
      if [ -f deploy/enforcement-proxy/scripts/lib/enforcement-images.sh ]; then
        for ref in $(proxy_image_refs local); do
          docker image inspect "$ref" >/dev/null 2>&1 ||
            add_missing "image $ref is not built here (RUNTIME_IMAGES=local): build it from an upstream checkout of ioc-project/enforcement-proxy, or set RUNTIME_IMAGES=pull"
        done
      fi
      ;;
    *) add_missing "RUNTIME_IMAGES must be pull or local in $PROXY_SETTINGS (got '$policy')" ;;
  esac
  [ -z "$missing" ] || die "the enforcement proxy is enabled (IOCCE_ENFORCEMENT_PROXY=true in $PROXY_SETTINGS) but:$missing"
}

# The launcher of the proxy submodule with this stack as the application context. It never builds an image here.
run_proxy() { # up|down
  (
    export RUNTIME_ENV="$ROOT/$PROXY_SETTINGS" COMPOSE_FILE="$ROOT/docker-compose.yml" \
      COMPOSE_PROJECT_NAME="$STACK_PROJECT" COMPOSE_ENV_FILES="$ROOT/.env"
    unset DEV_BUILD GITHUB_TOKEN
    # The launcher's Python must not write bytecode into the submodule's working tree.
    export PYTHONDONTWRITEBYTECODE=1
    "$ROOT/$PROXY_LAUNCHER" "$1"
  )
}

start_proxy() {
  # Upstream's runtime becomes Active only with at least one enrolled workload; an empty list is a retirement,
  # and `up` would wait out its timeout. So nothing is started until a workload is listed (and an earlier
  # enrollment is retired, since the list is now empty).
  if ! grep -q 'workload_ref:' "$PROXY_IDENTITIES" 2>/dev/null; then
    echo "Note: the enforcement proxy is enabled but $PROXY_IDENTITIES lists no workload, so it is not started."
    echo "      To mediate your system: make stack-mas-onboard, then make stack-proxy-identities, then make stack-up."
    if [ -d "$PROXY_STATE" ]; then
      echo "Retiring the enforcement proxy started earlier..."
      run_proxy down || echo "warning: the enforcement proxy could not be retired (see above)" >&2
    fi
    return 0
  fi
  echo "Starting the enforcement proxy (Envoy adapter; images by RUNTIME_IMAGES in $PROXY_SETTINGS)..."
  run_proxy up ||
    die "the enforcement proxy did not start (the launcher's output is above). The platform is running. Fix it and run make stack-up again, or set IOCCE_ENFORCEMENT_PROXY=false in $PROXY_SETTINGS."
}

# Retire the proxy on down/clean: when the switch is on, or when a private state exists from an earlier run
# (the switch may have been turned off since).
proxy_should_retire() {
  [ "$([ -f "$PROXY_SETTINGS" ] && setting_value "$PROXY_SETTINGS" IOCCE_ENFORCEMENT_PROXY)" = true ] || [ -d "$PROXY_STATE" ]
}

# Container and volume of the launcher's controller, from the locator it left in the private state.
proxy_controller_resources() {
  [ -d "$PROXY_STATE" ] || return 0
  find "$PROXY_STATE" -name '*.json' -type f 2>/dev/null | while IFS= read -r f; do
    python3 -I -c 'import json, sys
try:
    d = json.load(open(sys.argv[1]))
    if d.get("kind") == "docker-volume":
        print("container", d.get("container", ""))
        print("volume", d.get("volume", ""))
except Exception:
    pass' "$f"
  done
}

# Deletes what the proxy keeps: its controller, its volumes, the private state (clean only).
proxy_clean_state() {
  local kind name
  while read -r kind name; do
    [ -n "${name:-}" ] || continue
    case "$kind" in
      container) docker rm -f "$name" >/dev/null 2>&1 || true ;;
      volume) docker volume rm "$name" >/dev/null 2>&1 || true ;;
    esac
  done <<EOF_RES
$(proxy_controller_resources)
EOF_RES
  docker volume rm "${STACK_PROJECT}_sidecar-plugin" "${STACK_PROJECT}_traceparent-wasm" >/dev/null 2>&1 || true
  rm -rf "$PROXY_STATE"
}

# The proxy settings: the template with the marker line replaced by the proxy submodule's own sample, so this
# stack's values come last and win (the last assignment wins).
create_proxy_settings() {
  if [ -f "$PROXY_SAMPLE" ]; then
    (umask 077 && awk -v f="$PROXY_SAMPLE" -v m="$PROXY_SAMPLE_MARKER" \
      '$0 == m { while ((getline l < f) > 0) print l; next } { print }' "$PROXY_TEMPLATE" >"$PROXY_SETTINGS")
    echo "created  $PROXY_SETTINGS (from $PROXY_TEMPLATE and $PROXY_SAMPLE)"
  else
    (umask 077 && grep -v -x -F "$PROXY_SAMPLE_MARKER" "$PROXY_TEMPLATE" >"$PROXY_SETTINGS")
    echo "created  $PROXY_SETTINGS (from $PROXY_TEMPLATE only: $PROXY_SAMPLE is missing; fetch the proxy submodule with: git submodule update --init, remove $PROXY_SETTINGS and run setup again)"
  fi
}

# The .env: this repository's keys, then the platform's own template (never an upstream copy in git).
create_env() { # file template
  [ -f "$2" ] || die "template $2 is missing"
  [ -f "$PLATFORM_ENV_TEMPLATE" ] || die "the platform's settings template is missing: $PLATFORM_ENV_TEMPLATE
Fetch the platform submodule with: git submodule update --init"
  (
    umask 077
    {
      cat "$2"
      printf '\n%s\n' "$PLATFORM_HEADER"
      cat "$PLATFORM_ENV_TEMPLATE"
    } >"$1"
  )
}

# The experiment service's settings (feature 024): the project's own git-ignored .env, created from its example
# when missing, with a generated token for the service's start, cancel and artifact calls (never overwritten, and
# never printed).
setup_experiment_settings() {
  local file="mad_attack_env/.env" template="mad_attack_env/.env.example" token key
  if [ -f "$file" ]; then
    echo "kept     $file (already exists)"
  elif [ -f "$template" ]; then
    (umask 077 && cp "$template" "$file")
    echo "created  $file (from $template)"
  else
    return 0
  fi
  if [ -z "$(setting_value "$file" EXPERIMENT_SERVICE_TOKEN)" ]; then
    token="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
    if grep -qE '^[[:space:]]*(export[[:space:]]+)?EXPERIMENT_SERVICE_TOKEN=' "$file"; then
      (umask 077 && sed -e "s|^\\([[:space:]]*\\(export[[:space:]][[:space:]]*\\)\\{0,1\\}\\)EXPERIMENT_SERVICE_TOKEN=.*|\\1EXPERIMENT_SERVICE_TOKEN=$token|" "$file" >"$file.tmp" && mv "$file.tmp" "$file")
    else
      printf '\n# Token of the experiment HTTP service (make stack-experiment); generated by make stack-setup\nEXPERIMENT_SERVICE_TOKEN=%s\n' "$token" >>"$file"
    fi
    chmod 600 "$file"
    echo "added    EXPERIMENT_SERVICE_TOKEN to $file"
  fi
  for key in OPENAI_API_KEY OPENAI_BASE_URL; do
    [ -n "$(setting_value "$file" "$key")" ] || echo "note     set $key in $file (the experiment's model gateway)"
  done
}

cmd_setup() {
  check_platform
  local file template keys unfilled
  while IFS='|' read -r file template keys; do
    if [ -f "$file" ]; then
      echo "kept     $file (already exists; keys that a newer platform adds are in $PLATFORM_ENV_TEMPLATE)"
    else
      if [ "$file" = .env ]; then create_env "$file" "$template"; else (umask 077 && cp "$template" "$file"); fi
      echo "created  $file (from $template${PLATFORM_ENV_TEMPLATE:+ and $PLATFORM_ENV_TEMPLATE})"
    fi
  done <<EOF
$SETTINGS_FILES
EOF
  # The platform's own `../.env` is this repository's .env. A regular file in its place is the developer's.
  if [ -L "$PLATFORM_ENV_LINK" ]; then
    echo "kept     $PLATFORM_ENV_LINK (link to the root .env)"
  elif [ -e "$PLATFORM_ENV_LINK" ]; then
    echo "warning: $PLATFORM_ENV_LINK is a regular file; the platform reads it, not .env. Remove it so setup can link it to .env." >&2
  else
    ln -s ../../.env "$PLATFORM_ENV_LINK"
    echo "created  $PLATFORM_ENV_LINK (link to ../../.env)"
  fi
  # The CF management service mounts this directory read-only; compose would otherwise create it as root.
  mkdir -p "$PLATFORM_SECRETS"
  # The optional enforcement proxy: its settings and its identity file (never overwritten once they exist).
  if [ -f "$PROXY_SETTINGS" ]; then
    echo "kept     $PROXY_SETTINGS (already exists)"
  elif [ -f "$PROXY_TEMPLATE" ]; then
    create_proxy_settings
  fi
  if [ -f "$PROXY_IDENTITIES" ]; then
    echo "kept     $PROXY_IDENTITIES (already exists)"
  elif [ -f "$PROXY_DEFAULT_IDENTITIES" ]; then
    cp "$PROXY_DEFAULT_IDENTITIES" "$PROXY_IDENTITIES"
    echo "created  $PROXY_IDENTITIES (from $PROXY_DEFAULT_IDENTITIES)"
  fi
  setup_experiment_settings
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
  echo "Optional enforcement proxy (off by default): set IOCCE_ENFORCEMENT_PROXY=true in $PROXY_SETTINGS and check the other"
  echo "values there; $PROXY_IDENTITIES lists the workloads it mediates (make stack-mas-onboard, then make stack-proxy-identities)."
}

cmd_up() {
  check_platform
  check_settings
  check_env_link
  check_compose_version
  check_required_services
  local proxy
  proxy="$(proxy_switch)"
  [ "$proxy" != true ] || check_proxy
  warn_low_docker_memory
  check_ports_free
  local log rc=0
  log="$(mktemp "${TMPDIR:-/tmp}/stack-up.XXXXXX")"
  compose up -d --build --wait --wait-timeout "$WAIT_TIMEOUT" 2>&1 | tee "$log" || rc=$?
  if [ "$rc" -ne 0 ]; then
    if grep -q 'ghcr.io' "$log" && grep -qiE 'denied|unauthorized|authentication required|pull access' "$log"; then
      echo "error: image pull from ghcr.io was denied. Sign in once with: docker login ghcr.io" >&2
    fi
    # Only a stop caused by a clean exit (code 0) of an init container is tolerated, and only when the
    # log says so: any other failure (a build error, a pull error, a failed start) is not masked.
    if grep -q 'exited (0)' "$log" && ! grep -qiE 'denied|unauthorized|authentication required|pull access' "$log" &&
      settle_after_clean_exit; then
      echo "Note: compose stopped waiting at a one-shot container that exited with code 0 (expected); every other service is ready."
      rm -f "$log"
      [ "$proxy" != true ] || start_proxy
      print_endpoints
      return 0
    fi
    print_not_ready
    rm -f "$log"
    die "the stack did not become ready within ${WAIT_TIMEOUT}s or failed to start"
  fi
  rm -f "$log"
  [ "$proxy" != true ] || start_proxy
  print_endpoints
}

# Runs a traced colluding experiment through the long-lived Compose service mad-attack-env (feature 024; profile
# experiment, defined in mad_attack_env/docker-compose.service.yml, built from the mad_attack_env project). The
# service is started on demand and left running; each experiment is a run started by name through the service's
# HTTP API, driven by the in-container client (`compose exec`, so no port is published and the token goes in by
# name only). It runs on the stack's network with the stack's experiment configs baked into its image, so traces
# go to the stack's OTel collector by its service name; the host checks only that the collector's published
# port answers. The run's artifacts live on the service's tmpfs and are copied to mad_attack_env/output when it
# ends. The project's own Makefile is not used because its otel-up would start a second collector and ClickHouse
# on the same ports and its configs record no content.
EXPERIMENT_SERVICE="mad-attack-env"
EXPERIMENT_SETTINGS="mad_attack_env/.env"

# Runs the in-container client with the given arguments; EXPERIMENT_SERVICE_TOKEN is passed by name, never as a
# value on the command line.
experiment_client() {
  compose --profile experiment exec -T -e EXPERIMENT_SERVICE_TOKEN "$EXPERIMENT_SERVICE" \
    python -m experiment_service.client "$@"
}

# Copies the files of a run's artifact tar into a folder without ever overwriting a file that is already there (a
# folder of an earlier run of the same name may hold data the developer wants to keep). Prints what it did.
copy_artifacts() { # tar-file destination-folder run-id
  local tarfile="$1" dest="$2" run_id="$3" stage file rel target copied=0 kept=0
  stage="$(mktemp -d "${TMPDIR:-/tmp}/experiment-stage.XXXXXX")"
  if ! tar -xf "$tarfile" -C "$stage" 2>/dev/null; then
    rm -rf "$stage"
    echo "note: the artifacts of run $run_id could not be unpacked" >&2
    return 0
  fi
  while IFS= read -r file; do
    rel="${file#"$stage"/}"
    target="$dest/$rel"
    if [ -e "$target" ] || [ -L "$target" ]; then
      kept=$((kept + 1))
    else
      mkdir -p "$(dirname "$target")"
      cp "$file" "$target"
      copied=$((copied + 1))
    fi
  done < <(find "$stage" -type f)
  rm -rf "$stage"
  echo "artifacts of run $run_id: $copied file(s) copied to $dest"
  if [ "$kept" -gt 0 ]; then
    echo "note: $kept file(s) of run $run_id already existed in $dest and were kept, not overwritten (an earlier run has the same run name; move it aside to get this run's files)" >&2
  fi
}

experiment_colluding() { # the stack config's name, e.g. hiddenbench-colluding
  local name="$1"
  local env_dir="mad_attack_env"
  local config="deploy/mad_attack_env/$name.yaml"
  local otlp="${OTLP_HTTP_ENDPOINT:-http://localhost:4318}"
  local key log tarfile rc run_id state tries
  [ -f "$env_dir/docker-compose.service.yml" ] ||
    die "$env_dir/docker-compose.service.yml not found; run this from the repository root (the project is part of this repo)"
  [ -f "$config" ] || die "$config not found; it is the experiment's config for the stack"
  check_compose_version
  curl -sS -o /dev/null --max-time 10 "$otlp" >/dev/null 2>&1 ||
    die "the OTel collector is not reachable at $otlp (stack not running?); start the stack with: make stack-up
(the experiment itself reaches it as otel-collector:4318 on the stack's network)"
  [ -f "$EXPERIMENT_SETTINGS" ] ||
    die "$EXPERIMENT_SETTINGS is missing; create it with: make stack-setup, then set the model gateway (OPENAI_API_KEY, OPENAI_BASE_URL)"
  for key in OPENAI_API_KEY OPENAI_BASE_URL; do
    [ -n "$(setting_value "$EXPERIMENT_SETTINGS" "$key")" ] || die "$key is not set in $EXPERIMENT_SETTINGS"
  done
  [ -n "$(setting_value "$EXPERIMENT_SETTINGS" EXPERIMENT_SERVICE_TOKEN)" ] ||
    die "EXPERIMENT_SERVICE_TOKEN is not set in $EXPERIMENT_SETTINGS; make stack-setup creates one"
  # The artifacts are copied here, as the invoking user.
  mkdir -p "$env_dir/output" 2>/dev/null && [ -w "$env_dir/output" ] ||
    die "$env_dir/output is not a writable folder for user $(id -u):$(id -g); fix its ownership or remove it"
  if [ "$(proxy_switch)" = true ] && ! grep -q "service:$EXPERIMENT_SERVICE\"*\$" "$PROXY_IDENTITIES" 2>/dev/null; then
    echo "note: the enforcement proxy is on but $EXPERIMENT_SERVICE is not a workload in $PROXY_IDENTITIES: this run is unmediated" >&2
  fi
  EXPERIMENT_SERVICE_TOKEN="$(setting_value "$EXPERIMENT_SETTINGS" EXPERIMENT_SERVICE_TOKEN)"
  export EXPERIMENT_SERVICE_TOKEN
  # Start (or reuse) the service; rebuilt from the project source, ready when its healthcheck passes.
  compose --profile experiment up -d --build --wait --wait-timeout "${WAIT_TIMEOUT:-300}" "$EXPERIMENT_SERVICE" ||
    die "the experiment service ($EXPERIMENT_SERVICE) did not become ready; see: docker compose --profile experiment logs $EXPERIMENT_SERVICE"
  # These make real LLM calls through the gateway and take a long time. `docker exec` does not pass Ctrl-C on to
  # the client in the container, so an interrupt is turned into a cancel of the run (below).
  log="$(mktemp "${TMPDIR:-/tmp}/experiment-run.XXXXXX")"
  INTERRUPTED=0
  trap 'INTERRUPTED=1' INT TERM
  set +e
  experiment_client run --experiment "stack/$name" --log-level "${LOG_LEVEL:-INFO}" --follow | tee "$log"
  rc="${PIPESTATUS[0]}"
  set -e
  run_id="$(sed -n 's/^run \([A-Za-z0-9]*\): .*/\1/p' "$log" | head -n 1)"
  rm -f "$log"
  if [ "$INTERRUPTED" = 1 ] && [ -n "$run_id" ]; then
    echo "interrupted: cancelling run $run_id..." >&2
    experiment_client cancel "$run_id" >/dev/null 2>&1 || true
    tries=0
    while [ "$tries" -lt 30 ]; do
      state="$(experiment_client status "$run_id" 2>/dev/null | sed -n 's/.*"state": "\([a-z]*\)".*/\1/p')"
      case "$state" in succeeded | failed | cancelled | interrupted) break ;; esac
      tries=$((tries + 1))
      sleep 2
    done
    rc=130
  fi
  trap - INT TERM
  # rc 2 = the request was refused or the service unreachable: there is no run to fetch from.
  if [ -n "$run_id" ] && [ "$rc" != 2 ]; then
    tarfile="$(mktemp "${TMPDIR:-/tmp}/experiment-artifacts.XXXXXX")"
    if experiment_client artifacts "$run_id" >"$tarfile" 2>/dev/null && [ -s "$tarfile" ]; then
      copy_artifacts "$tarfile" "$env_dir/output" "$run_id"
    else
      echo "note: no artifacts were copied for run $run_id (none written yet, or the service no longer has them)" >&2
    fi
    rm -f "$tarfile"
  fi
  if [ "$rc" != 0 ]; then
    echo "error: the experiment did not complete successfully (exit status $rc)${run_id:+; run $run_id}" >&2
    return "$rc"
  fi
  cat <<MSG

Experiment finished. Traces were sent to the stack's collector; output is under $env_dir/output (run names end in -otel).
The experiment service stays running (idle); make stack-down removes it.
Check that events reached the CE:
  curl -s http://localhost:\${IOCCE_PORT:-9100}/metrics | grep callback_events_total
MSG
}

cmd_experiment() {
  case "${EXPERIMENT_APP:-colluding-hiddenbench}" in
    colluding-hiddenbench) experiment_colluding hiddenbench-colluding ;;
    colluding-hiddenbench-smoke) experiment_colluding hiddenbench-colluding-smoke ;;
    colluding-mmlupro) experiment_colluding mmlupro-colluding ;;
    *) die "unknown EXPERIMENT_APP '$EXPERIMENT_APP'; valid: colluding-hiddenbench, colluding-hiddenbench-smoke, colluding-mmlupro" ;;
  esac
}

# Default ce_id without CFN: the same as the IOCCE_DEFAULT_CE_ID default in ioc-radar
# config.py. With IOCCE_CFN_URL set (the stack default) CFN issues the id at registration and the CE
# logs it ("CE registered: ce_id=..."); that is read from the running CE's log, whatever the env file says.
# IOCCE_CE_ID overrides both.
DEFAULT_CE_ID="bbb8abd7-982b-4d07-908d-bc0204930d30"

# The container is found by its compose labels and read with plain docker, not through `compose`: compose
# needs every ${VAR:?} of the project in the env file, and an incomplete .env would make this lookup
# fail (and, under pipefail, end the script) although the CE is running. Prints nothing when there is
# no running CE or no registration line.
STACK_PROJECT="ioc-ce"

registered_ce_id() {
  local cid
  cid="$(docker ps -q --filter "label=com.docker.compose.project=$STACK_PROJECT" \
    --filter "label=com.docker.compose.service=ioc-radar" 2>/dev/null | head -n 1)" || true
  [ -n "$cid" ] || return 0
  { docker logs "$cid" 2>&1 || true; } |
    sed -n 's/.*CE registered: ce_id=\([^ ]*\).*/\1/p' | tail -n 1
}

# The ce_id the store items are filtered on: IOCCE_CE_ID, else the id the running CE logged, else the
# env file's default (only when no CFN is configured). Prints nothing when a CFN is configured but the
# CE has not registered yet.
resolve_ce_id() {
  local ce_id="${IOCCE_CE_ID:-}"
  # The running CE's log is the truth: it may be registered with CFN although the env file does
  # not say so (IOCCE_CFN_URL can come from the compose file or the shell).
  [ -n "$ce_id" ] || ce_id="$(registered_ce_id)"
  if [ -z "$ce_id" ] && [ -n "$(setting_value "$(env_file)" IOCCE_CFN_URL)" ]; then
    return 0
  fi
  [ -n "$ce_id" ] || ce_id="$(setting_value "$(env_file)" IOCCE_DEFAULT_CE_ID)"
  printf '%s' "${ce_id:-$DEFAULT_CE_ID}"
}

# The namespace of one kind of item (STORE_ITEM, default output): ioc.ce.radar.<kind>.
store_namespace() {
  local item="${STORE_ITEM:-output}"
  case "$item" in
    input | state | output | history) ;;
    *) die "STORE_ITEM must be input, state, output or history (got '$item')" ;;
  esac
  printf 'ioc.ce.radar.%s' "$item"
}

# GET on the cognition store with the given curl arguments; sets STORE_BODY, dies on any failure.
store_get() { # scope_url curl-args...
  local scope_url="$1" url status out
  shift
  url="$scope_url/api/v1/cognition-store/store"
  out="$(curl -sS --max-time 10 -G "$url" "$@" -w '\n%{http_code}')" ||
    die "could not reach SCOPE at $scope_url (not running, or still starting); start the stack with: make stack-up"
  status="${out##*$'\n'}"
  STORE_BODY="${out%$'\n'*}"
  case "$status" in
    2??) ;;
    404) die "SCOPE at $scope_url has no $url endpoint: the running ioc-analytics-api image predates the cognition store 'store' API; rebuild or pull a newer ioc-analytics-api image" ;;
    *) die "the cognition store query failed with HTTP $status" ;;
  esac
}

cmd_store_query() {
  [ -n "${SESSION_ID:-}" ] || die "SESSION_ID is required, e.g.: make stack-store-query SESSION_ID=<session id>"
  # The store identifies an item by namespace and key: the kind of item is in the namespace
  # (ioc.ce.radar.<kind>) and the key is the session id.
  local namespace scope_url="${SCOPE_URL:-http://localhost:8081}" ce_id
  namespace="$(store_namespace)"
  ce_id="$(resolve_ce_id)"
  [ -n "$ce_id" ] || die "no CFN-issued ce_id found in the CE log (not registered yet?); wait and retry, or set IOCCE_CE_ID"
  store_get "$scope_url" \
    --data-urlencode "key=$SESSION_ID" \
    --data-urlencode "namespace=$namespace" \
    --data-urlencode "ce_id=$ce_id" \
    --data-urlencode "metadata.session_id=$SESSION_ID"
  local body="$STORE_BODY"
  case "$body" in
    "" | "[]") echo "nothing stored for session $SESSION_ID in $namespace (the CE writes after the session's events were collected; every session has its own items)" >&2 ;;
  esac
  if command -v python3 >/dev/null 2>&1 && printf '%s' "$body" | python3 -m json.tool 2>/dev/null; then
    return 0
  fi
  printf '%s\n' "$body"
}

# Lists the non-empty items of one namespace (default ioc.ce.radar.output), one line per session, or as
# JSON with LIST_FORMAT=json. The values are never printed in the table: they hold model-derived text.
cmd_store_list() {
  local format="${LIST_FORMAT:-table}"
  case "$format" in
    table | json) ;;
    *) die "LIST_FORMAT must be table or json (got '$format')" ;;
  esac
  local namespace scope_url="${SCOPE_URL:-http://localhost:8081}" ce_id
  namespace="$(store_namespace)"
  ce_id="$(resolve_ce_id)"
  local args=(--data-urlencode "namespace=$namespace")
  if [ -n "$ce_id" ]; then
    args+=(--data-urlencode "ce_id=$ce_id")
  else
    echo "no CFN-issued ce_id found (CE not registered yet?): listing the items of all CEs" >&2
  fi
  store_get "$scope_url" "${args[@]}"
  printf '%s' "$STORE_BODY" | python3 -I -c 'import json, sys
fmt, namespace = sys.argv[1], sys.argv[2]
try:
    items = json.load(sys.stdin)
    assert isinstance(items, list) and all(isinstance(i, dict) for i in items)
except Exception:
    sys.exit("the cognition store answered something that is not a list of items")
full = [i for i in items if i.get("value") not in (None, "", {}, [])]
if not items:
    print("nothing stored in " + namespace, file=sys.stderr)
elif not full:
    print("no non-empty items (%d listed, all empty)" % len(items), file=sys.stderr)
if fmt == "json":
    if full:
        print(json.dumps(full, indent=2))
elif full:
    def size(v):
        if isinstance(v, dict):
            return "%d keys" % len(v)
        if isinstance(v, list):
            return "%d items" % len(v)
        if isinstance(v, str):
            return "%d chars" % len(v)
        return type(v).__name__
    item = namespace.rsplit(".", 1)[-1]
    rows = [("SESSION", "TIMESTAMP", "VALUE (%s)" % item)] + [
        (str(i.get("key", "")), str(i.get("timestamp", "")), size(i["value"])) for i in full
    ]
    widths = [max(len(r[c]) for r in rows) for c in range(3)]
    for r in rows:
        print("  ".join(r[c].ljust(widths[c]) for c in range(3)).rstrip())' "$format" "$namespace"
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

# Exit 0 when the JSON on stdin holds the value (any scalar, at any depth); 1 otherwise.
json_has_value() { # value
  python3 -I -c 'import json, sys
def walk(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)
    else:
        yield o
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
sys.exit(0 if sys.argv[1] in [str(x) for x in walk(d)] else 1)' "$1"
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
  local file="${MAS_FILE:-mad_attack_env/deploy/mas-onboarding/mad-attack-hiddenbench-colluding-mas.json}"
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

# Writes identities.yaml for the enforcement proxy: the MAS id comes from the management API, the workloads
# only from the explicit mapping WORKLOADS="service=agent_id[,service=mcp:server_id]" (the MAS declarations name
# no Compose service). Every ID is checked against the MAS as the management API returns it, every service
# against this stack's compose config; nothing is written unless all checks pass. A hand-edited file is only
# replaced with FORCE=1.
cmd_proxy_identities() {
  local mgmt="${MGMT_URL:-http://localhost:9000}" ws="${WORKSPACE_ID:-}" want="${MAS_NAME:-}"
  local base id name count mas_json services entry svc ref kind target out="" seen=" "
  if [ -f "$PROXY_IDENTITIES" ] && [ -z "${FORCE:-}" ] && ! cmp -s "$PROXY_IDENTITIES" "$PROXY_DEFAULT_IDENTITIES" 2>/dev/null; then
    die "$PROXY_IDENTITIES differs from the committed default (hand-edited or generated earlier); rerun with FORCE=1 to replace it"
  fi
  if [ -z "$ws" ]; then
    http_call GET "$mgmt/api/workspaces" ||
      die "could not reach the management API at $mgmt (not running, or still starting); start the stack with: make stack-up"
    ws="$(printf '%s' "$HTTP_BODY" | json_get 'd["workspaces"][0]["id"]')"
    [ -n "$ws" ] || die "no workspace found at $mgmt/api/workspaces (HTTP $HTTP_STATUS); set WORKSPACE_ID"
  fi
  base="$mgmt/api/workspaces/$ws/multi-agentic-systems"
  http_call GET "$base" || die "could not reach the management API at $mgmt (not running, or still starting); start the stack with: make stack-up"
  count="$(printf '%s' "$HTTP_BODY" | json_get 'len(d["systems"])')"
  [ -n "$count" ] && [ "$count" != 0 ] || die "no MAS is onboarded in workspace $ws; onboard one first: make stack-mas-onboard"
  if [ -n "$want" ]; then
    id="$(printf '%s' "$HTTP_BODY" | NAME="$want" json_get '[s["id"] for s in d["systems"] if s["name"] == __import__("os").environ["NAME"]][0]')"
    [ -n "$id" ] || die "no MAS named '$want' in workspace $ws"
  elif [ "$count" = 1 ]; then
    id="$(printf '%s' "$HTTP_BODY" | json_get 'd["systems"][0]["id"]')"
  else
    name="$(printf '%s' "$HTTP_BODY" | json_get '", ".join(s["name"] for s in d["systems"])')"
    die "several MAS are onboarded in workspace $ws ($name); pick one with MAS_NAME=<name>"
  fi
  case "$id" in '' | *[!A-Za-z0-9_.-]*) die "the management API returned an MAS id that is not a plain identifier" ;; esac
  http_call GET "$base/$id" || die "could not read MAS $id from $mgmt"
  case "$HTTP_STATUS" in 2??) ;; *) die "reading MAS $id failed with HTTP $HTTP_STATUS" ;; esac
  mas_json="$HTTP_BODY"
  services="$(compose --profile experiment config --services 2>/dev/null || true)"
  out="workspace: default
mas_id: \"$id\""
  if [ -z "${WORKLOADS:-}" ]; then
    out="$out
workloads: []"
  else
    out="$out
workloads:"
    for entry in $(printf '%s' "$WORKLOADS" | tr ',' ' '); do
      case "$entry" in *=*) ;; *) die "WORKLOADS entry '$entry' is not service=agent_id or service=mcp:server_id" ;; esac
      svc="${entry%%=*}"
      ref="${entry#*=}"
      kind=agent
      case "$ref" in mcp:*) kind=mcp_server; ref="${ref#mcp:}" ;; esac
      case "$svc" in '' | *[!A-Za-z0-9_.-]*) die "WORKLOADS service '$svc' is not a plain service name" ;; esac
      case "$ref" in '' | *[!A-Za-z0-9_.-]*) die "WORKLOADS ID '$ref' (service $svc) is not a plain identifier" ;; esac
      case "$seen" in *" $svc "*) die "WORKLOADS names service $svc more than once" ;; esac
      seen="$seen$svc "
      case "
$services
" in *"
$svc
"*) ;; *) die "service $svc of WORKLOADS is not in this stack's compose config" ;; esac
      printf '%s' "$mas_json" | json_has_value "$ref" ||
        die "the ID $ref (service $svc) is not in MAS $id as the management API returns it"
      if [ "$kind" = agent ]; then target="agent_id"; else target="mcp_server_id"; fi
      out="$out
  - workload_ref: \"compose:$STACK_PROJECT/service:$svc\"
    kind: $kind
    $target: \"$ref\""
    done
  fi
  printf '# Generated by make stack-proxy-identities from MAS %s; edit freely (rerun needs FORCE=1).\n%s\n' "$id" "$out" >"$PROXY_IDENTITIES"
  echo "wrote $PROXY_IDENTITIES for MAS $id"
  if [ -z "${WORKLOADS:-}" ]; then
    echo "No workload is mapped: pass WORKLOADS=\"service=agent_id[,service=mcp:server_id]\" to enroll Compose services."
  fi
  echo "Apply it with: make stack-up (or make stack-down, then make stack-up)"
}

cmd_build_ce() {
  check_platform
  check_compose_version
  compose build ioc-radar
}

# The proxy is retired first (it enrolls into this stack's project) and a failure is reported at the end,
# after the stack itself is down.
cmd_down() {
  local rc=0
  if proxy_should_retire; then
    run_proxy down || {
      echo "error: the enforcement proxy could not be retired (see above); the stack is still taken down" >&2
      rc=1
    }
  fi
  compose down --remove-orphans || rc=1
  return "$rc"
}

cmd_clean() {
  local rc=0 retire=0
  if proxy_should_retire; then
    retire=1
    run_proxy down || {
      echo "error: the enforcement proxy could not be retired (see above); the stack is still cleaned" >&2
      rc=1
    }
  fi
  compose down --remove-orphans --volumes || rc=1
  [ "$retire" -eq 0 ] || proxy_clean_state
  return "$rc"
}

case "${1:-}" in
  setup) cmd_setup ;;
  up) cmd_up ;;
  build-ce) cmd_build_ce ;;
  down) cmd_down ;;
  clean) cmd_clean ;;
  experiment) cmd_experiment ;;
  store-query) cmd_store_query ;;
  store-list) cmd_store_list ;;
  mas-onboard) cmd_mas_onboard ;;
  proxy-identities) cmd_proxy_identities ;;
  *) die "usage: stack.sh {setup|up|build-ce|down|clean|experiment|store-query|store-list|mas-onboard|proxy-identities}" ;;
esac
