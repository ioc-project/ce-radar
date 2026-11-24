import { useQuery } from "@tanstack/react-query";
import { preloadedSource, type TraceSummary } from "../detector/source";
import type { DetectionResult } from "../detector/types";
import { queryKeys } from "../query/keys";

const source = preloadedSource;

/** Every trace with a detection response, each with its newest one. */
export function useTraces(): { traces: TraceSummary[]; loading: boolean } {
  const query = useQuery({
    queryKey: queryKeys.traces.all(),
    queryFn: () => source.listTraces(),
  });
  return { traces: query.data ?? [], loading: query.isPending };
}

/**
 * One trace's responses, in round order and only for the rounds the detector
 * answered. Fetched once, when the page opens, so the history and the
 * summaries of earlier rounds are on hand without a call per click.
 */
export function useTraceResponses(traceId: string | undefined): {
  responses: DetectionResult[];
  loading: boolean;
} {
  const query = useQuery({
    queryKey: queryKeys.traces.responses(traceId ?? ""),
    queryFn: () => source.listResponses(traceId ?? ""),
    enabled: Boolean(traceId),
  });
  return { responses: query.data ?? [], loading: query.isPending };
}
