#!/usr/bin/env bash
# Copyright 2026 Cisco Systems, Inc. and its affiliates
#
# SPDX-License-Identifier: Apache-2.0

# Boot, inspect and stop the whole CF + SCOPE + enforcement proxy stack.
# Run `task --list` for the standard interface; --help describes direct use.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
stack_env="${STACK_ENV:-${root}/../.env}"
stack_compose="${root}/docker-compose.yml"
# Pinned so a checkout or worktree with another directory name still manages
# the same stack (fixed container_name values would otherwise collide) and the
# default network keeps the name the sibling enforcement proxy expects.
project="${COMPOSE_PROJECT_NAME:-ioc-scale-cf-deployment}"

usage() {
  cat <<'USAGE'
Usage: bash deploy/scripts/run-stack.sh up|down|status|logs|config|pull|doctor
       bash deploy/scripts/run-stack.sh --help

Run direct commands from the repository root; use task deploy:* for root .env.

Environment:
  STACK_ENV             environment file (default: root .env)
  STACK_CE              demo (default), template or none
  STACK_ENFORCEMENT     empty (default) or envoy
  STACK_SERVICE         optional service for logs
  STACK_WAIT_TIMEOUT    seconds `up` waits for services to settle (default 180)
  COMPOSE_PROJECT_NAME  Compose project name (default: ioc-scale-cf-deployment)

`up` runs `docker compose up -d`, then waits until every container is running
(and healthy where a healthcheck exists) or has exited 0 (one-shot init jobs).
`down` stops and removes containers and the network, and preserves volumes.
`doctor` checks Docker, the environment file and the rendered Compose config.
Demo CE needs a config file (demo-ce/config/config.json, or DEMO_CE_CONFIG_FILE).
STACK_ENFORCEMENT=envoy enables the optional Envoy overlay (see enforcement/README.md).
USAGE
}

die() { echo "$*" >&2; exit 2; }

case "${1:-up}" in
  -h|--help|help) usage; exit 0 ;;
esac

action="${1:-up}"
shift || true
[[ $# -eq 0 ]] || die "${action} accepts no extra arguments"

enforcement="${STACK_ENFORCEMENT:-}"
case "${enforcement}" in
  ""|envoy) ;;
  *) die "enforcement must be empty or envoy" ;;
esac
ce="${STACK_CE:-}"
case "${ce}" in
  ""|demo|template|none) ;;
  *) die "CE selection must be template, demo, or none" ;;
esac

demo_service=ioc-scale-cf-demo-ce
template_service=ioc-scale-cf-deploy-template-ce
local_template_service=ioc-scale-cf-template-ce
compose_base=(docker compose -p "${project}" --project-directory "${root}" --env-file "${stack_env}" -f "${stack_compose}")
# Selected CE and enforcement flavor for up/config/pull/doctor.
compose=("${compose_base[@]}")
if [[ -n "${ce}" ]]; then
  # The Task selector owns profile activation and preserves other project containers.
  export COMPOSE_PROFILES= COMPOSE_REMOVE_ORPHANS=false
  compose+=(-f "${root}/ce/compose.yaml")
  [[ "${ce}" == none ]] || compose+=(--profile "deploy-${ce}-ce")
fi
[[ -z "${enforcement}" ]] || compose+=(-f "${root}/enforcement/${enforcement}/compose.yaml")
# down/status/logs cover both CEs and the Envoy overlay.
compose_all=("${compose_base[@]}" -f "${root}/ce/compose.yaml"
             --profile deploy-demo-ce --profile deploy-template-ce
             -f "${root}/enforcement/envoy/compose.yaml")

# Read a literal KEY=value from the env file without sourcing it.
env_value() {
  awk -F= -v k="$1" '$1 == k { sub(/^[^=]*=/, ""); sub(/[[:space:]]+#.*$/, ""); v = $0 } END { print v }' "${stack_env}"
}

require_env() {
  [[ -f "${stack_env}" ]] || die "missing ${stack_env}; run: cp .env.example .env"
  command -v docker >/dev/null || die "docker is not installed"
  docker info >/dev/null 2>&1 || die "docker daemon is not reachable"
}

require_value() {
  local name="$1" value="${!1:-}"
  [[ -n "${value}" ]] || value="$(env_value "${name}")"
  [[ -n "${value}" ]] || die "missing required setting: ${name} (set it in ${stack_env})"
}

preflight() {
  require_env
  require_value IOC_SCALE_DB_USER
  require_value IOC_SCALE_DB_PASSWORD
  command -v python3 >/dev/null || die "python3 is required"
  local rendered
  rendered="$("${compose[@]}" config --format json)"
  # Use Compose's resolved mounts rather than parsing dotenv path settings again.
  python3 -c '
import json, pathlib, sys
try:
    services = json.load(sys.stdin)["services"]
    def mount(service, target):
        return pathlib.Path(next(v["source"] for v in services[service]["volumes"]
                                 if v["target"] == target))
    files = []
    if "ioc-scale-cf-demo-ce" in services:
        files.append(mount("ioc-scale-cf-demo-ce", "/etc/demo-ce/config.json"))
    for path in files:
        if not path.is_file():
            raise ValueError("missing %s; see deploy/README.md and the selected enforcement README" % path)
except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
    print("stack configuration: %s" % error, file=sys.stderr)
    sys.exit(2)
' <<< "${rendered}"
  if [[ "${enforcement}" == "envoy" ]]; then
    CF_DEPLOY_ENVOY_CONFIG_SHA256="$(python3 "${root}/scripts/prepare-envoy.py" <<< "${rendered}")"
    export CF_DEPLOY_ENVOY_CONFIG_SHA256
  fi
}

