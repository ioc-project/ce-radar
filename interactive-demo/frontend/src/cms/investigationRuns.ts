// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { queryClient } from "../query/client";
import { queryKeys } from "../query/keys";

/**
 * Investigations the presenter has started, kept in this browser. A run shows
 * as investigating for RUN_DURATION_MS, then reveals the trace's saved
 * prediction through the repository. "Start again"
 * clears them, so every trace is "Not analyzed" again.
 */
const KEY = "detective:investigation-runs:v1";
const RUN_DURATION_MS = 5000;

export const INVESTIGATION_STARTED_EVENT = "radar:investigation-started";
export const INVESTIGATION_COMPLETED_EVENT = "radar:investigation-completed";

export type InvestigationLifecycleDetail = {
  traceFileId: string;
  investigationId: string;
};

function announce(name: string, run: InvestigationRun): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<InvestigationLifecycleDetail>(name, {
      detail: {
        traceFileId: run.traceFileId,
        investigationId: investigationIdFor(run.traceFileId),
      },
    }),
  );
}

export interface InvestigationRun {
  traceFileId: string;
  startedAt: number;
  completedAt: number;
}

let memoryRuns: Record<string, InvestigationRun> = {};
let memoryOnly = false;

function isStoredRun(key: string, value: unknown): value is InvestigationRun {
  if (!value || typeof value !== "object") return false;
  const run = value as Partial<InvestigationRun>;
  return run.traceFileId === key
    && typeof run.startedAt === "number" && Number.isFinite(run.startedAt)
    && typeof run.completedAt === "number" && Number.isFinite(run.completedAt)
    && run.completedAt >= run.startedAt
    && run.completedAt - run.startedAt <= RUN_DURATION_MS;
}

function read(): Record<string, InvestigationRun> {
  if (memoryOnly) return memoryRuns;
  try {
    const raw = window.localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? Object.fromEntries(Object.entries(parsed).filter(([key, value]) => isStoredRun(key, value)))
      : {};
  } catch {
    return memoryRuns;
  }
}

function write(runs: Record<string, InvestigationRun>): void {
  memoryRuns = runs;
  if (memoryOnly) return;
  try {
    window.localStorage.setItem(KEY, JSON.stringify(runs));
  } catch {
    memoryOnly = true;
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
    queryClient.invalidateQueries({ queryKey: queryKeys.investigations.all(), refetchType: "all" }),
    queryClient.invalidateQueries({ queryKey: queryKeys.traces.all(), refetchType: "all" }),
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
        void refresh().then(() => announce(INVESTIGATION_COMPLETED_EVENT, run));
      },
      Math.max(0, run.completedAt - Date.now()),
    ),
  );
}

/** Starts the investigation of a trace; it completes RUN_DURATION_MS later. */
export async function startInvestigation(traceFileId: string): Promise<void> {
  const runs = read();
  if (Object.prototype.hasOwnProperty.call(runs, traceFileId)) return;
  const now = Date.now();
  const run = {
    traceFileId,
    startedAt: now,
    completedAt: now + RUN_DURATION_MS,
  };
  write({ ...runs, [traceFileId]: run });
  scheduleCompletion(run);
  announce(INVESTIGATION_STARTED_EVENT, run);
  await refresh();
}

// A reload mid-run must still see the run complete.
listInvestigationRuns().filter(isInvestigationRunning).forEach(scheduleCompletion);

export function resetInvestigationRuns(): void {
  timers.forEach((timer) => clearTimeout(timer));
  timers.clear();
  memoryRuns = {};
  try {
    window.localStorage.removeItem(KEY);
    memoryOnly = false;
  } catch {
    memoryOnly = true;
  }
}

/** The id the report of a trace's investigation is reached by. */
export function investigationIdFor(traceFileId: string): string {
  return `inv-${traceFileId}`;
}

/**
 * The interactive tour needs a finished investigation so the tabs exist.
 * Reuses a completed run when one is already stored; otherwise writes a
 * short completed run (within RUN_DURATION_MS) without the live wait.
 */
export async function ensureCompletedInvestigation(
  traceFileId: string,
): Promise<string> {
  const current = getInvestigationRun(traceFileId);
  if (current && !isInvestigationRunning(current)) {
    return investigationIdFor(traceFileId);
  }
  const now = Date.now();
  const run: InvestigationRun = {
    traceFileId,
    startedAt: now - 4000,
    completedAt: now - 1000,
  };
  write({ ...read(), [traceFileId]: run });
  await refresh();
  return investigationIdFor(traceFileId);
}
