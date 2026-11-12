#!/usr/bin/env bash
#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Smoke tests for the full-stack environment (specs/003-full-stack-compose).
# Bash 3.2 compatible. Run: scripts/bash/test-stack.sh   (or: make test-stack)

set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PASS=0
FAIL=0
FAILED_NAMES=""

pass() { PASS=$((PASS + 1)); echo "  PASS: $1"; }
fail() {
  FAIL=$((FAIL + 1))
  FAILED_NAMES="$FAILED_NAMES
  - $1"
  echo "  FAIL: $1"
  [ -n "${2:-}" ] && echo "        $2"
}

assert_eq() { # name expected actual
  if [ "$2" = "$3" ]; then pass "$1"; else fail "$1" "expected [$2], got [$3]"; fi
}

assert_contains() { # name haystack needle
  case "$2" in *"$3"*) pass "$1" ;; *) fail "$1" "missing [$3]" ;; esac
}

assert_not_contains() { # name haystack needle
  case "$2" in *"$3"*) fail "$1" "unexpected [$3]" ;; *) pass "$1" ;; esac
}

assert_nonzero() { # name rc
  if [ "$2" -ne 0 ]; then pass "$1"; else fail "$1" "expected a non-zero exit"; fi
}

assert_same_file() { # name a b
  if cmp -s "$2" "$3"; then pass "$1"; else fail "$1" "$2 differs from $3"; fi
}

assert_mode_600() { # name path
  if [ -n "$(find "$2" -maxdepth 0 -perm 600 2>/dev/null)" ]; then pass "$1"; else fail "$1" "$2 is not mode 0600"; fi
}

assert_file() { # name path
  if [ -f "$2" ]; then pass "$1"; else fail "$1" "no such file: $2"; fi
}

# Runs a command, expects a non-zero exit and the needle in stdout+stderr.
assert_fails_naming() { # name needle command...
  local name="$1" needle="$2" out rc
  shift 2
  out="$("$@" 2>&1)"
  rc=$?
  if [ "$rc" -eq 0 ]; then
    fail "$name" "expected a non-zero exit"
  else
    assert_contains "$name" "$out" "$needle"
  fi
}

# Fixture for setup and preflight tests: scripts and template files only, never
# the submodules or the real .env files.
FIXTURE=""
new_fixture() {
  FIXTURE="$(mktemp -d "${TMPDIR:-/tmp}/stack-test.XXXXXX")"
  mkdir -p "$FIXTURE/scripts/bash" "$FIXTURE/deploy" "$FIXTURE/bin"
}
cleanup_fixture() { [ -n "$FIXTURE" ] && rm -rf "$FIXTURE"; FIXTURE=""; }

# --- config tests (run against the real tree: include paths are relative to it) ---

# The two submodule compose files require their own .env. Create them empty only
# when absent and remove exactly those on exit. Both paths are git-ignored.
CREATED_ENVS=""
ensure_submodule_envs() {
  local f
  for f in ioc-scaling-oxp/.env oxp-sample-apps/noa-trip-planner-a2a/.env; do
    if [ ! -e "$ROOT/$f" ]; then
      : >"$ROOT/$f"
      CREATED_ENVS="$CREATED_ENVS $ROOT/$f"
    fi
  done
}
remove_created_envs() {
  local f
  for f in $CREATED_ENVS; do rm -f "$f"; done
  CREATED_ENVS=""
}
trap 'cleanup_fixture; remove_created_envs' EXIT

CONFIG_JSON=""
CONFIG_ERR=""
CONFIG_RC=0
load_config() {
  [ -n "$CONFIG_JSON" ] && return 0
  ensure_submodule_envs
  CONFIG_ERR="$(mktemp "${TMPDIR:-/tmp}/stack-cfg.XXXXXX")"
  CONFIG_JSON="$(cd "$ROOT" && EVENT_EXPORTER_CONFIG_FILE="$ROOT/deploy/event-exporter-rules.yaml" \
    docker compose --env-file .env.example config --format json 2>"$CONFIG_ERR")"
  CONFIG_RC=$?
}

