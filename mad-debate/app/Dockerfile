# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
# One image for the moderator and every agent; the environment picks the role.
# mad_attack_env comes from a named build context (see `make image`).
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN --mount=type=bind,from=mad_attack_env,target=/src pip install --no-cache-dir /src
COPY agent.py moderator.py observation.py ./
# OpenShell runs the process as a non-root user and checks that it can use the WorkingDir.
RUN chmod 777 /app
