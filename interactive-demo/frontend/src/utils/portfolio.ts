import type { TraceManagerRow } from "./traceManagerRow";
import type { Application } from "./applicationStore";
import { getApplicationCopy } from "../content/application-copy";
import { maxAgentsForApp } from "./madDebates";

export type AppHealth = "malicious" | "suspicious" | "healthy" | "unanalyzed";

export interface AppPortfolioStats {
  totalTraces: number;
  pendingTraces: number;
  health: AppHealth;
}

/**
 * The most agents any one trace of the application has. Seat ids repeat
 * across traces but are not the same agents, so this is a maximum, not a sum.
 */
export function getApplicationInventory(
  app: Pick<Application, "id" | "name">,
): {
  agents: number;
} {
  return { agents: maxAgentsForApp(app.id) };
}

export function getApplicationPurpose(app: Application): {
  purpose: string;
  shortDescription: string;
} {
  const copy = getApplicationCopy(app);
  if (copy) {
    return { purpose: copy.purpose, shortDescription: copy.shortDescription };
  }

  const description = app.description?.trim();
  if (description && description.length > 0) {
    return {
      shortDescription: description,
      purpose: description,
    };
  }

  return {
    shortDescription: "Agentic application under Detective monitoring.",
    purpose:
      "Detective inspects this application's traces for contradictions between inferred intent and observed actions.",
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
