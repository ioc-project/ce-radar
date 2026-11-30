# Specification Quality Checklist: Switch RADAR to the public ioc-scope-api package and the scope submodule

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-27
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs) — beyond the package names the request itself mandates
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders — as far as a dependency swap allows
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- The package names and the private registry are named because the request is itself a dependency swap.
- Planning must verify that `ioc-scope-api` 1.2.0's client matches the OXP API of the `cognition-fabric` deployment (see Assumptions).
- Planning must compare the old and new exporter (Dockerfile, config, schema) per FR-013.
- The `ioc-scope-api` dependency set is much larger than `oxp-client`'s; FR-016 and SC-008 make the cost visible.
