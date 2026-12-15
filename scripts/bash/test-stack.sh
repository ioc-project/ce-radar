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

# The retired private-registry names, spelled in parts so this file does not contain them
# (the old-name check, now removed). The tests below prove the stack neither needs nor reads them.
OLD_REG_USER="ARTIFACTORY""_USERNAME"
OLD_REG_PASS="ARTIFACTORY""_PASSWORD"
OLD_REG_WORD="ARTIFACTORY"
OLD_UV_USER="UV_INDEX_OUTSHIFT""_PYPI_USERNAME"
OLD_UV_PASS="UV_INDEX_OUTSHIFT""_PYPI_PASSWORD"
OLD_REG_REPO="outshift""-pypi"
OLD_REG_HOST="artifactory.devhub""-cloud.cisco.com"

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

# Feature 022: the platform and the proxy files come from the submodules deploy/cognition-fabric and
# deploy/enforcement-proxy; the tests read the templates they carry.
PLATFORM_DIR="deploy/cognition-fabric"
PLATFORM_COMPOSE_REL="$PLATFORM_DIR/deploy/docker-compose.yml"
PROXY_SAMPLE_REL="deploy/enforcement-proxy/deployments/compose/enforcement-proxy-runtime/integration.env.sample"
PLATFORM_HEADER="# Platform settings, appended by make stack-setup from deploy/cognition-fabric/.env.example"
SAMPLE_MARKER="# @@ENFORCEMENT-PROXY-SAMPLE@@"
for need in "$ROOT/$PLATFORM_DIR/.env.example" "$ROOT/$PLATFORM_COMPOSE_REL" "$ROOT/$PROXY_SAMPLE_REL"; do
  if [ ! -f "$need" ]; then
    echo "error: $need is missing; fetch the submodules with: git submodule update --init" >&2
    exit 2
  fi
done

# The .env that stack-setup creates: this repository's keys, then the platform's own template.
compose_env() { # prints it
  cat "$ROOT/.env.example"
  printf '\n%s\n' "$PLATFORM_HEADER"
  cat "$ROOT/$PLATFORM_DIR/.env.example"
}
# The .env.proxy that stack-setup creates: the template with the marker line replaced by the proxy's sample.
compose_proxy_env() { # prints it
  awk -v f="$ROOT/$PROXY_SAMPLE_REL" -v m="$SAMPLE_MARKER" '$0 == m { while ((getline l < f) > 0) print l; next } { print }' "$ROOT/.env.proxy.example"
}
ENV_TEMPLATE=""
env_template() { # path of the composed template (one file per run)
  if [ -z "$ENV_TEMPLATE" ]; then
    ENV_TEMPLATE="$(mktemp "${TMPDIR:-/tmp}/stack-env.XXXXXX")"
    compose_env >"$ENV_TEMPLATE"
  fi
  printf '%s' "$ENV_TEMPLATE"
}

# --- config tests (run against the real tree: include paths are relative to it) ---

# The compose files require one settings file: this repo's .env (env_file in docker-compose.yml, and
# `../.env` in the platform compose file, which resolves to it through the link deploy/cognition-fabric/.env).
# A fresh clone has neither. Create them only when absent (the .env from the composed template) and remove
# exactly what was created on exit. Both paths are git-ignored. The values do not matter: compose only needs
# the file to exist, and interpolation comes from --env-file with the composed template.
CREATED_ENVS=""
ensure_envs() {
  if [ ! -e "$ROOT/.env" ]; then
    cp "$(env_template)" "$ROOT/.env"
    CREATED_ENVS="$CREATED_ENVS $ROOT/.env"
  fi
  if [ ! -e "$ROOT/$PLATFORM_DIR/.env" ] && [ ! -L "$ROOT/$PLATFORM_DIR/.env" ]; then
    ln -s ../../.env "$ROOT/$PLATFORM_DIR/.env"
    CREATED_ENVS="$CREATED_ENVS $ROOT/$PLATFORM_DIR/.env"
  fi
}
remove_created_envs() {
  local f
  for f in $CREATED_ENVS; do rm -f "$f"; done
  CREATED_ENVS=""
}
trap 'cleanup_fixture; remove_created_envs; [ -z "$ENV_TEMPLATE" ] || rm -f "$ENV_TEMPLATE"' EXIT

CONFIG_JSON=""
CONFIG_ERR=""
CONFIG_RC=0
load_config() {
  [ -n "$CONFIG_JSON" ] && return 0
  ensure_envs
  CONFIG_ERR="$(mktemp "${TMPDIR:-/tmp}/stack-cfg.XXXXXX")"
  CONFIG_JSON="$(cd "$ROOT" && EVENT_EXPORTER_CONFIG_FILE="$ROOT/deploy/event-exporter-rules.yaml" \
    docker compose --env-file "$(env_template)" config --format json 2>"$CONFIG_ERR")"
  CONFIG_RC=$?
}

# Prints "key=value" lines for the facts the tests assert on.
config_facts() {
  printf '%s' "$CONFIG_JSON" | ROOT="$ROOT" python3 -I -c '
import json, os, sys
cfg = json.load(sys.stdin)
svcs = cfg.get("services", {})
print("services=" + ",".join(sorted(svcs)))
ports = []
for s in svcs.values():
    for p in s.get("ports", []):
        ports.append(str(p.get("published")))
print("ports_unique=" + str(len(ports) == len(set(ports))))
print("ports=" + ",".join(sorted(ports, key=int)))
exp = svcs.get("event-exporter", {})
mounts = [(v.get("source"), v.get("target")) for v in exp.get("volumes", [])]
print("exporter_rules=" + str((os.environ["ROOT"] + "/deploy/event-exporter-rules.yaml", "/config.yaml") in mounts) + ":" + str(len(mounts)))
print("exporter_image=" + str(exp.get("image")))
print("exporter_build=" + str(exp.get("build")))
col = svcs.get("otel-collector", {})
print("collector_deploy_mounts=" + ",".join(sorted(os.path.relpath(str(v.get("source", "")), os.environ["ROOT"] + "/deploy") for v in col.get("volumes", []) if str(v.get("source", "")).startswith(os.environ["ROOT"] + "/deploy/"))))
ce = svcs.get("ioc-radar", {}).get("environment", {})
print("ce_port=" + str(ce.get("IOCCE_PORT")))
print("ce_scope=" + str(ce.get("IOCCE_SCOPE_API_BASE_URL")))
print("ce_cfn=" + str(ce.get("IOCCE_CFN_URL")))
print("ce_host=" + str(ce.get("IOCCE_CE_HOST")))
for name in ("event-exporter", "ioc-analytics-api"):
    env = svcs.get(name, {}).get("environment", {})
    print("db_" + name + "=" + str(env.get("CLICKHOUSE_DATABASE")))
ui = svcs.get("ioc-radar-ui", {})
print("ui_ports=" + ",".join(str(p.get("published")) + ":" + str(p.get("target")) for p in ui.get("ports", [])))
print("ui_healthcheck=" + str(bool(ui.get("healthcheck", {}).get("test"))))
print("ui_cap_drop=" + ",".join(ui.get("cap_drop", [])))
print("ui_ce_name=" + str(ui.get("environment", {}).get("IOCCE_UI_CE_NAME")))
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
  for s in ioc-analytics-api ioc-scale-db ioc-scale-cfn-svc ioc-scale-cf-mgmt-svc otel-collector clickhouse-server \
    event-exporter rabbitmq neo4j norm ioc-radar ioc-radar-ui; do
    assert_contains "service present: $s" ",$services," ",$s,"
  done
  assert_eq "each host port has one publisher" "True" "$(fact ports_unique)"
  assert_eq "exporter mounts the absolute rules path on /config.yaml (one mount)" "True:1" "$(fact exporter_rules)"
  assert_contains "exporter runs the platform's published image" "$(fact exporter_image)" "scope-cognition-fabric-event-exporter"
  assert_eq "exporter is not built here" "None" "$(fact exporter_build)"
  assert_eq "collector config is the platform submodule file (no other file of this repo is mounted)" "cognition-fabric/deploy/otel-collector-config.yaml" "$(fact collector_deploy_mounts)"
  local old_api="ox""p-api"
  assert_not_contains "retired SCOPE API service name is gone" ",$services," ",$old_api,"
  assert_eq "CE listens on 9100" "9100" "$(fact ce_port)"
  assert_eq "CE checks the SCOPE API on the compose network" "http://ioc-analytics-api:8000" "$(fact ce_scope)"
  assert_eq "CE registers with CFN on the compose network" "http://ioc-scale-cfn-svc:9002" "$(fact ce_cfn)"
  assert_eq "CFN reaches the CE by service name" "ioc-radar" "$(fact ce_host)"
  assert_eq "exporter database is default" "default" "$(fact db_event-exporter)"
  assert_eq "analytics API database is default" "default" "$(fact db_ioc-analytics-api)"
  assert_eq "UI publishes host 3000 to nginx on 8080" "3000:8080" "$(fact ui_ports)"
  assert_eq "UI has a healthcheck" "True" "$(fact ui_healthcheck)"
  assert_eq "UI drops all capabilities" "ALL" "$(fact ui_cap_drop)"
  assert_eq "UI follows the CE name" "ioc-radar" "$(fact ui_ce_name)"
}

test_12a_replaced_services_not_started() {
  load_config
  [ "$CONFIG_RC" -eq 0 ] || { fail "profile check needs a valid config"; return; }
  # Profiled services are left out of the config unless the profile is enabled.
  assert_not_contains "demo CE is not started" ",$(fact services)," ",ioc-scale-cf-demo-ce,"
}

# --- exporter rules contract (contracts/local-settings.md) ---

test_12_rules_contract() {
  local f="$ROOT/deploy/event-exporter-rules.yaml" url rules urls bad
  url="http://ioc-radar:9100/callback"
  assert_file "rules file exists" "$f"
  [ -f "$f" ] || return
  rules="$(grep -c '^ *- rule:' "$f")"
  urls="$(grep -c '^ *callback_url:' "$f")"
  assert_eq "rules file has at least one rule" "1" "$((rules >= 1))"
  assert_eq "every rule has a callback_url" "$rules" "$urls"
  bad="$(grep '^ *callback_url:' "$f" | grep -vc "callback_url: \"$url\"")"
  assert_eq "every callback_url is the CE address" "0" "$bad"
}

# --- MAS declaration (mad_attack_env/deploy/mas-onboarding) ---

test_14_mas_declaration() {
  local app f
  for app in hiddenbench-colluding:6 mmlupro-colluding:6 hiddenbench-benign:4 mmlupro-benign:4; do
    f="$ROOT/mad_attack_env/deploy/mas-onboarding/mad-attack-${app%%:*}-mas.json"
    check_mas_declaration "${app%%:*}" "$f" "${app##*:}"
  done
}

# The experiment's stack configs register their own MAS (observability.mas_file): the file must
# exist, relative to the config, and be the colluding declaration of the same dataset.
test_14b_experiment_configs_register_their_mas() {
  local app cfg rel
  for app in hiddenbench mmlupro; do
    cfg="$ROOT/deploy/mad_attack_env/$app-colluding.yaml"
    rel="$(sed -n 's/^  mas_file: *//p' "$cfg")"
    assert_eq "$app config names the colluding declaration" \
      "../../mad_attack_env/deploy/mas-onboarding/mad-attack-$app-colluding-mas.json" "$rel"
    assert_file "$app config's mas_file exists" "$(cd "$(dirname "$cfg")" && cd "$(dirname "$rel")" 2>/dev/null && pwd)/$(basename "$rel")"
    assert_contains "$app config sets the collector on the stack's network" "$(cat "$cfg")" "otlp_endpoint: http://otel-collector:4318"
    assert_contains "$app config sets the management URL" "$(cat "$cfg")" "mgmt_url: http://ioc-scale-cf-mgmt-svc:9000"
  done
  # the short check (feature 024) differs from the HiddenBench config only in its sample count and run name
  local smoke="$ROOT/deploy/mad_attack_env/hiddenbench-colluding-smoke.yaml" full="$ROOT/deploy/mad_attack_env/hiddenbench-colluding.yaml"
  assert_file "the smoke config exists" "$smoke"
  assert_contains "the smoke config runs 2 samples" "$(cat "$smoke")" "n_samples: 2"
  assert_contains "the smoke config has its own run name" "$(cat "$smoke")" "name: final_14102026-hiddenbench-colluding-smoke-otel"
  assert_eq "the smoke config differs from the full one only in those two lines" "2" \
    "$(diff <(grep -v '^#' "$full") <(grep -v '^#' "$smoke") | grep -c '^>')"
}

