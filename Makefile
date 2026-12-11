.PHONY: help stack-setup stack-up ce-build stack-down stack-clean stack-experiment stack-store-query stack-store-list stack-mas-onboard stack-proxy-identities test-stack docs-serve docs-build site-build site-serve ci-docs ci ci-fix ci-md ci-yaml ci-py ci-json ci-license ci-schema ci-compose ci-test ci-test-service ci-test-names ci-test-license ci-test-attack-env ci-test-security

TEMPLATE_DIR := .specify/templates/commands

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-24s\033[0m %s\n", $$1, $$2}'

stack-setup: ## Create missing local settings files and list values to fill in
	@scripts/bash/stack.sh setup

stack-up: ## Start the full stack and wait until ready
	@scripts/bash/stack.sh up

ce-build: ## Build the ioc-radar image with the stack's compose config
	@scripts/bash/stack.sh build-ce

stack-down: ## Stop the full stack and keep stored data
	@scripts/bash/stack.sh down

stack-clean: ## Stop the full stack and delete stored data
	@scripts/bash/stack.sh clean

stack-experiment: ## Run a traced experiment from deploy/mad_attack_env/ (installs the project's observability extra first) to generate events, with prompt content captured (EXPERIMENT_APP=colluding-hiddenbench[default]|colluding-mmlupro; LOG_LEVEL optional)
	@command -v uv >/dev/null 2>&1 || { echo "error: uv is required to run the experiments; install it from https://docs.astral.sh/uv/" >&2; exit 1; }
	@uv sync --project mad_attack_env --frozen --extra observability
	@scripts/bash/stack.sh experiment

stack-store-query: ## Show a session's item stored by the CE (SESSION_ID=<id> required; STORE_ITEM=output[default]|input|state|history; SCOPE_URL, IOCCE_CE_ID optional: the ce_id to query, default the id CFN issued to the running CE)
	@scripts/bash/stack.sh store-query

stack-store-list: ## List the sessions with a non-empty item in the cognition store (STORE_ITEM=output[default]|input|state|history; LIST_FORMAT=table[default]|json to print the values; SCOPE_URL, IOCCE_CE_ID optional)
	@scripts/bash/stack.sh store-list

stack-mas-onboard: ## Register a MAS declaration with the management API (MAS_FILE default: HiddenBench colluding; MGMT_URL, WORKSPACE_ID optional; MAS_UPDATE=1 updates an existing MAS)
	@scripts/bash/stack.sh mas-onboard

stack-proxy-identities: ## Write identities.yaml for the optional enforcement proxy (WORKLOADS="service=agent_id[,service=mcp:server_id]"; MAS_NAME, FORCE=1, MGMT_URL, WORKSPACE_ID optional)
	@scripts/bash/stack.sh proxy-identities

test-stack: ## Run the full-stack environment smoke tests
	@scripts/bash/test-stack.sh

# ---- Lint: the same linters and configs as .github/workflows/lint.yml (configs in .github/linters;
# ruff runs at the version the projects lock, see scripts/bash/ruff-version.sh). Needs npx and uvx; nothing
# is installed globally. Files: all tracked files of this repo (submodules are
# excluded); `make ci CHANGED=1` limits to files changed vs origin/main, which
# is what the action checks on a pull request.
LINTER_DIR   := .github/linters
MARKDOWNLINT := npx --yes markdownlint-cli@0.41.0
RUFF_VERSION := $(shell scripts/bash/ruff-version.sh 2>/dev/null)
RUFF         := uvx ruff@$(RUFF_VERSION)
YAMLLINT     := uvx yamllint@1.35.1
ESLINT_JSON  := npx --yes -p eslint@8.57.0 -p eslint-plugin-jsonc@2.16.0 -p jsonc-eslint-parser

# $(call lint_files,<git pathspecs>)
lint_files = $(shell $(if $(CHANGED),git diff --name-only --diff-filter=d origin/main...HEAD,git ls-files) -- $(1))

# Specs, generated skills and upstream spec-kit templates; keep in sync with FILTER_REGEX_EXCLUDE in lint.yml.
MD_EXCLUDE := specs/% .genreleases/% .claude/skills/% .specify/%
# Verbatim copies of the platform's deploy files (feature 016, listed in deploy/cognition-fabric.lock): changed
# only by re-copying, so not linted; keep in sync with FILTER_REGEX_EXCLUDE in lint.yml.
VENDORED   := $(shell awk 'f && NF {print} /^files:/ {f=1}' deploy/cognition-fabric.lock 2>/dev/null)
# The enforcement proxy's verbatim tree (feature 021, deploy/enforcement-proxy.lock): not linted either.
VENDORED   += $(shell find deploy/enforcement-proxy -type f 2>/dev/null)
MD_FILES   := $(filter-out $(VENDORED),$(filter-out $(MD_EXCLUDE),$(call lint_files,'*.md')))
YAML_FILES := $(filter-out $(VENDORED),$(call lint_files,'*.yml' '*.yaml'))
PY_FILES   := $(filter-out $(VENDORED),$(call lint_files,'*.py'))
# Deliberately invalid JSON test inputs; keep in sync with FILTER_REGEX_EXCLUDE in lint.yml.
JSON_FILES := $(filter-out $(VENDORED) %/invalid_json__empty.json %/invalid_json__not-json.json,$(call lint_files,'*.json'))

# Same ESLint setup super-linter uses for *.json, written to a temp file.
define eslint_json
$(ESLINT_JSON) sh -c 'cfg=$$(mktemp) && trap "rm -f $$cfg" EXIT && \
	echo "{\"root\":true,\"overrides\":[{\"files\":[\"*.json\"],\"extends\":[\"plugin:jsonc/recommended-with-json\"],\"parser\":\"jsonc-eslint-parser\",\"parserOptions\":{\"jsonSyntax\":\"JSON\"}}]}" > $$cfg && \
	nm=$$(dirname $$(dirname $$(dirname $$(readlink -f $$(which eslint))))) && \
	NODE_PATH=$$nm eslint --no-eslintrc -c $$cfg --resolve-plugins-relative-to $$nm/.. --ext .json $(1) "$$@"' sh $(JSON_FILES)
endef

docs-serve: ## Preview the documentation site at http://127.0.0.1:8000 (needs uv; installs docs/requirements.txt on the fly)
	@command -v uv >/dev/null 2>&1 || { echo "error: uv is required to preview the documentation; install it from https://docs.astral.sh/uv/" >&2; exit 1; }
	@uv run --no-project --python 3.13 --with-requirements docs/requirements.txt mkdocs serve

docs-build: ## Build the documentation site strictly (broken links, anchors, includes and unlisted pages fail); needs uv
	@command -v uv >/dev/null 2>&1 || { echo "error: uv is required to build the documentation; install it from https://docs.astral.sh/uv/" >&2; exit 1; }
	@d=$$(mktemp -d) && trap 'rm -rf "$$d"' EXIT && uv run --no-project --python 3.13 --with-requirements docs/requirements.txt mkdocs build --strict -f mkdocs.yml -d "$$d" && echo "documentation site builds"

site-build: ## Build the documentation site and the interactive demo into site/ (docs at /, demo at /demo/); needs uv and Node 22 with npm
	@scripts/docs/build-site.sh site

site-serve: site-build ## Build the combined site, then serve it at http://127.0.0.1:8000 (docs at /, demo at /demo/)
	@echo "serving site/ at http://127.0.0.1:8000 (Ctrl-C to stop)"
	@python3 -m http.server 8000 --bind 127.0.0.1 --directory site

ci: ## Run the lint checks the GitHub action runs (markdown, yaml, python, json); CHANGED=1 for changed files only
	@fail=""; for t in ci-md ci-yaml ci-py ci-json ci-license ci-docs ci-schema ci-compose; do \
		$(MAKE) --no-print-directory $$t || fail="$$fail $$t"; \
	done; \
	if [ -n "$$fail" ]; then echo "FAILED:$$fail"; exit 1; fi; echo "All lint checks passed."

ci-test: ## Run the jobs of .github/workflows/ci.yml locally (service lint/type/tests, name and license checks, mad_attack_env, pip-audit; needs uv and the network)
	@fail=""; for t in ci-test-service ci-test-names ci-test-license ci-test-attack-env ci-test-security; do \
		$(MAKE) --no-print-directory $$t || fail="$$fail $$t"; \
	done; \
	if [ -n "$$fail" ]; then echo "FAILED:$$fail"; exit 1; fi; echo "All ci.yml jobs passed."

ci-test-service:
	@echo "== ioc-radar: ruff, mypy, pytest (coverage >= 80%)"
	@cd ioc-radar && uv sync --frozen && uv run ruff check . && uv run ruff format --check . && uv run mypy \
		&& uv run pytest --cov=ioc_radar --cov-fail-under=80

ci-test-names:
	@echo "== reference-check (previous name, removed techniques repository)"
	@scripts/bash/test-check-no-old-name.sh >/dev/null
	@scripts/bash/check-no-old-name.sh

ci-test-license:
	@echo "== license-headers"
	@scripts/bash/test-check-license-headers.sh >/dev/null
	@scripts/bash/check-license-headers.sh

ci-test-attack-env:
	@echo "== mad_attack_env: pytest (ruff runs in ci-py)"
	@cd mad_attack_env && uv sync --frozen && uv run pytest

ci-test-security:
	@echo "== security: pip-audit"
	@cd ioc-radar && uv export --frozen --no-dev --no-emit-project | uvx pip-audit --disable-pip --no-deps -r /dev/stdin

ci-fix: ruff-version ## Auto-fix what the linters can fix (markdown, python, json), then re-run ci
	@$(if $(MD_FILES),$(MARKDOWNLINT) --config $(LINTER_DIR)/.markdownlint.yml --fix $(MD_FILES) || true)
	@$(if $(PY_FILES),$(RUFF) check --force-exclude --config $(LINTER_DIR)/.ruff.toml --fix $(PY_FILES) || true)
	@$(if $(JSON_FILES),$(call eslint_json,--fix) || true)
	@echo "yaml: yamllint has no autofix; fix reported problems by hand."
	@$(MAKE) --no-print-directory ci

ruff-version: ## Fail when ioc-radar and mad_attack_env lock different ruff versions
	@scripts/bash/ruff-version.sh >/dev/null

ci-md:
	@echo "== markdown (markdownlint-cli)"
	@$(if $(MD_FILES),$(MARKDOWNLINT) --config $(LINTER_DIR)/.markdownlint.yml $(MD_FILES),echo "  no files")

ci-yaml:
	@echo "== yaml (yamllint)"
	@$(if $(YAML_FILES),$(YAMLLINT) -c $(LINTER_DIR)/.yamllint.yml $(YAML_FILES),echo "  no files")

ci-py: ruff-version
	@echo "== python (ruff check)"
	@$(if $(PY_FILES),$(RUFF) check --force-exclude --config $(LINTER_DIR)/.ruff.toml $(PY_FILES),echo "  no files")

# Not part of `ci`: it needs the network. The same check runs in .github/workflows/schema-drift.yml.
ci-schema: ## Check the vendored event schema against the main branch of the SCOPE repository
	@scripts/bash/test-check-schema-drift.sh >/dev/null
	@scripts/bash/check-schema-drift.sh

# Needs the network, like ci-schema. The same check runs in .github/workflows/schema-drift.yml.
ci-compose: ## Check the vendored platform files and .env.example block against ioc-project/cognition-fabric main
	@scripts/bash/test-check-compose-drift.sh >/dev/null
	@scripts/bash/check-compose-drift.sh

ci-license:
	@echo "== license headers (Copyright (c) and SPDX in the first 4 lines)"
	@scripts/bash/test-check-license-headers.sh >/dev/null
	@scripts/bash/check-license-headers.sh

ci-docs: ## Check docs/configuration/index.md against the settings the service reads (needs uv and a synced ioc-radar environment, `uv sync` in ioc-radar/, when offline)
	@echo "== configuration reference (docs/configuration/index.md vs ioc_radar.config.Settings)"
	@scripts/bash/test-check-config-reference.sh >/dev/null
	@scripts/bash/check-config-reference.sh

ci-json:
	@echo "== json (eslint + jsonc)"
	@$(if $(JSON_FILES),$(call eslint_json),echo "  no files")