# Prints "key=value" lines for the facts the tests assert on.
config_facts() {
  printf '%s' "$CONFIG_JSON" | ROOT="$ROOT" python3 -I -c '
import json, os, sys
cfg = json.load(sys.stdin)
svcs = cfg.get("services", {})
print("services=" + ",".join(sorted(svcs)))
api_build = svcs.get("claris-api", {}).get("build", {})
print("api_build=" + str(api_build.get("context", "").endswith("/ioc-scaling-oxp/ioc-analytics-api")) + ":" + str(api_build.get("dockerfile")))
ports = []
for s in svcs.values():
    for p in s.get("ports", []):
        ports.append(str(p.get("published")))
print("ports_unique=" + str(len(ports) == len(set(ports))))
print("ports=" + ",".join(sorted(ports, key=int)))
app = svcs.get("trip-planner", {})
print("app_otlp=" + str(app.get("environment", {}).get("OTLP_HTTP_ENDPOINT")))
print("armcap=" + ",".join(str(svcs.get(n, {}).get("environment", {}).get("OPENSSL_armcap")) for n in ("trip-planner", "mcp-server")))
print("app_depends=" + ",".join(sorted(app.get("depends_on", {}))))
exp = svcs.get("event-exporter", {})
mounts = [(v.get("source"), v.get("target")) for v in exp.get("volumes", [])]
print("exporter_rules=" + str((os.environ["ROOT"] + "/deploy/event-exporter-rules.yaml", "/config.yaml") in mounts))
def vol_types(name):
    return ",".join(sorted("%s:%s" % (v.get("type"), v.get("target")) for v in svcs.get(name, {}).get("volumes", [])))
print("vols_neo4j=" + vol_types("neo4j"))
print("vols_postgres=" + vol_types("postgres"))
print("vols_clickhouse=" + vol_types("clickhouse-server"))
ce = svcs.get("ioc-ce-security-detections", {}).get("environment", {})
print("ce_port=" + str(ce.get("IOCCE_PORT")))
print("ce_oxp=" + str(ce.get("IOCCE_OXP_API_BASE_URL")))
for name in ("event-exporter", "claris-api", "norm", "embedding", "mce", "grouping",
             "analysis", "hierarchical-grouping", "decision-block", "stateful-eval"):
    env = svcs.get(name, {}).get("environment", {})
    # workers read CLICKHOUSE_DATABASE only through the api; assert it where set
    if name in ("event-exporter", "claris-api"):
        print("db_" + name + "=" + str(env.get("CLICKHOUSE_DATABASE")))
'
}

fact() { config_facts | awk -F= -v k="$1" '$1 == k {sub(/^[^=]*=/, ""); print}'; }

test_10_config_valid() {
  load_config
  assert_eq "config exits 0 (docker compose config)" "0" "$CONFIG_RC"
  assert_eq "config prints no warnings" "" "$(cat "$CONFIG_ERR" 2>/dev/null)"
}

test_11_config_wiring() {
  load_config
  [ "$CONFIG_RC" -eq 0 ] || { fail "config wiring needs a valid config"; return; }
  local services
  services="$(fact services)"
  local s
  for s in trip-planner slim mcp-server otel-collector clickhouse-server claris-api event-exporter \
    rabbitmq neo4j redis postgres ioc-ce-security-detections; do
    assert_contains "service present: $s" ",$services," ",$s,"
  done
  assert_eq "each host port has one publisher" "True" "$(fact ports_unique)"
  assert_eq "sample app sends OTLP to the collector via the host" \
    "http://host.docker.internal:4318" "$(fact app_otlp)"
  assert_eq "sample app waits for SLIM and the MCP server" "mcp-server,slim" "$(fact app_depends)"
  assert_eq "a2a services get the arm64 OpenSSL workaround" "0,0" "$(fact armcap)"
  assert_not_contains "old single-service sample app is gone" ",$services," ",noa-trip-planner,"
  assert_eq "exporter mounts the absolute rules path on /config.yaml" "True" "$(fact exporter_rules)"
  assert_eq "CE listens on 9100" "9100" "$(fact ce_port)"
  assert_eq "CE checks the OXP API on the published port" \
    "http://host.docker.internal:8081" "$(fact ce_oxp)"
  assert_eq "exporter database is default" "default" "$(fact db_event-exporter)"
  assert_eq "analytics API database is default" "default" "$(fact db_claris-api)"
}

test_12a_claris_api_built_from_submodule() {
  load_config
  [ "$CONFIG_RC" -eq 0 ] || { fail "build check needs a valid config"; return; }
  assert_eq "claris-api is built from the submodule source" "True:api/Dockerfile" "$(fact api_build)"
}

test_13_named_volumes() {
  load_config
  [ "$CONFIG_RC" -eq 0 ] || { fail "volume checks need a valid config"; return; }
  assert_eq "PostgreSQL data is a named volume" "volume:/var/lib/postgresql/data" "$(fact vols_postgres)"
  assert_eq "ClickHouse data is a named volume" "volume:/var/lib/clickhouse" "$(fact vols_clickhouse)"
  assert_eq "Neo4j uses named volumes, not \$HOME bind mounts" \
    "volume:/config,volume:/data,volume:/logs,volume:/plugins" "$(fact vols_neo4j)"
}

