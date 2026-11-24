#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Build from the repository root so the event schema in the ioc-scaling-oxp submodule is reachable:
#   docker build -f ioc-ce-security-detections/Dockerfile \
#     --secret id=ARTIFACTORY_USERNAME,env=ARTIFACTORY_USERNAME \
#     --secret id=ARTIFACTORY_PASSWORD,env=ARTIFACTORY_PASSWORD .
# oxp-client comes from the private registry; the credentials are build secrets and never enter a layer.
FROM python:3.13-slim-trixie AS builder

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

RUN pip install --no-cache-dir "uv==0.5.26"

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.13 \
    UV_PROJECT_ENVIRONMENT=/app

WORKDIR /src

# The detector library is a path dependency (pyproject.toml: ../ioc-governance-security-detections-techniques/library,
# which resolves to / from WORKDIR /src). Only what its build needs is copied. Rebuild after a submodule update.
COPY ioc-governance-security-detections-techniques/library/pyproject.toml \
     ioc-governance-security-detections-techniques/library/README.md \
     /ioc-governance-security-detections-techniques/library/
COPY ioc-governance-security-detections-techniques/library/belief_rogue_detector \
     /ioc-governance-security-detections-techniques/library/belief_rogue_detector

# Separate layer for caching: dependency resolution is independent of source code changes.
COPY ioc-ce-security-detections/pyproject.toml ioc-ce-security-detections/uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ARTIFACTORY_USERNAME,env=UV_INDEX_OUTSHIFT_PYPI_USERNAME \
    --mount=type=secret,id=ARTIFACTORY_PASSWORD,env=UV_INDEX_OUTSHIFT_PYPI_PASSWORD \
  uv sync --frozen --no-dev --no-install-project

# uv keys its cache of a local project on pyproject.toml, not on the source files, so without
# --reinstall-package below a cached wheel of an older source tree is installed.
COPY ioc-ce-security-detections/LICENSE.txt ./
COPY ioc-ce-security-detections/src ./src

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=secret,id=ARTIFACTORY_USERNAME,env=UV_INDEX_OUTSHIFT_PYPI_USERNAME \
    --mount=type=secret,id=ARTIFACTORY_PASSWORD,env=UV_INDEX_OUTSHIFT_PYPI_PASSWORD \
  uv sync --frozen --no-dev --no-editable --reinstall-package ioc-ce-security-detections

FROM python:3.13-slim-trixie AS runner

RUN useradd -m user

# Copy venv from builder with just the dependencies we need + our package
COPY --from=builder --chown=user:user /app /app

# The event schema is owned by the event exporter (submodule). Rebuild the image after updating it.
COPY --chown=user:user \
  ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json \
  /app/schema/realtime-client-event.schema.json

ENV IOCCE_EVENT_SCHEMA_PATH=/app/schema/realtime-client-event.schema.json

USER user

# 8080: HTTP (/health, /metrics, callback, notification); 50051: gRPC CognitionEngine.
EXPOSE 8080 50051

# Same probe as docker-compose.yml, so the image reports health when run without compose.
# /health only reads in-memory state: it never triggers an OXP check.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD ["/app/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('IOCCE_PORT', '8080') + '/health', timeout=3)"]

CMD ["/app/bin/ioc-ce-security-detections"]