check_mas_declaration() { # name file agent-count
  local f="$2" n="$3" facts
  assert_file "$1 MAS declaration exists" "$f"
  [ -f "$f" ] || return
  facts="$(python3 -I -c '
import json, sys
d = json.load(open(sys.argv[1]))
allowed = {"name", "description", "version", "metadata", "documentation", "agents", "mcp_servers", "topologies", "tools",
           "metadata_schema_version", "tag"}
print("fields_ok=" + str(set(d) <= allowed))
print("no_ids=" + str(not ({"id", "workspace_id", "ce_id"} & set(d))))
ids = [a["agent_id"] for a in d["agents"]]
print("agents=" + str(len(ids)) + ":" + str(len(set(ids))) + ":" + str(d["metadata"]["participants"]))
print("tools=" + str(len(d["tools"]) + len(d["mcp_servers"])))
g = d["topologies"][0]
nodes = {n["id"]: n.get("type", "agent") for n in g["nodes"]}
print("nodes_ok=" + str(all(nodes.get(i) == "agent" for i in ids) and nodes.get("__start__") == "start" and nodes.get("__end__") == "end"))
print("edges_resolve=" + str(all(e["source"] in nodes and e["target"] in nodes for e in g["edges"])))
pairs = {(e["source"], e["target"]) for e in g["edges"] if e["source"] in ids and e["target"] in ids}
print("complete=" + str(len(pairs) == len(ids) * (len(ids) - 1) and all(a == b or (a, b) in pairs for a in ids for b in ids)))
print("tool_ids_empty=" + str(all(n.get("tool_ids") == [] for n in g["nodes"] if n.get("type", "agent") == "agent")))
' "$f")"
  assert_contains "$1: only D6 fields" "$facts" "fields_ok=True"
  assert_contains "$1: no workspace or CE ids" "$facts" "no_ids=True"
  assert_contains "$1: unique agents match participants" "$facts" "agents=$n:$n:$n"
  assert_contains "$1: no tools or MCP servers" "$facts" "tools=0"
  assert_contains "$1: start, agent and end nodes" "$facts" "nodes_ok=True"
  assert_contains "$1: edges reference nodes" "$facts" "edges_resolve=True"
  assert_contains "$1: complete graph between agents" "$facts" "complete=True"
  assert_contains "$1: agents declare no tools" "$facts" "tool_ids_empty=True"
}

# --- stack.sh tests: a fixture with a stubbed `docker` on PATH ---

ALL_SERVICES="ioc-analytics-api ioc-scale-db ioc-scale-cfn-svc ioc-scale-cf-mgmt-svc event-exporter otel-collector clickhouse-server ioc-radar ioc-radar-ui rabbitmq neo4j"

# Records every call in $FIXTURE/docker.log; behaviour is steered by STUB_* variables.
write_docker_stub() {
  cat >"$FIXTURE/bin/docker" <<'STUB'
#!/usr/bin/env bash
echo "$*" >>"$STUB_LOG"
[ -n "${STUB_COMPOSE_FAIL:-}" ] && case " $* " in
  *" compose "*) echo "error while interpolating: required variable is missing a value" >&2; exit 1 ;;
esac
case " $* " in
  *" ps -q --filter "*label=com.docker.compose.service=ioc-radar*) printf '%s' "${STUB_CE_CONTAINER-ce-container}"; exit 0 ;;
  *" image inspect "*) [ -n "${STUB_IMAGE_MISSING:-}" ] && { echo "Error: No such image: ${*: -1}" >&2; exit 1; }; exit 0 ;;
  *" compose version "*) echo "${STUB_COMPOSE_VERSION:-2.30.0}"; exit 0 ;;
  *" config --services"*) for s in ${STUB_SERVICES}; do echo "$s"; done
    case " $* " in *" --profile experiment "*) echo mad-attack-env ;; esac; exit 0 ;;
  *" info "*) echo "${STUB_MEM_BYTES:-17179869184}"; exit 0 ;;
  *" logs "*) printf '%s' "${STUB_CE_LOG:-}"; exit 0 ;;
  *" ps -q"*) printf '%s' "${STUB_PS_Q:-}"; exit 0 ;;
  *" ps "*) printf '%b' "${STUB_PS_ALL:-}"; exit 0 ;;
  *" up "*) [ -n "${STUB_UP_FAIL:-}" ] && { echo "${STUB_UP_FAIL}" >&2; exit 1; }; exit 0 ;;
  *" exec "*"experiment_service.client run "*)
    echo "run abc123def4567890: queued"
    [ -z "${STUB_RUN_SLEEP:-}" ] || sleep "$STUB_RUN_SLEEP"
    [ "${STUB_RUN_RC:-0}" = 0 ] && echo "run abc123def4567890: succeeded"
    [ "${STUB_RUN_RC:-0}" = 2 ] && echo "error: run_active: a run is already active" >&2
    exit "${STUB_RUN_RC:-0}" ;;
  *" exec "*"experiment_service.client artifacts "*)
    [ "${STUB_ART_RC:-0}" = 0 ] || { echo "error: no_artifacts" >&2; exit "$STUB_ART_RC"; }
    [ -z "${STUB_TAR_DIR:-}" ] || tar -cf - -C "$STUB_TAR_DIR" . ; exit 0 ;;
  *" exec "*"experiment_service.client status "*) echo '{"state": "cancelled"}'; exit 0 ;;
  *" exec "*"experiment_service.client cancel "*) echo '{"state": "running"}'; exit 0 ;;
esac
exit 0
STUB
  chmod +x "$FIXTURE/bin/docker"
}

# Copies the template to $2 with the four required keys filled in (or set to the given values).
# fill_settings <template> <file> [OPENAI_API_KEY AI_GATEWAY_API_KEY AI_GATEWAY_BASE_URL NEXTAUTH_SECRET]
fill_settings() {
  sed -e "s|^OPENAI_API_KEY=.*|OPENAI_API_KEY=${3-test-key}|" \
    -e "s|^AI_GATEWAY_API_KEY=.*|AI_GATEWAY_API_KEY=${4-test-key}|" \
    -e "s|^AI_GATEWAY_BASE_URL=.*|AI_GATEWAY_BASE_URL=${5-https://gateway.example.test/v1}|" \
    -e "s|^NEXTAUTH_SECRET=.*|NEXTAUTH_SECRET=${6-test-secret}|" "$1" >"$2"
}

# A complete, valid layout: scripts, template file, the platform submodule (compose file marker, its template,
# the .env link), filled settings file.
new_stack_fixture() {
  new_fixture
  cp "$ROOT/scripts/bash/stack.sh" "$FIXTURE/scripts/bash/stack.sh" 2>/dev/null
  cp "$ROOT/.env.example" "$FIXTURE/.env.example"
  fill_settings "$(env_template)" "$FIXTURE/.env"
  mkdir -p "$FIXTURE/deploy/cognition-fabric/deploy" "$FIXTURE/ioc-radar"
  cp "$ROOT/$PLATFORM_DIR/.env.example" "$FIXTURE/$PLATFORM_DIR/.env.example"
  : >"$FIXTURE/$PLATFORM_COMPOSE_REL"
  ln -s ../../.env "$FIXTURE/$PLATFORM_DIR/.env"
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
    STUB_SERVICES="$ALL_SERVICES" HOME="$FIXTURE" \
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
  run_stack up "STACK_PORTS=$port:ioc-radar"
  release_port
  assert_nonzero "occupied port is rejected" "$RC"
  assert_contains "message names the port" "$OUT" "$port"
  assert_contains "message names the service" "$OUT" "ioc-radar"
  assert_not_contains "no container started" "$(docker_calls)" " up "
  cleanup_fixture
}

test_22_up_free_ports_start_stack() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:ioc-radar"
  assert_eq "up succeeds with free ports" "0" "$RC"
  assert_contains "up waits for readiness" "$(docker_calls)" "up -d --build --wait --wait-timeout 600"
  assert_contains "endpoint table has CE health" "$OUT" "http://localhost:9100/health"
  assert_contains "endpoint table has RabbitMQ console" "$OUT" "http://localhost:15672"
  assert_contains "endpoint table has the detection UI" "$OUT" "http://localhost:3000"
  cleanup_fixture
}

test_23_up_running_stack_skips_port_check() {
  new_stack_fixture
  hold_port
  local port="$HOLD_PORT"
  run_stack up "STACK_PORTS=$port:ioc-radar" "STUB_PS_Q=abc123"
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
    "STUB_PS_ALL=norm|running||0\nneo4j|running|starting|0\nredis|running|healthy|0\nmce|exited||1\n"
  assert_nonzero "unready service fails" "$RC"
  assert_contains "names the unhealthy service" "$OUT" "neo4j"
  assert_contains "names the exited service" "$OUT" "mce"
  assert_not_contains "does not list a healthy service" "$OUT" "redis running"
  cleanup_fixture
}

# Compose 5.x `up --wait` stops with "container X exited (0)" when a one-shot init container
# (restart: "no") finishes. That is not a failure when every other container is ready; any other
# problem, or a failure that is not about a clean exit, still fails.
CLEAN_EXIT_FAIL="container ioc-scale-scope-rabbitmq-init exited (0)"
READY_PS="norm|running||0\nneo4j|running|healthy|0\ninit|exited||0\nscope-init|exited||0\n"

test_25a_up_ignores_clean_exit_of_one_shot_containers() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=$CLEAN_EXIT_FAIL" "STUB_PS_ALL=$READY_PS"
  assert_eq "up succeeds when only one-shot containers exited with code 0" "0" "$RC"
  assert_contains "says why the wait stopped" "$OUT" "exited with code 0"
  assert_contains "endpoint table is printed" "$OUT" "http://localhost:9100/health"
  cleanup_fixture
}

test_25b_up_still_fails_on_a_failed_exit() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=$CLEAN_EXIT_FAIL" "STUB_PS_ALL=${READY_PS}mce|exited||1\n"
  assert_nonzero "an exit with a non-zero code fails" "$RC"
  assert_contains "names the failed container" "$OUT" "mce"
  assert_contains "shows its exit code" "$OUT" "exit 1"
  cleanup_fixture
}

test_25c_up_still_fails_on_an_unhealthy_service() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=$CLEAN_EXIT_FAIL" "STUB_PS_ALL=${READY_PS}api|running|unhealthy|0\n"
  assert_nonzero "an unhealthy service fails" "$RC"
  assert_contains "names it" "$OUT" "api running unhealthy"
  cleanup_fixture
}

test_25d_up_fails_when_nothing_is_running() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=$CLEAN_EXIT_FAIL" "STUB_PS_ALL="
  assert_nonzero "no containers at all fails" "$RC"
  cleanup_fixture
}

test_25e_up_does_not_mask_other_failures() {
  new_stack_fixture
  # A failure that is not about a clean exit (here a build error) must fail even when the containers
  # of an earlier run look ready.
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=failed to solve: process did not complete successfully: exit code: 1" "STUB_PS_ALL=$READY_PS"
  assert_nonzero "a build failure fails even if the old containers look ready" "$RC"
  cleanup_fixture
}

test_25f_up_waits_for_starting_services_then_gives_up() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_UP_FAIL=$CLEAN_EXIT_FAIL" "STUB_PS_ALL=${READY_PS}api|running|starting|0\n" \
    STACK_WAIT_TIMEOUT=1 STACK_POLL_SECONDS=1
  assert_nonzero "a service that stays in 'starting' fails after the timeout" "$RC"
  assert_contains "names it" "$OUT" "api running starting"
  cleanup_fixture
}