# --- exporter rules contract (contracts/local-settings.md) ---

test_12_rules_contract() {
  local f="$ROOT/deploy/event-exporter-rules.yaml" url rules urls bad
  url="http://host.docker.internal:9100/callback"
  assert_file "rules file exists" "$f"
  [ -f "$f" ] || return
  rules="$(grep -c '^ *- rule:' "$f")"
  urls="$(grep -c '^ *callback_url:' "$f")"
  assert_eq "rules file has at least one rule" "1" "$((rules >= 1))"
  assert_eq "every rule has a callback_url" "$rules" "$urls"
  bad="$(grep '^ *callback_url:' "$f" | grep -vc "callback_url: \"$url\"")"
  assert_eq "every callback_url is the CE address" "0" "$bad"
}

# --- stack.sh tests: a fixture with a stubbed `docker` on PATH ---

ALL_SERVICES="claris-api postgres event-exporter otel-collector clickhouse-server trip-planner slim mcp-server ioc-ce-security-detections rabbitmq neo4j redis"

# Records every call in $FIXTURE/docker.log; behaviour is steered by STUB_* variables.
write_docker_stub() {
  cat >"$FIXTURE/bin/docker" <<'STUB'
#!/usr/bin/env bash
echo "$*" >>"$STUB_LOG"
[ -n "${STUB_LOG_ENV:-}" ] && echo "ARTIFACTORY_USERNAME=${ARTIFACTORY_USERNAME:-}" >>"$STUB_LOG"
case " $* " in
  *" compose version "*) echo "${STUB_COMPOSE_VERSION:-2.30.0}"; exit 0 ;;
  *" config --services"*) for s in ${STUB_SERVICES}; do echo "$s"; done; exit 0 ;;
  *" info "*) echo "${STUB_MEM_BYTES:-17179869184}"; exit 0 ;;
  *" ps -q"*) printf '%s' "${STUB_PS_Q:-}"; exit 0 ;;
  *" ps "*) printf '%b' "${STUB_PS_ALL:-}"; exit 0 ;;
  *" up "*) [ -n "${STUB_UP_FAIL:-}" ] && { echo "${STUB_UP_FAIL}" >&2; exit 1; }; exit 0 ;;
esac
exit 0
STUB
  chmod +x "$FIXTURE/bin/docker"
}

# A complete, valid layout: scripts, template files, submodule markers, filled settings files.
new_stack_fixture() {
  new_fixture
  cp "$ROOT/scripts/bash/stack.sh" "$FIXTURE/scripts/bash/stack.sh" 2>/dev/null
  cp "$ROOT/.env.example" "$FIXTURE/.env.example"
  cp "$ROOT/.env.example" "$FIXTURE/.env"
  mkdir -p "$FIXTURE/ioc-scaling-oxp" "$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a" "$FIXTURE/ioc-ce-security-detections"
  : >"$FIXTURE/ioc-scaling-oxp/docker-compose.yml"
  : >"$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a/docker-compose.yml"
  printf 'OPENAI_API_KEY=test-key\nAI_GATEWAY_API_KEY=test-key\nAI_GATEWAY_BASE_URL=https://gateway.example.test/v1\n' >"$FIXTURE/ioc-scaling-oxp/.env"
  printf 'AI_GATEWAY_API_KEY=test-key\nAI_GATEWAY_BASE_URL=https://gateway.example.test/v1\n' >"$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a/.env"
  write_docker_stub
  : >"$FIXTURE/docker.log"
}

# run_stack <subcommand> [VAR=value ...]  -> sets OUT and RC
OUT=""
RC=0
run_stack() {
  local sub="$1"
  shift
  OUT="$(cd "$FIXTURE" && env PATH="$FIXTURE/bin:$PATH" STUB_LOG="$FIXTURE/docker.log" \
    STUB_SERVICES="$ALL_SERVICES" HOME="$FIXTURE" ARTIFACTORY_USERNAME=test-user ARTIFACTORY_PASSWORD=test-pass \
    "$@" bash scripts/bash/stack.sh "$sub" 2>&1)"
  RC=$?
}

docker_calls() { cat "$FIXTURE/docker.log"; }

# Picks a free local port and holds it open in the background (HOLD_PORT, HOLD_PID).
HOLD_PORT=""
HOLD_PID=""
hold_port() {
  HOLD_PORT="$(python3 -I -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')"
  python3 -I -c '
import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(1); time.sleep(30)' "$HOLD_PORT" >/dev/null 2>&1 &
  HOLD_PID=$!
  sleep 0.5
}
release_port() {
  [ -n "$HOLD_PID" ] && { kill "$HOLD_PID" 2>/dev/null; wait "$HOLD_PID" 2>/dev/null; }
  HOLD_PID=""
}

