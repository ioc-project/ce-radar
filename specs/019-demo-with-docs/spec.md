# Feature Specification: Interactive demo published with the docs

**Feature Branch**: `feat/019-demo-with-docs`
**Created**: 2026-11-30
**Status**: Draft
**Input**: User description: "using 19 as the feature number, please integrate the `interactive-demo` to be published along with the docs at the `/demo` endpoint. Also update the docs to refer to the interactive demo."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open the demo from the published site (Priority: P1)

A reader of the RADAR documentation site (a security engineer, a prospective user, a presenter) wants to see what the Rogue Detector does on a team of LLM agents without installing anything. They go to the `/demo` address of the documentation site and the interactive demo opens, fully working, in their browser.

**Why this priority**: This is the feature. Without the demo served at `/demo`, nothing else has value.

**Independent Test**: Publish the site, open `<site>/demo/` in a fresh browser, start an investigation and run the interactive tour; every page of the demo loads and plays.

**Acceptance Scenarios**:

1. **Given** the documentation site is published, **When** a reader opens `/demo` (with or without a trailing slash), **Then** the demo's landing page is shown.
2. **Given** the demo is open, **When** the reader starts an investigation or the interactive tour, **Then** the recorded debates and the detector's saved results play back as they do in a local run.
3. **Given** the reader is on any demo page (for example the settings page), **When** they reload the browser or open that page's address directly, **Then** the same page is shown, not a "not found" page.
4. **Given** the demo is open, **When** the reader follows its internal links, images and downloads, **Then** all of them resolve under `/demo` and none points to the docs site root or fails.

---

### User Story 2 - Find the demo from the docs (Priority: P1)

A reader browsing the documentation wants to know the demo exists and reach it from where they already are. The docs mention the demo where it is relevant and link to it.

**Why this priority**: A demo nobody can discover adds little; the user asked explicitly for the docs to refer to it.

**Independent Test**: From the docs home page and the getting-started section, find and follow a link to the demo in at most two clicks; the docs build reports no broken links.

**Acceptance Scenarios**:

1. **Given** the docs home page, **When** a reader looks for a way to try RADAR without setup, **Then** a clear reference to the interactive demo with a working link is present.
2. **Given** the getting-started section, **When** a reader reads it, **Then** the demo is described there (what it is, that it is offline and recorded, how it differs from the attack-experiment demo) with a link.
3. **Given** the detection documentation that describes verdicts and the detector, **When** a reader wants to see the verdict colours or a detection in action, **Then** it points to the demo.
4. **Given** the site navigation, **When** a reader scans the top-level entries, **Then** the demo is reachable from the navigation.

---

### User Story 3 - The demo is published and checked together with the docs (Priority: P2)

A maintainer merges a change to `main`. The documentation site and the demo are built and published as one site in one run, so the demo is never out of step with the docs. A pull request that breaks the demo build, or the docs, fails its check before merge.

**Why this priority**: Makes the publication dependable, but readers get value from stories 1 and 2 first.

**Independent Test**: Open a pull request that breaks the demo's build; the docs check fails. Merge a good change; the site shows both the docs and the demo within the usual publish time.

**Acceptance Scenarios**:

