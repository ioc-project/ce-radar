.PHONY: generate-agent-files test-scripts help stack-setup stack-up stack-down stack-clean stack-experiment stack-store-query test-stack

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
