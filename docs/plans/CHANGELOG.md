# Changelog

All notable changes to the `cisco-eti/repo-template` are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Bump policy:

- **MAJOR** — constitutional change, breaking quality gate, breaking skill interface
- **MINOR** — new skill, new docs/plan file, new spec template, new language rule
- **PATCH** — wording fix, typo, non-behavioral doc update

---

## [1.0.0] — 2026-03-13

### Added

- `docs/plan/CONSTITUTION.md` — Outshift agentic-era development constitution (8 principles, governance rules, semver bump policy)
- `docs/plan/ARCHITECTURE.md` — repository layout, spec-to-code data flow, agent autonomy levels
- `docs/plan/TESTING.md` — 7-gate quality framework (spec completeness, unit, integration, contract, lint, security, quickstart)
- `docs/plan/SKILLS.md` — skills inventory, agentskills.io standard reference, language rules table, sourcing policy
- `docs/plan/SPECS.md` — spec and plan conventions, directory structure, lifecycle, agent expectations
- `docs/plan/VERSIONING.md` — versioned-releases + Renovate architecture for downstream sync
- `docs/plan/CHANGELOG.md` — this file
- `docs/plan/README.md` — index of the docs/plan directory
- `.specify/memory/constitution.md` — spec-kit active constitution (mirrors docs/plan/CONSTITUTION.md)
- `.specify/templates/` — spec-kit document templates (constitution, spec, plan, tasks, checklist, agent-file)
- `.specify/upstream.yml` — version tracking file for downstream repos
- `.claude/skills/speckit.specify/SKILL.md` — create/update feature spec from natural language
- `.claude/skills/speckit.plan/SKILL.md` — generate implementation plan from spec
- `.claude/skills/speckit.tasks/SKILL.md` — generate executable task list from plan
- `.claude/skills/speckit.implement/SKILL.md` — execute tasks from tasks.md
- `.claude/skills/speckit.constitution/SKILL.md` — create/update project constitution
- `.claude/skills/speckit.sync-template/SKILL.md` — on-demand upstream template sync skill
- `.agents/skills/` — universal equivalents of all Claude skills (Cursor, OpenCode, etc.)
- `specs/` — empty directory scaffolding for feature specs
- `.github/workflows/release.yml` — packages and publishes GitHub Release on version tags
- `.github/workflows/sync-template.yml` — applies template files when Renovate bumps upstream version
- `renovate.json` — Renovate configuration for downstream repos

[1.0.0]: https://github.com/cisco-eti/repo-template/releases/tag/v1.0.0
