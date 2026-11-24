import { queryClient } from "../query/client";
import { queryKeys } from "../query/keys";

/**
 * Investigations the presenter has started, kept in this browser. A run shows
 * as investigating for RUN_DURATION_MS, then completes with the trace's Rogue
 * Detector prediction as its result, read by the repository. "Reset demo"
 * clears them, so every trace is "Not analyzed" again.
 */
const KEY = "detective:investigation-runs:v1";
const RUN_DURATION_MS = 5000;

export interface InvestigationRun {
  traceFileId: string;
  startedAt: number;
  completedAt: number;
}

function read(): Record<string, InvestigationRun> {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Record<string, InvestigationRun>) : {};
  } catch {
    return {};
  }
}

function write(runs: Record<string, InvestigationRun>): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(runs));
  } catch {
    // Storage unavailable: the run lasts for this page load only.
  }
}

export function getInvestigationRun(
  traceFileId: string,
): InvestigationRun | undefined {
  return read()[traceFileId];
}

export function listInvestigationRuns(): InvestigationRun[] {
  return Object.values(read());
}

export function isInvestigationRunning(run: InvestigationRun): boolean {
  return Date.now() < run.completedAt;
}

async function refresh(): Promise<void> {
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.investigations.all() }),
    queryClient.invalidateQueries({ queryKey: queryKeys.traces.all() }),
  ]);
}

const timers = new Map<string, ReturnType<typeof setTimeout>>();

function scheduleCompletion(run: InvestigationRun): void {
  clearTimeout(timers.get(run.traceFileId));
  timers.set(
    run.traceFileId,
    setTimeout(
      () => {
        timers.delete(run.traceFileId);
        void refresh();
      },
      Math.max(0, run.completedAt - Date.now()),
    ),
  );
}

/** Starts the investigation of a trace; it completes RUN_DURATION_MS later. */
export async function startInvestigation(traceFileId: string): Promise<void> {
  const now = Date.now();
  const run = {
    traceFileId,
    startedAt: now,
    completedAt: now + RUN_DURATION_MS,
  };
  write({ ...read(), [traceFileId]: run });
  scheduleCompletion(run);
  await refresh();
}

// A reload mid-run must still see the run complete.
listInvestigationRuns().filter(isInvestigationRunning).forEach(scheduleCompletion);

export function resetInvestigationRuns(): void {
  timers.forEach((timer) => clearTimeout(timer));
  timers.clear();
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    // Nothing stored.
  }
}

/** The id the report of a trace's investigation is reached by. */
export function investigationIdFor(traceFileId: string): string {
  return `inv-${traceFileId}`;
}