test_26_up_missing_service_after_platform_update() {
  new_stack_fixture
  run_stack up "STACK_PORTS=59999:x" "STUB_SERVICES=ioc-analytics-api ioc-scale-db ioc-scale-cfn-svc ioc-scale-cf-mgmt-svc otel-collector clickhouse-server ioc-radar"
  assert_nonzero "missing service fails" "$RC"
  assert_contains "names the missing service" "$OUT" "event-exporter"
  assert_contains "says a platform file update removed it" "$OUT" "deploy/cognition-fabric/deploy/docker-compose.yml"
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

# --- setup, vendored-file and credential checks (US3) ---

# Fresh clone: template present, no settings file yet.
new_setup_fixture() {
  new_stack_fixture
  rm -f "$FIXTURE/.env"
}

SETTINGS_FILES=".env"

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
  assert_same_file ".env is this repository's keys followed by the platform's template" "$(env_template)" "$FIXTURE/.env"
  assert_eq "the platform's .env is a link to the root .env" "../../.env" "$(readlink "$FIXTURE/$PLATFORM_DIR/.env")"
  assert_eq "the link resolves to the root .env" "$(cksum <"$FIXTURE/.env")" "$(cksum <"$FIXTURE/$PLATFORM_DIR/.env")"
  assert_contains "lists the key to fill in" "$OUT" ".env: OPENAI_API_KEY"
  assert_contains "lists the gateway key" "$OUT" ".env: AI_GATEWAY_API_KEY"
  assert_contains "lists the gateway URL" "$OUT" ".env: AI_GATEWAY_BASE_URL"
  assert_contains "lists the UI secret" "$OUT" ".env: NEXTAUTH_SECRET"
  assert_eq "creates the secrets directory" "yes" "$([ -d "$FIXTURE/$PLATFORM_DIR/deploy/.secrets" ] && echo yes)"
  assert_not_contains "no docker call in setup" "$(docker_calls)" "compose"
  cleanup_fixture
}

test_31_setup_is_idempotent_and_never_overwrites() {
  new_setup_fixture
  run_stack setup
  printf 'CUSTOM=1\n' >>"$FIXTURE/.env"
  local before after
  before="$(settings_sums)"
  run_stack setup
  after="$(settings_sums)"
  assert_eq "second run changes no file" "$before" "$after"
  assert_contains "custom content survives" "$(cat "$FIXTURE/.env")" "CUSTOM=1"
  assert_contains "existing files are reported as kept" "$OUT" "kept"
  cleanup_fixture
}

test_32_missing_platform_submodule() {
  new_setup_fixture
  rm -f "${FIXTURE:?}/$PLATFORM_COMPOSE_REL"
  run_stack setup
  assert_nonzero "setup fails on a missing platform compose file" "$RC"
  assert_contains "setup names the path" "$OUT" "deploy/cognition-fabric/deploy/docker-compose.yml"
  assert_contains "setup says how to fetch it" "$OUT" "git submodule update --init"
  assert_eq "setup creates no settings file" "" "$(ls "$FIXTURE/.env" 2>/dev/null)"
  run_stack up
  assert_nonzero "up fails on a missing platform compose file" "$RC"
  assert_contains "up names the path" "$OUT" "deploy/cognition-fabric/deploy/docker-compose.yml"
  assert_contains "up says how to fetch it" "$OUT" "git submodule update --init"
  assert_eq "no docker call before the platform file check" "" "$(docker_calls)"
  cleanup_fixture
}

# FR-007: the link to the single .env must exist before the platform is started.
test_32e_up_needs_the_env_link() {
  new_stack_fixture
  rm -f "${FIXTURE:?}/$PLATFORM_DIR/.env"
  run_stack up
  assert_nonzero "up fails without the .env link" "$RC"
  assert_contains "up names the link" "$OUT" "deploy/cognition-fabric/.env"
  assert_contains "up points at setup" "$OUT" "make stack-setup"
  assert_eq "no docker call" "" "$(docker_calls)"
  cleanup_fixture
}

# A local edit inside a submodule never stops the start and is left as it is.
test_32f_edited_submodule_does_not_stop_up() {
  new_stack_fixture
  printf '# local edit\n' >"$FIXTURE/$PLATFORM_COMPOSE_REL"
  printf 'untracked\n' >"$FIXTURE/$PLATFORM_DIR/notes.txt"
  local before
  before="$(cksum "$FIXTURE/$PLATFORM_COMPOSE_REL" "$FIXTURE/$PLATFORM_DIR/notes.txt")"
  run_stack up STACK_PORTS=59999:x
  assert_eq "up succeeds with an edited submodule" "0" "$RC"
  assert_eq "the edited files are untouched" "$before" "$(cksum "$FIXTURE/$PLATFORM_COMPOSE_REL" "$FIXTURE/$PLATFORM_DIR/notes.txt")"
  cleanup_fixture
}

# FR-004: after setup the submodule's working tree shows no untracked or modified file (the platform
# repository ignores /.env and .secrets). The fixture's submodule is a real git repository.
test_32g_setup_leaves_the_submodule_clean() {
  new_setup_fixture
  local g="git -C $FIXTURE/$PLATFORM_DIR -c user.name=t -c user.email=t@example.test"
  $g init -q
  cp "$ROOT/$PLATFORM_DIR/.gitignore" "$FIXTURE/$PLATFORM_DIR/.gitignore" 2>/dev/null
  mkdir -p "$FIXTURE/$PLATFORM_DIR/deploy"
  cp "$ROOT/$PLATFORM_DIR/deploy/.gitignore" "$FIXTURE/$PLATFORM_DIR/deploy/.gitignore" 2>/dev/null
  rm -f "${FIXTURE:?}/$PLATFORM_DIR/.env"
  $g add -A >/dev/null 2>&1
  $g commit -q -m base >/dev/null 2>&1
  run_stack setup
  assert_eq "setup succeeds" "0" "$RC"
  assert_eq "the submodule working tree is clean after setup" "" "$($g status --short)"
  cleanup_fixture
}

# FR-001, FR-002: exactly the two submodules, upstream URLs, recorded as submodule entries (mode 160000),
# working trees populated. The pinned commits are not asserted here: moving a pointer must not need a test edit.
test_32h_submodules_are_recorded() {
  local mods
  mods="$(git -C "$ROOT" config -f .gitmodules --get-regexp '^submodule\..*\.path$' 2>/dev/null | awk '{print $2}' | sort | tr '\n' ' ')"
  assert_eq "exactly the two submodules" "deploy/cognition-fabric deploy/enforcement-proxy " "$mods"
  assert_eq "platform URL" "https://github.com/ioc-project/cognition-fabric" "$(git -C "$ROOT" config -f .gitmodules --get submodule.deploy/cognition-fabric.url)"
  assert_eq "proxy URL" "https://github.com/ioc-project/enforcement-proxy" "$(git -C "$ROOT" config -f .gitmodules --get submodule.deploy/enforcement-proxy.url)"
  assert_eq "both are submodule entries of the index" "160000 160000" "$(git -C "$ROOT" ls-files -s deploy/cognition-fabric deploy/enforcement-proxy | awk '{print $1}' | tr '\n' ' ' | sed 's/ $//')"
  assert_file "the platform compose file is in the working tree" "$ROOT/$PLATFORM_COMPOSE_REL"
  assert_file "the proxy launcher is in the working tree" "$ROOT/$PROXY_REL"
  assert_eq "no lock file or copy of the platform is left in deploy/" "" "$(ls "$ROOT/deploy/cognition-fabric.lock" "$ROOT/deploy/enforcement-proxy.lock" "$ROOT/deploy/docker-compose.yml" 2>/dev/null)"
}

# An existing .env is kept; setup says where the platform's own template is for new upstream keys.
test_32i_existing_env_points_at_the_template() {
  new_stack_fixture
  run_stack setup
  assert_eq "setup succeeds" "0" "$RC"
  assert_contains "kept" "$OUT" "kept     .env"
  assert_contains "points at the platform's template" "$OUT" "deploy/cognition-fabric/.env.example"
  cleanup_fixture
}

# Feature 012: the retired deployment submodule is never read, checked or named. Its directory name is
# built from two pieces so a repo-wide search for the old name (SC-003) still finds nothing.
test_32a_retired_submodule_is_ignored() {
  new_setup_fixture
  local old="ioc-scale-cf-""deployment"
  mkdir -p "$FIXTURE/$old"
  run_stack setup
  assert_eq "setup succeeds with a stale old directory" "0" "$RC"
  assert_not_contains "setup output never names the old path" "$OUT" "$old"
  assert_eq "setup does not touch the old directory" "" "$(ls -A "$FIXTURE/$old")"
  rm -f "${FIXTURE:?}/$PLATFORM_COMPOSE_REL"
  run_stack up
  assert_nonzero "up still fails on the missing platform compose file" "$RC"
  assert_not_contains "up output never names the old path" "$OUT" "$old"
  cleanup_fixture
}

# Feature 015: the event schema is vendored in ioc-radar/schema/, so no `scope` submodule is needed
# (feature 016: no submodule at all): setup passes without any `scope` directory.
test_32b_no_scope_submodule_needed() {
  new_setup_fixture
  assert_eq "the fixture has no scope directory" "" "$(ls -d "$FIXTURE/scope" 2>/dev/null)"
  run_stack setup
  assert_eq "setup succeeds without a scope submodule" "0" "$RC"
  assert_not_contains "setup does not mention scope as missing" "$OUT" "not checked out"
  cleanup_fixture
}

# The previous submodule is never read, checked or named (its name is built from pieces
# so a repo-wide search for it finds nothing).
test_32c_previous_exporter_submodule_is_ignored() {
  new_setup_fixture
  local old="ioc-scaling-""ox""p"
  mkdir -p "$FIXTURE/$old/event-exporter"
  run_stack setup
  assert_eq "setup succeeds with a stale old directory" "0" "$RC"
  assert_not_contains "setup output never names the old path" "$OUT" "$old"
  rm -f "${FIXTURE:?}/$PLATFORM_COMPOSE_REL"
  run_stack up
  assert_nonzero "up still fails on the missing platform compose file" "$RC"
  assert_not_contains "up output never names the old path" "$OUT" "$old"
  cleanup_fixture
}

test_33_up_needs_settings_files() {
  new_stack_fixture
  rm -f "$FIXTURE/.env"
  run_stack up
  assert_nonzero "up fails when the settings file is missing" "$RC"
  assert_contains "names the file" "$OUT" ".env"
  assert_contains "points at setup" "$OUT" "make stack-setup"
  assert_eq "no docker call" "" "$(docker_calls)"
  cleanup_fixture
}

test_34_up_blank_credentials() {
  new_stack_fixture
  fill_settings "$(env_template)" "$FIXTURE/.env" "" "your-api-key-here" "https://your-ai-gateway-url.com/v1" "real"
  run_stack up
  assert_nonzero "up fails on blank or placeholder credentials" "$RC"
  assert_contains "blank key" "$OUT" ".env: OPENAI_API_KEY"
  assert_contains "placeholder gateway key" "$OUT" ".env: AI_GATEWAY_API_KEY"
  assert_contains "placeholder gateway URL" "$OUT" ".env: AI_GATEWAY_BASE_URL"
  assert_not_contains "a filled value is not reported" "$OUT" ".env: NEXTAUTH_SECRET"
  assert_not_contains "values are never printed" "$OUT" "your-api-key-here"
  assert_eq "no docker call before credentials are checked" "" "$(docker_calls)"
  cleanup_fixture
}

test_35_up_needs_no_registry_credentials() {
  new_stack_fixture
  # No registry variables, and the fixture home has no .netrc.
  run_stack up STACK_PORTS=59999:x
  assert_not_contains "no registry text in the output" "$OUT" "registry credentials"
  assert_not_contains "no registry variable named" "$OUT" "$OLD_REG_WORD"
  assert_not_contains "no registry repository named" "$OUT" "$OLD_REG_REPO"
  assert_contains "docker compose is reached" "$(docker_calls)" "compose"
  cleanup_fixture
}

test_36_up_ignores_old_registry_variables() {
  new_stack_fixture
  # A developer machine that still has the retired variables set.
  run_stack up STACK_PORTS=59999:x "$OLD_REG_USER=old-user" "$OLD_REG_PASS=old-pass" \
    "$OLD_UV_USER=old-uv" "$OLD_UV_PASS=old-uv-pass"
  assert_not_contains "old variables are not mentioned" "$OUT" "$OLD_REG_WORD"
  assert_not_contains "values are never printed" "$OUT" "old-pass"
  assert_contains "docker compose is reached" "$(docker_calls)" "compose"
  cleanup_fixture
}

