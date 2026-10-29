# Quickstart: OXP Checker Uses the Official OXP Client

## Local development

```bash
export UV_INDEX_OUTSHIFT_PYPI_USERNAME=<artifactory user>
export UV_INDEX_OUTSHIFT_PYPI_PASSWORD=<artifactory token>
cd ioc-ce-security-detections
uv sync                 # oxp-client resolves from outshift-pypi, everything else from PyPI
uv run pytest
uv run ruff check . && uv run mypy
```

## Container and full stack

```bash
export ARTIFACTORY_USERNAME=<artifactory user>
export ARTIFACTORY_PASSWORD=<artifactory token>
make stack-up           # preflight checks the credentials, then builds the CE image with BuildKit secrets
ioc-ce-security-detections/scripts/smoke-container.sh
```

## Verify

1. `curl localhost:8080/health` reports the OXP API reachable while the stack is up.
2. Stop the OXP API; within one interval `/health` reports it unreachable with a reason such as `connection error: ConnectError`.
3. `docker history <image>` and `grep -r ARTIFACTORY` over the image filesystem show no credentials.
4. Unset the two variables and run `make stack-up`: it stops and names the registry and variables.
