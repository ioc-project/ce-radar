# Template Versioning

## Problem

`cisco-eti/repo-template` is a living template. It will gain new skills, updated constitutional principles, new language rules, and improved spec-kit commands over time. Downstream repos created from this template must be able to:

1. Know what version of the template they were initialized from
2. Discover that a newer version exists
3. Pull in non-breaking updates automatically
4. Be prompted for human review on breaking (MAJOR) changes

## Design

### Versioning Scheme

The template uses **Semantic Versioning** (`MAJOR.MINOR.PATCH`):

| Bump | What changed | Downstream impact |
|------|-------------|------------------|
| **MAJOR** | Constitutional principle added/changed, mandatory quality gate changed, breaking skill interface change | Requires human review — governance implications |
| **MINOR** | New skill added, new docs/plan file, new spec template, new language rule | Safe to auto-apply |
| **PATCH** | Wording fix, typo correction, non-behavioral doc update | Safe to auto-apply silently |

### Artifacts

On every new version tag (`v*.*.*`) the repo-template CI packages and publishes a **GitHub Release** containing:

```text
cisco-eti-repo-template-v<VERSION>.zip
├── docs/plan/           # Constitution, architecture, testing, skills, specs, versioning
├── .specify/
│   ├── memory/constitution.md
│   └── templates/       # Spec-kit document templates + commands
├── .claude/skills/      # Skills for Claude Code (each command = subdirectory/SKILL.md)
├── .agents/skills/      # Universal skills (Cursor, OpenCode, and other agents)
└── renovate.json        # Renovate config (for bootstrapping new downstream repos)
```

The release also publishes a machine-readable **manifest** (`manifest.json`) alongside the ZIP:

```json
{
  "version": "1.1.0",
  "semver_bump": "minor",
  "changed_files": [
    "docs/plan/SKILLS.md",
    ".claude/skills/speckit.new-skill/SKILL.md"
  ],
  "breaking_files": [],
  "changelog_url": "https://github.com/cisco-eti/repo-template/blob/main/docs/plan/CHANGELOG.md"
}
```

### Version Tracking in Downstream Repos

Every downstream repo maintains `.specify/upstream.yml`:

```yaml
# Template version tracking — managed by Renovate + speckit.sync-template
source: cisco-eti/repo-template
version: "1.0.0"          # current applied version
pinned_at: "2026-03-13"
# Files that downstream has intentionally diverged from the template:
overrides:
  - docs/plan/CONSTITUTION.md   # project-specific amendments
```

### Update Flow

```text
repo-template tags v1.1.0
        │
        ├── GHA release.yml packages ZIP + manifest.json
        │       └── publishes GitHub Release
        │
        └── Renovate in downstream repo detects new release
                └── opens PR bumping .specify/upstream.yml version: "1.0.0" → "1.1.0"
                        │
                        └── GHA sync-template.yml triggers on PR
                                ├── downloads v1.1.0 ZIP
                                ├── reads manifest.json
                                ├── skips files listed in overrides
                                ├── applies MINOR/PATCH files automatically
                                ├── if MAJOR: adds PR comment "⚠️ Constitutional change — human review required"
                                └── commits changed files to the PR branch
```

## Files Owned by This System

| File | Owner | Description |
|------|-------|-------------|
| `docs/plan/CHANGELOG.md` | repo-template | Version history |
| `.specify/upstream.yml` | downstream repos | Version tracking + overrides |
| `.github/workflows/release.yml` | repo-template | Packages and publishes releases |
| `.github/workflows/sync-template.yml` | downstream repos | Applies files when Renovate bumps version |
| `renovate.json` | downstream repos | Renovate configuration |
| `.claude/skills/speckit.sync-template/SKILL.md` | both | On-demand sync skill |

## Override Policy

Downstream repos may diverge from the template on specific files by listing them in `.specify/upstream.yml` under `overrides`. The sync workflow will skip those files.

Constitutional overrides (`docs/plan/CONSTITUTION.md`) are common: most projects extend the base constitution with project-specific principles. Override is explicit — a file not listed is always updated to the latest template version.

## On-Demand Sync

Engineers or agents can run `/speckit.sync-template` at any time to:

- Check the current version against the latest release
- Preview what would change
- Apply the update (respecting overrides)

See `.claude/skills/speckit.sync-template/SKILL.md` for the full skill definition.

## Gotchas

- **Do not manually edit files that are not overridden** — they will be overwritten on the next sync
- **MAJOR bumps require human approval** — the Renovate PR will be labeled `template:breaking` and the sync workflow will add a blocking review requirement
- **Overrides are per-file, not per-section** — if you need to preserve part of a file, override the whole file and maintain your version manually