test_20_up_compose_too_old() {
  new_stack_fixture
  run_stack up STUB_COMPOSE_VERSION=2.20.1
  assert_nonzero "old Compose is rejected" "$RC"
  assert_contains "message names required version" "$OUT" "2.24"
  assert_contains "message names installed version" "$OUT" "2.20.1"
  assert_not_contains "no container started" "$(docker_calls)" " up "
  cleanup_fixture
}

test_21_up_occupied_port() {
  new_stack_fixture
  hold_port
  local port="$HOLD_PORT"
  run_stack up "STACK_PORTS=$port:ioc-ce-security-detections"
  release_port
  assert_nonzero "occupied port is rejected" "$RC"
  assert_contains "message names the port" "$OUT" "$port"
  assert_contains "message names the service" "$OUT" "ioc-ce-security-detections"
  assert_not_contains "no container started" "$(docker_calls)" " up "
  cleanup_fixture
}

test_22_up_free_ports_start_stack() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:ioc-ce-security-detections"
  assert_eq "up succeeds with free ports" "0" "$RC"
  assert_contains "up waits for readiness" "$(docker_calls)" "up -d --build --wait --wait-timeout 600"
  assert_contains "endpoint table has CE health" "$OUT" "http://localhost:9100/health"
  assert_contains "endpoint table has RabbitMQ console" "$OUT" "http://localhost:15672"
  cleanup_fixture
}

test_23_up_running_stack_skips_port_check() {
  new_stack_fixture
  hold_port
  local port="$HOLD_PORT"
  run_stack up "STACK_PORTS=$port:ioc-ce-security-detections" "STUB_PS_Q=abc123"
  release_port
  assert_eq "re-running up on a running stack is allowed" "0" "$RC"

  cleanup_fixture
}

test_24_up_registry_denied() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=Error response from daemon: Head \"https://ghcr.io/v2/cisco-eti/oxp/container-images/oxp-worker-norm/manifests/latest\": denied"
  assert_nonzero "pull denial fails" "$RC"
  assert_contains "message names the registry login" "$OUT" "docker login ghcr.io"
  cleanup_fixture
}

test_25_up_service_not_ready() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=dependency failed to start: container neo4j is unhealthy" \
    "STUB_PS_ALL=norm running \nneo4j running starting\nredis running healthy\nmce exited \n"
  assert_nonzero "unready service fails" "$RC"
  assert_contains "names the unhealthy service" "$OUT" "neo4j"
  assert_contains "names the exited service" "$OUT" "mce"
  assert_not_contains "does not list a healthy service" "$OUT" "redis running"
  cleanup_fixture
}

test_26_up_missing_service_after_submodule_update() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_SERVICES=claris-api otel-collector clickhouse-server trip-planner slim mcp-server ioc-ce-security-detections"
  assert_nonzero "missing service fails" "$RC"
  assert_contains "names the missing service" "$OUT" "event-exporter"
  assert_contains "says a submodule update removed it" "$OUT" "submodule"
  assert_not_contains "no container started" "$(docker_calls)" " up "
  cleanup_fixture
}

test_27_down_keeps_data() {
  new_stack_fixture
  run_stack down
  assert_eq "down succeeds when nothing is running" "0" "$RC"
  assert_contains "down removes orphans" "$(docker_calls)" "down --remove-orphans"
  assert_not_contains "down never removes volumes" "$(docker_calls)" "--volumes"
  cleanup_fixture
}

test_28_down_works_without_env_file() {
  new_stack_fixture
  rm -f "$FIXTURE/.env"
  run_stack down
  assert_eq "down works on a fresh clone (no .env yet)" "0" "$RC"
  cleanup_fixture
}

test_29_up_warns_on_low_docker_memory() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_MEM_BYTES=2055892992"
  assert_eq "low memory does not block the start" "0" "$RC"
  assert_contains "warns about Docker memory" "$OUT" "warning: Docker has 1.9 GiB"
  assert_contains "recommends a size" "$OUT" "8 GiB"
  run_stack up "STACK_PORTS=59999:x"
  assert_not_contains "no warning with enough memory" "$OUT" "warning"
  cleanup_fixture
}

# --- setup, submodule and credential checks (US3) ---

