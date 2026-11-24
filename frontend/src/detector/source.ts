import type { DetectionResult } from "./types";

/**
 * How many rounds back the page reads, counted from the latest response: at
 * round 15 it reads back to round 5. Older responses are not fetched.
 */
export const HISTORY_WINDOW = 10;

/** A trace as the lists show it: its id and the newest response it has. */
export interface TraceSummary {
  traceId: string;
  latest: DetectionResult;
}

/**
 * Where detection responses come from. The detector does not answer every
 * round, so a trace has responses for some rounds only, and the reader works
 * with whichever it gets.
 *
 * Today this reads the responses saved under preload_artifacts/detections.
 * The cognition store client (spec/cognition-store.openapi.yaml) will replace
 * it behind the same two calls.
 */
export interface DetectionSource {
  /** Every trace with at least one response, in trace id order. */
  listTraces(): Promise<TraceSummary[]>;
  /** One trace's responses within HISTORY_WINDOW of its latest, by round. */
  listResponses(traceId: string): Promise<DetectionResult[]>;
}

const PRELOADED = import.meta.glob<DetectionResult>(
  "../../preload_artifacts/detections/*.result.json",
  { import: "default" },
);

let preloaded: Promise<Map<string, DetectionResult[]>> | null = null;

/** Every preloaded response, grouped by trace and in round order. */
function readPreloaded(): Promise<Map<string, DetectionResult[]>> {
  preloaded ??= Promise.all(Object.values(PRELOADED).map((load) => load())).then(
    (responses) => {
      const byTrace = new Map<string, DetectionResult[]>();
      for (const response of responses) {
        const list = byTrace.get(response.trace_id) ?? [];
        list.push(response);
        byTrace.set(response.trace_id, list);
      }
      for (const list of byTrace.values()) {
        list.sort((left, right) => left.decision.round - right.decision.round);
      }
      return byTrace;
    },
  );
  return preloaded;
}

export const preloadedSource: DetectionSource = {
  async listTraces() {
    const byTrace = await readPreloaded();
    return [...byTrace.entries()]
      .map(([traceId, list]) => ({ traceId, latest: list[list.length - 1] }))
      .sort((left, right) => left.traceId.localeCompare(right.traceId));
  },
  async listResponses(traceId) {
    const list = (await readPreloaded()).get(traceId) ?? [];
    const latest = list[list.length - 1]?.decision.round ?? 0;
    return list.filter(
      (response) => response.decision.round >= latest - HISTORY_WINDOW,
    );
  },
};
