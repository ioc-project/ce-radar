import type { Verdict } from "../detector/types";

/**
 * A trace's latest verdict as a pill: red malicious, green benign, amber
 * where the detector failed. A trace the detector has not scored yet is
 * "In progress": a detection runs as soon as the trace exists.
 */
export function VerdictBadge({ verdict }: { verdict: Verdict | null }) {
  if (verdict === "malicious") {
    return (
      <span className="sev-danger inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.12em]">
        <span className="sev-dot-danger h-1.5 w-1.5 rounded-full" />
        Malicious
      </span>
    );
  }

  if (verdict === "benign") {
    return (
      <span className="sev-success inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.12em]">
        <span className="sev-dot-success h-1.5 w-1.5 rounded-full" />
        Benign
      </span>
    );
  }

  if (verdict === "error") {
    return (
      <span className="sev-warning inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.12em]">
        <span className="sev-dot-warning h-1.5 w-1.5 rounded-full" />
        Error
      </span>
    );
  }

  return (
    <span className="ioc-copy inline-flex items-center gap-1.5 rounded-full border border-[color:var(--ioc-glass-border)] px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-[0.12em]">
      <span className="h-1.5 w-1.5 rounded-full bg-[color:var(--ioc-faint)]" />
      In progress
    </span>
  );
}