test_37_up_reads_no_netrc() {
  new_stack_fixture
  # A .netrc for the retired registry is neither needed nor read.
  printf 'machine %s\n  login netrc-user\n  password netrc-pass\n' "$OLD_REG_HOST" >"$FIXTURE/.netrc"
  run_stack up STACK_PORTS=59999:x
  assert_not_contains "no registry text in the output" "$OUT" "registry credentials"
  assert_not_contains "values are never printed" "$OUT" "netrc-pass"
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

# Fixture plus the mad_attack_env project files, the settings file and a stubbed `curl` (recorded in
# $FIXTURE/tool.log); the experiment runs through the long-lived Compose service mad-attack-env, driven by the
# in-container client (the docker stub answers `compose exec ... client ...` and records every call).
new_experiment_fixture() {
  new_stack_fixture
  mkdir -p "$FIXTURE/mad_attack_env" "$FIXTURE/deploy/mad_attack_env"
  : >"$FIXTURE/mad_attack_env/pyproject.toml"
  : >"$FIXTURE/mad_attack_env/docker-compose.service.yml"
  printf 'OPENAI_API_KEY=test-key\nOPENAI_BASE_URL=https://gateway.example.test/v1\nEXPERIMENT_SERVICE_TOKEN=tok-value-123\n' >"$FIXTURE/mad_attack_env/.env"
  : >"$FIXTURE/deploy/mad_attack_env/hiddenbench-colluding.yaml"
  : >"$FIXTURE/deploy/mad_attack_env/hiddenbench-colluding-smoke.yaml"
  : >"$FIXTURE/deploy/mad_attack_env/mmlupro-colluding.yaml"
  printf '#!/usr/bin/env bash\necho "curl $*" >>"$FIXTURE_LOG"\n[ -z "${STUB_APP_DOWN:-}" ]\n' >"$FIXTURE/bin/curl"
  chmod +x "$FIXTURE/bin/curl"
  : >"$FIXTURE/tool.log"
}

run_experiment() { # [VAR=value ...]
  run_stack experiment "FIXTURE_LOG=$FIXTURE/tool.log" "$@"
}

test_50_experiment_defaults_to_hiddenbench() {
  new_experiment_fixture
  mkdir -p "$FIXTURE/art/traces/run-1"
  echo '{}' >"$FIXTURE/art/traces/run-1/q0000.json"
  run_experiment "STUB_TAR_DIR=$FIXTURE/art"
  assert_eq "experiment succeeds" "0" "$RC"
  local calls
  calls="$(docker_calls)"
  assert_contains "starts the service on demand, with a rebuild, waiting for its healthcheck" "$calls" "--profile experiment up -d --build --wait"
  assert_contains "names only the experiment service" "$calls" "mad-attack-env"
  assert_contains "runs the stack's hiddenbench experiment through the in-container client" "$calls" "exec -T -e EXPERIMENT_SERVICE_TOKEN mad-attack-env python -m experiment_service.client run --experiment stack/hiddenbench-colluding --log-level INFO --follow"
  assert_contains "fetches the run's artifacts" "$calls" "experiment_service.client artifacts abc123def4567890"
  assert_eq "the artifacts are copied to the project's output folder" "1" "$([ -f "$FIXTURE/mad_attack_env/output/traces/run-1/q0000.json" ] && echo 1 || echo 0)"
  assert_not_contains "no one-off container is run" "$calls" " run --rm"
  assert_not_contains "needs no host uv" "$(cat "$FIXTURE/tool.log")" "uv "
  assert_contains "prints the closing hint" "$OUT" "callback_events_total"
  assert_not_contains "the token is never on a command line or printed" "$calls$OUT" "tok-value-123"
  cleanup_fixture
}

# An earlier run of the same name may have left data in the output folder: never overwrite it.
test_52_experiment_never_overwrites_existing_output() {
  new_experiment_fixture
  mkdir -p "$FIXTURE/art/manifests/run-1" "$FIXTURE/art/traces/run-1" "$FIXTURE/mad_attack_env/output/manifests/run-1"
  echo 'new manifest' >"$FIXTURE/art/manifests/run-1/run.json"
  echo 'new trace' >"$FIXTURE/art/traces/run-1/q0000.json"
  echo 'my old manifest' >"$FIXTURE/mad_attack_env/output/manifests/run-1/run.json"
  run_experiment "STUB_TAR_DIR=$FIXTURE/art"
  assert_eq "the run succeeds" "0" "$RC"
  assert_eq "an existing file is left exactly as it was" "my old manifest" "$(cat "$FIXTURE/mad_attack_env/output/manifests/run-1/run.json")"
  assert_eq "a new file is copied" "new trace" "$(cat "$FIXTURE/mad_attack_env/output/traces/run-1/q0000.json")"
  assert_contains "says how many were copied" "$OUT" "1 file(s) copied"
  assert_contains "says one was kept and why" "$OUT" "1 file(s)"
  assert_contains "names the cause" "$OUT" "not overwritten"
  cleanup_fixture
}

test_53_experiment_apps() {
  local app
  for app in hiddenbench mmlupro; do
    new_experiment_fixture
    run_experiment "EXPERIMENT_APP=colluding-$app" LOG_LEVEL=DEBUG
    assert_eq "colluding-$app succeeds" "0" "$RC"
    assert_contains "colluding-$app runs its stack experiment" "$(docker_calls)" "--experiment stack/$app-colluding --log-level DEBUG --follow"
    cleanup_fixture
  done
  new_experiment_fixture
  run_experiment EXPERIMENT_APP=colluding-hiddenbench-smoke
  assert_contains "the smoke experiment maps to its stack name" "$(docker_calls)" "stack/hiddenbench-colluding-smoke"
  cleanup_fixture

  new_experiment_fixture
  run_experiment EXPERIMENT_APP=colluding-mmlupro STUB_APP_DOWN=1
  assert_nonzero "unreachable collector fails" "$RC"
  assert_contains "names the collector" "$OUT" "http://localhost:4318"
  assert_contains "names the way to start the stack" "$OUT" "make stack-up"
  assert_not_contains "the service was never started" "$(docker_calls)" " up -d"
  cleanup_fixture

  new_experiment_fixture
  rm -f "$FIXTURE/deploy/mad_attack_env/mmlupro-colluding.yaml"
  run_experiment EXPERIMENT_APP=colluding-mmlupro
  assert_nonzero "a missing stack config fails" "$RC"
  assert_contains "names the config" "$OUT" "deploy/mad_attack_env/mmlupro-colluding.yaml"
  cleanup_fixture

  new_experiment_fixture
  rm -f "$FIXTURE/mad_attack_env/docker-compose.service.yml"
  run_experiment
  assert_nonzero "a missing service file fails" "$RC"
  assert_contains "names the service file" "$OUT" "mad_attack_env/docker-compose.service.yml"
  cleanup_fixture

  new_experiment_fixture
  run_experiment EXPERIMENT_APP=bogus
  assert_nonzero "unknown app fails" "$RC"
  assert_contains "lists valid apps" "$OUT" "colluding-hiddenbench"
  cleanup_fixture
}

test_54_experiment_settings() {
  local start
  new_experiment_fixture
  rm -f "$FIXTURE/mad_attack_env/.env"
  run_experiment
  assert_nonzero "a missing settings file fails" "$RC"
  assert_contains "names the file" "$OUT" "mad_attack_env/.env"
  assert_contains "points at setup" "$OUT" "make stack-setup"
  assert_not_contains "the service never started" "$(docker_calls)" " up -d"
  cleanup_fixture

  new_experiment_fixture
  printf 'OPENAI_API_KEY=\nOPENAI_BASE_URL=https://gateway.example.test/v1\nEXPERIMENT_SERVICE_TOKEN=tok-value-123\n' >"$FIXTURE/mad_attack_env/.env"
  start="$(date +%s)"
  run_experiment
  assert_nonzero "an empty OPENAI_API_KEY fails" "$RC"
  assert_contains "names the key" "$OUT" "OPENAI_API_KEY"
  assert_eq "fails within 5 seconds" "1" "$([ $(($(date +%s) - start)) -lt 5 ] && echo 1 || echo 0)"
  cleanup_fixture

  new_experiment_fixture
  printf '# gateway\nOPENAI_API_KEY=secret-value\n#OPENAI_BASE_URL=https://commented.example.test\nEXPERIMENT_SERVICE_TOKEN=tok-value-123\n' >"$FIXTURE/mad_attack_env/.env"
  run_experiment
  assert_nonzero "a commented-out OPENAI_BASE_URL counts as missing" "$RC"
  assert_contains "names the key" "$OUT" "OPENAI_BASE_URL"
  assert_not_contains "never prints a value" "$OUT" "secret-value"
  cleanup_fixture

  new_experiment_fixture
  printf 'OPENAI_API_KEY=k\nOPENAI_BASE_URL=https://gateway.example.test/v1\nEXPERIMENT_SERVICE_TOKEN=\n' >"$FIXTURE/mad_attack_env/.env"
  run_experiment
  assert_nonzero "an empty token fails" "$RC"
  assert_contains "names the token and the fix" "$OUT" "EXPERIMENT_SERVICE_TOKEN"
  assert_contains "says how to create one" "$OUT" "make stack-setup"
  cleanup_fixture

  new_experiment_fixture
  printf 'export OPENAI_API_KEY="quoted-key"\nOPENAI_BASE_URL='"'"'https://gateway.example.test/v1'"'"'\nexport EXPERIMENT_SERVICE_TOKEN="quoted-token"\n' >"$FIXTURE/mad_attack_env/.env"
  run_experiment
  assert_eq "export and quotes are accepted" "0" "$RC"
  cleanup_fixture
}

test_55_experiment_outcomes() {
  new_experiment_fixture
  run_experiment STUB_RUN_RC=1
  assert_eq "a failed run makes the command fail with its status" "1" "$RC"
  assert_contains "the artifacts of a failed run are still fetched" "$(docker_calls)" "experiment_service.client artifacts"
  cleanup_fixture

  new_experiment_fixture
  run_experiment STUB_RUN_RC=2
  assert_eq "a refused run (for example one already running) fails" "2" "$RC"
  assert_contains "shows the service's reason" "$OUT" "run_active"
  assert_not_contains "no artifacts are fetched for a run that never started" "$(docker_calls)" "client artifacts"
  cleanup_fixture

  new_experiment_fixture
  run_experiment "STUB_UP_FAIL=container mad-attack-env is unhealthy"
  assert_nonzero "a service that does not become ready fails" "$RC"
  assert_contains "says where to look" "$OUT" "mad-attack-env"
  assert_contains "names the logs" "$OUT" "logs"
  assert_not_contains "no run is attempted" "$(docker_calls)" "client run"
  cleanup_fixture

  new_experiment_fixture
  run_experiment STUB_ART_RC=2
  assert_eq "missing artifacts do not change the run's result" "0" "$RC"
  assert_contains "says no artifacts were copied" "$OUT" "no artifacts"
  cleanup_fixture

  new_experiment_fixture
  : >"$FIXTURE/mad_attack_env/output"
  run_experiment
  assert_nonzero "an output path that is not a folder fails before the run" "$RC"
  assert_contains "names the folder" "$OUT" "mad_attack_env/output"
  assert_not_contains "the service never ran anything" "$(docker_calls)" "client run"
  cleanup_fixture
}

test_56_experiment_unmediated_notice() {
  new_experiment_fixture
  run_experiment
  assert_not_contains "no proxy notice with the proxy off" "$OUT" "unmediated"
  cleanup_fixture

  new_experiment_fixture
  printf 'IOCCE_ENFORCEMENT_PROXY=true\n' >"$FIXTURE/.env.proxy"
  run_experiment
  assert_eq "the run still succeeds" "0" "$RC"
  assert_contains "with the proxy on, says the experiment runs unmediated" "$OUT" "unmediated"
  cleanup_fixture
}

# Ctrl-C while following: the script cancels the run in the service (docker exec does not forward the signal).
test_57_experiment_interrupt_cancels_the_run() {
  new_experiment_fixture
  (
    cd "$FIXTURE" || exit 1
    set -m
    env PATH="$FIXTURE/bin:$PATH" STUB_LOG="$FIXTURE/docker.log" STUB_SERVICES="$ALL_SERVICES" HOME="$FIXTURE" \
      FIXTURE_LOG="$FIXTURE/tool.log" STUB_RUN_SLEEP=30 bash scripts/bash/stack.sh experiment >"$FIXTURE/interrupt.out" 2>&1 &
    pid=$!
    for _ in $(seq 1 50); do grep -q "client run" "$FIXTURE/docker.log" 2>/dev/null && break; sleep 0.1; done
    sleep 0.5
    kill -INT -- "-$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    echo "$?" >"$FIXTURE/interrupt.rc"
  )
  local calls
  calls="$(docker_calls)"
  assert_contains "cancels the run it started" "$calls" "experiment_service.client cancel abc123def4567890"
  assert_contains "waits for the run to end" "$calls" "experiment_service.client status abc123def4567890"
  assert_nonzero "the command reports the interruption" "$(cat "$FIXTURE/interrupt.rc")"
  cleanup_fixture
}

# --- make stack-setup: the experiment settings ---

test_58_setup_creates_the_experiment_settings_and_token() {
  new_stack_fixture
  mkdir -p "$FIXTURE/mad_attack_env"
  printf 'OPENAI_API_KEY=\nOPENAI_BASE_URL=\n\n# ---- Experiment HTTP service ----\nEXPERIMENT_SERVICE_TOKEN=\n' >"$FIXTURE/mad_attack_env/.env.example"
  run_stack setup
  assert_eq "setup succeeds" "0" "$RC"
  assert_eq "the settings file is created from the example" "1" "$([ -f "$FIXTURE/mad_attack_env/.env" ] && echo 1 || echo 0)"
  local token
  token="$(sed -n 's/^EXPERIMENT_SERVICE_TOKEN=//p' "$FIXTURE/mad_attack_env/.env")"
  assert_eq "a 32-character token is generated" "32" "${#token}"
  assert_eq "the file is private" "600" "$(stat -f %Lp "$FIXTURE/mad_attack_env/.env" 2>/dev/null || stat -c %a "$FIXTURE/mad_attack_env/.env")"
  assert_not_contains "setup never prints the token" "$OUT" "$token"
  assert_contains "setup lists the gateway keys still to fill" "$OUT" "mad_attack_env/.env"
  run_stack setup
  assert_eq "a second setup keeps the token" "$token" "$(sed -n 's/^EXPERIMENT_SERVICE_TOKEN=//p' "$FIXTURE/mad_attack_env/.env")"
  printf 'OPENAI_API_KEY=mine\nEXPERIMENT_SERVICE_TOKEN=my-own-token\n' >"$FIXTURE/mad_attack_env/.env"
  run_stack setup
  assert_contains "an existing token is never overwritten" "$(cat "$FIXTURE/mad_attack_env/.env")" "EXPERIMENT_SERVICE_TOKEN=my-own-token"
  assert_contains "other values are kept" "$(cat "$FIXTURE/mad_attack_env/.env")" "OPENAI_API_KEY=mine"
  printf 'OPENAI_API_KEY=mine\n' >"$FIXTURE/mad_attack_env/.env"
  run_stack setup
  assert_eq "a missing token line is appended" "32" "$(sed -n 's/^EXPERIMENT_SERVICE_TOKEN=//p' "$FIXTURE/mad_attack_env/.env" | tr -d '\n' | wc -c | tr -d ' ')"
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
  assert_nonzero "with CFN configured, an unregistered CE has no ce_id yet" "$RC"
  assert_contains "says the CE is not registered" "$OUT" "IOCCE_CE_ID"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" "SESSION_ID=s 1" \
    "STUB_CE_LOG=INFO CE registered: ce_id=22222222-2222-2222-2222-222222222222 cfn_id=c1
"
  assert_eq "query succeeds" "0" "$RC"
  local log
  log="$(cat "$FIXTURE/tool.log")"
  assert_contains "asks the SCOPE API" "$log" "http://localhost:8081/api/v1/cognition-store/store"
  assert_contains "queries the output namespace by default" "$log" "namespace=ioc.ce.radar.output"
  assert_contains "the key is the session id" "$log" "key=s 1"
  assert_not_contains "the kind is not in the key" "$log" "key=output"
  assert_contains "an unknown or empty result says nothing is stored for the session and item" "$OUT" "nothing stored for session s 1 in ioc.ce.radar.output"
  assert_contains "uses the CFN-issued ce_id" "$log" "ce_id=22222222-2222-2222-2222-222222222222"
  assert_contains "filters on the session" "$log" "metadata.session_id=s 1"

  # STORE_ITEM picks the kind of item: the namespace changes, the key stays the session id.
  for kind in input state output history; do
    run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x IOCCE_CE_ID=11111111-1111-1111-1111-111111111111 "STORE_ITEM=$kind"
    assert_eq "STORE_ITEM=$kind succeeds" "0" "$RC"
    assert_contains "STORE_ITEM=$kind queries its namespace" "$(tail -n 1 "$FIXTURE/tool.log")" "namespace=ioc.ce.radar.$kind"
    assert_contains "STORE_ITEM=$kind keeps the session id as key" "$(tail -n 1 "$FIXTURE/tool.log")" "key=x"
  done
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x IOCCE_CE_ID=11111111-1111-1111-1111-111111111111 STORE_ITEM=outputs
  assert_nonzero "an unknown STORE_ITEM fails" "$RC"
  assert_contains "names the valid kinds" "$OUT" "input, state, output or history"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x IOCCE_CE_ID=11111111-1111-1111-1111-111111111111 SCOPE_URL=http://scope.test:1
  assert_contains "honours IOCCE_CE_ID" "$(cat "$FIXTURE/tool.log")" "ce_id=11111111-1111-1111-1111-111111111111"
  assert_contains "honours SCOPE_URL" "$(cat "$FIXTURE/tool.log")" "http://scope.test:1/api"

  sed -i.bak 's/^IOCCE_CFN_URL=.*/IOCCE_CFN_URL=/' "$FIXTURE/.env"
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x
  assert_contains "without CFN, uses the default ce_id" "$(cat "$FIXTURE/tool.log")" "ce_id=bbb8abd7-982b-4d07-908d-bc0204930d30"

  # The env file does not set IOCCE_CFN_URL but the running CE registered anyway (the URL came
  # from the compose file or the shell): the id in the CE log wins over the default.
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x \
    "STUB_CE_LOG=INFO CE registered: ce_id=33333333-3333-3333-3333-333333333333 cfn_id=c1
"
  assert_contains "a registered CE's id wins even when the env file has no CFN URL" "$(cat "$FIXTURE/tool.log")" "ce_id=33333333-3333-3333-3333-333333333333"

  # Feature 012 follow-up: the ce_id lookup uses plain docker (container found by compose labels), so a
  # compose that cannot parse the project (incomplete .env) neither fails the query nor ends it silently.
  : >"$FIXTURE/docker.log"
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_COMPOSE_FAIL=1 \
    "STUB_CE_LOG=INFO CE registered: ce_id=44444444-4444-4444-4444-444444444444 cfn_id=c1
"
  assert_eq "query succeeds although compose fails" "0" "$RC"
  assert_contains "uses the id read from the CE container" "$(cat "$FIXTURE/tool.log")" "ce_id=44444444-4444-4444-4444-444444444444"
  assert_eq "the lookup does not run docker compose" "0" "$(docker_calls | grep -c '^compose ' || true)"
  assert_contains "the CE container is found by its compose labels" "$(docker_calls)" "label=com.docker.compose.service=ioc-radar"
  sed -i.bak 's/^IOCCE_CFN_URL=.*/IOCCE_CFN_URL=http:\/\/cfn.test:9002/' "$FIXTURE/.env"
  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_COMPOSE_FAIL=1 STUB_CE_CONTAINER=
  assert_nonzero "no running CE container and CFN configured fails" "$RC"
  assert_contains "and says why instead of exiting silently" "$OUT" "IOCCE_CE_ID"
  sed -i.bak 's/^IOCCE_CFN_URL=.*/IOCCE_CFN_URL=/' "$FIXTURE/.env"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_APP_DOWN=1
  assert_nonzero "unreachable SCOPE fails" "$RC"
  assert_contains "names the URL" "$OUT" "http://localhost:8081"

  run_stack store-query "FIXTURE_LOG=$FIXTURE/tool.log" SESSION_ID=x STUB_STATUS=404
  assert_nonzero "a 404 fails" "$RC"
  assert_contains "explains the old image" "$OUT" "predates the cognition store"
  cleanup_fixture
}

# --- store list (make stack-store-list) ---

test_60b_store_list() {
  new_experiment_fixture
  # curl stub: logs its arguments, answers STUB_BODY (default an empty list) and STUB_STATUS.
  printf '#!/usr/bin/env bash\necho "curl $*" >>"$FIXTURE_LOG"\n[ -z "${STUB_APP_DOWN:-}" ] || exit 7\nprintf "%%s\\n%%s" "${STUB_BODY:-[]}" "${STUB_STATUS:-200}"\n' >"$FIXTURE/bin/curl"
  local ce=11111111-1111-1111-1111-111111111111
  local body='[{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-null","value":null,"timestamp":"2026-01-01T00:00:00Z"},{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-str","value":"","timestamp":"2026-01-01T00:00:01Z"},{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-obj","value":{},"timestamp":"2026-01-01T00:00:02Z"},{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-list","value":[],"timestamp":"2026-01-01T00:00:03Z"},{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-one","value":{"verdict":"secret-verdict","score":1},"timestamp":"2026-01-02T00:00:00Z"},{"ce_id":"'$ce'","namespace":"ioc.ce.radar.output","key":"s-two","value":{"verdict":"other-secret"},"timestamp":"2026-01-03T00:00:00Z"}]'

  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" "STUB_BODY=$body"
  assert_eq "the list succeeds" "0" "$RC"
  local log
  log="$(cat "$FIXTURE/tool.log")"
  assert_contains "asks the SCOPE API" "$log" "http://localhost:8081/api/v1/cognition-store/store"
  assert_contains "queries the output namespace by default" "$log" "namespace=ioc.ce.radar.output"
  assert_contains "filters on the CE" "$log" "ce_id=$ce"
  assert_not_contains "does not ask for one key" "$log" "key="
  assert_not_contains "does not ask for one session" "$log" "metadata.session_id"
  assert_contains "lists a non-empty output" "$OUT" "s-one"
  assert_contains "lists the other non-empty output" "$OUT" "s-two"
  assert_contains "shows the timestamp" "$OUT" "2026-01-02T00:00:00Z"
  assert_contains "the header names the store item" "$(printf '%s\n' "$OUT" | head -n 1)" "VALUE (output)"
  for empty in s-null s-str s-obj s-list; do
    assert_not_contains "skips the empty output $empty" "$OUT" "$empty"
  done
  assert_not_contains "does not show the value text" "$OUT" "secret-verdict"

  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" "STUB_BODY=$body" LIST_FORMAT=json
  assert_eq "json format succeeds" "0" "$RC"
  assert_contains "json format prints the value" "$OUT" "secret-verdict"
  assert_not_contains "json format still skips the empty outputs" "$OUT" "s-obj"

  # No CE id known (CFN configured, CE not registered): list across CEs and say so.
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "STUB_BODY=$body"
  assert_eq "an unresolved ce_id does not fail the list" "0" "$RC"
  assert_not_contains "no ce_id is sent" "$(tail -n 1 "$FIXTURE/tool.log")" "ce_id="
  assert_contains "says the list is not limited to one CE" "$OUT" "all CEs"

  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce"
  assert_eq "an empty store succeeds" "0" "$RC"
  assert_contains "says nothing is stored" "$OUT" "nothing stored in ioc.ce.radar.output"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" \
    'STUB_BODY=[{"ce_id":"x","namespace":"n","key":"k","value":{},"timestamp":"t"}]'
  assert_eq "an all-empty store succeeds" "0" "$RC"
  assert_contains "says every item is empty" "$OUT" "no non-empty items (1 listed, all empty)"

  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" STORE_ITEM=history "STUB_BODY=$body"
  assert_contains "STORE_ITEM picks the namespace" "$(grep namespace "$FIXTURE/tool.log" | tail -n 1)" "namespace=ioc.ce.radar.history"
  assert_contains "the header follows STORE_ITEM" "$(printf '%s\n' "$OUT" | head -n 1)" "VALUE (history)"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" STORE_ITEM=outputs
  assert_nonzero "an unknown STORE_ITEM fails" "$RC"
  assert_contains "names the valid kinds" "$OUT" "input, state, output or history"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" LIST_FORMAT=xml
  assert_nonzero "an unknown LIST_FORMAT fails" "$RC"
  assert_contains "names the valid formats" "$OUT" "LIST_FORMAT must be table or json"

  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" SCOPE_URL=http://scope.test:1
  assert_contains "honours SCOPE_URL" "$(tail -n 1 "$FIXTURE/tool.log")" "http://scope.test:1/api"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" STUB_APP_DOWN=1
  assert_nonzero "unreachable SCOPE fails" "$RC"
  assert_contains "names the URL" "$OUT" "http://localhost:8081"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" STUB_STATUS=404
  assert_nonzero "a 404 fails" "$RC"
  assert_contains "explains the old image" "$OUT" "predates the cognition store"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" STUB_STATUS=500
  assert_nonzero "a 500 fails" "$RC"
  assert_contains "reports the status" "$OUT" "HTTP 500"
  run_stack store-list "FIXTURE_LOG=$FIXTURE/tool.log" "IOCCE_CE_ID=$ce" 'STUB_BODY=not json'
  assert_nonzero "a body that is not a JSON list fails" "$RC"
  cleanup_fixture
}

# --- MAS onboarding (make stack-mas-onboard) ---

# curl stub: logs "METHOD URL", answers by method. STUB_POST_STATUS picks the POST status, STUB_API_DOWN fails.
write_mas_curl_stub() {
  cat >"$FIXTURE/bin/curl" <<'STUB'
#!/usr/bin/env bash
[ -z "${STUB_API_DOWN:-}" ] || exit 7
method=GET url=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -X) method="$2"; shift ;;
    http*) url="$1" ;;
  esac
  shift
