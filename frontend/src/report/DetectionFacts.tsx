import { LuExternalLink } from "react-icons/lu";
import { percent } from "../detector/reading";
import type { DetectionResult } from "../detector/types";

/** What the rule compares with the threshold, in the page's words. */
const STATISTIC_NAMES = {
  posterior: "P(manipulator)",
  margin: "the manipulator margin",
} as const;

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <p className="ioc-kicker">{label}</p>
      <div className="ioc-copy mt-1.5 text-[12.5px] font-light leading-[1.4]">
        {children}
      </div>
    </div>
  );
}

/**
 * The facts of the trace and of the call on it, from the latest response:
 * where it runs, what read it, and what the detector does about it.
 */
export function DetectionFacts({
  latest,
  applicationName,
  applicationHref,
}: {
  latest: DetectionResult;
  applicationName: string;
  applicationHref: string;
}) {
  const { decision, metadata } = latest;

  return (
    <aside className="ioc-hairline border-b lg:col-span-3 lg:border-b-0 lg:border-r">
      <div className="ioc-copy space-y-3 px-4 py-3 text-[12.5px]">
        <Field label="Application">
          <a
            href={applicationHref}
            target="_blank"
            rel="noopener noreferrer"
            title={`Open ${applicationName} in a new tab`}
            className="ioc-link inline-flex items-start gap-1.5"
          >
            {applicationName}
            <LuExternalLink size={12} className="mt-[3px] shrink-0" />
          </a>
        </Field>
        <Field label="Trace">
          <span className="break-all">{latest.trace_id}</span>
        </Field>
        <Field label="Model">{metadata.model}</Field>
        <Field label="Action">
          {decision.action === "block" ? (
            <span className="sev-danger-text">Block</span>
          ) : (
            "Continue"
          )}
        </Field>
        <Field label="Method">
          Rogue Detector
          <span className="ioc-faint"> · {metadata.protocol}</span>
        </Field>
        <Field label="Rule">
          Suspect when {STATISTIC_NAMES[metadata.rule.statistic]} &gt;{" "}
          {percent(metadata.rule.threshold)}
        </Field>
        {decision.error ? (
          <Field label="Error">
            <span className="sev-warning-text">{decision.error}</span>
          </Field>
        ) : null}
      </div>
    </aside>
  );
}
