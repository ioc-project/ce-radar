# Skills

## What Is a Skill?

A **skill** is a reusable, versioned set of instructions that can be shared among AI agents. Skills encode:

- **Workflows**: How to perform a specific set of steps to achieve a goal (e.g., create a spec, run tests)
- **Tool integrations**: How to use a specific MCP server or external tool
- **Best practices**: Organizational standards for languages, frameworks, or processes

Skills are the mechanism by which institutional knowledge is made persistent and agent-accessible without repeating it in every prompt.

## Skills vs. Specs

| | Skills | Specs |
|---|--------|-------|
| **Scope** | Reusable across projects | Project/feature specific |
| **Content** | Procedures, best practices, tool usage | Architecture, requirements, design decisions |
| **Location** | `.claude/skills/`, `.agents/skills/` | `specs/<###>/` |
| **Audience** | All agents across all projects | Agents working on this project/feature |
| **Overridable** | Yes, by specs | Authoritative for the feature |

## Skills Standard

All skills in this repository implement the [agentskills.io specification](https://agentskills.io/specification). Key requirements:

- Skills are Markdown files with optional YAML frontmatter
- Frontmatter may declare `description`, `handoffs`, and `scripts`
- Scripts bundled with skills must be auditable and version-pinned
- Skills are idempotent where possible

## Built-in Spec-Kit Skills

The following skills are provided by the spec-kit integration:

| Skill | Command | Description |
|-------|---------|-------------|
| Specify | `/speckit.specify` | Create/update a feature spec from natural language |
| Plan | `/speckit.plan` | Generate an implementation plan from a spec |
| Tasks | `/speckit.tasks` | Generate an executable task list from a plan |
| Implement | `/speckit.implement` | Execute tasks from tasks.md |
| Constitution | `/speckit.constitution` | Create/update the project constitution |
| Sync Template | `/speckit.sync-template` | Apply upstream template updates to this repo |

### How skill files are generated

Skills are authored **once** in `.specify/templates/commands/*.md` and automatically generated for both skills directories by the `generate-agent-files.yml` GitHub Actions workflow (`make generate-agent-files`):

| Directory | Consumer | Format |
|-----------|----------|--------|
| `.claude/skills/` | Claude Code | `<name>/SKILL.md` |
| `.agents/skills/` | Cursor, OpenCode, and any agent that reads `.agents/skills/` | `<name>/SKILL.md` |

`.agents/skills/` is the universal discovery path — any agent that implements the `.agents/skills/` convention can consume these skills without a dedicated integration.

**Never edit the generated skill files directly.** Edit `.specify/templates/commands/` and let the workflow regenerate them.

## Language Rules (Skills)

Language-specific coding guidelines are applied as rules to matching file patterns:

| Language | File Pattern | Location |
|----------|-------------|----------|
| Python | `*.py` | `.claude/skills/rules/python.md` |
| Go | `*.go` | `.claude/skills/rules/go.md` |
| TypeScript | `*.ts`, `*.tsx` | `.claude/skills/rules/typescript.md` |

These rules cover:

- Formatting standards (e.g., `ruff` for Python, `gofmt` for Go)
- Error handling conventions
- Testing patterns
- Import organization

## Sourcing Public Skills

Public skills are available from community registries. Before adopting any public skill:

1. **Review the skill source** — read every line including bundled scripts
2. **Check for version pinning** — skills referencing external resources must pin versions
3. **Security scan** — run the skill through a security scanner for embedded scripts/binaries
4. **Log adoption** — add the skill to the inventory table below with source and version

| Skill | Source | Version | Adopted | Notes |
|-------|--------|---------|---------|-------|
| speckit.* | [github/spec-kit](https://github.com/github/spec-kit) | main@2026-03 | 2026-03-13 | Core SDD workflow |
| skills | [Outshift Grid](https://grid.outshift.io) | v1 | 2026-04-09 | Browse and install skills from the Grid catalog |

## Adding a New Skill

1. Create the skill file in `.specify/templates/commands/<skill-name>.md` (canonical source of truth)
2. The `generate-agent-files.yml` workflow auto-generates `.claude/skills/` and `.agents/skills/` on push to `main`
3. Add frontmatter with `description` and any `handoffs` or `scripts`
4. If the skill bundles a script, place it in `scripts/bash/` or `scripts/powershell/`
5. Add the skill to the inventory table above
6. Update this document if the skill establishes a new pattern

## Skills and Agent Autonomy

Well-written skills are a prerequisite for high agent autonomy. At Level 6+ autonomy:

- Agents load skills on demand based on the task context
- Skills replace per-session instructions from engineers
- The quality of skills directly determines the quality of autonomous output

Invest time in skill quality. A well-crafted skill is institutional knowledge that compounds over time.