# Fresh clone: templates present, no settings files yet.
new_setup_fixture() {
  new_stack_fixture
  rm -f "$FIXTURE/.env" "$FIXTURE/ioc-scaling-oxp/.env" "$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a/.env"
  cp "$ROOT/ioc-scaling-oxp/.env.template" "$FIXTURE/ioc-scaling-oxp/.env.template"
  cp "$ROOT/oxp-sample-apps/noa-trip-planner-a2a/.env.example" "$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a/.env.example"
}

SETTINGS_FILES=".env ioc-scaling-oxp/.env oxp-sample-apps/noa-trip-planner-a2a/.env"

settings_sums() {
  local f
  for f in $SETTINGS_FILES; do cksum "$FIXTURE/$f" 2>/dev/null || echo "missing $f"; done
}

test_30_setup_creates_files() {
  new_setup_fixture
  run_stack setup
  assert_eq "setup succeeds" "0" "$RC"
  local f
  for f in $SETTINGS_FILES; do
    assert_file "created $f" "$FIXTURE/$f"
    assert_mode_600 "mode 0600 on $f" "$FIXTURE/$f"
  done
  assert_same_file ".env is an unmodified copy of its template" "$FIXTURE/.env.example" "$FIXTURE/.env"
  assert_same_file "OXP .env is an unmodified copy" "$FIXTURE/ioc-scaling-oxp/.env.template" "$FIXTURE/ioc-scaling-oxp/.env"
  assert_contains "lists OXP key to fill in" "$OUT" "ioc-scaling-oxp/.env: OPENAI_API_KEY"
  assert_contains "lists OXP gateway key" "$OUT" "ioc-scaling-oxp/.env: AI_GATEWAY_API_KEY"
  assert_contains "lists OXP gateway URL" "$OUT" "ioc-scaling-oxp/.env: AI_GATEWAY_BASE_URL"
  assert_contains "lists sample app key" "$OUT" "oxp-sample-apps/noa-trip-planner-a2a/.env: AI_GATEWAY_API_KEY"
  assert_not_contains "no docker call in setup" "$(docker_calls)" "compose"
  cleanup_fixture
}

test_31_setup_is_idempotent_and_never_overwrites() {
  new_setup_fixture
  run_stack setup
  printf 'CUSTOM=1\n' >>"$FIXTURE/ioc-scaling-oxp/.env"
  local before after
  before="$(settings_sums)"
  run_stack setup
  after="$(settings_sums)"
  assert_eq "second run changes no file" "$before" "$after"
  assert_contains "custom content survives" "$(cat "$FIXTURE/ioc-scaling-oxp/.env")" "CUSTOM=1"
  assert_contains "existing files are reported as kept" "$OUT" "kept"
  cleanup_fixture
}

test_32_missing_submodule() {
  new_setup_fixture
  rm -f "$FIXTURE/ioc-scaling-oxp/docker-compose.yml"
  run_stack setup
  assert_nonzero "setup fails on a missing submodule" "$RC"
  assert_contains "setup names the path" "$OUT" "ioc-scaling-oxp"
  assert_contains "setup says how to fetch it" "$OUT" "git submodule update --init --recursive"
  run_stack up
  assert_nonzero "up fails on a missing submodule" "$RC"
  assert_contains "up names the path" "$OUT" "ioc-scaling-oxp"
  assert_contains "up says how to fetch it" "$OUT" "git submodule update --init --recursive"
  assert_eq "no docker call before the submodule check" "" "$(docker_calls)"
  cleanup_fixture
}

test_33_up_needs_settings_files() {
  new_stack_fixture
  rm -f "$FIXTURE/ioc-scaling-oxp/.env"
  run_stack up
  assert_nonzero "up fails when a settings file is missing" "$RC"
  assert_contains "names the file" "$OUT" "ioc-scaling-oxp/.env"
  assert_contains "points at setup" "$OUT" "make stack-setup"
  assert_eq "no docker call" "" "$(docker_calls)"
  cleanup_fixture
}

test_34_up_blank_credentials() {
  new_stack_fixture
  printf 'OPENAI_API_KEY=\nAI_GATEWAY_API_KEY=real\nAI_GATEWAY_BASE_URL=\n' >"$FIXTURE/ioc-scaling-oxp/.env"
  printf 'AI_GATEWAY_BASE_URL=https://your-ai-gateway-url.com/v1\nAI_GATEWAY_API_KEY=your-api-key-here\n' >"$FIXTURE/oxp-sample-apps/noa-trip-planner-a2a/.env"
  run_stack up
  assert_nonzero "up fails on blank or placeholder credentials" "$RC"
  assert_contains "blank OXP key" "$OUT" "ioc-scaling-oxp/.env: OPENAI_API_KEY"
  assert_contains "blank OXP gateway URL" "$OUT" "ioc-scaling-oxp/.env: AI_GATEWAY_BASE_URL"
  assert_contains "placeholder sample app key" "$OUT" "oxp-sample-apps/noa-trip-planner-a2a/.env: AI_GATEWAY_API_KEY"
  assert_contains "placeholder sample app URL" "$OUT" "oxp-sample-apps/noa-trip-planner-a2a/.env: AI_GATEWAY_BASE_URL"
  assert_not_contains "a filled key is not reported" "$OUT" "ioc-scaling-oxp/.env: AI_GATEWAY_API_KEY"
  assert_not_contains "values are never printed" "$OUT" "your-api-key-here"
  assert_eq "no docker call before credentials are checked" "" "$(docker_calls)"
  cleanup_fixture
}

