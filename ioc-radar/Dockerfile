#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Build from the repository root so the vendored event schema (ioc-radar/schema/) is reachable:
#   docker build -f ioc-radar/Dockerfile .
# Every dependency comes from the public package index; the build needs no credentials.
FROM python:3.15-slim-trixie AS builder

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN pip install --no-cache-dir "uv==0.5.26"

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.13 \
    UV_PROJECT_ENVIRONMENT=/app

WORKDIR /src

# Separate layer for caching: dependency resolution is independent of source code changes.
COPY ioc-radar/pyproject.toml ioc-radar/uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --frozen --no-dev --no-install-project

# uv keys its cache of a local project on pyproject.toml, not on the source files, so without
# --reinstall-package below a cached wheel of an older source tree is installed.
COPY ioc-radar/LICENSE.txt ./
COPY ioc-radar/src ./src

RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --frozen --no-dev --no-editable --reinstall-package ioc-radar

# ioc-scope-api lists the ruff linter as a runtime requirement. RADAR imports only the package's
# model modules, so the linter stays out of the image (the smoke test checks for dev tools).
RUN uv pip uninstall --python /app/bin/python ruff

FROM python:3.15-slim-trixie AS runner

RUN useradd -m user

# Copy venv from builder with just the dependencies we need + our package
COPY --from=builder --chown=user:user /app /app

# The event schema is owned by the SCOPE repository and vendored in ioc-radar/schema/.
COPY --chown=user:user ioc-radar/schema/realtime-client-event.schema.json /app/schema/realtime-client-event.schema.json

ENV IOCCE_EVENT_SCHEMA_PATH=/app/schema/realtime-client-event.schema.json

# The build's identity, logged at start: the release version (ioc-radar/pyproject.toml) and the git
# commit. The build context has no .git, so the caller passes both (bake, compose and CI do). Declared
# last so a different value does not invalidate the layers above.
ARG APP_VERSION=""
ARG GIT_COMMIT=""
ENV APP_VERSION=${APP_VERSION} \
    GIT_COMMIT=${GIT_COMMIT}
LABEL org.opencontainers.image.version=${APP_VERSION} \
      org.opencontainers.image.revision=${GIT_COMMIT}

USER user

# 8080: HTTP (/health, /metrics, callback, notification); 50051: gRPC CognitionEngine.
EXPOSE 8080 50051

# Same probe as docker-compose.yml, so the image reports health when run without compose.
# /health only reads in-memory state: it never triggers a SCOPE check.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/app/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('IOCCE_PORT', '8080') + '/health', timeout=3)"]

CMD ["/app/bin/ioc-radar"]
