import { SCOPE_API_URL, STORE_NAMESPACE } from "../config";
import { getEngineId, SourceError } from "../detector/source";
import type { AppRule, BlockingRules, BlockingSeverity } from "./rules";

/**
 * The blocking rules as the cognition store keeps them: `value.enforcement`
 * of RADAR's config items, namespace `<VITE_STORE_NAMESPACE>.config` (default
 * `ioc.ce.radar.config`); contract in spec/radar-config.schema.yaml.
 *
 * - key `default`: the general rule (RADAR writes "malicious" when absent);
 * - key `<mas_id>` (the app id): the app's own rule (RADAR writes a copy of
 *   the general rule when it creates the item); an item written before that
 *   has none, and the app follows the general rule. The page never removes it.
 *
 * `enforcement` is `{ "block_verdicts": [...] }`, a subset of
 * `["suspicious", "malicious"]`; `[]` blocks nothing. The store replaces an
 * item on every POST, so an item is written back whole, its other values
 * (RADAR's tunables) and metadata unchanged. A missing app item is created as
 * RADAR creates it: the app tunables of `default` and `metadata.mas_id`.
 * Nothing is kept in the browser: the rules are read from the store.
 */

/** The tunables RADAR keeps per app (ioc-radar store_config.APPLICATION_FIELDS). */
const APP_FIELDS = [
  "check_interval_seconds",
  "check_timeout_seconds",
  "max_events_per_session",
  "max_ended_sessions",
  "events_page_size",
  "event_index_delay_seconds",
  "running_session_max_age_seconds",
] as const;

const DEFAULT_KEY = "default";
const STORE_PATH = "/api/v1/cognition-store/store";
export const CONFIG_NAMESPACE = `${STORE_NAMESPACE}.config`;

type Verdict = "suspicious" | "malicious";
interface Enforcement {
  block_verdicts: Verdict[];
}
type Value = Record<string, unknown>;

interface ConfigItem {
  key: string;
  timestamp: string;
  value: unknown;
  metadata?: Record<string, unknown> | null;
}

/** The rules read, and the items whose `enforcement` is not one the UI offers (by key). */
export interface StoredRules {
  rules: BlockingRules;
  unrecognized: string[];
}

function verdictsOf(rule: BlockingSeverity | null): Verdict[] {
  return rule === "malicious"
    ? ["malicious"]
    : rule === "suspicious-and-malicious"
      ? ["suspicious", "malicious"]
      : [];
}

/** A stored enforcement as a rule (null: blocks nothing); undefined when it is not one the UI offers. */
function ruleOf(enforcement: unknown): BlockingSeverity | null | undefined {
  const verdicts = (enforcement as Partial<Enforcement> | null)?.block_verdicts;
  if (!Array.isArray(verdicts)) return undefined;
  const set = new Set(verdicts);
  if (verdicts.some((verdict) => verdict !== "suspicious" && verdict !== "malicious"))
    return undefined;
  if (set.size === 0) return null;
  if (set.size === 1 && set.has("malicious")) return "malicious";
  if (set.size === 2) return "suspicious-and-malicious";
  return undefined;
}

async function call(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${SCOPE_API_URL}${path}`, init);
  } catch {
    throw new SourceError("Cognition store", SCOPE_API_URL);
  }
  if (!response.ok) throw new SourceError("Cognition store", SCOPE_API_URL);
  return response;
}

/** Every config item of our engine, the newest per key (as RADAR reads them). */
async function readItems(ceId: string): Promise<Map<string, ConfigItem>> {
  const query = new URLSearchParams({ ce_id: ceId, namespace: CONFIG_NAMESPACE });
  const response = await call(`${STORE_PATH}?${query}`, {
    headers: { Accept: "application/json" },
  });
  const items = new Map<string, ConfigItem>();
  for (const item of (await response.json()) as ConfigItem[]) {
    const known = items.get(item.key);
    if (!known || item.timestamp >= known.timestamp) items.set(item.key, item);
  }
  return items;
}

function asValue(value: unknown): Value {
  return value && typeof value === "object" && !Array.isArray(value)
    ? { ...(value as Value) }
    : {};
}

/** The metadata read, without its empty fields (the store fills them back). */
function metadataOf(item: ConfigItem | undefined): Value | undefined {
  const fields = Object.entries(item?.metadata ?? {}).filter(
    ([, field]) => field !== null && field !== undefined,
  );
  return fields.length ? Object.fromEntries(fields) : undefined;
}

export async function readRules(): Promise<StoredRules> {
  const items = await readItems(await getEngineId());
  const unrecognized: string[] = [];
  let general: BlockingSeverity | null = null;
  const perApp: Record<string, AppRule> = {};
  for (const [key, item] of items) {
    const value = asValue(item.value);
    if (!("enforcement" in value)) continue;
    const rule = ruleOf(value.enforcement);
    if (rule === undefined) {
      unrecognized.push(key);
    } else if (key === DEFAULT_KEY) {
      general = rule;
    } else {
      perApp[key] = rule ?? "none";
    }
  }
  return { rules: { general, perApp }, unrecognized };
}

function enforcementOf(rule: AppRule): Enforcement {
  return { block_verdicts: rule === "none" ? [] : verdictsOf(rule) };
}

/**
 * Writes what changed from `base` (the rules the edit started from) to
 * `rules`: the general rule and each app rule that differs, so a rule changed
 * in the store meanwhile and not touched here is kept. Each item is read just
 * before and written back whole.
 */
export async function writeRules(
  rules: BlockingRules,
  base: BlockingRules,
): Promise<void> {
  const ceId = await getEngineId();
  const items = await readItems(ceId);
  const wanted = new Map<string, Enforcement>();
  if (rules.general !== base.general) {
    wanted.set(DEFAULT_KEY, { block_verdicts: verdictsOf(rules.general) });
  }
  const appIds = new Set([...Object.keys(rules.perApp), ...Object.keys(base.perApp)]);
  for (const appId of appIds) {
    const rule = rules.perApp[appId];
    if (appId === DEFAULT_KEY || rule === undefined || rule === base.perApp[appId]) continue;
    wanted.set(appId, enforcementOf(rule));
  }
  const defaults = asValue(items.get(DEFAULT_KEY)?.value);
  for (const [key, enforcement] of wanted) {
    const item = items.get(key);
    const value = asValue(item?.value);
    if (JSON.stringify(value.enforcement) === JSON.stringify(enforcement)) continue;
    if (!item && key !== DEFAULT_KEY) {
      for (const field of APP_FIELDS) {
        if (field in defaults) value[field] = defaults[field];
      }
    }
    value.enforcement = enforcement;
    const metadata =
      metadataOf(item) ?? (key === DEFAULT_KEY ? undefined : { mas_id: key });
    await call(STORE_PATH, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        ce_id: ceId,
        namespace: CONFIG_NAMESPACE,
        key,
        value,
        ...(metadata ? { metadata } : {}),
      }),
    });
  }
}
