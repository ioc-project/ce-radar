import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { createPortal } from "react-dom";
import { LuArrowLeft, LuArrowRight, LuX } from "react-icons/lu";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ensureCompletedInvestigation,
  investigationIdFor,
} from "../cms/investigationRuns";
import { BRAND_TITLE } from "./Layout";

export const INTERACTIVE_TOUR_EVENT = "radar:interactive-tour";
const WELCOME_KEY = "radar:welcome-seen:v1";

function hasSeenWelcome(): boolean {
  try {
    return window.localStorage.getItem(WELCOME_KEY) === "1";
  } catch {
    return false;
  }
}

function markWelcomeSeen(): void {
  try {
    window.localStorage.setItem(WELCOME_KEY, "1");
  } catch {
    // Private mode can block localStorage; the invite still closes.
  }
}

type StepId =
  | "welcome"
  | "app"
  | "trace"
  | "start"
  | "investigation"
  | "verdict"
  | "history"
  | "traceTab";

interface Step {
  id: StepId;
  title: string;
  body: string;
  selector?: string;
  radius?: number;
}

const STEPS: Step[] = [
  {
    id: "welcome",
    title: "Welcome to RADAR",
    body: "Take a short walkthrough of applications, traces, and how an investigation is read — or skip and look around on your own.",
  },
  {
    id: "app",
    title: "Choose an application",
    body: "Each card is an agentic app. Open one to see the traces it has recorded.",
    selector: '[data-tour="app-card"]',
    radius: 14,
  },
  {
    id: "trace",
    title: "Open a trace",
    body: "Each row is one recorded debate. Click a trace to read the messages, or keep going to investigate it.",
    selector: '[data-tour="trace-row"]',
    radius: 8,
  },
  {
    id: "start",
    title: "Start investigation",
    body: "This control stays in the header. It asks for an application and a trace, then the detector reads the debate and returns a verdict.",
    selector: '[data-tour="start-investigation"]',
    radius: 999,
  },
  {
    id: "investigation",
    title: "The investigation",
    body: "When the run finishes you land here. The badge is the detector’s verdict for this debate.",
    selector: '[data-tour="investigation-heading"]',
    radius: 12,
  },
  {
    id: "verdict",
    title: "Verdict",
    body: "The first tab is the summary: classification, why this verdict, evidence per agent, and the agent graph.",
    selector: '[data-tour="tab-overview"]',
    radius: 8,
  },
  {
    id: "history",
    title: "Analyze History",
    body: "Scores after each round. Overview shows every agent; a round dot keeps only that round’s evidence.",
    selector: '[data-tour="tab-history"]',
    radius: 8,
  },
  {
    id: "traceTab",
    title: "Trace",
    body: "The last tab is the recorded debate itself — the user task, the votes, and every message, round by round.",
    selector: '[data-tour="tab-trace"]',
    radius: 8,
  },
];

interface Hole {
  top: number;
  left: number;
  width: number;
  height: number;
  radius: number;
}

function WelcomeRadarArt() {
  const nodes = [
    [120, 28],
    [192, 68],
    [192, 172],
    [120, 212],
    [48, 172],
    [48, 68],
  ];
  return (
    <svg
      viewBox="0 0 240 240"
      className="ioc-tour-welcome-art"
      aria-hidden="true"
      fill="none"
    >
      <defs>
        <linearGradient id="tour-radar-beam" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#04a4ca" stopOpacity="0.2" />
          <stop offset="50%" stopColor="#7ddcf0" stopOpacity="0.95" />
          <stop offset="100%" stopColor="#04a4ca" stopOpacity="0.2" />
        </linearGradient>
        <filter id="tour-radar-soft" x="-80%" y="-80%" width="260%" height="260%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
      </defs>
      <circle
        className="ioc-landing-constellation-glow"
        cx="120"
        cy="120"
        r="36"
        fill="rgba(125,220,240,0.22)"
        filter="url(#tour-radar-soft)"
      />
      <circle cx="120" cy="120" r="92" stroke="rgba(154,216,234,0.22)" strokeWidth="1.4" />
      <circle
        cx="120"
        cy="120"
        r="58"
        fill="rgba(4,164,202,0.06)"
        stroke="rgba(125,220,240,0.32)"
        strokeWidth="1.4"
      />
      {nodes.map(([x, y]) => (
        <line
          key={`l-${x}-${y}`}
          x1="120"
          y1="120"
          x2={x}
          y2={y}
          stroke="url(#tour-radar-beam)"
          strokeWidth="1.5"
        />
      ))}
      {nodes.map(([x, y], i) => (
        <g key={`n-${x}-${y}`}>
          <circle
            className="ioc-landing-constellation-glow"
            cx={x}
            cy={y}
            r="14"
            fill="rgba(4,164,202,0.18)"
            filter="url(#tour-radar-soft)"
            style={{ animationDelay: `${i * 0.45}s` }}
          />
          <circle cx={x} cy={y} r="7" fill="#e8fbff" />
        </g>
      ))}
      <circle cx="120" cy="120" r="10" fill="#7ddcf0" />
    </svg>
  );
}