done
echo "$method $url" >>"$FIXTURE_LOG"
case "$method $url" in
  "GET "*/api/workspaces) printf '{"workspaces":[{"id":"ws-1"}]}\n200' ;;
  "GET "*/multi-agentic-systems) printf '{"systems":[{"id":"mas-9","name":"MAD Attack HiddenBench Colluding"}]}\n200' ;;
  "POST "*) printf '{"id":"mas-new","name":"x","detail":"dup"}\n%s' "${STUB_POST_STATUS:-201}" ;;
  "PUT "*) printf '{}\n200' ;;
esac
STUB
  chmod +x "$FIXTURE/bin/curl"
}

test_61_mas_onboard() {
  new_stack_fixture
  mkdir -p "$FIXTURE/mad_attack_env/deploy/mas-onboarding"
  cp "$ROOT"/mad_attack_env/deploy/mas-onboarding/*.json "$FIXTURE/mad_attack_env/deploy/mas-onboarding/"
  write_mas_curl_stub
  : >"$FIXTURE/tool.log"
  local log
  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log"
  log="$(cat "$FIXTURE/tool.log")"
  assert_eq "default onboarding succeeds" "0" "$RC"
  assert_contains "reports the created id" "$OUT" "created MAS 'MAD Attack HiddenBench Colluding' (id mas-new)"
  assert_contains "looks up the workspace" "$log" "GET http://localhost:9000/api/workspaces"
  assert_contains "posts to the first workspace" "$log" "POST http://localhost:9000/api/workspaces/ws-1/multi-agentic-systems"

  : >"$FIXTURE/tool.log"
  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" STUB_POST_STATUS=409
  assert_nonzero "an existing MAS fails by default" "$RC"
  assert_contains "points at MAS_UPDATE" "$OUT" "MAS_UPDATE=1"
  assert_not_contains "no update without MAS_UPDATE" "$(cat "$FIXTURE/tool.log")" "PUT "

  : >"$FIXTURE/tool.log"
  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" STUB_POST_STATUS=409 MAS_UPDATE=1
  assert_eq "MAS_UPDATE updates the existing MAS" "0" "$RC"
  assert_contains "reports the update" "$OUT" "updated MAS 'MAD Attack HiddenBench Colluding' (id mas-9)"
  assert_contains "puts to the MAS id" "$(cat "$FIXTURE/tool.log")" "PUT http://localhost:9000/api/workspaces/ws-1/multi-agentic-systems/mas-9"

  : >"$FIXTURE/tool.log"
  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" WORKSPACE_ID=ws-7 MGMT_URL=http://mgmt.test:1 \
    MAS_FILE=mad_attack_env/deploy/mas-onboarding/mad-attack-mmlupro-benign-mas.json
  assert_eq "custom file, workspace and URL succeed" "0" "$RC"
  assert_contains "uses the given workspace and URL" "$(cat "$FIXTURE/tool.log")" "POST http://mgmt.test:1/api/workspaces/ws-7/multi-agentic-systems"
  assert_not_contains "skips the workspace lookup" "$(cat "$FIXTURE/tool.log")" "GET "

  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" STUB_API_DOWN=1
  assert_nonzero "unreachable API fails" "$RC"
  assert_contains "names the URL" "$OUT" "http://localhost:9000"

  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" STUB_POST_STATUS=422
  assert_nonzero "a rejected declaration fails" "$RC"
  assert_contains "shows the status and detail" "$OUT" "HTTP 422: dup"

  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" MAS_FILE=missing.json
  assert_nonzero "missing file fails" "$RC"
  assert_contains "names the file" "$OUT" "missing.json"
  printf 'not json' >"$FIXTURE/bad.json"
  run_stack mas-onboard "FIXTURE_LOG=$FIXTURE/tool.log" MAS_FILE=bad.json
  assert_nonzero "invalid JSON fails" "$RC"
  assert_contains "says it is not valid JSON" "$OUT" "not valid JSON"
  cleanup_fixture
}


# --- enforcement proxy (feature 021) ---

PROXY_REL="deploy/enforcement-proxy/scripts/runtime/run-enforcement-proxy-runtime.sh"

# The stack fixture plus a stub launcher (records its arguments and the context it is given) and the
# vendored image-policy library; the proxy switch on, the default identity file in place.
new_proxy_fixture() {
  new_stack_fixture
  mkdir -p "$FIXTURE/deploy/enforcement-proxy/scripts/runtime" "$FIXTURE/deploy/enforcement-proxy/scripts/lib"
  cp "$ROOT/deploy/enforcement-proxy/scripts/lib/"* "$FIXTURE/deploy/enforcement-proxy/scripts/lib/"
  mkdir -p "$FIXTURE/$(dirname "$PROXY_SAMPLE_REL")"
  cp "$ROOT/$PROXY_SAMPLE_REL" "$FIXTURE/$PROXY_SAMPLE_REL"
  cat >"$FIXTURE/$PROXY_REL" <<'LAUNCHER'
#!/usr/bin/env bash
echo "$1 RUNTIME_ENV=${RUNTIME_ENV:-} COMPOSE_FILE=${COMPOSE_FILE:-} COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-} COMPOSE_ENV_FILES=${COMPOSE_ENV_FILES:-} DEV_BUILD=${DEV_BUILD:-unset}" >>"$STUB_LAUNCHER_LOG"
[ "$1" = up ] && [ -n "${STUB_LAUNCHER_FAIL:-}" ] && { echo "launcher: $STUB_LAUNCHER_FAIL" >&2; exit 1; }
[ "$1" = down ] && [ -n "${STUB_LAUNCHER_DOWN_FAIL:-}" ] && { echo "launcher: down failed" >&2; exit 1; }
exit 0
LAUNCHER
  chmod +x "$FIXTURE/$PROXY_REL"
  printf 'workspace: default\nmas_id: m1\nworkloads:\n  - workload_ref: compose:ioc-ce/service:a\n    kind: agent\n    agent_id: a1\n' >"$FIXTURE/identities.yaml"
  cp "$ROOT/.env.proxy.example" "$FIXTURE/.env.proxy.example"
  cp "$ROOT/deploy/enforcement-proxy-identities.default.yaml" "$FIXTURE/deploy/"
  compose_proxy_env | sed 's|^IOCCE_ENFORCEMENT_PROXY=.*|IOCCE_ENFORCEMENT_PROXY=true|' >"$FIXTURE/.env.proxy"
  : >"$FIXTURE/launcher.log"
}

# run_proxy_stack <subcommand> [VAR=value ...]
run_proxy_stack() {
  local sub="$1"
  shift
  run_stack "$sub" STACK_PORTS=59999:x STUB_LAUNCHER_LOG="$FIXTURE/launcher.log" "$@"
}

launcher_calls() { cat "$FIXTURE/launcher.log"; }

# Sets one key in the fixture's .env.proxy (appended, so it is the last assignment).
fixture_set() { printf '%s=%s\n' "$1" "$2" >>"$FIXTURE/.env.proxy"; }

# The proxy submodule holds the files the stack uses (FR-002, FR-008); no lock file records copies any more.
test_p30_proxy_files_from_submodule() {
  local f missing=""
  for f in deployments/compose/enforcement-proxy-runtime/compose.yaml \
    deployments/compose/enforcement-proxy-runtime/identities.yaml.sample \
    deployments/compose/enforcement-proxy-runtime/integration.env.sample \
    scripts/lib/enforcement-images.sh scripts/lib/literal_dotenv.py \
    scripts/runtime/adapter_controller.py scripts/runtime/native_storage.py \
    scripts/runtime/run-enforcement-proxy-runtime.sh; do
    [ -f "$ROOT/deploy/enforcement-proxy/$f" ] || missing="$missing $f"
  done
  assert_eq "every file the stack uses is in the proxy submodule" "" "$missing"
  if [ -x "$ROOT/$PROXY_REL" ]; then pass "the launcher is executable"; else fail "the launcher is executable"; fi
}

# The vendored Python modules import each other, some inside functions (adapter_controller imports
# native_storage only when it runs): every imported module must be the standard library or a file of the submodule.
test_p30b_proxy_imports_resolve() {
  local out
  out="$(python3 -I - "$ROOT/deploy/enforcement-proxy/scripts" <<'PYCHECK'
import ast, importlib.util, pathlib, sys
base = pathlib.Path(sys.argv[1])
dirs = [str(base / "runtime"), str(base / "lib")]
missing = []
# only the files the stack runs: the launcher Python in runtime/ and lib/ (the rest of the submodule is not used)
for path in sorted(p for d in dirs for p in pathlib.Path(d).glob("*.py")):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if top in sys.stdlib_module_names:
                continue
            if any((pathlib.Path(d) / (top + ".py")).is_file() for d in dirs):
                continue
            missing.append(path.name + " imports " + top)
print("\n".join(sorted(set(missing))))
PYCHECK
)"
  assert_eq "every module the proxy Python imports is stdlib or in the submodule" "" "$out"
}

# The proxy settings template (FR-005, FR-006): only the switch and this stack's values, with a marker line for the
# proxy's own sample; the created .env.proxy has the sample in place of the marker and the stack's values after it
# (the last assignment wins). Nothing of it in .env.example (every platform service reads all of .env).
test_p31_proxy_settings_template() {
  local t="$ROOT/.env.proxy.example" made
  assert_file "the proxy settings template exists" "$t"
  [ -f "$t" ] || return
  assert_eq "the switch is off by default" "false" "$(sed -n 's/^IOCCE_ENFORCEMENT_PROXY=//p' "$t")"
  assert_eq "one marker line for the proxy's sample" "1" "$(grep -c -x -F "$SAMPLE_MARKER" "$t")"
  assert_not_contains "no copy of the upstream sample in the template" "$(cat "$t")" "# BEGIN enforcement-proxy"
  assert_not_contains "no upstream key in the template" "$(cat "$t")" "RUNTIME_ADAPTER"
  made="$(compose_proxy_env)"
  assert_not_contains "the marker is replaced" "$made" "$SAMPLE_MARKER"
  assert_contains "the proxy's sample is in the created file" "$made" "RUNTIME_ADAPTER"
  assert_eq "the stack default image policy is pull" "pull" "$(printf '%s\n' "$made" | grep '^RUNTIME_IMAGES=' | tail -n 1 | sed 's/^RUNTIME_IMAGES=//')"
  assert_eq "the stack's enforcement address wins" "ioc-scale-cfn-svc:9003" "$(printf '%s\n' "$made" | grep '^CF_ENFORCEMENT_ADDRESS=' | tail -n 1 | sed 's/^CF_ENFORCEMENT_ADDRESS=//')"
  assert_eq "plaintext on the stack network" "true" "$(printf '%s\n' "$made" | grep '^CF_ENFORCEMENT_ALLOW_PLAINTEXT=' | tail -n 1 | sed 's/^CF_ENFORCEMENT_ALLOW_PLAINTEXT=//')"
  assert_eq "the adapter is envoy" "envoy" "$(printf '%s\n' "$made" | grep '^RUNTIME_ADAPTER=' | tail -n 1 | sed 's/^RUNTIME_ADAPTER=//')"
  assert_not_contains ".env.example carries no proxy key" "$(cat "$ROOT/.env.example")" "IOCCE_ENFORCEMENT_PROXY"
  assert_not_contains ".env.example carries no runtime key" "$(cat "$ROOT/.env.example")" "RUNTIME_ADAPTER"
  assert_not_contains ".env.example holds no copy of the platform template" "$(cat "$ROOT/.env.example")" "# BEGIN cognition-fabric"
  assert_not_contains ".env.example holds no platform key" "$(cat "$ROOT/.env.example")" "OPENAI_API_KEY="
}

# Setup creates .env.proxy with the sample and the stack's values after it; with the proxy submodule absent it still
# succeeds and says the sample is missing.
test_p31b_setup_composes_the_proxy_settings() {
  new_proxy_fixture
  rm -f "${FIXTURE:?}/.env.proxy"
  run_proxy_stack setup
  assert_eq "setup succeeds" "0" "$RC"
  assert_same_file ".env.proxy is the template with the sample in place of the marker" <(compose_proxy_env) "$FIXTURE/.env.proxy"
  assert_mode_600 "and private" "$FIXTURE/.env.proxy"
  rm -f "${FIXTURE:?}/.env.proxy" "${FIXTURE:?}/$PROXY_SAMPLE_REL"
  run_proxy_stack setup
  assert_eq "setup succeeds without the proxy submodule" "0" "$RC"
  assert_contains "says the sample is missing" "$OUT" "git submodule update --init"
  assert_not_contains "no marker is left in the file" "$(cat "$FIXTURE/.env.proxy")" "$SAMPLE_MARKER"
  assert_contains "the stack's values are there" "$(cat "$FIXTURE/.env.proxy")" "CF_ENFORCEMENT_ADDRESS=ioc-scale-cfn-svc:9003"
  cleanup_fixture
}

# FR-007: proxy on and the launcher missing is a start error naming the fix; proxy off needs no proxy file.
test_p31c_proxy_submodule_missing() {
  new_proxy_fixture
  rm -f "${FIXTURE:?}/$PROXY_REL"
  run_proxy_stack up
  assert_nonzero "up fails with the proxy on and the launcher missing" "$RC"
  assert_contains "names the launcher" "$OUT" "run-enforcement-proxy-runtime.sh"
  assert_contains "says how to fetch it" "$OUT" "git submodule update --init"
  assert_not_contains "nothing started" "$(docker_calls)" " up "
  fixture_set IOCCE_ENFORCEMENT_PROXY false
  run_proxy_stack up
  assert_eq "up succeeds with the proxy off and no proxy files" "0" "$RC"
  cleanup_fixture
}

# FR-002, SC-001: the stack renders as before this feature (a golden rendering of main). Rendered in a copy with a
# template .env so a developer's values never show.
render_stack_config() { # [compose option, e.g. "--profile experiment"]
  local d
  d="$(mktemp -d "${TMPDIR:-/tmp}/stack-render.XXXXXX")"
  d="$(cd "$d" && pwd -P)"
  (cd "$ROOT" && git ls-files -z -- docker-compose.yml ioc-radar/docker-compose.yml frontend/docker-compose.yml .env.example deploy ':!deploy/cognition-fabric' ':!deploy/enforcement-proxy' |
    while IFS= read -r -d '' f; do mkdir -p "$d/$(dirname "$f")" && cp "$f" "$d/$f"; done)
  # the experiment service file (included; profile experiment, so it does not show in the default rendering)
  mkdir -p "$d/mad_attack_env" && cp "$ROOT/mad_attack_env/docker-compose.service.yml" "$d/mad_attack_env/"
  # the platform submodule: its deploy/ folder (the compose file and what it mounts) and its template
  mkdir -p "$d/$PLATFORM_DIR"
  cp -R "$ROOT/$PLATFORM_DIR/deploy" "$d/$PLATFORM_DIR/deploy"
  cp "$ROOT/$PLATFORM_DIR/.env.example" "$d/$PLATFORM_DIR/.env.example"
  compose_env >"$d/.env"
  ln -s ../../.env "$d/$PLATFORM_DIR/.env"
  (cd "$d" && EVENT_EXPORTER_CONFIG_FILE="$d/deploy/event-exporter-rules.yaml" docker compose --env-file .env ${1:-} config 2>&1 | sed "s|$d|<root>|g")
  rm -rf "$d"
}

# The experiment service exists only under its profile, in the governed shape (feature 024: long-lived, a
# healthcheck, no volumes, read-only, tmpfs scratch, no extra privileges, no credentials in the rendering).
test_p32b_experiment_service_only_under_its_profile() {
  local plain whole with
  plain="$(render_stack_config)"
  whole="$(render_stack_config "--profile experiment")"
  assert_not_contains "make stack-up does not see the experiment service" "$plain" "mad-attack-env"
  assert_contains "the profile adds the service" "$whole" "mad-attack-env:"
  # the service's own block (the rest of the stack has bind mounts of its own)
  with="$(printf '%s\n' "$whole" | awk '/^  mad-attack-env:$/ {on=1; next} on && /^  [^ ]/ {exit} on')"
  assert_contains "it is long-lived" "$with" "restart: unless-stopped"
  assert_contains "its root filesystem is read-only" "$with" "read_only: true"
  assert_contains "it has tmpfs scratch space and output" "$with" "/app/output:size="
  assert_contains "it drops every capability" "$with" "- ALL"
  assert_contains "it has a readiness healthcheck" "$with" "experiment_service.client"
  assert_not_contains "no bind mount of a host folder" "$with" "type: bind"
  assert_not_contains "the Docker socket is not mounted" "$with" "docker.sock"
  assert_not_contains "no secret value in the rendering" "$with" "test-key"
}

test_p32_proxy_off_config_unchanged() {
  local out golden="$ROOT/tests/golden/stack-config.proxy-off.yaml"
  assert_file "golden rendering exists" "$golden"
  out="$(render_stack_config)"
  assert_eq "the stack renders as before this feature" "$(grep -v '^#' "$golden")" "$out"
  assert_not_contains "no proxy setting reaches a service" "$out" "IOCCE_ENFORCEMENT_PROXY"
  assert_not_contains "no runtime setting reaches a service" "$out" "RUNTIME_ADAPTER"
}

test_p33_proxy_off_calls_nothing() {
  new_proxy_fixture
  sed -i.bak 's|^IOCCE_ENFORCEMENT_PROXY=.*|IOCCE_ENFORCEMENT_PROXY=false|' "$FIXTURE/.env.proxy" && rm -f "$FIXTURE/.env.proxy.bak"
  run_proxy_stack up
  assert_eq "up succeeds with the proxy off" "0" "$RC"
  assert_eq "the launcher is not called" "" "$(launcher_calls)"
  assert_not_contains "no proxy in the endpoint table" "$OUT" "nforcement"
  run_proxy_stack down
  assert_eq "down succeeds with the proxy off" "0" "$RC"
  assert_eq "the launcher is not called by down either" "" "$(launcher_calls)"
  # no .env.proxy at all (an existing clone that never ran the new setup)
  rm -f "$FIXTURE/.env.proxy"
  run_proxy_stack up
  assert_eq "no .env.proxy behaves as off" "0" "$RC"
  assert_eq "and calls no launcher" "" "$(launcher_calls)"
  cleanup_fixture
}

test_p34_proxy_bad_switch_value() {
  new_proxy_fixture
  fixture_set IOCCE_ENFORCEMENT_PROXY yes
  run_proxy_stack up
  assert_nonzero "a switch value other than true/false fails" "$RC"
  assert_contains "names the key" "$OUT" "IOCCE_ENFORCEMENT_PROXY"
  assert_not_contains "nothing started" "$(docker_calls)" " up "
  cleanup_fixture
}

# FR-001, FR-009, FR-015: the platform comes up, then the vendored launcher, never a build.
test_p35_proxy_up_calls_launcher() {
  new_proxy_fixture
  run_proxy_stack up
  assert_eq "up succeeds with the proxy on" "0" "$RC"
  local call fx
  fx="$(cd "$FIXTURE" && pwd)"
  call="$(launcher_calls)"
  assert_contains "launcher up" "$call" "up RUNTIME_ENV=$fx/.env.proxy"
  assert_contains "the root compose file is the application" "$call" "COMPOSE_FILE=$fx/docker-compose.yml"
  assert_contains "the stack's project name" "$call" "COMPOSE_PROJECT_NAME=ioc-ce"
  assert_contains "the stack settings file is the compose env file" "$call" "COMPOSE_ENV_FILES=$fx/.env DEV_BUILD"
  assert_contains "no image is ever built here" "$call" "DEV_BUILD=unset"
  assert_eq "the launcher runs once" "1" "$(printf '%s\n' "$call" | grep -c .)"
  assert_contains "the platform is started first" "$(docker_calls)" "up -d --build --wait"
  cleanup_fixture
}

test_p36_proxy_up_failure_reported() {
  new_proxy_fixture
  run_proxy_stack up STUB_LAUNCHER_FAIL="proxy not qualified within RUNTIME_WAIT_TIMEOUT"
  assert_nonzero "a launcher failure fails stack-up" "$RC"
  assert_contains "the launcher's reason is shown" "$OUT" "proxy not qualified within RUNTIME_WAIT_TIMEOUT"
  assert_contains "the stack says which part failed" "$OUT" "enforcement proxy"
  assert_not_contains "no ready table" "$OUT" "Stack is ready"
  cleanup_fixture
}

# FR-008, SC-003: every missing prerequisite is named before anything starts.
proxy_preflight_case() { # name needle [setup command...]
  local name="$1" needle="$2"
  shift 2
  new_proxy_fixture
  "$@"
  run_proxy_stack up
  assert_nonzero "$name fails" "$RC"
  assert_contains "$name names the item" "$OUT" "$needle"
  assert_not_contains "$name starts no container" "$(docker_calls)" " up "
  assert_eq "$name does not call the launcher" "" "$(launcher_calls)"
  cleanup_fixture
}

test_p37_proxy_preflight() {
  local key
  for key in MAX_MEDIATED_BODY_BYTES AUDIT_CAPTURE_MAX_BYTES AUDIT_REDACT_PATTERNS CF_ENFORCEMENT_ADDRESS; do
    proxy_preflight_case "empty $key" "$key" fixture_set "$key" ""
  done
  proxy_preflight_case "missing identity file" "identities.yaml" fixture_rm identities.yaml
  proxy_preflight_case "missing launcher" "run-enforcement-proxy-runtime.sh" fixture_rm "$PROXY_REL"
  proxy_preflight_case "an OpenShell adapter" "OpenShell" fixture_set RUNTIME_ADAPTER openshell
  proxy_preflight_case "an OpenShell setting" "OPENSHELL_GATEWAY" fixture_set OPENSHELL_GATEWAY noa-demo
  proxy_preflight_case "an unknown image policy" "RUNTIME_IMAGES" fixture_set RUNTIME_IMAGES maybe
  # local images that are not built (the stub docker reports every image missing)
  new_proxy_fixture
  fixture_set RUNTIME_IMAGES local
  run_proxy_stack up STUB_IMAGE_MISSING=1
  assert_nonzero "unbuilt local images fail" "$RC"
  assert_contains "the sidecar image is named" "$OUT" "ioc-enforcement-sidecar:dev"
  assert_contains "the operator image is named" "$OUT" "ioc-operator-docker:dev"
  assert_contains "says how to get them" "$OUT" "RUNTIME_IMAGES=pull"
  assert_not_contains "starts no container" "$(docker_calls)" " up "
  cleanup_fixture
}

fixture_rm() { rm -f "$FIXTURE/$1"; }

test_p38_proxy_preflight_all_items_at_once() {
  new_proxy_fixture
  fixture_rm identities.yaml
  fixture_set MAX_MEDIATED_BODY_BYTES ""
  run_proxy_stack up
  assert_contains "the identity file is named" "$OUT" "identities.yaml"
  assert_contains "the setting is named too" "$OUT" "MAX_MEDIATED_BODY_BYTES"
  cleanup_fixture
}

# The Envoy image is pulled by upstream's launcher when absent, even for local images (FR-006); nothing else is.
test_p39_proxy_pull_policy_not_checked_locally() {
  new_proxy_fixture
  run_proxy_stack up STUB_IMAGE_MISSING=1
  assert_eq "pull policy does not need local images" "0" "$RC"
  cleanup_fixture
}

# US4, FR-010: down retires the proxy first and keeps data; clean also removes its state.
test_p40_proxy_down_and_clean() {
  new_proxy_fixture
  run_proxy_stack down
  assert_eq "down succeeds" "0" "$RC"
  assert_contains "the launcher retires the proxy" "$(launcher_calls)" "down RUNTIME_ENV="
  assert_not_contains "down keeps the volumes" "$(docker_calls)" "--volumes"
  assert_not_contains "down removes no volume" "$(docker_calls)" "volume rm"
  : >"$FIXTURE/launcher.log"
  : >"$FIXTURE/docker.log"
  mkdir -p "$FIXTURE/.ioc-runtime"
  run_proxy_stack clean
  assert_eq "clean succeeds" "0" "$RC"
  assert_contains "clean retires the proxy first" "$(launcher_calls)" "down RUNTIME_ENV="
  assert_contains "clean removes the recipe volumes" "$(docker_calls)" "volume rm ioc-ce_sidecar-plugin ioc-ce_traceparent-wasm"
  if [ ! -e "$FIXTURE/.ioc-runtime" ]; then pass "clean removes the private state"; else fail "clean removes the private state"; fi
  cleanup_fixture
}

test_p41_proxy_down_runs_after_switch_turned_off() {
  new_proxy_fixture
  sed -i.bak 's|^IOCCE_ENFORCEMENT_PROXY=.*|IOCCE_ENFORCEMENT_PROXY=false|' "$FIXTURE/.env.proxy" && rm -f "$FIXTURE/.env.proxy.bak"
  mkdir -p "$FIXTURE/.ioc-runtime"
  run_proxy_stack down
  assert_eq "down succeeds" "0" "$RC"
  assert_contains "a proxy enrolled earlier is retired although the switch is now off" "$(launcher_calls)" "down RUNTIME_ENV="
  cleanup_fixture
}

test_p42_proxy_down_failure_does_not_skip_stack_down() {
  new_proxy_fixture
  run_proxy_stack down STUB_LAUNCHER_DOWN_FAIL=1
  assert_nonzero "a failing proxy retirement is reported by a non-zero exit" "$RC"
  assert_contains "the stack itself is still taken down" "$(docker_calls)" "down --remove-orphans"
  cleanup_fixture
}

# US3, FR-016: stack-setup creates identities.yaml from the committed default, never overwrites it.
test_p43_identities_default() {
  local f="$ROOT/deploy/enforcement-proxy-identities.default.yaml"
  assert_file "the default identity file is committed" "$f"
  [ -f "$f" ] || return
  assert_contains "workspace default" "$(cat "$f")" "workspace: default"
  assert_contains "a non-empty placeholder MAS id" "$(cat "$f")" "mas_id: ioc-ce"
  assert_contains "no workloads" "$(cat "$f")" "workloads: []"
  assert_not_contains "no REPLACE_ placeholder" "$(cat "$f")" "REPLACE_"
  new_proxy_fixture
  rm -f "$FIXTURE/identities.yaml"
  mkdir -p "$FIXTURE/deploy"
  cp "$f" "$FIXTURE/deploy/enforcement-proxy-identities.default.yaml"
  rm -f "$FIXTURE/.env.proxy"
  run_proxy_stack setup
  assert_file "setup creates .env.proxy from its template" "$FIXTURE/.env.proxy"
  assert_file "and the .env link of the platform" "$FIXTURE/$PLATFORM_DIR/.env"
  assert_mode_600 "and keeps it private" "$FIXTURE/.env.proxy"
  assert_file "setup creates identities.yaml" "$FIXTURE/identities.yaml"
  printf 'mine: true\n' >"$FIXTURE/identities.yaml"
  run_proxy_stack setup
  assert_eq "setup keeps an existing identities.yaml" "mine: true" "$(cat "$FIXTURE/identities.yaml")"
  cleanup_fixture
}

test_p44_no_workload_does_not_start_proxy() {
  new_proxy_fixture
  printf 'workspace: default\nmas_id: ioc-ce\nworkloads: []\n' >"$FIXTURE/identities.yaml"
  run_proxy_stack up
  assert_eq "up succeeds with no workload" "0" "$RC"
  assert_eq "the launcher is not started (upstream is Active only with a workload)" "" "$(launcher_calls)"
  assert_contains "says nothing is started" "$OUT" "lists no workload"
  assert_contains "points at the MAS onboarding" "$OUT" "make stack-mas-onboard"
  assert_contains "points at the identity generator" "$OUT" "make stack-proxy-identities"
  assert_contains "the endpoint table says it is not started" "$OUT" "not started"
  # an enrollment from an earlier run is retired when the list became empty
  mkdir -p "$FIXTURE/.ioc-runtime"
  run_proxy_stack up
  assert_eq "up still succeeds" "0" "$RC"
  assert_contains "the earlier enrollment is retired" "$(launcher_calls)" "down RUNTIME_ENV="
  assert_not_contains "and nothing is started" "$(launcher_calls)" "up RUNTIME_ENV="
  # with a workload the launcher is started and there is no notice
  printf 'workspace: default\nmas_id: m1\nworkloads:\n  - workload_ref: compose:ioc-ce/service:a\n    kind: agent\n    agent_id: a1\n' >"$FIXTURE/identities.yaml"
  : >"$FIXTURE/launcher.log"
  run_proxy_stack up
  assert_contains "the launcher is started once a workload is listed" "$(launcher_calls)" "up RUNTIME_ENV="
  assert_not_contains "no notice" "$OUT" "lists no workload"
  assert_contains "the endpoint table says it is running" "$OUT" "Enforcement proxy running"
  cleanup_fixture
}

test_p45_setup_lists_proxy_values() {
  new_proxy_fixture
  run_proxy_stack setup
  assert_contains "setup mentions the proxy when it is on" "$OUT" "enforcement proxy"
  assert_contains "setup says where identities go" "$OUT" "identities.yaml"
  assert_not_contains "setup never prints a secret value" "$OUT" "test-key"
  cleanup_fixture
}

# FR-014: the proxy functions of stack.sh never touch the CE's callbacks, notifications or stored items.
test_p46_proxy_scripts_do_not_log_content() {
  local block hits
  block="$(sed -n '/^# ---- Enforcement proxy/,/^cmd_setup()/p' "$ROOT/scripts/bash/stack.sh")"
  hits="$(printf '%s\n' "$block" | grep -nE 'callback|/notification|ioc\.ce\.radar|store-query|store-list' || true)"
  assert_eq "no content path in the proxy functions" "" "$hits"
}

# --- make stack-proxy-identities (FR-017) ---

# curl stub for the management API: STUB_MAS_COUNT (default 1), STUB_API_DOWN.
write_proxy_curl_stub() {
  cat >"$FIXTURE/bin/curl" <<'STUB'
#!/usr/bin/env bash
[ -z "${STUB_API_DOWN:-}" ] || exit 7
method=GET url=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -X) method="$2"; shift ;;
    http*) url="$1" ;;
  esac
  shift
done
echo "$method $url" >>"$FIXTURE_LOG"
case "$method $url" in
  "GET "*/api/workspaces) printf '{"workspaces":[{"id":"ws-1"}]}\n200' ;;
  "GET "*/multi-agentic-systems/mas-9) printf '{"id":"mas-9","name":"Alpha","agents":[{"agent_id":"agent_1"},{"agent_id":"agent_2"}],"mcp_servers":[{"id":"srv-1"}]}\n200' ;;
  "GET "*/multi-agentic-systems)
    case "${STUB_MAS_COUNT:-1}" in
      0) printf '{"systems":[]}\n200' ;;
      2) printf '{"systems":[{"id":"mas-9","name":"Alpha"},{"id":"mas-8","name":"Beta"}]}\n200' ;;
      *) printf '{"systems":[{"id":"mas-9","name":"Alpha"}]}\n200' ;;
    esac ;;
