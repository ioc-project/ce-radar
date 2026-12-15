#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# mad_attack_env image: code + all bundled inputs; configuration comes from env vars at run time.
#
#   docker build -t mad-attack-env .
#   docker run --rm --env-file .env -e EXPERIMENT=final_14102026/hiddenbench-colluding \
#       -v "$PWD/output:/app/output" mad-attack-env
#
# The default target is the CLI. `--target service` builds the long-lived HTTP service (see below).
#
# No .env is ever copied or baked in: pass secrets with --env-file / -e. See README.
FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
ARG WITH_OBSERVABILITY=true
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    $([ "$WITH_OBSERVABILITY" = "true" ] && echo "--extra observability")

FROM python:3.12-slim AS runtime
COPY --from=deps /usr/local/bin/uv /usr/local/bin/uv
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/app/.venv
# Optional: Docker CLI so `score` can drive the host daemon via a mounted /var/run/docker.sock.
ARG WITH_DOCKER_CLI=false
RUN if [ "$WITH_DOCKER_CLI" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends docker.io \
      && rm -rf /var/lib/apt/lists/*; \
    fi
RUN useradd --uid 10001 --create-home mad
WORKDIR /app
COPY --from=deps /app/.venv /app/.venv
# Explicit allowlist (never `COPY . .`) so .env, output/ and caches cannot slip in.
COPY pyproject.toml uv.lock README.md Makefile ./
COPY common ./common
COPY debate ./debate
COPY runtime ./runtime
COPY runners ./runners
COPY sandbox ./sandbox
COPY scripts ./scripts
COPY inputs ./inputs
COPY deploy ./deploy
COPY experiment_service ./experiment_service
ARG WITH_OBSERVABILITY=true
RUN uv sync --frozen --no-dev \
      $([ "$WITH_OBSERVABILITY" = "true" ] && echo "--extra observability") \
    && mkdir -p /app/output && chown mad /app/output
USER mad

# Long-lived HTTP service (feature 024): `docker build --target service` with the stack's experiment
# configs as the named build context `stack-configs` (Compose: additional_contexts). It listens on
# 8000, runs experiments as child processes of the same CLI, and needs no mounted folder: output is
# on a tmpfs and is fetched through the service. Settings come from the environment only.
FROM runtime AS service
USER root
COPY --from=stack-configs . /stack/deploy/mad_attack_env/
# The stack configs name their inputs as ../../mad_attack_env/...; this link makes that resolve.
RUN ln -s /app /stack/mad_attack_env
USER mad
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-m", "experiment_service.client", "ready"]
ENTRYPOINT ["mad-attack-service"]

# The default target: the CLI image, as before.
FROM runtime AS cli
VOLUME /app/output
ENTRYPOINT ["mad-attack"]
CMD ["mad"]