test_35_up_needs_registry_credentials() {
  new_stack_fixture
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME= UV_INDEX_OUTSHIFT_PYPI_PASSWORD=
  assert_nonzero "up fails without registry credentials" "$RC"
  assert_contains "names the registry" "$OUT" "outshift-pypi"
  assert_contains "names the username variable" "$OUT" "ARTIFACTORY_USERNAME"
  assert_contains "names the password variable" "$OUT" "ARTIFACTORY_PASSWORD"
  assert_eq "no docker call before credentials are checked" "" "$(docker_calls)"
  cleanup_fixture
}

test_36_up_reads_registry_credentials_from_dotenv() {
  new_stack_fixture
  printf 'ARTIFACTORY_USERNAME=env-file-user\nARTIFACTORY_PASSWORD=env-file-pass\n' >>"$FIXTURE/.env"
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= STACK_PORTS=59999:x \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME= UV_INDEX_OUTSHIFT_PYPI_PASSWORD= STUB_LOG_ENV=1
  assert_not_contains "values in .env pass the preflight" "$OUT" "ARTIFACTORY_USERNAME"
  assert_contains "build gets the .env values exported" "$(docker_calls)" "ARTIFACTORY_USERNAME=env-file-user"
  assert_not_contains "values are never printed" "$OUT" "env-file-pass"
  cleanup_fixture
}

test_37_up_accepts_uv_index_credentials() {
  new_stack_fixture
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= STACK_PORTS=59999:x \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME=uv-user UV_INDEX_OUTSHIFT_PYPI_PASSWORD=uv-pass STUB_LOG_ENV=1
  assert_not_contains "uv variables pass the preflight" "$OUT" "ARTIFACTORY_USERNAME"
  assert_contains "mapped to the build names" "$(docker_calls)" "ARTIFACTORY_USERNAME=uv-user"
  cleanup_fixture
}

test_38_up_reads_registry_credentials_from_netrc() {
  new_stack_fixture
  printf 'machine buf.build\n  login other\n  password other-pass\nmachine artifactory.devhub-cloud.cisco.com\n  login netrc-user\n  password netrc-pass\n' >"$FIXTURE/.netrc"
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= STACK_PORTS=59999:x \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME= UV_INDEX_OUTSHIFT_PYPI_PASSWORD= STUB_LOG_ENV=1
  assert_not_contains "a netrc entry passes the preflight" "$OUT" "registry credentials are missing"
  assert_contains "uses the registry host's login, not another machine's" "$(docker_calls)" "ARTIFACTORY_USERNAME=netrc-user"
  assert_not_contains "values are never printed" "$OUT" "netrc-pass"
  cleanup_fixture
}

test_39_netrc_one_line_layout_and_other_host_only() {
  new_stack_fixture
  printf 'machine artifactory.devhub-cloud.cisco.com login one-line password pw\n' >"$FIXTURE/.netrc"
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= STACK_PORTS=59999:x \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME= UV_INDEX_OUTSHIFT_PYPI_PASSWORD= STUB_LOG_ENV=1
  assert_contains "one-line netrc works" "$(docker_calls)" "ARTIFACTORY_USERNAME=one-line"
  cleanup_fixture
  new_stack_fixture
  printf 'machine buf.build login other password other-pass\n' >"$FIXTURE/.netrc"
  run_stack up ARTIFACTORY_USERNAME= ARTIFACTORY_PASSWORD= \
    UV_INDEX_OUTSHIFT_PYPI_USERNAME= UV_INDEX_OUTSHIFT_PYPI_PASSWORD=
  assert_nonzero "a netrc without the registry host does not satisfy the preflight" "$RC"
  cleanup_fixture
}

# --- clean (US4) ---

