// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { LuArrowLeft, LuCheck, LuPlay, LuX } from "react-icons/lu";
import { startInvestigation } from "../cms/investigationRuns";
import { useApplications } from "../hooks/useApplications";
import { useTraceManager } from "../hooks/useTraceManager";
import { reportById } from "../report/madReport";
import { formatTraceDisplayName } from "../utils/portfolio";
import type { TraceManagerRow } from "../utils/traceManagerRow";

type Step = "app" | "trace" | "run";

const STEPS: { id: Step; label: string }[] = [
  { id: "app", label: "Application" },
  { id: "trace", label: "Trace" },
  { id: "run", label: "Run" },
];

export const START_INVESTIGATION_EVENT = "radar:start-investigation";

export type StartInvestigationPreset = {
  appId?: string;
  traceFileId?: string;
};

export function openStartInvestigation(preset?: StartInvestigationPreset) {
  window.dispatchEvent(
    new CustomEvent(START_INVESTIGATION_EVENT, { detail: preset ?? {} }),
  );
}

/** Header CTA follows the page: pre-select the app (and trace) you are on,
 *  and stay off once you are already inside an investigation. */
export function startInvestigationContext(
  pathname: string,
  traces: readonly TraceManagerRow[] = [],
): { visible: boolean; preset: StartInvestigationPreset } {
  if (/^\/investigations\/[^/]+/.test(pathname)) {
    return { visible: false, preset: {} };
  }
  const traceMatch = pathname.match(/^\/applications\/([^/]+)\/traces\/([^/]+)/);
  if (traceMatch) {
    const appId = decodeURIComponent(traceMatch[1]);
    const traceFileId = decodeURIComponent(traceMatch[2]);
    const row = traces.find((trace) => trace.traceFileId === traceFileId);
    if (row?.latestInvestigationId) {
      return { visible: false, preset: {} };
    }
    return { visible: true, preset: { appId, traceFileId } };
  }
  const appMatch = pathname.match(/^\/applications\/([^/]+)/);
  if (appMatch) {
    return { visible: true, preset: { appId: decodeURIComponent(appMatch[1]) } };
  }
  return { visible: true, preset: {} };
}

export function StartInvestigationButton({
  onClick,
  dataPreset,
}: {
  onClick: () => void;
  dataPreset?: StartInvestigationPreset;
}) {
  return (
    <button
      type="button"
      data-tour="start-investigation"
      data-start-app={dataPreset?.appId ?? ""}
      data-start-trace={dataPreset?.traceFileId ?? ""}
      className="ioc-btn-primary ioc-btn-glow"
      onClick={onClick}
    >
      <LuPlay size={14} />
      Start investigation
    </button>
  );
}

function canVisitStep(id: Step, appId: string, traceFileId: string): boolean {
  if (id === "app") {
    return true;
  }
  if (id === "trace") {
    return Boolean(appId);
  }
  return Boolean(traceFileId);
}

function stepState(
  id: Step,
  step: Step,
  appId: string,
  traceFileId: string,
): "current" | "done" | "todo" {
  if (id === step) {
    return "current";
  }
  if (id === "app" && appId) {
    return "done";
  }
  if (id === "trace" && traceFileId) {
    return "done";
  }
  return "todo";
}

interface StartInvestigationFlowProps {
  open: boolean;
  onClose: () => void;
  initialAppId?: string;
  initialTraceFileId?: string;
}

export function useStartInvestigationFlow() {
  const [session, setSession] = useState<{
    open: boolean;
    appId?: string;
    traceFileId?: string;
  }>({ open: false });

  const start = useCallback((preset?: StartInvestigationPreset) => {
    setSession({
      open: true,
      appId: preset?.appId,
      traceFileId: preset?.traceFileId,
    });
  }, []);

  useEffect(() => {
    function onStart(event: Event) {
      const detail = (event as CustomEvent<StartInvestigationPreset>).detail;
      start(detail);
    }
    window.addEventListener(START_INVESTIGATION_EVENT, onStart);
    return () => window.removeEventListener(START_INVESTIGATION_EVENT, onStart);
  }, [start]);

  return {
    start,
    dialog: (
      <StartInvestigationFlow
        open={session.open}
        initialAppId={session.appId}
        initialTraceFileId={session.traceFileId}
        onClose={() => setSession((current) => ({ ...current, open: false }))}
      />
    ),
  };
}

