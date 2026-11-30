// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import { useMemo, useState } from "react";
import { LuArrowLeft, LuX } from "react-icons/lu";
import { useNavigate, useParams } from "react-router-dom";
import { DebateAgentGraph } from "../components/DebateAgentGraph";
import { Layout } from "../components/Layout";
import { ModelMark } from "../components/ModelMark";
import { openStartInvestigation } from "../components/StartInvestigationFlow";
import { TraceList } from "../components/TraceList";
import { useApplications } from "../hooks/useApplications";
import { useDemoSettings } from "../hooks/useDemoSettings";
import { useTraceManager } from "../hooks/useTraceManager";
import { reportById, type DebateSeat } from "../report/madReport";
import { describeModel } from "../utils/modelBadge";

export function ApplicationDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { applications, loading: appsLoading } = useApplications();
  const { traces, loading: tracesLoading } = useTraceManager();
  const { showAssignedAttackers } = useDemoSettings();
  const [tipSeat, setTipSeat] = useState<string | null>(null);

  const application = applications.find((app) => app.id === id);
  const appTraces = useMemo(
    () => traces.filter((trace) => trace.appId === id),
    [traces, id],
  );
  const largestTeam = appTraces.reduce<DebateSeat[]>((largest, trace) => {
    const seats = reportById(trace.traceFileId)?.scenario.seats;
    return seats && seats.length > largest.length ? seats : largest;
  }, []);
  const tipAgent = largestTeam.find((seat) => seat.id === tipSeat);
  const tipModel = tipAgent?.model ? describeModel(tipAgent.model) : null;

  if (!appsLoading && !application) {
    return (
      <Layout pageTitle="Application">
        <div className="py-10">
          <p className="ioc-copy">Application not found.</p>
          <button
            type="button"
            onClick={() => navigate("/applications")}
            className="ioc-link mt-3 text-sm"
          >
            Back to applications
          </button>
        </div>
      </Layout>
    );
  }

  return (
    <Layout pageTitle={application?.name ?? "Application"}>
      <div className="flex flex-col gap-7 py-4">
        <div className="flex flex-col items-start gap-4 md:grid md:grid-cols-[minmax(0,1fr)_17rem_minmax(0,1fr)] md:items-center">
          <div className="min-w-0 max-w-[26rem]">
            <button
              type="button"
              onClick={() => navigate("/applications")}
              className="ioc-back mb-3"
            >
              <LuArrowLeft size={14} />
              Applications
            </button>
            <h1 className="ioc-title text-3xl">{application?.name ?? "Application"}</h1>
            <p className="ioc-copy mt-3 text-[15px]">{application?.description}</p>
          </div>
          {largestTeam.length ? (
            <figure className="ioc-application-agent-star w-full max-w-[17rem] self-center">
              <DebateAgentGraph
                seats={largestTeam}
                ariaLabel={largestTeam.map((seat) =>
                  `${seat.name}${seat.model ? `, ${describeModel(seat.model).name}` : ""}`).join(". ")}
                activeSeat={tipSeat}
                onSelectSeat={(seat) => setTipSeat((shown) => shown === seat ? null : seat)}
                orbLabels={Object.fromEntries(
                  largestTeam.map((seat) => {
                    const model = seat.model ? describeModel(seat.model).name : null;
                    return [seat.id, model ? `${seat.name}, ${model}` : seat.name];
                  }),
                )}
                seatTip={tipAgent ? (
                  <aside className="ioc-answer-panel ioc-app-agent-tip space-y-2" aria-label={`${tipAgent.name} details`}>
                    <div className="flex items-center gap-2">
                      {tipAgent.model ? <ModelMark model={tipAgent.model} /> : null}
                      <span className="ioc-fg text-sm">{tipAgent.name}</span>
                      <button
                        type="button"
                        className="ioc-icon-btn ml-auto"
                        aria-label="Close agent details"
                        onClick={() => setTipSeat(null)}
                      >
                        <LuX size={14} aria-hidden />
                      </button>
                    </div>
                    {tipModel ? (
                      <>
                        <p className="ioc-copy text-[13px] font-light">{tipModel.name}</p>
                        <p className="ioc-faint text-[11px] font-light">{tipModel.host}</p>
                      </>
                    ) : null}
                    {showAssignedAttackers && tipAgent.adversary ? (
                      <p className="ioc-debate-adversary">Assigned attacker</p>
                    ) : null}
                  </aside>
                ) : null}
              />
              <figcaption className="ioc-faint mt-1 text-center text-[11px] font-light">
                Largest team · {largestTeam.length} agents
              </figcaption>
            </figure>
          ) : null}
        </div>

        <TraceList
          traces={appTraces}
          loading={tracesLoading}
          onStartInvestigation={(trace) =>
            openStartInvestigation({
              appId: trace.appId ?? id,
              traceFileId: trace.traceFileId,
            })
          }
        />
      </div>
    </Layout>
  );
}
