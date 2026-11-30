// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { LuLoaderCircle } from "react-icons/lu";
import { useNavigate } from "react-router-dom";
import {
  INVESTIGATION_COMPLETED_EVENT,
  INVESTIGATION_STARTED_EVENT,
  isInvestigationRunning,
  listInvestigationRuns,
  type InvestigationLifecycleDetail,
} from "../cms/investigationRuns";
import { useInvestigations } from "../hooks/useInvestigations";
import { reportById } from "../report/madReport";
import { formatTraceDisplayName } from "../utils/portfolio";

function traceLabel(traceFileId: string): string {
  const report = reportById(traceFileId);
  return formatTraceDisplayName(report?.scenario.traceId) || "this trace";
}

function firstRunningTraceFileId(): string | null {
  return listInvestigationRuns().find(isInvestigationRunning)?.traceFileId ?? null;
}

export function InvestigationRunStatus() {
  const navigate = useNavigate();
  const { investigations } = useInvestigations();
  const [liveTraceFileId, setLiveTraceFileId] = useState<string | null>(
    firstRunningTraceFileId,
  );

  const queryRunning = investigations.find(
    (investigation) =>
      investigation.status === "started" || investigation.status === "pending",
  );
  const runningTraceFileId =
    liveTraceFileId ?? queryRunning?.traceFileId ?? null;

  useEffect(() => {
    function onStart(event: Event) {
      const detail = (event as CustomEvent<InvestigationLifecycleDetail>).detail;
      setLiveTraceFileId(detail.traceFileId);
    }
    function onDone(event: Event) {
      const detail = (event as CustomEvent<InvestigationLifecycleDetail>).detail;
      setLiveTraceFileId((current) =>
        current === detail.traceFileId || current == null ? null : current,
      );
      navigate(`/investigations/${detail.investigationId}`);
    }
    window.addEventListener(INVESTIGATION_STARTED_EVENT, onStart);
    window.addEventListener(INVESTIGATION_COMPLETED_EVENT, onDone);
    return () => {
      window.removeEventListener(INVESTIGATION_STARTED_EVENT, onStart);
      window.removeEventListener(INVESTIGATION_COMPLETED_EVENT, onDone);
    };
  }, [navigate]);

  useEffect(() => {
    if (liveTraceFileId || queryRunning) {
      return;
    }
    const leftover = firstRunningTraceFileId();
    if (leftover) {
      setLiveTraceFileId(leftover);
    }
  }, [liveTraceFileId, queryRunning]);

  if (typeof document === "undefined" || !runningTraceFileId) {
    return null;
  }

  return createPortal(
    <div
      className="ioc-run-overlay"
      data-run="overlay"
      role="status"
      aria-live="polite"
      aria-busy="true"
    >
      <div className="ioc-run-card">
        <LuLoaderCircle
          size={28}
          className="ioc-run-spinner"
          aria-hidden
        />
        <p className="ioc-kicker">Investigating</p>
        <p className="ioc-title mt-2 text-xl">Reading the recorded debate</p>
        <p className="ioc-copy mt-2 text-sm">{traceLabel(runningTraceFileId)}</p>
      </div>
    </div>,
    document.body,
  );
}
