# Feature Specification: Blocking Rule in RADAR's Configuration Items

**Feature Branch**: `feat/2026-12-21-config-enforcement`
**Created**: 2026-12-21
**Status**: Draft
**Input**: User description: "RADAR writes the enforcement key in its config items, with the same keys as the UI: the
default item gets block_verdicts malicious when it is first started, so that the UI reads it the first time; after
that only the UI changes the general rule, never RADAR. A new application item copies the enforcement of default.
RADAR only writes the key; applying the block comes later."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A fresh deployment starts with a general blocking rule (Priority: P1)

An operator starts RADAR on a stack whose store holds no configuration yet (or holds a `default` item written by an
earlier version, without a blocking rule). RADAR stores the general blocking rule "block agents found malicious"
next to its tunables. The first time the operator opens the blocking rules page, the page shows that rule as the one
in force, read from the store. From then on the operator changes the general rule from the page; RADAR never changes
it again, also across restarts.

**Why this priority**: Today the general rule exists only after someone saves it from the page, so a fresh stack has
no rule and the page has nothing to read. This is the starting point the rest relies on.

**Independent Test**: Start RADAR on an empty store and read the `default` item: it holds the rule "malicious". Change
the rule from the page, restart RADAR, read the item again: the operator's rule is still there.

**Acceptance Scenarios**:

1. **Given** a store with no `default` item, **When** RADAR starts, **Then** the item it writes holds its tunables and
   the general rule "block malicious".
2. **Given** a `default` item without a blocking rule, **When** RADAR starts, **Then** it adds the rule "block
   malicious" and keeps every other value of the item as it was.
3. **Given** a `default` item whose blocking rule was set by the operator (any value, "block nothing" included),
   **When** RADAR starts, **Then** the rule is left exactly as stored.
4. **Given** a `default` item whose blocking rule is not a valid rule, **When** RADAR starts, **Then** the item is not
   rewritten and the log names the unusable field (never its value).

---

### User Story 2 - A new application gets its own copy of the general rule (Priority: P1)

When RADAR first sees a session of an application that has no configuration item yet, it creates the item as it does
today, and the item now also holds a blocking rule: a copy of the general rule stored at that moment. The operator
then sees that application with its own rule on the blocking rules page and can change it there. A later change of
the general rule does not change applications that already have their item; it applies to applications created
afterwards.

**Why this priority**: Items written by RADAR and items written by the page must have the same keys, so that each
application's rule is in its own item whoever created it.

**Independent Test**: With the general rule set to "block suspicious and malicious", report a session of a new
application and read its item: it holds that rule. Change the general rule, report a session of a second new
application: the first item is unchanged and the second holds the new rule.

**Acceptance Scenarios**:

1. **Given** a usable general rule in `default`, **When** RADAR creates the item of a new application, **Then** the
   item holds the same rule, its tunables and the application id, as today.
2. **Given** no usable general rule in `default` (absent, or not a valid rule), **When** RADAR creates the item of a
   new application, **Then** the item holds the rule "block malicious".
3. **Given** an application whose item already exists, with or without a blocking rule, **When** its sessions are
   reported, **Then** RADAR does not rewrite the item.

---

### User Story 3 - The page and RADAR write the same shape (Priority: P2)

Whichever component writes an item, the blocking rule has one shape, described in one contract shared by both. When
the operator saves a rule for an application on the page, the application's item keeps an explicit rule, also when
it equals the general one; the page never removes the rule from an item.

**Why this priority**: Two writers of the same items must agree, or each one undoes the other's work.

**Independent Test**: Validate every item written by RADAR and by the page against the shared contract; save on the
page, for an application, the same rule as the general one, and check that the application's item still holds it.

**Acceptance Scenarios**:

1. **Given** items written by RADAR and by the page, **When** they are checked against the shared contract, **Then**
   all of them are valid.