function readAttr(selector: string, name: string): string {
  return document.querySelector(selector)?.getAttribute(name) ?? "";
}

function waitFor(selector: string, timeout = 5000): Promise<HTMLElement | null> {
  const existing = document.querySelector<HTMLElement>(selector);
  if (existing && existing.getBoundingClientRect().width > 0) {
    return Promise.resolve(existing);
  }
  return new Promise((resolve) => {
    const started = Date.now();
    const tick = () => {
      const node = document.querySelector<HTMLElement>(selector);
      if (node && node.getBoundingClientRect().width > 0) {
        resolve(node);
        return;
      }
      if (Date.now() - started > timeout) {
        resolve(null);
        return;
      }
      window.requestAnimationFrame(tick);
    };
    window.requestAnimationFrame(tick);
  });
}

function measure(selector: string, radius: number): Hole | null {
  const node = document.querySelector<HTMLElement>(selector);
  if (!node) return null;
  node.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
  const box = node.getBoundingClientRect();
  if (box.width < 1 || box.height < 1) return null;
  const pad = 8;
  return {
    top: box.top - pad,
    left: box.left - pad,
    width: box.width + pad * 2,
    height: box.height + pad * 2,
    radius,
  };
}

export function InteractiveTour() {
  const navigate = useNavigate();
  const location = useLocation();
  const [index, setIndex] = useState<number | null>(null);
  const [hole, setHole] = useState<Hole | null>(null);
  const ctx = useRef({ appId: "", traceFileId: "" });
  const running = index !== null;
  const step = running ? STEPS[index] : null;

  const rememberTargets = useCallback(() => {
    const appId = readAttr('[data-tour="app-card"]', "data-tour-app")
      || readAttr('[data-tour="trace-row"]', "data-tour-app");
    const traceFileId = readAttr('[data-tour="trace-row"]', "data-tour-trace");
    if (appId) ctx.current.appId = appId;
    if (traceFileId) ctx.current.traceFileId = traceFileId;
  }, []);

  const place = useCallback(() => {
    if (index == null) {
      setHole(null);
      return;
    }
    const current = STEPS[index];
    if (!current.selector) {
      setHole(null);
      return;
    }
    setHole(measure(current.selector, current.radius ?? 10));
  }, [index]);

  const goTo = useCallback(async (nextIndex: number) => {
    const next = STEPS[nextIndex];
    rememberTargets();
    if (next.id === "app") {
      if (location.pathname !== "/applications") {
        navigate("/applications");
      }
    } else if (next.id === "trace") {
      const appId = ctx.current.appId || readAttr('[data-tour="app-card"]', "data-tour-app");
      ctx.current.appId = appId;
      if (appId) navigate(`/applications/${appId}`);
    } else if (next.id === "start") {
      const appId = ctx.current.appId;
      if (appId && !location.pathname.startsWith(`/applications/${appId}`)) {
        navigate(`/applications/${appId}`);
      }
    } else if (
      next.id === "investigation"
      || next.id === "verdict"
      || next.id === "history"
      || next.id === "traceTab"
    ) {
      rememberTargets();
      const traceFileId = ctx.current.traceFileId
        || readAttr('[data-tour="trace-row"]', "data-tour-trace");
      ctx.current.traceFileId = traceFileId;
      if (traceFileId) {
        const id = await ensureCompletedInvestigation(traceFileId);
        const tab = next.id === "history"
          ? "?tab=history"
          : next.id === "traceTab"
            ? "?tab=trace"
            : "";
        navigate(`/investigations/${id}${tab}`);
      } else {
        navigate(`/investigations/${investigationIdFor("furniture_v12_mmlupro_benign")}`);
      }
    }
    setIndex(nextIndex);
    if (next.selector) {
      await waitFor(next.selector);
      rememberTargets();
    }
    window.requestAnimationFrame(() => {
      setHole(next.selector ? measure(next.selector, next.radius ?? 10) : null);
    });
  }, [location.pathname, navigate, rememberTargets]);

  const close = useCallback(() => {
    markWelcomeSeen();
    setIndex(null);
    setHole(null);
  }, []);

  const startWalkthrough = useCallback(() => {
    markWelcomeSeen();
    void goTo(1);
  }, [goTo]);

  const offeredWelcome = useRef(false);
  useEffect(() => {
    if (offeredWelcome.current || hasSeenWelcome()) return;
    offeredWelcome.current = true;
    void goTo(0);
  }, [goTo]);

  useEffect(() => {
    function onStart() {
      markWelcomeSeen();
      void goTo(1);
    }
    window.addEventListener(INTERACTIVE_TOUR_EVENT, onStart);
    return () => window.removeEventListener(INTERACTIVE_TOUR_EVENT, onStart);
  }, [goTo]);

  useEffect(() => {
    document.body.classList.toggle("ioc-touring", running);
    return () => document.body.classList.remove("ioc-touring");
  }, [running]);

  useEffect(() => {
    if (!running) return;
    place();
    const onMove = () => place();
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [running, place, location.pathname, location.search]);

  useEffect(() => {
    if (!running) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        if (index === 0) startWalkthrough();
        else if (index != null && index < STEPS.length - 1) void goTo(index + 1);
        else close();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        if (index != null && index > 1) void goTo(index - 1);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [running, index, goTo, close, startWalkthrough]);

  if (!running || !step || typeof document === "undefined") {
    return null;
  }

  const last = index === STEPS.length - 1;
  const welcome = step.id === "welcome";

  return createPortal(
    <div className="ioc-tour" role="dialog" aria-modal="true" aria-labelledby="ioc-tour-title">
      {welcome ? (
        <div className="ioc-tour-dim is-full" />
      ) : (
        <TourMask hole={hole} onHoleClick={() => {
          if (index != null && index < STEPS.length - 1) void goTo(index + 1);
        }} />
      )}

      <div
        className={welcome ? "ioc-tour-welcome" : "ioc-tour-tip"}
        data-tour={welcome ? "welcome" : undefined}
        style={welcome ? undefined : tipStyle(hole)}
      >
        <button
          type="button"
          className="ioc-tour-close"
          aria-label={welcome ? "Skip" : "End tour"}
          onClick={close}
        >
          <LuX size={16} />
        </button>
        {welcome ? <WelcomeRadarArt /> : null}
        <p className="ioc-kicker">
          {welcome ? "Getting started" : `${index} / ${STEPS.length - 1}`}
        </p>
        <h2 id="ioc-tour-title" className={`ioc-title${welcome ? " ioc-tour-welcome-title" : " mt-1 text-xl"}`}>
          {step.title}
        </h2>
        {welcome ? <p className="ioc-tour-welcome-name">{BRAND_TITLE}</p> : null}
        <p className={`ioc-copy leading-relaxed${welcome ? " ioc-tour-welcome-body" : " mt-2 text-[14px]"}`}>
          {step.body}
        </p>
        <div className={`flex flex-wrap items-center${welcome ? " ioc-tour-welcome-actions" : " mt-4 gap-2"}`}>
          {welcome ? (
            <>
              <button type="button" className="ioc-btn-ghost" onClick={close}>
                Skip
              </button>
              <button
                type="button"
                className="ioc-btn-primary ioc-btn-glow"
                data-tour="welcome-start"
                onClick={startWalkthrough}
              >
                Walkthrough
                <LuArrowRight size={14} aria-hidden />
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="ioc-btn-ghost"
                disabled={index <= 1}
                onClick={() => void goTo(Math.max(1, (index ?? 1) - 1))}
              >
                <LuArrowLeft size={14} aria-hidden />
                Back
              </button>
              <button
                type="button"
                className="ioc-btn-primary ml-auto"
                onClick={() => {
                  if (last) close();
                  else void goTo((index ?? 0) + 1);
                }}
              >
                {last ? "Done" : "Next"}
                {last ? null : <LuArrowRight size={14} aria-hidden />}
              </button>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

function TourMask({
  hole,
  onHoleClick,
}: {
  hole: Hole | null;
  onHoleClick: () => void;
}) {
  if (!hole) {
    return <div className="ioc-tour-dim is-full" />;
  }
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const top = Math.max(0, hole.top);
  const left = Math.max(0, hole.left);
  const right = Math.max(0, vw - (hole.left + hole.width));
  const bottom = Math.max(0, vh - (hole.top + hole.height));
  const width = Math.min(hole.width, vw - left);
  const height = Math.min(hole.height, vh - top);
  return (
    <>
      <div className="ioc-tour-dim" style={{ top: 0, left: 0, right: 0, height: top }} />
      <div className="ioc-tour-dim" style={{ top, left: 0, width: left, height }} />
      <div className="ioc-tour-dim" style={{ top, right: 0, width: right, height }} />
      <div className="ioc-tour-dim" style={{ top: top + height, left: 0, right: 0, height: bottom }} />
      <button
        type="button"
        className="ioc-tour-hole"
        aria-label="Continue tour"
        onClick={onHoleClick}
        style={{
          top,
          left,
          width,
          height,
          borderRadius: hole.radius,
        }}
      />
    </>
  );
}

function tipStyle(hole: Hole | null): CSSProperties | undefined {
  if (!hole) {
    return { top: "50%", left: "50%", transform: "translate(-50%, -50%)" };
  }
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const tipWidth = 360;
  const below = hole.top + hole.height + 16;
  const above = hole.top - 16;
  const placeBelow = below + 220 < vh || hole.top < vh / 2;
  const left = Math.min(Math.max(16, hole.left), vw - tipWidth - 16);
  return placeBelow
    ? { top: below, left }
    : { top: Math.max(16, above), left, transform: "translateY(-100%)" };
}
