.PHONY: generate-agent-files test-scripts help stack-setup stack-up stack-down stack-clean stack-experiment stack-store-query test-stack ci ci-fix ci-md ci-yaml ci-py ci-json

TEMPLATE_DIR := .specify/templates/commands

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-24s\033[0m %s\n", $$1, $$2}'

generate-agent-files: ## Regenerate .claude/skills/ and .agents/skills/ from .specify/templates/commands/
	@echo "Source: $(TEMPLATE_DIR)/"
	@for target_dir in ".claude/skills" ".agents/skills"; do \
		for src in $(TEMPLATE_DIR)/*.md; do \
			base=$$(basename "$$src" .md); \
			if [ "$$base" = "skills" ]; then \
				skill_name="skills"; \
			else \
				skill_name="speckit.$$base"; \
			fi; \
			dir="$$target_dir/$$skill_name"; \
			mkdir -p "$$dir"; \
			dest="$$dir/SKILL.md"; \
			desc=$$(grep '^description:' "$$src" 2>/dev/null | head -1 | sed 's/^description: *//'); \
			{ \
				if [ -n "$$desc" ]; then \
					printf '<!-- %s -->\n' "$$desc"; \
				fi; \
				echo "<!-- AUTO-GENERATED — DO NOT EDIT -->"; \
				printf '<!-- Source: %s/%s.md -->\n' "$(TEMPLATE_DIR)" "$$base"; \
				echo "<!-- Regenerate: make generate-agent-files -->"; \
				echo ""; \
				cat "$$src"; \
			} > "$$dest"; \
		done; \
		count=$$(find "$$target_dir" -name "SKILL.md" 2>/dev/null | wc -l | tr -d ' '); \
		echo "  $$target_dir/ — $$count skills"; \
	done
	@echo "Done. All agent skill files regenerated."

test-scripts: ## Run bootstrap script smoke tests
	@echo "Testing spec-kit bootstrap scripts..."
	@echo ""
	@echo "1. _common.sh — source and basic functions"
	@bash -c 'source scripts/bash/_common.sh && json_error "test" >/dev/null && echo "  PASS: _common.sh"'
	@echo "2. create-new-feature.sh — error cases"
	@bash scripts/bash/create-new-feature.sh --json 2>/dev/null | grep -q '"error"' && echo "  PASS: missing --short-name"
	@bash scripts/bash/create-new-feature.sh --json --short-name test 2>/dev/null | grep -q '"error"' && echo "  PASS: missing description"
	@echo "3. setup-plan.sh — detect spec dir"
	@bash scripts/bash/setup-plan.sh --json 2>/dev/null | grep -q '"FEATURE_SPEC"' && echo "  PASS: setup-plan.sh" || echo "  SKIP: no feature branch"
	@echo "4. check-prerequisites.sh — list docs"
	@bash scripts/bash/check-prerequisites.sh --json 2>/dev/null | grep -q '"AVAILABLE_DOCS"' && echo "  PASS: check-prerequisites.sh" || echo "  SKIP: no feature branch"
	@echo "5. update-agent-context.sh — error case"
	@bash scripts/bash/update-agent-context.sh invalid 2>/dev/null | grep -q '"error"' && echo "  PASS: unknown agent type"
	@echo ""
	@echo "All smoke tests complete."

stack-setup: ## Create missing local settings files and list values to fill in
	@scripts/bash/stack.sh setup

stack-up: ## Start the full stack and wait until ready
	@scripts/bash/stack.sh up

stack-down: ## Stop the full stack and keep stored data
	@scripts/bash/stack.sh down

stack-clean: ## Stop the full stack and delete stored data
	@scripts/bash/stack.sh clean

stack-experiment: ## Run experiments to generate events (EXPERIMENT_APP=trip-planner|colluding-hiddenbench|colluding-mmlupro)
	@scripts/bash/stack.sh experiment

stack-store-query: ## Show the CE's stored 'output' for a session (SESSION_ID=<id>; OXP_URL, IOCCE_CE_ID optional: the ce_id to query, default IOCCE_DEFAULT_CE_ID)
	@scripts/bash/stack.sh store-query

test-stack: ## Run the full-stack environment smoke tests
	@scripts/bash/test-stack.sh

# ---- Lint: the same linters, versions and configs as .github/workflows/lint.yml
# (super-linter v7.1.0, configs in .github/linters). Needs npx and uvx; nothing
# is installed globally. Files: all tracked files of this repo (submodules are
# excluded); `make ci CHANGED=1` limits to files changed vs origin/main, which
# is what the action checks on a pull request.
LINTER_DIR   := .github/linters
MARKDOWNLINT := npx --yes markdownlint-cli@0.41.0
RUFF         := uvx ruff@0.6.2
YAMLLINT     := uvx yamllint@1.35.1
ESLINT_JSON  := npx --yes -p eslint@8.57.0 -p eslint-plugin-jsonc@2.16.0 -p jsonc-eslint-parser

# $(call lint_files,<git pathspecs>)
lint_files = $(shell $(if $(CHANGED),git diff --name-only --diff-filter=d origin/main...HEAD,git ls-files) -- $(1))

# Specs, generated skills and upstream spec-kit templates; keep in sync with FILTER_REGEX_EXCLUDE in lint.yml.
MD_EXCLUDE := specs/% .genreleases/% .claude/skills/% .agents/skills/% $(addprefix .specify/templates/commands/,implement.md tasks.md specify.md plan.md)
MD_FILES   := $(filter-out $(MD_EXCLUDE),$(call lint_files,'*.md'))
YAML_FILES := $(call lint_files,'*.yml' '*.yaml')
PY_FILES   := $(call lint_files,'*.py')
# Deliberately invalid JSON test inputs; keep in sync with FILTER_REGEX_EXCLUDE in lint.yml.
JSON_FILES := $(filter-out %/invalid_json__empty.json %/invalid_json__not-json.json,$(call lint_files,'*.json'))

# Same ESLint setup super-linter uses for *.json, written to a temp file.
define eslint_json
$(ESLINT_JSON) sh -c 'cfg=$$(mktemp) && trap "rm -f $$cfg" EXIT && \
	echo "{\"root\":true,\"overrides\":[{\"files\":[\"*.json\"],\"extends\":[\"plugin:jsonc/recommended-with-json\"],\"parser\":\"jsonc-eslint-parser\",\"parserOptions\":{\"jsonSyntax\":\"JSON\"}}]}" > $$cfg && \
	nm=$$(dirname $$(dirname $$(dirname $$(readlink -f $$(which eslint))))) && \
	NODE_PATH=$$nm eslint --no-eslintrc -c $$cfg --resolve-plugins-relative-to $$nm/.. --ext .json $(1) "$$@"' sh $(JSON_FILES)
endef

ci: ## Run the lint checks the GitHub action runs (markdown, yaml, python, json); CHANGED=1 for changed files only
	@fail=""; for t in ci-md ci-yaml ci-py ci-json; do \
		$(MAKE) --no-print-directory $$t || fail="$$fail $$t"; \
	done; \
	if [ -n "$$fail" ]; then echo "FAILED:$$fail"; exit 1; fi; echo "All lint checks passed."

ci-fix: ## Auto-fix what the linters can fix (markdown, python, json), then re-run ci
	@$(if $(MD_FILES),$(MARKDOWNLINT) --config $(LINTER_DIR)/.markdownlint.yml --fix $(MD_FILES) || true)
	@$(if $(PY_FILES),$(RUFF) check --force-exclude --config $(LINTER_DIR)/.ruff.toml --fix $(PY_FILES) || true)
	@$(if $(JSON_FILES),$(call eslint_json,--fix) || true)
	@echo "yaml: yamllint has no autofix; fix reported problems by hand."
	@$(MAKE) --no-print-directory ci

ci-md:
	@echo "== markdown (markdownlint-cli)"
	@$(if $(MD_FILES),$(MARKDOWNLINT) --config $(LINTER_DIR)/.markdownlint.yml $(MD_FILES),echo "  no files")

ci-yaml:
	@echo "== yaml (yamllint)"
	@$(if $(YAML_FILES),$(YAMLLINT) -c $(LINTER_DIR)/.yamllint.yml $(YAML_FILES),echo "  no files")

ci-py:
	@echo "== python (ruff check)"
	@$(if $(PY_FILES),$(RUFF) check --force-exclude --config $(LINTER_DIR)/.ruff.toml $(PY_FILES),echo "  no files")

ci-json:
	@echo "== json (eslint + jsonc)"
	@$(if $(JSON_FILES),$(call eslint_json),echo "  no files")
