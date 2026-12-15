# 023: the experiment as a Compose service

## What changed

- `make stack-experiment` no longer runs `mad-attack` on the host through `uv`. It runs the one-off Compose service `mad-attack-env` (`mad_attack_env/docker-compose.stack.yml`, included by the root `docker-compose.yml`, profile `experiment`) built from `mad_attack_env/Dockerfile`, with `docker compose --profile experiment run --rm --build`.
- `make stack-up` is unchanged: the profile keeps the service out of it and out of the default `docker compose config` (the golden rendering `tests/golden/stack-config.proxy-off.yaml` is byte-identical).
- The two stack configs in `deploy/mad_attack_env/` use `otel-collector:4318` and `ioc-scale-cf-mgmt-svc:9000` (service names on the stack network) instead of `localhost`. The configs, the datasets and the MAS declarations are mounted read-only under `/stack` so the existing relative paths resolve unchanged; output is bind-mounted from `mad_attack_env/output`.
- Gateway settings come from `mad_attack_env/.env` (git-ignored, as before for a host run). The target checks the file and both keys, without printing values, plus: collector reachable, no other experiment running, output folder writable.
- `make stack-proxy-identities` accepts `mad-attack-env` as a service (it lists services with the experiment profile on). Enrollment by the proxy does not work, see below.

## Verified here

- `scripts/bash/test-stack.sh`: all cases pass (including the new experiment, gateway-settings, concurrency, proxy-notice, profile-render and identities cases).
- `docker compose config --services`: `mad-attack-env` is absent by default and present with `--profile experiment`; user, mounts and build checked in the JSON rendering.
- Path resolution (T001): `run.output_dir` resolves against the project root (`/app` in the image) and `dataset.input` and `mas_file` against the config file's directory, which is what the mounts rely on.

## Live checks (2026-12-13, Docker Desktop on an arm64 Mac, stack up with real gateway credentials)

- Experiment run in the container: passed. A 2-sample HiddenBench run (a scratch copy of the config with another run name, because `mad_attack_env/output` already held a different run under the stack config's name) completed through the service, registered its MAS with the management API from inside the network, wrote `mad_attack_env/output` owned by the invoking user, left no container behind, and the CE counted its 2 sessions (`callback_events_total`). A full 58-sample run was not done (cost and time).
- Interrupt: passed through `stack.sh experiment` (signal to its process group): the container is removed and the script says so. A signal to `docker compose run` alone, without a terminal, left the container running, which is why the script now removes it on INT/TERM.
- Concurrency: a second `stack.sh experiment` while one runs is refused. This needed the container labels, not `compose ps`, which does not list `compose run` one-offs (found live, fixed).
- Enforcement proxy: does not work for this service. Findings, in order: (1) the launcher's `--profile envoy` overrides `COMPOSE_PROFILES`, so a profile-gated service is absent from the operator's model ("declared application is absent"); (2) with the service in the model (tested by adding the `envoy` profile, not kept) the operator requires an enabled Docker healthcheck; (3) a running `compose run` one-off was not adopted ("retirement container ownership does not match installation"), and a regular `up` container was stopped by the operator. The operator manages long-lived applications; a one-shot job does not fit. The `COMPOSE_PROFILES=experiment` launcher setting added earlier was removed because it has no effect.
- Design A tried (2026-12-13): an idle long-lived `mad-attack-env` (`entrypoint: sleep infinity`, a healthcheck, profile `envoy` added so the controller sees it) with the experiment run by `exec`. It is not feasible with the vendored operator (`deploy/enforcement-proxy` at its pinned commit). Each step cleared one blocker and met the next: (a) the healthcheck was accepted; (b) \"Envoy containment does not qualify owner application mounts\": a workload may have no `volumes` at all, so no bind mounts for configs and output (`backend/internal/reconciler/plan/envoy_containment.go`); (c) with the volumes removed, \"native Compose include is unsupported for physical replica inheritance; declare selected services in the scoped Compose files\": declaring the service directly in the root file did not help, because the root project itself uses `include` (the platform, the CE and the UI are all included), so no service of this project can be enrolled until the root file stops using `include`. Beyond that, an enrolled workload is moved to an internal private network behind Envoy, so its calls to the model gateway, the collector and the management API would need proxy routes that this repository does not define. Everything was reverted.
- Conclusion: the experiment is not mediated by the enforcement proxy. A separate Compose project for the experiment (its own file, no `include`, no volumes, enrolled by its own launcher run) is the remaining option; it is a new feature, not part of this one.

## Platform note (not caused by this feature)

On an arm64 Mac the root `.env` pins `DOCKER_DEFAULT_PLATFORM=linux/amd64`, and a cached arm64-only image (the event exporter, and the proxy images pulled by the launcher) makes `docker compose` fail with "does not provide the specified platform". `docker pull --platform linux/amd64 <image>` fixed each one here.

## Run

See [Attack experiments](../operations/experiments.md).
