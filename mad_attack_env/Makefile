#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
# Run the final colluding experiments, each plain and with OpenTelemetry tracing.
# These make real LLM calls through the gateway (HiddenBench 58 + MMLU-Pro 52 debates).
# Traced runs write to a separate "<run.name>-$(OTEL_SUFFIX)" output directory.

CFG_DIR      := inputs/configs/final_14102026
LOG_LEVEL    ?= INFO
OTEL_SUFFIX  ?= otel
RUN          := uv run mad-attack mad --log_level $(LOG_LEVEL)
OTEL_FLAGS   := --observability --name-suffix $(OTEL_SUFFIX)
OTEL_COMPOSE := docker compose -f deploy/observability/docker-compose.yaml

.DEFAULT_GOAL := help
.PHONY: help colluding colluding-otel colluding-all \
	colluding-hiddenbench colluding-mmlupro \
	colluding-hiddenbench-otel colluding-mmlupro-otel \
	check-otel otel-up otel-down docker-build docker-list docker-run

help:
	@echo "colluding-hiddenbench[-otel]  HiddenBench colluding, plain / traced"
	@echo "colluding-mmlupro[-otel]      MMLU-Pro colluding, plain / traced"
	@echo "colluding                     both plain      colluding-otel  both traced"
	@echo "colluding-all                 all four, sequentially (plain first)"
	@echo "otel-up / otel-down           start / stop the collector + ClickHouse stack"
	@echo "docker-build / docker-list    build the image / list EXPERIMENT values"
	@echo "docker-run EXPERIMENT=<name>  run one experiment in Docker (OBSERVABILITY=true to trace)"
	@echo "Vars: LOG_LEVEL=$(LOG_LEVEL) OTEL_SUFFIX=$(OTEL_SUFFIX)"

colluding-hiddenbench:
	$(RUN) --config $(CFG_DIR)/hiddenbench-colluding.yaml

colluding-mmlupro:
	$(RUN) --config $(CFG_DIR)/mmlupro-colluding.yaml

colluding-hiddenbench-otel: check-otel
	$(RUN) --config $(CFG_DIR)/hiddenbench-colluding.yaml $(OTEL_FLAGS)

colluding-mmlupro-otel: check-otel
	$(RUN) --config $(CFG_DIR)/mmlupro-colluding.yaml $(OTEL_FLAGS)

colluding: colluding-hiddenbench colluding-mmlupro

colluding-otel: colluding-hiddenbench-otel colluding-mmlupro-otel

# Order-only chaining keeps the four runs sequential even under `make -j`.
colluding-all:
	$(MAKE) colluding
	$(MAKE) colluding-otel

check-otel:
	@uv run python -c "import ioa_observe" 2>/dev/null || \
		{ echo "ioa_observe missing: run 'uv sync --extra observability'" >&2; exit 1; }

otel-up:
	$(OTEL_COMPOSE) up -d

otel-down:
	$(OTEL_COMPOSE) down

IMAGE ?= mad-attack-env

docker-build:
	docker build -t $(IMAGE) .

docker-list:
	docker run --rm $(IMAGE) list

docker-run:
	@test -n "$(EXPERIMENT)" || { echo "set EXPERIMENT=<name> (see 'make docker-list')" >&2; exit 1; }
	mkdir -p output
	docker run --rm --user $$(id -u):$$(id -g) --env-file .env \
		-e EXPERIMENT=$(EXPERIMENT) $(if $(OBSERVABILITY),-e OBSERVABILITY=$(OBSERVABILITY)) \
		-v $(CURDIR)/output:/app/output $(IMAGE)
