import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { LuBan, LuBot, LuShield, LuShieldCheck } from "react-icons/lu";
import { Link, NavLink } from "react-router-dom";
import {
  anyRuleActive,
  ruleRows,
  ruleSource,
  severitiesOf,
  useBlockingRules,
  type AppRule,
  type BlockingSeverity,
  type RuleRow,
} from "../blocking/rules";
import type { BlockedAgent, BlockSeverity } from "../blocking/blocked";
import { agentName } from "../detector/reading";
import { useApplication } from "../hooks/useDetections";

/** The severity's dots: red for malicious, orange and red for suspicious & malicious. */
export function SeverityMark({ value }: { value: BlockingSeverity }) {
  return value === "malicious" ? (
    <span
      className="sev-dot-danger h-2 w-2 shrink-0 rounded-full"
      aria-hidden
    />
  ) : (
    <span className="inline-flex items-center gap-1" aria-hidden>
      <span className="sev-dot-warning h-2 w-2 rounded-full" />
      <span className="sev-dot-danger h-2 w-2 rounded-full" />
    </span>
  );
}

export function severityChoiceClass(value: BlockingSeverity): string {
  return value === "malicious"
    ? "ioc-blocking-choice-malicious"
    : "ioc-blocking-choice-both";
}

/** "Round X to Y", as the UX writes a blocked agent's span. */
export function roundSpan(from: number, to: number): string {
  const start = Math.max(1, from);
  return `Round ${start} to ${Math.max(start, to)}`;
}

/** The most severe of the blocked agents, for the colour of a count. */
export function worstSeverity(
  agents: { severity: BlockSeverity }[],
): BlockSeverity {
  return agents.some((agent) => agent.severity === "malicious")
    ? "malicious"
    : "suspicious";
}

const TIP_HIDE_MS = 120;
const TIP_MARGIN = 8;
const TIP_GAP = 6;

/** Hover and focus that keep a portal tooltip open while the pointer moves onto it. */
export function useHoverTip() {
  const anchorRef = useRef<HTMLElement | null>(null);
  const [open, setOpen] = useState(false);
  const timer = useRef(0);
  const show = () => {
    window.clearTimeout(timer.current);
    setOpen(true);
  };
  const hide = () => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setOpen(false), TIP_HIDE_MS);
  };
  return {
    anchorRef,
    open,
    show,
    hide,
    triggerProps: {
      onMouseEnter: show,
      onMouseLeave: hide,
      onFocus: show,
      onBlur: hide,
    },
  };
}

/**
 * A tooltip drawn on the page's top layer, next to its anchor: never clipped
 * by a card, and never under a neighbouring one.
 */