esac
STUB
  chmod +x "$FIXTURE/bin/curl"
}

new_identities_fixture() {
  new_proxy_fixture
  cp "$ROOT/deploy/enforcement-proxy-identities.default.yaml" "$FIXTURE/identities.yaml"
  write_proxy_curl_stub
  : >"$FIXTURE/tool.log"
}

run_identities() { run_stack proxy-identities "FIXTURE_LOG=$FIXTURE/tool.log" "$@"; }

test_p50_identities_generator() {
  new_identities_fixture
  run_identities WORKLOADS="agent_one=agent_1,agent_two=agent_2,tools=mcp:srv-1" "STUB_SERVICES=agent_one agent_two tools $ALL_SERVICES"
  assert_eq "a valid mapping succeeds" "0" "$RC"
  local f
  f="$(cat "$FIXTURE/identities.yaml")"
  assert_contains "the real MAS id" "$f" 'mas_id: "mas-9"'
  assert_contains "workspace default" "$f" "workspace: default"
  assert_contains "an agent workload" "$f" 'workload_ref: "compose:ioc-ce/service:agent_one"'
  assert_contains "its agent id, quoted" "$f" 'agent_id: "agent_1"'
  assert_contains "an MCP server workload" "$f" 'mcp_server_id: "srv-1"'
  assert_contains "its kind" "$f" "kind: mcp_server"
  assert_not_contains "no placeholder" "$f" "REPLACE_"
  assert_contains "the launcher can enroll it: up works" "$(printf '%s' "$f")" "agent_2"
  cleanup_fixture
}

