import { useQuery } from "@tanstack/react-query";
import { POLL_INTERVAL_MS } from "../config";
import { queryClient } from "../query/client";
import { queryKeys } from "../query/keys";
import { recordListedSessions } from "./runs";
import { readRules, writeRules, type StoredRules } from "./store";

/**
 * Blocking rules, as the UX mock (radar-demo-html) keeps them: one general
 * rule and per-app overrides. They live only in the cognition store
 * (store.ts): read on every visit of the rules page (and polled elsewhere),
 * written only by Save; never kept in the browser.
 */
export type BlockingSeverity = "malicious" | "suspicious-and-malicious";
/**
 * A per-app rule; "none" leaves that app unblocked even under a general rule.
 * Picking the general rule for an app drops its own (it then follows the
 * general one); changing the general rule leaves the apps' own rules as they are.
 */
export type AppRule = BlockingSeverity | "none";

export interface BlockingRules {
  general: BlockingSeverity | null;
  perApp: Record<string, AppRule>;
}

export const SEVERITIES: readonly BlockingSeverity[] = [
  "malicious",
  "suspicious-and-malicious",
];

export const EMPTY_RULES: BlockingRules = { general: null, perApp: {} };

// Earlier builds kept the rules in localStorage; that copy is dropped.
try {
  window.localStorage.removeItem("radar:blocking-rules:v1");
} catch {
  // No storage: nothing to drop.
}

export function severityLabel(severity: BlockingSeverity): string {
  return severity === "malicious" ? "Malicious" : "Suspicious & malicious";
}

/** The rules as read from the store; `refetchOnMount: "always"` reads them again on each visit. */
export function useStoredRules(options: { refetchOnMount?: "always" } = {}) {
  return useQuery<StoredRules>({
    queryKey: queryKeys.blockingRules(),
    queryFn: readRules,
    refetchInterval: POLL_INTERVAL_MS,
    ...options,
  });
}

/** The rules in force; none until the store has answered. */
export function useBlockingRules(): BlockingRules {
  return useStoredRules().data?.rules ?? EMPTY_RULES;
}

export function sameRules(a: BlockingRules, b: BlockingRules): boolean {
  const apps = new Set([...Object.keys(a.perApp), ...Object.keys(b.perApp)]);
  return (
    a.general === b.general &&
    [...apps].every((appId) => a.perApp[appId] === b.perApp[appId])
  );
}

export function withGeneralRule(
  rules: BlockingRules,
  severity: BlockingSeverity,
): BlockingRules {
  return { general: severity, perApp: rules.perApp };
}

export function withAppRule(
  rules: BlockingRules,
  appId: string,
  rule: AppRule,
): BlockingRules {
  const perApp = { ...rules.perApp };
  if (rule === "none") {
    if (rules.general) perApp[appId] = "none";
    else delete perApp[appId];
  } else if (rule === rules.general) {
    delete perApp[appId];
  } else {
    perApp[appId] = rule;
  }
  return { general: rules.general, perApp };
}

/** `stored` with the changes from `base` to `rules` applied, as writeRules applies them. */
function applyChanges(
  stored: BlockingRules,
  base: BlockingRules,
  rules: BlockingRules,
): BlockingRules {
  const perApp = { ...stored.perApp };
  const appIds = new Set([...Object.keys(base.perApp), ...Object.keys(rules.perApp)]);
  for (const appId of appIds) {
    const rule = rules.perApp[appId];
    if (rule === base.perApp[appId]) continue;
    if (rule === undefined) delete perApp[appId];
    else perApp[appId] = rule;
  }
  return {
    general: rules.general !== base.general ? rules.general : stored.general,
    perApp,
  };
}

/**
 * Writes to the store what changed from `base` (the rules the edit started
 * from) to `next`; the sessions already listed keep the rule they ran with.
 */
export async function saveRules(
  next: BlockingRules,
  base: BlockingRules,
): Promise<void> {
  const key = queryKeys.blockingRules();
  const before = queryClient.getQueryData<StoredRules>(key)?.rules ?? EMPTY_RULES;
  recordListedSessions((appId) =>
    appId ? appRule(appId, before) : before.general,
  );
  await writeRules(next, base);
  // Shown at once, then read again: the store may hold changes made elsewhere.
  queryClient.setQueryData<StoredRules>(key, (stored) => ({
    rules: applyChanges(stored?.rules ?? base, base, next),
    unrecognized: stored?.unrecognized ?? [],
  }));
  await queryClient.invalidateQueries({ queryKey: key });
}

/** The rule in force on an app: its own, else the general one; null when unblocked. */
export function appRule(
  appId: string,
  rules: BlockingRules,
): BlockingSeverity | null {
  const own = rules.perApp[appId];
  return own === "none" ? null : (own ?? rules.general);
}

export function anyRuleActive(rules: BlockingRules): boolean {
  return rules.general
    ? true
    : Object.values(rules.perApp).some((rule) => rule !== "none");
}

export interface RuleRow {
  label: string;
  /** null: no rule (left out); "none": the app is not blocked. */
  rule: AppRule | null;
}

/** The rules in force, for the button's tooltip: the general one, each app overriding it, each app exempt. */
export function ruleRows(
  rules: BlockingRules,
  applications: { id: string; name: string }[],
): RuleRow[] {
  const rows: RuleRow[] = [{ label: "General", rule: rules.general }];
  for (const app of applications) {
    const own = rules.perApp[app.id];
    if (own && own !== "none" && own !== rules.general)
      rows.push({ label: app.name, rule: own });
  }
  for (const app of applications) {
    if (rules.perApp[app.id] === "none")
      rows.push({ label: app.name, rule: "none" });
  }
  return rows;
}

/** Whether an app's rule is its own or the general one. */
export function ruleSource(
  appId: string,
  rules: BlockingRules,
): "General" | "Per app override" {
  const own = rules.perApp[appId];
  return own !== undefined && own !== rules.general
    ? "Per app override"
    : "General";
}

/** The verdicts a rule stops. */
export function severitiesOf(
  rule: AppRule | null,
): ("malicious" | "suspicious")[] {
  return rule === "malicious"
    ? ["malicious"]
    : rule === "suspicious-and-malicious"
      ? ["malicious", "suspicious"]
      : [];
}
