# Build from the repository root so the event schema in the ioc-scaling-oxp submodule is reachable:
#   docker build -f ioc-ce-security-detections/Dockerfile .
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

# Separate layer for caching: dependency resolution is independent of source code changes.
COPY ioc-ce-security-detections/pyproject.toml ioc-ce-security-detections/uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --frozen --no-dev --no-install-project

COPY ioc-ce-security-detections/src ./src

RUN --mount=type=cache,target=/root/.cache/uv \
  uv sync --frozen --no-dev --no-editable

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

EXPOSE 8080

CMD ["/app/bin/ioc-ce-security-detections"]
