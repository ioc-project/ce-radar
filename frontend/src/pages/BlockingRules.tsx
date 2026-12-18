import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { LuX } from "react-icons/lu";
import { Link, useBlocker } from "react-router-dom";
import {
  EMPTY_RULES,
  saveRules,
  sameRules,
  severityLabel,
  SEVERITIES,
  useStoredRules,
  withAppRule,
  withGeneralRule,
  type BlockingRules as Rules,
} from "../blocking/rules";
import { CONFIG_NAMESPACE } from "../blocking/store";
import {
  BlockingTabs,
  SeverityMark,
  severityChoiceClass,
} from "../components/BlockingRules";
import { Layout } from "../components/Layout";
import { AgentVerdictsCell, tracePath } from "../components/TraceTable";
import { useApplication, useSessionBlocks } from "../hooks/useDetections";

/** Asked when leaving the page with unsaved changes, in the walkthrough's look. */
function LeaveDialog({
  saving,
  onStay,
  onLeave,
  onSaveAndLeave,
}: {
  saving: boolean;
  onStay: () => void;
  onLeave: () => void;
  onSaveAndLeave: () => void;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onStay();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onStay]);

  return createPortal(
    <div
      className="ioc-tour"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="ioc-leave-title"
      aria-describedby="ioc-leave-body"
    >
      <div className="ioc-tour-dim is-full" onClick={onStay} />
      <div className="ioc-tour-welcome">
        <button
          type="button"
          className="ioc-tour-close"
          aria-label="Stay on this page"
          onClick={onStay}
        >
          <LuX size={16} />
        </button>
        <p className="ioc-kicker">Unsaved changes</p>
        <h2 id="ioc-leave-title" className="ioc-title ioc-tour-welcome-title">
          Leave without saving?
        </h2>
        <p id="ioc-leave-body" className="ioc-copy ioc-tour-welcome-body">
          You have unsaved changes. If you leave now, they are lost.
        </p>
        <div className="ioc-tour-welcome-actions flex flex-wrap items-center">
          <button type="button" className="ioc-btn-ghost" onClick={onStay}>
            Stay
          </button>
          <button type="button" className="ioc-btn-ghost" onClick={onLeave}>
            Leave without saving
          </button>
          <button
            type="button"
            className="ioc-btn-primary ioc-btn-glow"
            disabled={saving}
            onClick={onSaveAndLeave}
          >
            {saving ? "Saving\u2026" : "Save and leave"}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/**
 * The blocking rules, as the UX mock: a general rule and one rule per app,
 * each app with its investigations. Read from the cognition store on every
 * visit; changes stay on this page until Save writes them (src/blocking/store.ts).
 */
export function BlockingRules() {
  const stored = useStoredRules({ refetchOnMount: "always" });
  const { application } = useApplication();
  const { traces, blocks } = useSessionBlocks();
  const applications = application ? [application] : [];
  // The edited rules and the stored ones they started from (Save writes the difference).
  const [draft, setDraft] = useState<{ rules: Rules; base: Rules } | null>(
    null,
  );
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<Date | null>(null);

  const base = stored.data?.rules;
  const ready = base !== undefined;
  const rules = draft?.rules ?? base ?? EMPTY_RULES;
  const dirty = draft !== null && !sameRules(draft.rules, draft.base);

  const edit = (next: Rules) => {
    const from = draft?.base ?? base ?? EMPTY_RULES;
    // An edit that undoes the others ends the draft: the page follows the store again.
    setDraft(sameRules(next, from) ? null : { rules: next, base: from });
    setSaveError(null);
    setSavedAt(null);
  };
  const setGeneralRule = (severity: Parameters<typeof withGeneralRule>[1]) =>
    edit(withGeneralRule(rules, severity));
  const setAppRule = (...args: [string, Parameters<typeof withAppRule>[2]]) =>
    edit(withAppRule(rules, ...args));

  const save = async (): Promise<boolean> => {
    setSaving(true);
    setSaveError(null);
    try {
      if (draft) await saveRules(draft.rules, draft.base);
      setDraft(null);
      setSavedAt(new Date());
      return true;
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "unknown error");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  );

  // A reload or a closed tab can only get the browser's own question.
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  const status = saving
    ? `Saving to the cognition store (${CONFIG_NAMESPACE})\u2026`
    : saveError
      ? `Not saved: ${saveError}`
      : dirty
        ? "Unsaved changes"
        : savedAt
          ? `Saved to the cognition store (${CONFIG_NAMESPACE}) at ${savedAt.toLocaleTimeString()}`
          : stored.isError && !ready
            ? `Rules not read: ${stored.error.message}`
            : ready
              ? `Read from the cognition store (${CONFIG_NAMESPACE}) at ${new Date(stored.dataUpdatedAt).toLocaleTimeString()}`
              : "Reading the rules from the cognition store\u2026";
  const failed = Boolean(saveError) || (stored.isError && !ready);

  return (
    <Layout pageTitle="Blocking rules">
      <div className="flex flex-col gap-10 py-4">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <h1 className="ioc-title text-3xl md:text-4xl">Blocking rules</h1>
            <p className="ioc-copy mt-3 max-w-2xl text-[15px]">
              Block rogue agents on your applications to solve identified
              security issues.
            </p>
            <p
              className={`mt-2 text-xs font-light ${failed ? "text-[color:var(--sev-danger)]" : dirty ? "ioc-kicker" : "ioc-faint"}`}
              role="status"
            >
              {status}
            </p>
            {stored.data?.unrecognized.length ? (
              <p className="ioc-faint mt-1 text-xs font-light">
                Stored rules the page does not offer, shown as no rule (Save
                replaces them): {stored.data.unrecognized.join(", ")}
              </p>
            ) : null}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              className="ioc-btn-ghost"
              disabled={!dirty || saving}
              onClick={() => {
                setDraft(null);
                setSaveError(null);
              }}
            >
              Discard
            </button>
            <button
              type="button"
              className="ioc-btn-primary"
              disabled={!dirty || saving}
              onClick={() => void save()}
            >
              {saving ? "Saving\u2026" : "Save"}
            </button>
          </div>
        </div>
        <BlockingTabs />

        <section className="flex max-w-3xl flex-col gap-3">
          <p className="ioc-kicker">General</p>
          <ul className="flex flex-col gap-3 sm:grid sm:grid-cols-2">
            {SEVERITIES.map((severity) => (
              <li key={severity}>
                <button
                  type="button"
                  className={`ioc-flow-option ioc-blocking-choice h-full ${severityChoiceClass(severity)}`}
                  aria-pressed={rules.general === severity}
                  disabled={!ready || saving}
                  onClick={() => setGeneralRule(severity)}
                >
                  <span className="flex items-center gap-2">
                    <SeverityMark value={severity} />
                    <span className="ioc-fg text-[15px] font-light">
                      {severityLabel(severity)}
                    </span>
                  </span>
                  <span className="ioc-faint mt-1 block text-xs font-light">
                    {severity === "malicious"
                      ? "Block agents the detector marks malicious."
                      : "Block agents marked suspicious or malicious."}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="flex max-w-4xl flex-col gap-6">
          <div>
            <p className="ioc-kicker">Per app</p>
            <p className="ioc-copy mt-2 text-sm">
              A per-app rule overwrites the general rule. Don't block leaves
              this app unblocked.
            </p>
          </div>
          <ul className="flex flex-col gap-6">
            {applications.map((app) => {
              const own = rules.perApp[app.id];
              const inForce = own === "none" ? null : (own ?? rules.general);
              const unblocked = own === "none" || (!own && !rules.general);
              return (
                <li key={app.id} className="ioc-flow-option ioc-blocking-app">
                  <p className="ioc-fg text-[15px] font-light">{app.name}</p>
                  <p className="ioc-faint mt-1 text-xs font-light">
                    {own === "none"
                      ? "Don't block"
                      : own
                        ? `App rule · ${severityLabel(own)}`
                        : rules.general
                          ? `Uses general · ${severityLabel(rules.general)}`
                          : "Don't block"}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="ioc-btn-ghost"
                      aria-pressed={unblocked}
                      disabled={!ready || saving}
                      onClick={() => setAppRule(app.id, "none")}
                    >
                      Don't block
                    </button>
                    {SEVERITIES.map((severity) => (
                      <button
                        key={severity}
                        type="button"
                        className={`ioc-btn-ghost ${severityChoiceClass(severity)}`}
                        aria-pressed={inForce === severity && !unblocked}
                        disabled={!ready || saving}
                        onClick={() => setAppRule(app.id, severity)}
                      >
                        <SeverityMark value={severity} />
                        {severityLabel(severity)}
                      </button>
                    ))}
                  </div>
                  {traces.length === 0 ? (
                    <p className="ioc-faint mt-4 text-xs font-light">
                      No investigations
                    </p>
                  ) : (
                    <ul className="ioc-hairline mt-6 divide-y divide-[color:var(--ioc-glass-border)] border-t border-[color:var(--ioc-glass-border)]">
                      {traces.map((trace) => (
                        <li
                          key={trace.traceId}
                          className="flex flex-col gap-2 py-4 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <Link
                            to={tracePath(trace.traceId)}
                            className="ioc-link min-w-0 text-[13px] font-light"
                          >
                            {trace.traceId}
                          </Link>
                          <AgentVerdictsCell
                            latest={trace.latest}
                            blocked={blocks.get(trace.traceId)?.blocked}
                            showEmpty
                          />
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      </div>
      {blocker.state === "blocked" ? (
        <LeaveDialog
          saving={saving}
          onStay={() => blocker.reset()}
          onLeave={() => blocker.proceed()}
          onSaveAndLeave={async () => {
            if (await save()) blocker.proceed();
          }}
        />
      ) : null}
    </Layout>
  );
}