test_40_clean_removes_volumes_only_through_docker() {
  new_stack_fixture
  run_stack clean
  assert_eq "clean succeeds" "0" "$RC"
  assert_contains "clean removes volumes" "$(docker_calls)" "down --remove-orphans --volumes"
  local body
  body="$(awk '/^cmd_clean\(\)/,/^}/' "$ROOT/scripts/bash/stack.sh")"
  assert_eq "cmd_clean exists" "yes" "${body:+yes}"
  assert_not_contains "cmd_clean never calls rm" "$body" "rm "
  cleanup_fixture
}

# --- experiment (make stack-experiment) ---

# Fixture plus the HTTP runner marker and stubbed `uv` and `curl` (recorded in $FIXTURE/tool.log).
new_experiment_fixture() {
  new_stack_fixture
  mkdir -p "$FIXTURE/oxp-sample-apps/noa-trip-planner/experiments"
  : >"$FIXTURE/oxp-sample-apps/noa-trip-planner/experiments/run_experiment_http.py"
  printf '#!/usr/bin/env bash\necho "uv $*" >>"$FIXTURE_LOG"\n' >"$FIXTURE/bin/uv"
  printf '#!/usr/bin/env bash\necho "curl $*" >>"$FIXTURE_LOG"\n[ -z "${STUB_APP_DOWN:-}" ]\n' >"$FIXTURE/bin/curl"
  chmod +x "$FIXTURE/bin/uv" "$FIXTURE/bin/curl"
  : >"$FIXTURE/tool.log"
}

run_experiment() { # [VAR=value ...]
  run_stack experiment "FIXTURE_LOG=$FIXTURE/tool.log" "$@"
}

test_50_experiment_runs_runner_against_app() {
  new_experiment_fixture
  run_experiment
  assert_eq "experiment succeeds" "0" "$RC"
  assert_contains "checks the app is ready" "$(cat "$FIXTURE/tool.log")" "http://localhost:8000/ready"
  assert_contains "runs the runner module" "$(cat "$FIXTURE/tool.log")" "-m experiments.run_experiment_http"
  assert_contains "uses the experiments group without rewriting the lock" "$(cat "$FIXTURE/tool.log")" "uv run --frozen --group experiments"
  assert_contains "targets the app URL" "$(cat "$FIXTURE/tool.log")" "--base-url http://localhost:8000"
  assert_contains "defaults to one coalition" "$(cat "$FIXTURE/tool.log")" "--coalition all_agents"
  assert_contains "points at the CE check" "$OUT" "callback_events_total"
  assert_eq "no docker call" "" "$(docker_calls)"
  cleanup_fixture
}

test_51_experiment_options() {
  new_experiment_fixture
  run_experiment APP_URL=http://app.test:9 EXPERIMENT_COALITION=all "EXPERIMENT_ARGS=--retries 2 --timeout 30"
  assert_eq "experiment with options succeeds" "0" "$RC"
  assert_contains "honours APP_URL" "$(cat "$FIXTURE/tool.log")" "--base-url http://app.test:9"
  assert_not_contains "all means no coalition filter" "$(cat "$FIXTURE/tool.log")" "--coalition"
  assert_contains "passes extra args" "$(cat "$FIXTURE/tool.log")" "--retries 2 --timeout 30"
  cleanup_fixture
}

test_52_experiment_fails_fast() {
  new_experiment_fixture
  rm -f "$FIXTURE/oxp-sample-apps/noa-trip-planner/experiments/run_experiment_http.py"
  run_experiment
  assert_nonzero "missing runner fails" "$RC"
  assert_contains "names the runner" "$OUT" "experiments/run_experiment_http.py"
  cleanup_fixture

  new_experiment_fixture
  rm -f "$FIXTURE/bin/uv"
  run_experiment "PATH=$FIXTURE/bin:/usr/bin:/bin"
  assert_nonzero "missing uv fails" "$RC"
  assert_contains "names uv" "$OUT" "uv is required"
  cleanup_fixture

  new_experiment_fixture
  run_experiment STUB_APP_DOWN=1
  assert_nonzero "unreachable app fails" "$RC"
  assert_contains "names the app URL" "$OUT" "http://localhost:8000"
  assert_contains "points at stack-up" "$OUT" "make stack-up"
  assert_not_contains "runner never started" "$(cat "$FIXTURE/tool.log")" "uv run"
  cleanup_fixture
}