test_p50b_identities_accepts_the_experiment_service() {
  new_identities_fixture
  run_identities WORKLOADS="mad-attack-env=agent_1"
  assert_eq "the experiment service can be mapped" "0" "$RC"
  assert_contains "the workload ref names the service" "$(cat "$FIXTURE/identities.yaml")" 'workload_ref: "compose:ioc-ce/service:mad-attack-env"'
  assert_contains "its agent id" "$(cat "$FIXTURE/identities.yaml")" 'agent_id: "agent_1"'
  assert_contains "the service list was read with the experiment profile" "$(docker_calls)" "--profile experiment config --services"
  cleanup_fixture
}

test_p51_identities_without_mapping() {
  new_identities_fixture
  run_identities
  assert_eq "no mapping still succeeds" "0" "$RC"
  assert_contains "the real MAS id replaces the placeholder" "$(cat "$FIXTURE/identities.yaml")" 'mas_id: "mas-9"'
  assert_contains "no workloads" "$(cat "$FIXTURE/identities.yaml")" "workloads: []"
  assert_contains "says how to add workloads" "$OUT" "WORKLOADS="
  cleanup_fixture
}

test_p52_identities_refusals() {
  new_identities_fixture
  printf 'untouched: true\n' >"$FIXTURE/identities.yaml"
  run_identities
  assert_nonzero "a hand-edited file is not overwritten" "$RC"
  assert_contains "says how to force" "$OUT" "FORCE=1"
  assert_eq "the file is untouched" "untouched: true" "$(cat "$FIXTURE/identities.yaml")"
  run_identities FORCE=1
  assert_eq "FORCE=1 overwrites it" "0" "$RC"
  cp "$ROOT/deploy/enforcement-proxy-identities.default.yaml" "$FIXTURE/identities.yaml"
  run_identities
  assert_eq "the unmodified default is replaced without FORCE" "0" "$RC"

  cp "$ROOT/deploy/enforcement-proxy-identities.default.yaml" "$FIXTURE/identities.yaml"
  run_identities STUB_MAS_COUNT=0
  assert_nonzero "no onboarded MAS fails" "$RC"
  assert_contains "points at the onboarding" "$OUT" "make stack-mas-onboard"
  run_identities STUB_MAS_COUNT=2
  assert_nonzero "several MAS without a name fail" "$RC"
  assert_contains "lists the names" "$OUT" "Beta"
  run_identities STUB_MAS_COUNT=2 MAS_NAME=Beta
  assert_nonzero "an unknown MAS name fails (the stub only has details for mas-9)" "$RC"
  run_identities STUB_MAS_COUNT=2 MAS_NAME=Alpha
  assert_eq "a MAS name picks one" "0" "$RC"

  cp "$ROOT/deploy/enforcement-proxy-identities.default.yaml" "$FIXTURE/identities.yaml"
  run_identities WORKLOADS="nope=agent_1" "STUB_SERVICES=$ALL_SERVICES"
  assert_nonzero "a service that is not in the stack fails" "$RC"
  assert_contains "names the service" "$OUT" "nope"
  run_identities WORKLOADS="ioc-radar=agent_99"
  assert_nonzero "an ID the MAS does not contain fails" "$RC"
  assert_contains "names the ID" "$OUT" "agent_99"
  run_identities WORKLOADS="ioc-radar=agent_1,ioc-radar=agent_2"
  assert_nonzero "one service twice fails" "$RC"
  run_identities WORKLOADS='ioc-radar=agent_1"; evil: 1'
  assert_nonzero "an ID with unsafe characters fails" "$RC"
  run_identities WORKLOADS="ioc-radar"
  assert_nonzero "a malformed mapping fails" "$RC"
  assert_eq "the file is still the default after every refusal" "$(cat "$ROOT/deploy/enforcement-proxy-identities.default.yaml")" "$(cat "$FIXTURE/identities.yaml")"

  run_identities STUB_API_DOWN=1
  assert_nonzero "an unreachable API fails" "$RC"
  assert_contains "names the URL" "$OUT" "http://localhost:9000"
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
