# Feature Specification: RADAR documentation site on GitHub Pages

**Feature Branch**: `feat/017-github-pages-docs`
**Created**: 2026-11-28
**Status**: Draft
**Input**: User description: "using the scope repo: https://github.com/ioc-project/scope documentation for github-pages as an example (and using the same style, tooling, and CI) create similar documentation for this repo"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read the RADAR documentation as a website (Priority: P1)

A platform operator, security engineer or Cognition Fabric (CFN) integrator who has heard of RADAR (Rogue Agents Detection, Attribution, and Response) opens the project's documentation address and finds a site that looks and navigates like the SCOPE documentation site: a landing page that says what RADAR is and where it sits in the Cognition Fabric, a top-level navigation by topic, a search box, and a link back to the Internet of Cognition home and to the repository.

**Why this priority**: The site is the feature. Without a published, navigable landing page and topic structure, nothing else (guides, references, CI) has a place to live. A landing page plus the topic navigation is a viable first release on its own.

**Independent Test**: Open the published address in a browser. The landing page loads, every top-level navigation tab opens a page, search returns results for "detector", and the header shows the same banner elements (organization wordmark, Internet of Cognition link, repository link) as the SCOPE site.

**Acceptance Scenarios**:

1. **Given** the site is published, **When** a visitor opens its root address, **Then** they see the RADAR landing page in the same visual style (dark theme, same fonts, same header banner, same footer and "edit this page" behaviour) as the SCOPE documentation.
2. **Given** a visitor is on any page, **When** they use the top navigation tabs, **Then** they reach each topic's index page, and each topic's pages are listed in the side navigation in the order the nav defines.
3. **Given** a visitor types a term in the search box, **When** results appear, **Then** matching pages from every topic are suggested and the matched term is highlighted on the target page.
4. **Given** a visitor is on a page, **When** they choose the edit link, **Then** they land on that page's source file in the repository.

---

### User Story 2 - Learn what RADAR does and how to run and use it (Priority: P1)

An operator wants to understand RADAR end to end: what it detects, how it receives events and sessions, how its detector reaches a verdict, what it writes back to the cognition store, and how to run it alone or in the full stack. The site gives each of these its own topic with pages written from the existing project material, so nobody needs to read the specifications or source to get started.

**Why this priority**: A site with a landing page and no content does not serve readers. Content for the core topics (concepts, running it, configuring it, integrating with CFN) is what makes the site useful.

**Independent Test**: A new reader, using only the site, can start RADAR in the full-stack environment, find the setting that controls a named behaviour (for example the output history length), and explain in their own words how a session becomes a verdict.

**Acceptance Scenarios**:

1. **Given** a reader with only the site, **When** they follow the getting-started page, **Then** they reach a running RADAR with a healthy `/health` response, with every command and setting name on the page matching the repository.
2. **Given** a reader looks for a configuration setting, **When** they open the configuration reference, **Then** every `IOCCE_*` setting the service reads is listed with its meaning and default, and no listed setting is one the service does not read.
3. **Given** a reader wants to understand a verdict, **When** they open the detection topic, **Then** the session lifecycle, the detector's verdict levels and the store namespaces (`ioc.ce.radar.{input,state,output,history}`) are explained, and the detector's existing architecture and pipeline documents are reachable from the site rather than duplicated or left stranded.
4. **Given** an integrator wants to connect RADAR to CFN, **When** they open the integration topic, **Then** the endpoints (`/health`, `/metrics`, `/callback`, `/notification`), the gRPC `ioc.ce.v1.CognitionEngine` service, registration and the cognition store outputs are described.

---

### User Story 3 - Documentation changes are checked and published automatically (Priority: P2)

A maintainer changes a documentation page. A proposed change is built and checked in CI before it merges, so broken links, missing pages and unknown anchors are caught in review; when the change reaches the main branch the site is rebuilt and republished without a manual step.

**Why this priority**: Publishing automation is what keeps the site from going stale, but the site can exist and be useful first (published once by hand) before the pipeline is complete, so it ranks below the content.

**Independent Test**: Open a pull request that adds a link to a page that does not exist; CI fails and names the broken link. Merge a correct change to the main branch; the published site shows it without any other action.

**Acceptance Scenarios**:

