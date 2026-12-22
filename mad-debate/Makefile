# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
#
# MAD debate demo. One section for each folder; .local/ holds everything generated.
#
#   app/        the application: agents, moderator, image, Compose
#   cf/         registration in Cognition Fabric
#   openshell/  the OpenShell gateway and its certificates
#   proxy/      the IoC enforcement proxy in front of the sandboxes (OpenShell) or the
#               containers (Envoy)
# Usage: see README.md.

ENV_FILE ?= .env
OPENAI_API_KEY ?= $(shell grep ^OPENAI_API_KEY= $(ENV_FILE) | cut -d= -f2)
OPENAI_BASE_URL ?= $(shell grep ^OPENAI_BASE_URL= $(ENV_FILE) | cut -d= -f2-)
OTLP_HTTP_ENDPOINT ?= http://localhost:4318
# One of mad_attack_env/inputs/configs/final_14102026/: {hiddenbench,mmlupro}-{benign,single,colluding}
CONFIG ?= hiddenbench-single
QUESTION_ID ?= 1
ROUNDS ?= 3
MODERATOR_URL ?= http://localhost:8000
PY := .venv/bin/python
# The agent URLs as the enforcement proxy reads them (agent-k listens on 9200 + k).
A2A_HTTP_URLS ?= {"agent-0": "http://localhost:9200", "agent-1": "http://localhost:9201", \
  "agent-2": "http://localhost:9202", "agent-3": "http://localhost:9203", \
  "agent-4": "http://localhost:9204", "agent-5": "http://localhost:9205"}

export OPENAI_API_KEY OPENAI_BASE_URL OTLP_HTTP_ENDPOINT A2A_HTTP_URLS

.PHONY: setup collector moderator ask status agent-0 agent-1 agent-2 agent-3 agent-4 agent-5 \
  image compose-up compose-down cf-files \
  openshell-install openshell-cli openshell-images openshell-trust openshell-gateway openshell-down \
  proxy-bootstrap proxy-check proxy-up proxy-down envoy-check envoy-up envoy-down

# --- app/: the application ----------------------------------------------------

# ioc-proxy-cli is installed only for the runtime script and the Compose recipe of the proxy
# (see "proxy/" below); it is not used as a command.
setup:
	test -d .venv || uv venv -p 3.13 .venv
	uv pip install -p .venv -r app/requirements.txt -e ../mad_attack_env ioc-proxy-cli==0.10.0

collector:
	docker run --rm -p 4318:4318 -v $(CURDIR)/app/otel-collector.yaml:/cfg/config.yaml \
	  otel/opentelemetry-collector:latest --config=/cfg/config.yaml

AGENTS := agent-0 agent-1 agent-2 agent-3 agent-4 agent-5

$(AGENTS):
	AGENT_ID=$@ PORT=920$(subst agent-,,$@) $(PY) app/agent.py

moderator:
	$(PY) app/moderator.py

ask:
	curl --silent --show-error --fail-with-body --request POST $(MODERATOR_URL)/v1/sessions \
	  --data '{"config": "$(CONFIG)", "question_id": $(QUESTION_ID), "rounds": $(ROUNDS)}'; echo

status:
	curl --silent --show-error --fail-with-body $(MODERATOR_URL)/v1/sessions/$(SESSION); echo

# mad_attack_env is a named build context: the build context is app/.
image:
	docker build --tag mad-debate:dev --build-context mad_attack_env=../mad_attack_env app

# The project directory is app/ (where compose.yaml is): the proxy controller expects it for every
# container of the project, so do not set --project-directory. OPENAI_API_KEY is exported above.
COMPOSE := docker compose --file app/compose.yaml

compose-up:
	$(COMPOSE) up --detach

compose-down:
	$(COMPOSE) down

# --- cf/: the MAS in Cognition Fabric -----------------------------------------
# Register it first: make stack-mas-onboard MAS_FILE=mad-debate/cf/mas.json (in ce-radar/).

cf-files:
	python3 cf/mas_files.py

# --- openshell/: the gateway (v0.1.6) -----------------------------------------
# make openshell-install   CLI, images, certificates, the proxy's middleware, gateway on :18850
# make openshell-down      proxy-down, then remove the middleware and the gateway (keeps .local/)

