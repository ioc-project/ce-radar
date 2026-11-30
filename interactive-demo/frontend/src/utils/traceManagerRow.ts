export interface TraceManagerRow {
  traceFileId: string;
  traceName: string;
  appId: string | null;
  appName: string | null;
  latestLabel: "malicious" | "suspicious" | "benign" | null;
  latestInvestigationId: string | null;
  latestStatus: "completed" | "pending" | "started" | "failed" | null;
  latestAnalyzedAtMs: number | null;
  investigationsCount: number;
  submittedAtMs: number;
}