1. **Given** a pull request touches documentation, **When** CI runs, **Then** the site is built in the same way as for publishing and a broken internal link, unknown anchor or page missing from the navigation fails the check.
2. **Given** a change merges to the main branch, **When** the publishing workflow runs, **Then** the site at the published address is updated, and a maintainer can also start the same workflow by hand.
3. **Given** the documentation tooling needs a dependency, **When** it is installed locally or in CI, **Then** it comes from the project's single pinned list of documentation dependencies, so a local preview and CI build the same site.
4. **Given** a maintainer wants to preview, **When** they run the one documented local command, **Then** the site is served locally with the same result as CI.

---

### User Story 4 - Existing project rules still hold for the new files (Priority: P2)

A maintainer runs the project's existing checks (`make ci`: lint, license headers and the drift checks; the old-name check also runs in CI). The new documentation, configuration, workflow and helper files follow the same rules as the rest of the repository, and the repository's single source of truth for configuration, naming and constraints is not contradicted by anything published.

**Why this priority**: The repository already enforces these rules in CI; the feature must not weaken or bypass them, but this is a guard rather than a user-facing capability.

**Independent Test**: Run `make ci` on the branch; it passes, and no tracked file in the new site uses the retired project name or a removed repository address.

**Acceptance Scenarios**:

1. **Given** the new workflow and script files, **When** the license-header check runs, **Then** they pass.
2. **Given** the new pages, **When** the old-name check runs, **Then** no page uses the previous project name or points at the removed techniques repository.
3. **Given** the documentation mentions a command, setting, endpoint or path, **When** a maintainer compares it with the repository, **Then** it matches; and no credential, token or personal address appears on any page.

---

### Edge Cases

- A page the navigation lists is missing, or a page exists that the navigation omits: the build reports it (the SCOPE configuration treats omitted files as warnings that CI must surface, not ignore).
- The detector's existing documents (architecture, pipeline, readme, HTML page) live under the service folder: they must not be published twice with diverging content; the site either includes them in place or links to one canonical copy.
- A concurrent publish: a newer run supersedes an older one; the site never serves a half-built result.
- The pull-request build runs without permission to publish: it only builds and checks, and never deploys.
- A documented setting changes in the service: the page and the service drift apart. The feature defines how this is noticed (see FR-014) rather than relying on memory.
- Diagrams and screenshots are large: the published site stays within the hosting size limits, and images have text alternatives.
- The reader's browser blocks cookies or the visitor declines consent: the site still works fully.
- The repository is renamed again or the Pages address changes: only one place holds the site address.

## Requirements *(mandatory)*

### Functional Requirements

**Site and style**

- **FR-001**: The repository MUST publish a documentation website, built from Markdown files kept in the repository, with a landing page, top-level topic tabs, a side navigation per topic, and full-text search.
- **FR-002**: The site MUST match the SCOPE documentation site in look and behaviour: same theme and dark palette, same fonts, same header banner (organization wordmark and "Internet of Cognition" link), same footer, same extra styling, edit-this-page links, copy buttons on code blocks, search suggestions and highlighting, and the same Markdown features (admonitions, tabs, tables, footnotes, definition lists, emoji, highlighted code). Visual assets that are shared (wordmark, theme overrides, stylesheet) are copied from the SCOPE repository, with their source recorded.
- **FR-003**: The site's identity MUST be RADAR's: its name, description, repository link and published address are this repository's, never SCOPE's.
- **FR-004**: The navigation MUST be defined in one place and give each topic an index page.

**Content**