OPENSHELL_VERSION := 0.1.6
OPENSHELL_DIR := $(CURDIR)/.local/openshell
OPENSHELL_STATE := $(OPENSHELL_DIR)/state
OPENSHELL_ARCH := $(shell uname -m | sed 's/arm64/aarch64/')
OPENSHELL_OS := $(if $(filter Darwin,$(shell uname -s)),apple-darwin,unknown-linux-gnu)
OPENSHELL_GW := mad-debate-openshell-gateway
GHCR := ghcr.io/nvidia/openshell
OPENSHELL := XDG_CONFIG_HOME=$(OPENSHELL_DIR)/config $(OPENSHELL_DIR)/bin/openshell --gateway mad-debate

openshell-install: openshell-cli openshell-images openshell-gateway
	$(OPENSHELL) sandbox list

openshell-cli:
	mkdir -p $(OPENSHELL_DIR)/bin
	curl -fsSL https://github.com/NVIDIA/OpenShell/releases/download/v$(OPENSHELL_VERSION)/openshell-$(OPENSHELL_ARCH)-$(OPENSHELL_OS).tar.gz \
	  | tar xz -C $(OPENSHELL_DIR)/bin
	$(OPENSHELL_DIR)/bin/openshell --version

# Pulled once at install time; the gateway and sandboxes never pull (if_not_present).
openshell-images:
	for i in gateway supervisor sandbox; do docker pull -q $(GHCR)/$$i:$(OPENSHELL_VERSION); done

# Certificates and gateway.toml.
openshell-trust:
	mkdir -p $(OPENSHELL_STATE)
	test -f $(OPENSHELL_STATE)/tls/ca.crt || docker run --rm --user $$(id -u):$$(id -g) \
	  -v $(OPENSHELL_STATE):$(OPENSHELL_STATE) $(GHCR)/gateway:$(OPENSHELL_VERSION) generate-certs \
	  --output-dir $(OPENSHELL_STATE)/tls --server-san host.docker.internal \
	  --server-san host.openshell.internal --server-san localhost
	sed 's#@OPENSHELL@#$(OPENSHELL_DIR)#g' openshell/gateway.toml.in > $(OPENSHELL_STATE)/gateway.toml

