import { CE_NAME, MGMT_API_URL, SCOPE_API_URL, STORE_NAMESPACE } from "../config";
import { RESULT_SCHEMA_VERSION, type DetectionResult } from "./types";

/**
 * A trace as the lists show it: its id (the session id), its latest result,
 * and when the store wrote it (the item's `timestamp`, the latest write).
 */
export interface TraceSummary {
  traceId: string;
  latest: DetectionResult;
  timestamp: string;
}

/**
 * The application, as the management plane registers it: the multi-agent
 * system our cognition engine is attached to, with its id and description,
 * and how many agents it has.
 */
export interface ApplicationInfo {
  id: string;
  name: string;
  description: string | null;
  agents: number;
}

/** Which API failed, and where: said as it is on the page. */
export class SourceError extends Error {
  constructor(
    readonly api: "Cognition store" | "Management API",
    readonly url: string,
  ) {
    super(`${api} unreachable at ${url}`);
  }
}

/**
 * The management plane does not tie our cognition engine to at most one
 * application: the engine is not registered (or registered twice under its
 * name), or several multi-agent systems have it attached.
 */
export class ApplicationLookupError extends Error {}

/** One item of the cognition store (spec/cognition-store.openapi.yaml). */
interface StoreItem {
  ce_id: string;
  namespace: string;
  key: string;
  timestamp: string;
  value: unknown;
}

/**
 * Where the detection results come from. Read only: nothing here writes.
 *
 * - The application: the multi-agent system our cognition engine (by name,
 *   `VITE_CE_NAME`) is attached to in the management plane.
 * - The traces: every session the CE stored a result for, one item per
 *   session in `<namespace>.output` (key = the session id, value = its
 *   latest result), in the order the store first saw them.
 * - One trace's earlier results: its `<namespace>.history` item (the results
 *   `output` replaced, oldest first), read only for the detection history.
 */
export interface DetectionSource {
  /** Null while no multi-agent system has our cognition engine. */
  getApplication(): Promise<ApplicationInfo | null>;
  listTraces(): Promise<TraceSummary[]>;
  listHistory(traceId: string): Promise<DetectionResult[]>;
}

async function getJson<T>(
  api: SourceError["api"],
  root: string,
  path: string,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${root}${path}`, {
      headers: { Accept: "application/json" },
    });
  } catch {
    throw new SourceError(api, root);
  }
  if (!response.ok) {
    throw new SourceError(api, root);
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new SourceError(api, root);
  }
}

function readStore(kind: "output" | "history", key?: string) {
  const query = new URLSearchParams({ namespace: `${STORE_NAMESPACE}.${kind}` });
  if (key !== undefined) {
    query.set("key", key);
  }
  return getJson<StoreItem[]>(
    "Cognition store",
    SCOPE_API_URL,
    `/api/v1/cognition-store/store?${query}`,
  );
}

/** Only results of the schema the UI reads; anything else is left out. */
function isResult(value: unknown): value is DetectionResult {
  return (
    typeof value === "object" &&
    value !== null &&
    (value as { schema_version?: unknown }).schema_version ===
      RESULT_SCHEMA_VERSION
  );
}

function readMgmt<T>(path: string) {
  return getJson<T>("Management API", MGMT_API_URL, path);
}

interface MasItem {
  id: string;
  name: string;
  description?: string | null;
  agents?: unknown[];
  cognition_engines?: { ce_id: string }[];
}

/**
 * Our engine's id: issued by the fabric at each registration, so it is looked
 * up by name (`VITE_CE_NAME`) in the management plane.
 */
export async function getEngineId(): Promise<string> {
  const { cognition_engines: engines } = await readMgmt<{
    cognition_engines: { id: string; name: string }[];
  }>("/cognition-engines");
  const ours = engines.filter((engine) => engine.name === CE_NAME);
  if (ours.length !== 1) {
    throw new ApplicationLookupError(
      ours.length === 0
        ? `Cognition engine ${CE_NAME} not registered in the management plane`
        : `${ours.length} cognition engines named ${CE_NAME}: expected one`,
    );
  }
  return ours[0].id;
}

export const storeSource: DetectionSource = {
  // The application is the system that lists our engine's id among its
  // cognition engines.
  async getApplication() {
    const ceId = await getEngineId();
    const { workspaces } = await readMgmt<{ workspaces: { id: string }[] }>(
      "/workspaces",
    );
    const systems = (
      await Promise.all(
        workspaces.map(async (workspace) => {
          const { systems } = await readMgmt<{ systems: MasItem[] }>(
            `/workspaces/${encodeURIComponent(workspace.id)}/multi-agentic-systems`,
          );
          return systems;
        }),
      )
    )
      .flat()
      .filter((system) =>
        system.cognition_engines?.some((engine) => engine.ce_id === ceId),
      );
    if (systems.length === 0) {
      return null;
    }
    if (systems.length > 1) {
      throw new ApplicationLookupError(
        `${systems.length} multi-agent systems with cognition engine ${CE_NAME}: expected one`,
      );
    }
    const [mas] = systems;
    return {
      id: mas.id,
      name: mas.name,
      description: mas.description ?? null,
      agents: mas.agents?.length ?? 0,
    };
  },

  // The store lists items in the order it first saw each key and keeps that
  // place when a result replaces another, so a new session comes last. The
  // timestamp is the latest write, not the discovery: never sort by it.
  async listTraces() {
    const items = await readStore("output");
    return items
      .filter((item) => isResult(item.value))
      .map((item) => ({
        traceId: item.key,
        latest: item.value as DetectionResult,
        timestamp: item.timestamp,
      }));
  },

  async listHistory(traceId) {
    const [item] = await readStore("history", traceId);
    // A stored history that is not an array counts as empty.
    const value = Array.isArray(item?.value) ? item.value : [];
    return value.filter(isResult);
  },
};

/**
 * A trace's results for the detection history: its history and its latest
 * result, one per round in round order. The same result can be stored twice
 * (a retried write); the later one of a round is kept.
 */
export function historyResponses(
  history: DetectionResult[],
  latest: DetectionResult,
): DetectionResult[] {
  const byRound = new Map<number, DetectionResult>();
  for (const result of [...history, latest]) {
    byRound.set(result.decision.round, result);
  }
  return [...byRound.values()].sort(
    (left, right) => left.decision.round - right.decision.round,
  );
}