- **FR-005**: The site MUST include an overview/landing page that states what RADAR is, where it sits in the Cognition Fabric, what it detects, and how it relates to SCOPE (events and sessions in, cognition store outputs back), with an architecture diagram in the style of the SCOPE diagrams.
- **FR-006**: The site MUST include a getting-started topic covering running RADAR on its own (container) and in the full-stack environment, the prerequisites, and how to confirm it is healthy.
- **FR-007**: The site MUST include a concepts/detection topic covering the session lifecycle, the check loop, the detector, its verdict levels and rules, session state, the store namespaces and the output history.
- **FR-008**: The site MUST include a configuration reference listing every environment setting the service reads, with meaning, default, and whether it is required.
- **FR-009**: The site MUST include an integration reference for HTTP endpoints, the gRPC service, CFN registration, and the SCOPE API usage, including what is never logged or echoed (event input/output, evaluation and notification content, message and explanation text).
- **FR-010**: The site MUST include an operations topic (health, metrics, container checks, the stack's make targets and smoke tests, the attack-environment experiment) and a development topic (project layout, tests, CI, drift checks, license and naming rules, how to add or change a documentation page).
- **FR-011**: The detector's existing documentation under the service folder MUST be reachable from the site's navigation, with one canonical copy.
- **FR-012**: Every command, setting name, endpoint, path and file name on a page MUST exist in the repository as written.

**Tooling and CI**

- **FR-013**: One pinned list of documentation dependencies MUST drive both the local preview and CI, and one documented command MUST preview the site locally.
- **FR-014**: CI MUST include a check, runnable offline by `make ci`, that fails when a setting the service reads is missing from the configuration reference or when the reference lists a setting the service does not read.
- **FR-015**: Pull requests that change documentation, site configuration, or the documentation workflow MUST be built and link-checked in CI, with broken links and anchors failing the check, and without publishing.
- **FR-016**: A workflow MUST publish the site on every merge to the main branch and on manual start, using least-privilege permissions, a single concurrent run, pinned versions of every action, and the same license header as the repository's other workflows.
- **FR-017**: The new workflow, scripts and configuration MUST pass the repository's license-header, old-name and lint checks, and MUST NOT introduce credentials, submodules, or network use into `make ci`.
- **FR-018**: The project's maintained documents (the root readme, the contributing guide, and the project constraints in the agent instructions) MUST point to the site and to the preview command.

**Privacy**

- **FR-019**: The site MUST NOT carry another project's analytics identifier. Analytics and the cookie-consent banner are included only if this project supplies its own measurement identifier; otherwise neither is present.

### Key Entities *(include if feature involves data)*

- **Documentation page**: a Markdown file with a place in the navigation; belongs to one topic; has a source link for editing.
- **Topic**: a top-level tab (overview, getting started, concepts/detection, configuration, integration, operations, development) with an index page and ordered child pages.
- **Site configuration**: the single definition of identity (name, description, address, repository), theme, extensions, validation strictness and navigation.
- **Shared visual assets**: wordmark, header and navigation overrides, stylesheet, diagrams; copied from SCOPE with provenance recorded.
- **Documentation dependency list**: the one pinned list used by local preview and CI.
- **Publishing workflow / pull-request check**: the automations that build and check on proposals and build and deploy on merge.
- **Configuration reference**: the page that must stay in step with the settings the service reads.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: After a merge to the main branch, the published site shows the change within 10 minutes with no manual step.
- **SC-002**: A new reader following only the getting-started page reaches a healthy RADAR in under 15 minutes, with zero commands or setting names on the page that do not exist in the repository.
- **SC-003**: 100% of the settings the service reads appear in the configuration reference, and 0 listed settings are unknown to the service, verified on every change by CI.
- **SC-004**: 0 broken internal links, unknown anchors or unlisted pages in the built site; a deliberately introduced broken link fails the pull-request check 100% of the time.
- **SC-005**: A reader reaches any page of the site in at most 3 clicks from the landing page, and a search for any page's title returns that page among the first 5 suggestions.
- **SC-006**: Placed side by side, the RADAR site and the SCOPE site show the same header, footer, palette, fonts and page furniture; a reviewer finds no style difference apart from names, address and content.
- **SC-007**: `make ci` passes on the branch with the new files, and a local preview of the site starts with one command and shows the same pages as the published site.
- **SC-008**: No page contains a credential, token, personal address or another project's analytics identifier (verified by review and by the existing checks).

## Assumptions

- The reference is the `docs/`, `mkdocs.yml`, `overrides/` and Pages deployment workflow of `ioc-project/scope` on its `main` branch. SCOPE-specific parts (generated ontology pages, the ontology listing, the version manager, Java and Node toolchains, tutorials with SCOPE screenshots) are not carried over, since RADAR has no ontology; the ontology-free build in the same workflow is the model.
- The site lives in this repository's root `docs/` folder alongside the existing `docs/migrations` and `docs/plans`; those two folders are maintenance records and are excluded from the published site unless a later feature decides otherwise.
- The published address is the repository's own GitHub Pages address; GitHub Pages is enabled for the repository by a maintainer (a one-time repository setting this feature documents but cannot perform from the code). Page visibility follows the repository's access settings.
- Content is written from existing material (readme, `CLAUDE.md` constraints, feature specs, the detector's documents), so the site adds no new product claims; where sources disagree, the repository's current behaviour wins.
- Analytics and the consent banner are omitted unless the maintainers supply an identifier (FR-019).
- Documentation tooling is Python-based and independent of the service's own dependencies, as in SCOPE; the service image is unchanged and no service code changes.
- Documentation pages are English only.
- Diagrams are static SVG files in the SCOPE diagram style.
