// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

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