test_53_experiment_colluding_apps() {
  local app
  for app in hiddenbench mmlupro; do
    new_experiment_fixture
    mkdir -p "$FIXTURE/ioc-governance-security-detections-techniques/mad_attack_env"
  : >"$FIXTURE/ioc-governance-security-detections-techniques/mad_attack_env/Makefile"
  printf '#!/usr/bin/env bash\necho "make $*" >>"$FIXTURE_LOG"\n' >"$FIXTURE/bin/make"
  chmod +x "$FIXTURE/bin/make"
    run_experiment "EXPERIMENT_APP=colluding-$app"
    assert_eq "colluding-$app succeeds" "0" "$RC"
    assert_contains "colluding-$app runs the traced target" "$(cat "$FIXTURE/tool.log")" "make -C ioc-governance-security-detections-techniques/mad_attack_env colluding-$app-otel"
    assert_not_contains "colluding-$app skips the trip planner runner" "$(cat "$FIXTURE/tool.log")" "uv run"
    cleanup_fixture
  done

  new_experiment_fixture
  run_experiment EXPERIMENT_APP=colluding-mmlupro
  assert_nonzero "missing techniques submodule fails" "$RC"
  assert_contains "points at submodule update" "$OUT" "git submodule update --init --recursive"
  cleanup_fixture

  new_experiment_fixture
  mkdir -p "$FIXTURE/ioc-governance-security-detections-techniques/mad_attack_env"
  : >"$FIXTURE/ioc-governance-security-detections-techniques/mad_attack_env/Makefile"
  printf '#!/usr/bin/env bash\necho "make $*" >>"$FIXTURE_LOG"\n' >"$FIXTURE/bin/make"
  chmod +x "$FIXTURE/bin/make"
  run_experiment EXPERIMENT_APP=colluding-mmlupro STUB_APP_DOWN=1
  assert_nonzero "unreachable collector fails" "$RC"
  assert_contains "names the collector" "$OUT" "http://localhost:4318"
  assert_not_contains "make never started" "$(cat "$FIXTURE/tool.log")" "make -C"
  cleanup_fixture

  new_experiment_fixture
  run_experiment EXPERIMENT_APP=bogus
  assert_nonzero "unknown app fails" "$RC"
  assert_contains "lists valid apps" "$OUT" "colluding-hiddenbench"
  cleanup_fixture
}

# --- store query (make stack-store-query) ---

test_60_store_query() {
  new_experiment_fixture
  # The store answers 200 with an empty list; the status line follows the body (curl -w).
  printf '#!/usr/bin/env bash\necho "curl $*" >>"$FIXTURE_LOG"\n[ -z "${STUB_APP_DOWN:-}" ] && printf "[]\\n%%s" "${STUB_STATUS:-200}"\n' >"$FIXTURE/bin/curl"
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log"
  assert_nonzero "SESSION_ID is required" "$RC"
  assert_contains "shows usage" "$OUT" "SESSION_ID is required"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" "SESSION_ID=s 1"
  assert_eq "query succeeds" "0" "$RC"
  local log
  log="$(cat "$FIXTURE/tool.log")"
  assert_contains "asks the OXP API" "$log" "http://localhost:8081/api/v1/cognition-store/store"
  assert_contains "filters on the key" "$log" "key=output"
  assert_contains "uses the default ce_id" "$log" "ce_id=bbb8abd7-982b-4d07-908d-bc0204930d30"
  assert_contains "filters on the session" "$log" "metadata.session_id=s 1"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x IOCCE_CE_ID=11111111-1111-1111-1111-111111111111 OXP_URL=http://oxp.test:1
  assert_contains "honours IOCCE_CE_ID" "$(cat "$FIXTURE/tool.log")" "ce_id=11111111-1111-1111-1111-111111111111"
  assert_contains "honours OXP_URL" "$(cat "$FIXTURE/tool.log")" "http://oxp.test:1/api"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_APP_DOWN=1
  assert_nonzero "unreachable OXP fails" "$RC"
  assert_contains "names the URL" "$OUT" "http://localhost:8081"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_STATUS=404
  assert_nonzero "a 404 fails" "$RC"
  assert_contains "explains the old image" "$OUT" "predates the cognition store"
  cleanup_fixture
}

# --- test cases for later tasks are added below ---

main() {
  echo "stack smoke tests"
  local t
  # Optional arguments select tests by name prefix, e.g.: test-stack.sh test_23
  for t in $(declare -F | awk '{print $3}' | grep '^test_' | sort); do
    if [ "$#" -gt 0 ]; then
      local want=0 a
      for a in "$@"; do case "$t" in "$a"*) want=1 ;; esac; done
      [ "$want" -eq 1 ] || continue
    fi
    echo "$t"
    "$t"
  done
  echo
  echo "passed: $PASS  failed: $FAIL"
  if [ "$FAIL" -ne 0 ]; then
    echo "failed tests:$FAILED_NAMES"
    exit 1
  fi
}

main "$@"