1. **Given** a pull request touching the demo or the docs, **When** the checks run, **Then** the docs and the demo are both built and any failure in either fails the check, and nothing is published.
2. **Given** a change merged to `main`, **When** the publish run finishes, **Then** the docs and the demo are both live at the same time.
3. **Given** a change that touches only the demo, **When** it is merged, **Then** the site is republished (the demo's files count as docs-site inputs).

---

### User Story 4 - Local preview of the whole site (Priority: P3)

A maintainer wants to preview the docs and the demo together before pushing.

**Why this priority**: Convenience for maintainers; not needed for readers.

**Independent Test**: Run the documented local preview command and open `/` and `/demo/` on the same address.

**Acceptance Scenarios**:

1. **Given** a clean checkout, **When** the maintainer runs the documented command, **Then** the combined site is built and previewable with the docs at `/` and the demo at `/demo/`.
2. **Given** the demo is run on its own as before (its own start command), **Then** it still works as documented in `interactive-demo/README.md`.

---

### Edge Cases

- A reader opens a deep demo address directly (bookmark, shared link): the page must load, not return "not found".
- A reader opens `/demo` without a trailing slash: they reach the demo, not an error.
- The docs' strict link check meets links to the demo: the check must accept them without a false failure, and must still fail on genuinely broken docs links.
- The demo's own stand-alone use (local start, `interactive-demo/README.md`) must not change in behaviour.
- The demo's `CNAME` file (for a site published elsewhere) must not take over or alter the docs site's address.
- The demo is synced by hand from the UX team: the integration must not require editing the demo's content, only publishing it where it is.
- The docs site's no-analytics, no-consent-banner rule must hold for the demo pages.
- The demo has no backend; it must work from static files only.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The published documentation site MUST serve the interactive demo at the `/demo` address, with the docs remaining at the site root.
- **FR-002**: Every page, asset, image and internal link of the demo MUST work when served under `/demo`.
- **FR-003**: Opening any demo page address directly, or reloading it, MUST show that page.
- **FR-004**: Opening `/demo` without a trailing slash MUST reach the demo.
- **FR-005**: The demo and the docs MUST be built and published in the same publish run, from the same repository state, to the same site.
- **FR-006**: The pull-request check for the docs MUST also build the demo, MUST fail if either build fails, and MUST publish nothing.
- **FR-007**: A change to the demo's files MUST trigger the docs check and the publish run.
- **FR-008**: The docs home page MUST describe the interactive demo and link to it.
- **FR-009**: The getting-started section MUST describe the interactive demo (offline, recorded debates, no installation) and say how it differs from the attack-experiment demo, with a link.
- **FR-010**: The detection documentation (verdicts and detector pages) MUST point to the demo where it illustrates the verdicts and a detection.
- **FR-011**: The docs navigation MUST include an entry that leads to the demo.
- **FR-012**: The docs' strict build MUST pass with the demo references, and MUST keep failing on genuinely broken docs links.
- **FR-013**: The demo's stand-alone start and build, and its user documentation, MUST keep working as today.
- **FR-014**: The demo's content MUST NOT be altered by this feature beyond what is needed to serve it under `/demo`.
- **FR-015**: The demo MUST NOT add analytics, tracking, a consent banner, runtime network calls to other services, or credentials to the site.
- **FR-016**: A maintainer MUST be able to preview the combined site locally with one documented command.
- **FR-017**: The project's existing checks (license headers, old-name check, lint, the configuration-reference check) MUST continue to pass, and any new script or workflow file MUST carry the license header.
- **FR-018**: The project instructions (`CLAUDE.md`) and the interactive-demo README MUST be updated to state that the demo is published with the docs at `/demo`, replacing "Not deployed from this repo".

### Key Entities

- **Documentation site**: the published static site built from `docs/` and `mkdocs.yml`; root of the combined site.
- **Interactive demo**: the offline, recorded-playback application in `interactive-demo/`; served under `/demo` of the combined site.
- **Combined site**: the single published output holding the docs at `/` and the demo at `/demo`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of the demo's pages (landing, investigation, tour, settings and every page they link to) load from `/demo` on the published site, including by direct address and after reload.
- **SC-002**: A reader reaches the demo from the docs home page in one click, and from the getting-started section in at most two.
- **SC-003**: The demo is live within 10 minutes of a merge to `main`, together with the docs (the existing site-update target).
- **SC-004**: 100% of pull requests that break the docs build or the demo build fail the docs check; 0 of them publish.
- **SC-005**: The docs' strict build reports zero broken links with the demo references in place.
- **SC-006**: A maintainer starts the combined local preview with one command and opens both the docs and the demo within 5 minutes on a clean checkout.
- **SC-007**: The demo's stand-alone start and build work exactly as before (zero regressions in `interactive-demo/README.md` steps).

## Assumptions

- The demo is published to the same GitHub Pages site as the docs (`/demo` is a sub-path of the docs site, not a separate site or domain).
- "Published along with the docs" means one site, one publish run; the demo does not get a separate deploy.
- The demo is static and has no backend; nothing about the CE, SCOPE or the platform changes.
- The demo's content stays as synced from the UX team; only its serving address changes.
- The demo's own `CNAME` file is for a site published elsewhere and is not used by the combined site.
- Docs wording follows the existing style of the docs (license lines, strict build, no analytics).
- `ce-frontend` (the online detector output UI) is out of scope.