activation_note() {
  [[ -n "${enforcement}" ]] || return 0
  echo "${enforcement}: component startup does not attach a MAS; example activation is unprovisioned."
}

selected_services() {
  "${compose[@]}" config --services
}

check_project_ownership() {
  local containers service local_dev state
  containers="$(docker ps --all --filter "label=com.docker.compose.project=${project}" \
    --filter label=com.docker.compose.oneoff=False \
    --format '{{.Label "com.docker.compose.service"}}|{{.Label "io.cisco.cf.local"}}|{{.State}}')"
  while IFS='|' read -r service local_dev state; do
    if [[ "${local_dev}" == true ]]; then
      case "${service}" in
        "${local_template_service}")
          if [[ "${action}" == up && "${ce}" == template && "${state}" =~ ^(running|restarting|paused)$ ]]; then
            die "${service} uses the Template CE ports. Stop its local task or run 'task infra:down' before starting the deployment Template CE."
          fi
          ;;
        "${demo_service}"|ioc-scale-cf-mgmt-svc|ioc-scale-cfn-svc|ioc-scale-cf-mgmt-plane-ui)
          if [[ "${service}" == "${demo_service}" && "${action}" == up && "${ce:-demo}" != demo && "${state}" == exited ]]; then
            continue
          fi
          if [[ "${state}" == exited || "${state}" == created ]]; then
            die "${service} belongs to the local CF workflow. Run 'docker rm ${service}' to remove the stopped container."
          fi
          die "${service} belongs to the local CF workflow. Stop its foreground task, then run 'docker rm ${service}' to remove the stopped container."
          ;;
      esac
      continue
    fi
    [[ "${action}" == up ]] || continue
    case "${service}" in
      "${demo_service}")
        [[ "${ce:-demo}" == demo ]] || die "Demo CE is present. Run 'task deploy:down' before changing the deployment CE."
        ;;
      "${template_service}")
        [[ "${ce:-demo}" == template ]] || die "Template CE is present. Run 'task deploy:down' before changing the deployment CE."
        ;;
    esac
  done <<< "${containers}"
}

# Poll until each container is running/healthy, or exited 0. A timeout names
# the services that have not settled instead of hanging.
wait_for_stack() {
  local timeout="${STACK_WAIT_TIMEOUT:-180}"
  [[ "${timeout}" =~ ^[1-9][0-9]*$ ]] || die "STACK_WAIT_TIMEOUT must be positive seconds"
  local deadline=$((SECONDS + timeout)) pending service
  # The project name is shared with the enforcement proxy demos, so restrict the
  # check to this file's own services and ignore containers from other files.
  local services=()
  while IFS= read -r service; do
    services+=("${service}")
  done < <(selected_services)
  while :; do
    pending="$("${compose[@]}" ps --all --format json "${services[@]}" | python3 -c '
import json, sys
raw = sys.stdin.read().strip()
rows = json.loads(raw) if raw.startswith("[") else [json.loads(l) for l in raw.splitlines() if l.strip()]
seen = set()
for r in rows:
    seen.add(r.get("Service"))
    state, health, code = r.get("State", ""), r.get("Health", ""), r.get("ExitCode", 0)
    ok = (state == "running" and health in ("", "healthy")) or (state == "exited" and code == 0)
    if not ok:
        print("%s (%s%s)" % (r.get("Service"), state, "/" + health if health else ""))
for name in sys.argv[1:]:
    if name not in seen:
        print("%s (not created)" % name)
' "${services[@]}")"
    [[ -n "${pending}" ]] || { echo "stack is up"; return 0; }
    if (( SECONDS >= deadline )); then
      echo "not ready after ${timeout}s:" >&2
      echo "${pending}" | sed 's/^/  /' >&2
      echo "inspect with: task deploy:logs SERVICE=<name>" >&2
      return 1
    fi
    sleep 3
  done
}

case "${action}" in
  up)
    require_env
    check_project_ownership
    preflight
    "${compose[@]}" config --format json | python3 "${root}/scripts/check-ports.py" "${project}"
    up_services=()
    while IFS= read -r service; do up_services+=("${service}"); done < <(selected_services)
    "${compose[@]}" up -d "${up_services[@]}"
    wait_for_stack
    activation_note
    ;;
  down)
    require_env
    check_project_ownership
    "${compose_all[@]}" down --remove-orphans=false
    ;;
  status)
    require_env
    "${compose_all[@]}" ps --all
    ;;
  logs)
    require_env
    "${compose_all[@]}" logs --tail "${STACK_LOG_TAIL:-200}" -f ${STACK_SERVICE:+"${STACK_SERVICE}"}
    ;;
  config)
    require_env
    "${compose[@]}" config
    ;;
  pull)
    require_env
    "${compose[@]}" pull
    ;;
  doctor)
    preflight
    echo "docker: ok"
    echo "env file: ${stack_env}"
    echo "compose config: ok"
    activation_note
    echo "images:"
    "${compose[@]}" config --images | sort -u | sed 's/^/  /'
    ;;
  *) usage >&2; exit 2 ;;
esac