# The gateway checks the middleware registration at start: the proxy's middleware runs first.
openshell-gateway: proxy-bootstrap
	curl -sf localhost:18851/readyz >/dev/null || { docker rm -f $(OPENSHELL_GW) 2>/dev/null; \
	docker run -d --name $(OPENSHELL_GW) --user 0 -p 18850:18850 -p 127.0.0.1:18851:18851 \
	  --add-host host.docker.internal:host-gateway \
	  -v /var/run/docker.sock:/var/run/docker.sock -v $(OPENSHELL_STATE):$(OPENSHELL_STATE) \
	  -e OPENSHELL_GATEWAY_CONFIG=$(OPENSHELL_STATE)/gateway.toml \
	  -e OPENSHELL_DB_URL="sqlite:$(OPENSHELL_STATE)/gateway.db?mode=rwc" \
	  -e OPENSHELL_LOCAL_TLS_DIR=$(OPENSHELL_STATE)/tls -e HOME=$(OPENSHELL_STATE) \
	  -e XDG_DATA_HOME=$(OPENSHELL_STATE)/data \
	  $(GHCR)/gateway:$(OPENSHELL_VERSION) --bind-address 0.0.0.0 --port 18850 --health-port 18851; }
	until curl -sf localhost:18851/readyz >/dev/null; do sleep 1; done
	mkdir -p $(OPENSHELL_DIR)/config/openshell/gateways/mad-debate/mtls
	cp $(OPENSHELL_STATE)/tls/ca.crt $(OPENSHELL_STATE)/tls/client/tls.crt $(OPENSHELL_STATE)/tls/client/tls.key \
	  $(OPENSHELL_DIR)/config/openshell/gateways/mad-debate/mtls/
	chmod 600 $(OPENSHELL_DIR)/config/openshell/gateways/mad-debate/mtls/*
	test -f $(OPENSHELL_DIR)/config/openshell/gateways/mad-debate/metadata.json || \
	  XDG_CONFIG_HOME=$(OPENSHELL_DIR)/config $(OPENSHELL_DIR)/bin/openshell gateway add https://localhost:18850 --local --name mad-debate

openshell-down: proxy-down
	$(PROXY_COMPOSE) down --remove-orphans
	docker rm -f $(OPENSHELL_GW)

# --- proxy/: the IoC enforcement proxy ----------------------------------------
# make proxy-check   read-only: the controller checks its inputs
# make proxy-up      the controller creates the 7 sandboxes from app/compose.yaml and enrols the MAS
# make proxy-down    remove the sandboxes (keeps the gateway)

PROXY_ASSETS = $(shell $(PY) -c "import os, ioc_proxy_cli as m; print(os.path.dirname(m.__file__))")/assets/proxy
RUNTIME_COMPOSE = $(PROXY_ASSETS)/deployments/compose/enforcement-proxy-runtime/compose.yaml
PROXY_COMPOSE = docker compose --project-name mad-debate --profile openshell \
  --env-file .local/runtime.env --file app/compose.yaml --file $(RUNTIME_COMPOSE)
# The proxy's runtime script (the one ioc-proxy-cli calls). It reads the application from
# COMPOSE_FILE and its settings from RUNTIME_ENV (.local/runtime.env).
PROXY_RUN = PYTHON=$(CURDIR)/$(PY) RUNTIME_ENV=$(CURDIR)/.local/runtime.env COMPOSE_FILE=$(CURDIR)/app/compose.yaml \
  COMPOSE_PROJECT_NAME=mad-debate bash $(PROXY_ASSETS)/scripts/runtime/run-enforcement-proxy-runtime.sh

# The settings need absolute paths, so they are rendered from the template.
.local/runtime.env: proxy/runtime.env.in
	mkdir -p .local
	sed 's#@OPENSHELL@#$(OPENSHELL_DIR)#g' proxy/runtime.env.in > $@

# The middleware serves TLS with the gateway's server certificate (SANs localhost and
# host.docker.internal); it runs as uid 65532, so the local-only key must be readable. It
# starts with an empty sandbox list (proxy/bootstrap.compose.yaml): the controller replaces
# its configuration at make proxy-up.
proxy-bootstrap: openshell-trust .local/runtime.env
	mkdir -p $(OPENSHELL_STATE)/middleware-tls
	cp -f $(OPENSHELL_STATE)/tls/server/tls.crt $(OPENSHELL_STATE)/tls/server/tls.key \
	  $(OPENSHELL_STATE)/tls/ca.crt $(OPENSHELL_STATE)/middleware-tls/
	chmod 644 $(OPENSHELL_STATE)/middleware-tls/tls.key
	$(PROXY_COMPOSE) --file proxy/bootstrap.compose.yaml up --detach --no-build --pull missing --wait openshell-middleware

proxy-check: .local/runtime.env
	$(PROXY_RUN) doctor
	$(PROXY_RUN) config

proxy-up: .local/runtime.env
	$(PROXY_RUN) up

proxy-down: .local/runtime.env
	$(PROXY_RUN) down

# --- proxy/: the same proxy with the Envoy adapter -----------------------------
# make envoy-check   read-only: the controller checks its inputs
# make envoy-up      the controller puts each container of app/compose.yaml on its own private
#                    bridge with one Envoy, gives it a client certificate, and enrols the MAS
# make envoy-down    retire the Envoy enrollment (an OpenShell one keeps running)
# Project mad-debate-envoy (proxy/compose.envoy.yaml), moderator on 127.0.0.1:18801.

# app/compose.yaml first: it sets the project directory, then the Envoy overlay.
ENVOY_RUN = PYTHON=$(CURDIR)/$(PY) RUNTIME_ENV=$(CURDIR)/.local/envoy.env \
  COMPOSE_FILE=$(CURDIR)/app/compose.yaml:$(CURDIR)/proxy/compose.envoy.yaml \
  COMPOSE_PROJECT_NAME=mad-debate-envoy bash $(PROXY_ASSETS)/scripts/runtime/run-enforcement-proxy-runtime.sh

# In .local/ next to runtime.env: the controller resolves identities.json from there, and
# one state folder (.local/.ioc-runtime) means one controller for both deployments.
.local/envoy.env: proxy/envoy.env
	mkdir -p .local
	cp -f $< $@

envoy-check: .local/envoy.env
	$(ENVOY_RUN) doctor
	$(ENVOY_RUN) config

envoy-up: .local/envoy.env
	$(ENVOY_RUN) up

envoy-down: .local/envoy.env
	$(ENVOY_RUN) down
	docker compose --project-name mad-debate-envoy down --remove-orphans