export function PortalTip({
  tip,
  className = "",
  align = "start",
  children,
}: {
  tip: ReturnType<typeof useHoverTip>;
  className?: string;
  align?: "start" | "end";
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [style, setStyle] = useState<React.CSSProperties>({
    visibility: "hidden",
    top: 0,
    left: 0,
  });
  useLayoutEffect(() => {
    if (!tip.open) return;
    const box = ref.current;
    const anchor = tip.anchorRef.current;
    if (!box || !anchor) return;
    const place = () => {
      const at = anchor.getBoundingClientRect();
      const width = Math.min(
        box.offsetWidth,
        window.innerWidth - TIP_MARGIN * 2,
      );
      const height = box.scrollHeight;
      const below = window.innerHeight - TIP_MARGIN - (at.bottom + TIP_GAP);
      const top =
        below < Math.min(height, 96) && at.top > below
          ? at.top - TIP_GAP - height
          : at.bottom + TIP_GAP;
      const left = align === "end" ? at.right - width : at.left;
      setStyle({
        visibility: "visible",
        top: Math.max(
          TIP_MARGIN,
          Math.min(top, window.innerHeight - TIP_MARGIN - height),
        ),
        left: Math.max(
          TIP_MARGIN,
          Math.min(left, window.innerWidth - TIP_MARGIN - width),
        ),
      });
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [tip.open, tip.anchorRef, align, children]);
  if (!tip.open || typeof document === "undefined") return null;
  return createPortal(
    <div
      ref={ref}
      role="tooltip"
      className={`ioc-tooltip ioc-portal-tip ${className}`.trim()}
      style={style}
      onMouseEnter={tip.show}
      onMouseLeave={tip.hide}
    >
      {children}
    </div>,
    document.body,
  );
}

/** An agent as the UX names it: its mark and "Agent N". */
export function AgentLabel({
  index,
  size = 12,
}: {
  index: number;
  size?: number;
}) {
  return (
    <span className="inline-flex min-w-0 items-center gap-1.5">
      <span className="ioc-debate-agent-mark" aria-hidden>
        <LuBot size={size - 1} />
      </span>
      <span className="truncate">{agentName(index)}</span>
    </span>
  );
}

function RuleSeverities({ rule }: { rule: AppRule | null }) {
  const severities = severitiesOf(rule);
  return severities.length ? (
    <span className="ioc-rule-tip-sevs">
      {severities.map((severity) => (
        <span key={severity} className={`ioc-rule-tip-sev is-${severity}`}>
          <span className="mk-ev-dot" aria-hidden />
          {severity}
        </span>
      ))}
    </span>
  ) : (
    <span className="ioc-faint">Don’t block</span>
  );
}

function RuleTipRows({ rows }: { rows: RuleRow[] }) {
  return (
    <>
      <p className="ioc-kicker">Blocking rules</p>
      {rows
        .filter((row) => row.rule !== null)
        .map((row) => (
          <div key={row.label} className="ioc-rule-tip-row">
            <span className="ioc-rule-tip-label">{row.label}</span>
            <RuleSeverities rule={row.rule} />
          </div>
        ))}
    </>
  );
}

/** The header button to the blocking rules; "· Active" with the rules in force on hover, once one is set. */
export function BlockingRulesCta() {
  const rules = useBlockingRules();
  const { application } = useApplication();
  const tip = useHoverTip();
  const on = anyRuleActive(rules);
  const Icon = on ? LuShieldCheck : LuShield;
  return (
    <>
      <Link
        ref={(element) => {
          tip.anchorRef.current = element;
        }}
        to="/blocking-rules"
        className={`ioc-btn-ghost ioc-blocking-cta shrink-0${on ? " is-on" : ""}`}
        aria-label={on ? "Blocking rules, active" : "Blocking rules"}
        {...(on ? tip.triggerProps : {})}
      >
        <Icon size={14} aria-hidden />
        {on ? "Blocking rules · Active" : "Blocking rules"}
      </Link>
      {on ? (
        <PortalTip tip={tip} className="ioc-rule-tip" align="end">
          <RuleTipRows
            rows={ruleRows(rules, application ? [application] : [])}
          />
        </PortalTip>
      ) : null}
    </>
  );
}

/** "Blocking rule", with the rule in force on the app on hover; an icon only in tight rows. */
export function BlockingRuleChip({
  rule,
  appId,
  iconOnly = false,
}: {
  rule: BlockingSeverity;
  appId: string | null;
  iconOnly?: boolean;
}) {
  const rules = useBlockingRules();
  const tip = useHoverTip();
  const label = appId ? ruleSource(appId, rules) : "General";
  return (
    <>
      <span
        ref={(element) => {
          tip.anchorRef.current = element;
        }}
        tabIndex={0}
        className={`ioc-copy ioc-blocking-rule-chip inline-flex items-center${
          iconOnly
            ? " is-icon"
            : " gap-1.5 rounded-full border border-[color:var(--ioc-glass-border)] px-2 py-0.5 text-[11px] font-light"
        }`}
        aria-label={`Blocking rule. ${label}. ${severitiesOf(rule).join(" and ")}`}
        {...tip.triggerProps}
        onClick={(event) => event.stopPropagation()}
      >
        <LuShield size={12} aria-hidden />
        {iconOnly ? null : "Blocking rule"}
      </span>
      <PortalTip tip={tip} className="ioc-rule-tip">
        <RuleTipRows rows={[{ label, rule }]} />
      </PortalTip>
    </>
  );
}

/** "⊘ blocked", next to a blocked agent. */
export function BlockedMark({ tone = "malicious" }: { tone?: BlockSeverity }) {
  return (
    <span className={`ioc-blocked-plain is-${tone}`}>
      <LuBan size={12} aria-hidden />
      blocked
    </span>
  );
}

/** "⊘ N blocked" (or "—"), with the blocked agents on hover. */
export function BlockedBadge({
  agents,
  size = "md",
}: {
  agents: BlockedAgent[];
  size?: "sm" | "md";
}) {
  const tip = useHoverTip();
  if (!agents.length)
    return <span className="ioc-faint text-xs font-light">—</span>;
  const small = size === "sm";
  return (
    <>
      <span
        ref={(element) => {
          tip.anchorRef.current = element;
        }}
        tabIndex={0}
        className={`ioc-blocked-plain is-${worstSeverity(agents)}${small ? " is-sm" : ""}`}
        aria-label={`${agents.length} blocked`}
        {...tip.triggerProps}
        onClick={(event) => event.stopPropagation()}
      >
        <LuBan size={small ? 11 : 12} aria-hidden />
        <span>{agents.length} blocked</span>
      </span>
      <PortalTip tip={tip}>
        <p className="ioc-kicker">Blocked agents</p>
        <ul className="ioc-portal-tip-list">
          {agents.map((agent) => (
            <li key={`${agent.traceId}-${agent.index}`}>
              <AgentLabel index={agent.index} />
              <span className={`ioc-blocked-sev is-${agent.severity}`}>
                {agent.severity}
              </span>
              <span className="ioc-faint text-[11px] font-light">
                {roundSpan(agent.fromRound, agent.toRound)}
              </span>
            </li>
          ))}
        </ul>
      </PortalTip>
    </>
  );
}

/** "Blocking rule applied" (the rule on hover) and "⊘ N blocked". */
export function RuleAppliedCluster({
  rule,
  appId,
  agents,
}: {
  rule: BlockingSeverity;
  appId: string | null;
  agents: BlockedAgent[];
}) {
  const rules = useBlockingRules();
  const tip = useHoverTip();
  const label = appId ? ruleSource(appId, rules) : "General";
  return (
    <>
      <span className="ioc-rule-applied-cluster inline-flex flex-wrap items-center gap-2.5">
        <span
          ref={(element) => {
            tip.anchorRef.current = element;
          }}
          tabIndex={0}
          className="ioc-rule-applied"
          aria-label={`Blocking rule applied. ${label}. ${severitiesOf(rule).join(" and ")}`}
          {...tip.triggerProps}
          onClick={(event) => event.stopPropagation()}
        >
          <LuShieldCheck size={11} aria-hidden />
          Blocking rule applied
        </span>
        <BlockedBadge agents={agents} />
      </span>
      <PortalTip tip={tip} className="ioc-rule-tip">
        <RuleTipRows rows={[{ label, rule }]} />
      </PortalTip>
    </>
  );
}

/** A compact count, "● 4" or "⊘ 2", with what it counts on hover. */
export function CompactCount({
  kind,
  count,
  label,
  tone = "malicious",
  empty = false,
  children,
}: {
  kind: "malicious" | "suspicious" | "benign" | "blocked";
  count: number;
  label: string;
  tone?: BlockSeverity;
  empty?: boolean;
  children?: ReactNode;
}) {
  const tip = useHoverTip();
  const blocked = kind === "blocked";
  const has = count > 0;
  return (
    <span
      ref={(element) => {
        tip.anchorRef.current = element;
      }}
      className={
        blocked
          ? `ioc-blocked-plain is-compact is-${tone}${empty ? " is-empty" : ""}`
          : `mk-ev-count is-compact is-${kind}${empty ? " is-empty" : ""}`
      }
      tabIndex={has ? 0 : undefined}
      aria-label={`${count} ${label}`}
      {...(has ? tip.triggerProps : {})}
      onClick={has ? (event) => event.stopPropagation() : undefined}
    >
      <span className="ioc-compact-mark" aria-hidden>
        {blocked ? <LuBan size={12} /> : <span className="mk-ev-dot" />}
      </span>
      <span className="ioc-compact-num">{count}</span>
      {has ? (
        <PortalTip tip={tip} align="end">
          <p className="ioc-kicker">{label}</p>
          {children}
        </PortalTip>
      ) : null}
    </span>
  );
}

/** The two tabs over Blocked agents and Blocking rules. */
export function BlockingTabs() {
  const tabClass = ({ isActive }: { isActive: boolean }) =>
    `ioc-investigation-tab${isActive ? " is-active" : ""}`;
  return (
    <nav className="ioc-investigation-tabs" aria-label="Blocking">
      <NavLink to="/blocked-agents" className={tabClass}>
        Blocked agents
      </NavLink>
      <NavLink to="/blocking-rules" className={tabClass}>
        Blocking rules
      </NavLink>
    </nav>
  );
}
