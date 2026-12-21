import { useQueries, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  blockedAgents,
  sessionBlock,
  type SessionBlock,
} from "../blocking/blocked";
import { appRule, useBlockingRules } from "../blocking/rules";
import { POLL_INTERVAL_MS } from "../config";
import {
  historyResponses,
  storeSource,
  type ApplicationInfo,
  type TraceSummary,
} from "../detector/source";
import type { DetectionResult } from "../detector/types";
import { queryKeys } from "../query/keys";

const source = storeSource;

/**
 * Every session with a result, each with its latest one, in the order they
 * were found. One query for every view, read again every poll interval, so
 * a new session shows up as a new trace and an open page takes a new result.
 * A failed read keeps what was read before; the error is only shown while
 * there is nothing to show.
 */
export function useTraces(): {
  traces: TraceSummary[];
  loading: boolean;
  error: Error | null;
} {
  const query = useQuery({
    queryKey: queryKeys.traces.all(),
    queryFn: () => source.listTraces(),
    refetchInterval: POLL_INTERVAL_MS,
  });
  return {
    traces: query.data ?? [],
    loading: query.isPending,
    error: query.data ? null : query.error,
  };
}

/** One trace's latest result, read off the shared list. */
export function useTrace(traceId: string | undefined): {
  latest: DetectionResult | undefined;
  loading: boolean;
  error: Error | null;
} {
  const { traces, loading, error } = useTraces();
  return {
    latest: traces.find((trace) => trace.traceId === traceId)?.latest,
    loading,
    error,
  };
}

/**
 * The application, read from the management plane every poll interval, so it
 * shows up once it is onboarded and goes away when it is removed. Null while
 * no multi-agent system has our engine. A failed read keeps what was read
 * before; the error is only shown while nothing was read.
 */
export function useApplication(): {
  application: ApplicationInfo | null | undefined;
  loading: boolean;
  error: Error | null;
} {
  const query = useQuery({
    queryKey: queryKeys.application(),
    queryFn: () => source.getApplication(),
    refetchInterval: POLL_INTERVAL_MS,
    retry: false,
  });
  return {
    application: query.data,
    loading: query.isPending,
    error: query.data === undefined ? query.error : null,
  };
}

/**
 * The results the detection history reads: the trace's earlier results and
 * its latest, in round order. Its history is read only while `open`, and
 * again every poll interval meanwhile; closed, only the latest is on hand.
 */
export function useHistoryResponses(
  traceId: string | undefined,
  latest: DetectionResult | undefined,
  open: boolean,
): { responses: DetectionResult[]; loading: boolean } {
  const query = useQuery({
    queryKey: queryKeys.traces.history(traceId ?? ""),
    queryFn: () => source.listHistory(traceId ?? ""),
    enabled: open && Boolean(traceId),
    refetchInterval: open ? POLL_INTERVAL_MS : false,
    // The page itself never reads the history: dropped once it unmounts.
    gcTime: 0,
  });
  const history = open ? query.data : undefined;
  const responses = useMemo(
    () => (latest ? historyResponses(history ?? [], latest) : []),
    [history, latest],
  );
  return { responses, loading: open && query.isPending };
}

/**
 * Every session's blocking: the agents RADAR denies (`agents[].disposition`),
 * the verdict left and, while someone is denied, the app's rule in the store.
 * For a session that blocks someone, its history is read too (polled), to
 * find the round each blocked agent was first denied in; until it is read,
 * that round is the latest one.
 */
export function useSessionBlocks(): {
  traces: TraceSummary[];
  blocks: Map<string, SessionBlock>;
} {
  const { traces } = useTraces();
  const { application } = useApplication();
  const rules = useBlockingRules();
  const rule = application ? appRule(application.id, rules) : rules.general;
  const withBlocked = traces.filter(
    ({ latest }) => blockedAgents(latest).size > 0,
  );
  const histories = useQueries({
    queries: withBlocked.map(({ traceId }) => ({
      queryKey: queryKeys.traces.history(traceId),
      queryFn: () => source.listHistory(traceId),
      refetchInterval: POLL_INTERVAL_MS,
    })),
  });
  const historyData = histories.map((query) => query.data);
  const blocks = useMemo(() => {
    const read = new Map(
      withBlocked.map(({ traceId }, position) => [
        traceId,
        historyData[position],
      ]),
    );
    return new Map(
      traces.map(({ traceId, latest }) => {
        const history = read.get(traceId);
        return [
          traceId,
          sessionBlock(
            traceId,
            latest,
            rule,
            history ? historyResponses(history, latest) : [latest],
          ),
        ];
      }),
    );
    // The array of results is new on every render; a read is new when its time is.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [traces, rule, histories.map((query) => query.dataUpdatedAt).join()]);
  return { traces, blocks };
}
