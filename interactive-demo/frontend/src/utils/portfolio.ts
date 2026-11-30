// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import type { TraceManagerRow } from "./traceManagerRow";
import { reports } from "../report/madReport";

export type AppHealth = "malicious" | "suspicious" | "healthy" | "unanalyzed";

export interface AppPortfolioStats {
  totalTraces: number;
  pendingTraces: number;
  health: AppHealth;
}

/** Agent counts are per trace, since seats are not shared across recordings. */
export function getApplicationInventory(appId: string | undefined) {
  const counts = reports.filter((report) => report.app === appId)
    .map(({ scenario }) => scenario.seats.length);
  return {
    agents: Math.max(0, ...counts),
    minAgents: counts.length ? Math.min(...counts) : 0,
  };
}

export function isAnalyzedTrace(trace: TraceManagerRow): boolean {
  return (
    trace.investigationsCount > 0 &&
    (trace.latestStatus === "completed" ||
      trace.latestStatus === "failed" ||
      trace.latestLabel !== null)
  );
}

export function isSuspiciousTrace(trace: TraceManagerRow): boolean {
  return trace.latestLabel === "malicious" || trace.latestLabel === "suspicious";
}

export function isHealthyTrace(trace: TraceManagerRow): boolean {
  return isAnalyzedTrace(trace) && trace.latestLabel === "benign";
}

export function getAppPortfolioStats(
  traces: TraceManagerRow[],
): AppPortfolioStats {
  const totalTraces = traces.length;
  const suspiciousTraces = traces.filter(isSuspiciousTrace).length;
  const healthyTraces = traces.filter(isHealthyTrace).length;
  const pendingTraces = traces.filter(
    (trace) =>
      trace.latestStatus === "pending" || trace.latestStatus === "started",
  ).length;
  const health: AppHealth =
    traces.some(({ latestLabel }) => latestLabel === "malicious")
      ? "malicious"
      : suspiciousTraces > 0
        ? "suspicious"
        : healthyTraces > 0
          ? "healthy"
          : "unanalyzed";

  return {
    totalTraces,
    pendingTraces,
    health,
  };
}

export function formatTraceDate(timestampMs: number | null | undefined): string {
  if (!timestampMs || !Number.isFinite(timestampMs)) {
    return "—";
  }

  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(timestampMs);
}

// Display-only: drops the malicious_/benign_ label and the .json extension.
// The underlying filenames/traceName values are left unchanged.
export function formatTraceDisplayName(
  name: string | null | undefined,
): string {
  if (!name) {
    return "";
  }
  return name
    .replace(/^evoguard\s*[·-]\s*/i, "")
    .replace(/(?:malicious|benign)_/gi, "")
    .replace(/\.json\b/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function detectionStatusLabel(trace: TraceManagerRow): string {
  if (trace.latestStatus === "pending" || trace.latestStatus === "started") {
    return "Running";
  }
  if (trace.latestStatus === "failed") {
    return "Failed";
  }
  if (trace.investigationsCount === 0) {
    return "Not analyzed";
  }
  if (trace.latestStatus === "completed" || trace.latestLabel) {
    return "Completed";
  }
  return "Analyzed";
}