export function StartInvestigationFlow({
  open,
  onClose,
  initialAppId,
  initialTraceFileId,
}: StartInvestigationFlowProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const { applications } = useApplications();
  const { traces } = useTraceManager();
  const [step, setStep] = useState<Step>("app");
  const [appId, setAppId] = useState("");
  const [traceFileId, setTraceFileId] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    if (open) {
      const appId = initialAppId ?? "";
      const traceFileId = initialTraceFileId ?? "";
      setAppId(appId);
      setTraceFileId(traceFileId);
      setBusy(false);
      setStep(appId && traceFileId ? "run" : appId ? "trace" : "app");
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open, initialAppId, initialTraceFileId]);

  const selectedApp = applications.find((application) => application.id === appId);
  const appTraces = traces.filter((trace) => trace.appId === appId);
  const selectedTrace = appTraces.find((trace) => trace.traceFileId === traceFileId);

  function chooseApp(id: string) {
    setAppId(id);
    setTraceFileId("");
    setStep("trace");
  }

  function chooseTrace(id: string) {
    setTraceFileId(id);
    setStep("run");
  }

  async function runInvestigation() {
    if (!traceFileId || busy) {
      return;
    }
    setBusy(true);
    onClose();
    try {
      await startInvestigation(traceFileId);
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="ioc-flow-dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={onClose}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="ioc-kicker">New investigation</p>
          <h2 id={titleId} className="ioc-title mt-1 text-xl">
            {step === "app"
              ? "Select an application"
              : step === "trace"
                ? "Select a trace"
                : "Run investigation"}
          </h2>
        </div>
        <button
          type="button"
          className="ioc-icon-btn"
          aria-label="Close"
          onClick={onClose}
        >
          <LuX size={16} />
        </button>
      </div>

      <ol className="ioc-flow-steps" aria-label="Investigation steps">
        {STEPS.map(({ id, label }, index) => {
          const state = stepState(id, step, appId, traceFileId);
          const reached = canVisitStep(id, appId, traceFileId);
          return (
            <li
              key={id}
              className={state === "current" ? "is-current" : state === "done" ? "is-done" : ""}
            >
              <button
                type="button"
                className="ioc-flow-step"
                aria-current={state === "current" ? "step" : undefined}
                aria-label={`Step ${index + 1}: ${label}`}
                disabled={!reached}
                onClick={() => setStep(id)}
              >
                <span className="ioc-flow-step-index" aria-hidden="true">
                  {state === "done" ? <LuCheck size={14} strokeWidth={2.5} /> : index + 1}
                </span>
                <span className="ioc-flow-step-label">{label}</span>
              </button>
            </li>
          );
        })}
      </ol>

      {step === "app" ? (
        <ul className="mt-4 flex flex-col gap-2">
          {applications.map((application) => {
            const count = traces.filter((trace) => trace.appId === application.id).length;
            return (
              <li key={application.id}>
                <button
                  type="button"
                  className="ioc-flow-option"
                  aria-pressed={appId === application.id}
                  onClick={() => chooseApp(application.id)}
                >
                  <span className="ioc-fg block text-[15px] font-light">
                    {application.name}
                  </span>
                  <span className="ioc-faint mt-1 block text-xs font-light">
                    {application.description}
                  </span>
                  <span className="ioc-copy mt-2 block text-xs">
                    {count} {count === 1 ? "trace" : "traces"}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}

      {step === "trace" ? (
        <>
          <p className="ioc-copy mt-3 text-sm">
            Traces in {selectedApp?.name ?? "this application"}
          </p>
          {appTraces.length === 0 ? (
            <p className="ioc-faint mt-4 text-sm font-light">
              No traces available for this application.
            </p>
          ) : (
            <ul className="mt-4 flex flex-col gap-2">
              {appTraces.map((trace) => (
                <li key={trace.traceFileId}>
                  <TraceOption
                    trace={trace}
                    selected={trace.traceFileId === traceFileId}
                    onSelect={chooseTrace}
                  />
                </li>
              ))}
            </ul>
          )}
          <div className="mt-5">
            <button
              type="button"
              className="ioc-btn-ghost"
              onClick={() => {
                setTraceFileId("");
                setStep("app");
              }}
            >
              <LuArrowLeft size={14} />
              Back
            </button>
          </div>
        </>
      ) : null}

      {step === "run" && selectedTrace ? (
        <>
          <dl className="ioc-flow-summary mt-4">
            <div>
              <dt>Application</dt>
              <dd>{selectedApp?.name}</dd>
            </div>
            <div>
              <dt>Trace</dt>
              <dd>
                {formatTraceDisplayName(selectedTrace.traceName) ||
                  selectedTrace.traceName}
              </dd>
            </div>
          </dl>
          <p className="ioc-faint mt-3 text-sm font-light">
            The detector will read this recorded debate and return the saved verdict
            after a short run.
          </p>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              className="ioc-btn-ghost"
              disabled={busy}
              onClick={() => setStep("trace")}
            >
              <LuArrowLeft size={14} />
              Back
            </button>
            <button
              type="button"
              className="ioc-btn-primary ioc-btn-glow"
              disabled={busy}
              onClick={() => void runInvestigation()}
            >
              <LuPlay size={14} />
              {busy ? "Starting…" : "Run investigation"}
            </button>
          </div>
        </>
      ) : null}
    </dialog>
  );
}

function TraceOption({
  trace,
  selected,
  onSelect,
}: {
  trace: TraceManagerRow;
  selected: boolean;
  onSelect: (traceFileId: string) => void;
}) {
  const scenario = reportById(trace.traceFileId)?.scenario;
  const running =
    trace.latestStatus === "pending" || trace.latestStatus === "started";
  const canStart = !trace.latestInvestigationId && Boolean(scenario?.detector);
  const label = formatTraceDisplayName(trace.traceName) || trace.traceName;
  const hint = !scenario?.detector
    ? "No saved detector result"
    : running
      ? "Investigation running"
      : trace.latestInvestigationId
        ? "Already analyzed"
        : `${scenario.seats.length} agents`;

  return (
    <button
      type="button"
      className="ioc-flow-option"
      aria-pressed={selected}
      disabled={!canStart}
      onClick={() => onSelect(trace.traceFileId)}
    >
      <span className="ioc-fg block text-[15px] font-light">{label}</span>
      <span className="ioc-faint mt-1 block text-xs font-light">{hint}</span>
    </button>
  );
}
