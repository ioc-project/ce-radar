#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# The detection UI: the static build served by nginx (non-root, port 8080). The browser calls the
# SCOPE API and the management API itself; their addresses are set at container start (IOCCE_UI_*,
# see docker/runtime-config.sh), so one image serves any stack. Build from this folder:
#   docker build -t ioc-radar-ui .
# Every dependency comes from the public npm registry; the build needs no credentials.
FROM node:22-alpine AS build

WORKDIR /src

# Separate layer for caching: dependencies change less often than the source.
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
  npm ci --no-audit --no-fund

COPY index.html vite.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY public ./public
COPY src ./src
# The build context has no .git: the caller passes the commit (bake and compose do).
ARG GIT_COMMIT=""
ENV GIT_COMMIT=${GIT_COMMIT}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31-alpine

# The base image's Alpine packages lag behind security fixes: take the current ones.
USER root
RUN apk upgrade --no-cache

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=0755 docker/runtime-config.sh /docker-entrypoint.d/40-radar-runtime-config.sh
COPY --from=build /src/dist /usr/share/nginx/html
# The one file written at start (by uid 101); the rest of the web root stays read-only.
COPY --from=build --chown=101:101 /src/dist/runtime-config.js /usr/share/nginx/html/runtime-config.js

EXPOSE 8080
USER 101
