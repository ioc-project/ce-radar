import applicationsJson from "../content/applications.json";
import type { Application } from "../utils/applicationStore";
import type { Investigation } from "../utils/investigationStore";
import type { TraceManagerRow } from "../utils/api";
import { debates } from "../utils/madDebates";
import { getDemoSettings } from "../hooks/useDemoSettings";
import { reportById } from "../report/madReport";
import {
  getInvestigationRun,
  investigationIdFor,
  isInvestigationRunning,
  listInvestigationRuns,
} from "./investigationRuns";

interface CmsApplication {
  id: string;
  name: string;
  description: string;
  createdAt: string;
}

const applications = applicationsJson as CmsApplication[];

/** Every application in the content, including those hidden in /settings. */
export function listAllApplications(): { id: string; name: string }[] {
  return applications.map(({ id, name }) => ({ id, name }));
}

function visibleApplications(): CmsApplication[] {
  const hidden = getDemoSettings().hiddenApps;
  return applications.filter((application) => !hidden.includes(application.id));
}

function toApplication(application: CmsApplication): Application {
  return {
    id: application.id,
    name: application.name,
    description: application.description,
    createdAt: new Date(application.createdAt).getTime(),
    investigationStatus: "idle",
    memoryReadinessByTechnique: { evoguard: 0 },
  };
}

/**
 * The investigation of a trace once the presenter has run it: its verdict,
 * account and model are the trace's Rogue Detector prediction. A trace without
 * a prediction cannot be investigated.
 */
function investigationFor(traceFileId: string): Investigation | null {
  const run = getInvestigationRun(traceFileId);
  const report = reportById(traceFileId);
  const detector = report?.scenario.detector;
  if (!run || !report || !detector) {
    return null;
  }
  const running = isInvestigationRunning(run);
  return {
    id: investigationIdFor(traceFileId),
    trace_id: report.scenario.traceId,
    traceFileId,
    applicationId: report.app,
    name: traceFileId,
    technique: "evoguard",
    description: detector.explanation,
    results: [],
    // The prediction records no run time, so there is no duration to show:
    // only when the presenter ran it.
    createdAt: run.startedAt,
    completedAt: running ? undefined : run.completedAt,
    status: running ? "started" : "completed",
    model: detector.model,
    verdict: detector.decision === "malicious" ? "malicious" : "benign",
  };
}

export const cmsRepository = {
  async listApplications(): Promise<Application[]> {
    return visibleApplications().map(toApplication);
  },

  async listInvestigations(appId?: string): Promise<Investigation[]> {
    const visible = visibleApplications().map((application) => application.id);
    return listInvestigationRuns()
      .map((run) => investigationFor(run.traceFileId))
      .filter((investigation): investigation is Investigation =>
        Boolean(investigation),
      )
      .filter((investigation) => visible.includes(investigation.applicationId))
      .filter((investigation) => !appId || investigation.applicationId === appId)
      .sort((left, right) => (right.completedAt ?? 0) - (left.completedAt ?? 0));
  },

  // Each recorded debate is a trace of the app its preload folder feeds. The
  // traces carry no collection date; until the presenter runs an investigation
  // a trace reads as not analyzed.
  async listTraceManagerRows(): Promise<TraceManagerRow[]> {
    const visible = visibleApplications();
    return debates.flatMap((debate) => {
      const app = visible.find((entry) => entry.id === debate.app);
      if (!app) {
        return [];
      }
      const investigation = investigationFor(debate.id);
      return [
        {
          traceFileId: debate.id,
          traceName: debate.id,
          appId: app.id,
          appName: app.name,
          latestLabel:
            investigation?.status === "completed" &&
            investigation.verdict !== "error"
              ? investigation.verdict
              : null,
          latestInvestigationId: investigation?.id ?? null,
          latestStatus: investigation?.status ?? null,
          latestAnalyzedAtMs: investigation?.completedAt ?? null,
          investigationsCount: investigation ? 1 : 0,
          submittedAtMs: 0,
        },
      ];
    });
  },
};