2. **Given** an application with its own rule, **When** the operator picks for it the same rule as the general one and
   saves, **Then** the item holds that rule explicitly.
3. **Given** an application item written before this feature (no blocking rule), **When** the page shows it, **Then**
   the application is shown under the general rule, and saving a rule for it gives the item an explicit rule.

---

### Edge Cases

- The store is unreachable at start: RADAR starts with its startup values and retries as today; the general rule is
  written when `default` is written.
- The operator stores "block nothing" as the general rule: it is a valid rule and RADAR keeps it.
- The page creates an application's item before RADAR sees the application: RADAR finds the item and does not
  rewrite it.
- RADAR and the page create the same application's item at the same moment: the store keeps the later write; both
  writes hold a valid rule.
- The application id is `default` (the reserved key): no application item is made, as today.
- Many applications: one item per application, as today; nothing is added per session.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: When RADAR writes a `default` item that has no blocking rule (a new item, or an existing item it
  completes), it MUST include the general rule "block malicious".
- **FR-002**: RADAR MUST NOT change a blocking rule already stored in `default`, whatever its value; an unusable rule
  MUST be reported in the log by field name only, and the item MUST NOT be rewritten because of it.
- **FR-003**: When RADAR creates the item of a new application, the item MUST hold a copy of the usable general rule
  stored in `default` at that moment, or "block malicious" when there is none.
- **FR-004**: RADAR MUST NOT rewrite an existing application item (unchanged behaviour), whether or not it holds a
  blocking rule.
- **FR-005**: The blocking rule MUST have one shape for both writers: the verdicts that block an agent, a subset of
  "suspicious" and "malicious", where an empty set blocks nothing; one contract MUST describe the configuration items
  for RADAR and the page.
- **FR-006**: When the page saves a rule for an application, it MUST write an explicit rule in the application's item
  and MUST NOT remove the rule from an item.
- **FR-007**: The page MUST read an application item without a blocking rule as following the general rule.
- **FR-008**: RADAR MUST NOT act on the blocking rule in this feature: evaluation answers, event collection,
  detection and the per-session settings of the previous feature MUST be unchanged.
- **FR-009**: The tunables already stored, their precedence and their validation MUST be unchanged.
- **FR-010**: No credential, URL or event content MUST be stored, logged or put in metrics by this feature.

### Key Entities

- **General blocking rule**: the blocking rule in the `default` configuration item; written once by RADAR when
  absent, owned by the operator (through the page) afterwards.
- **Application blocking rule**: the blocking rule in an application's configuration item (key = MAS id); a copy of
  the general rule when RADAR creates the item, owned by the operator afterwards.
- **Configuration contract**: the one description of the configuration items' values (tunables and blocking rule)
  that RADAR and the page both follow.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a fresh stack, the first visit of the blocking rules page shows the general rule "Malicious", read from
  the store, with no action by the operator.
- **SC-002**: 100% of application items created by RADAR after this feature hold a blocking rule equal to the general
  rule stored when they were created.
- **SC-003**: Across any number of restarts, RADAR changes 0 blocking rules that are already stored.
- **SC-004**: 100% of configuration items written by RADAR or by the page are valid against the shared contract.
- **SC-005**: Detection results, evaluation answers and event throughput (100 events per second) are the same as
  before the feature.

## Assumptions

- "Block malicious" is the fixed starting rule, with no new setting: the operator changes it from the page.
- An application's rule is fixed at creation (a copy, not a reference): a later change of the general rule applies
  to applications created afterwards. The user chose this over an application rule that follows the general one.
- Applying the rule (for example, refusing an agent's calls in the evaluation answer to the enforcement proxy) is out
  of scope; it needs its own specification.
- Application items written before this feature are not migrated; the page reads them as following the general rule
  (FR-007) until a rule is saved for them.
- The shared contract is the one the page already uses (the configuration schema next to the page's other
  contracts), extended where needed.
