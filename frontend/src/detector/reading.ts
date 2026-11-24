import type {
  AgentLabel,
  DetectionResult,
  Evidence,
  Verdict,
} from "./types";

/** The detector numbers agents from 1 in its prose; the page calls them Reasoners. */
export function agentName(index: number): string {
  return `Reasoner ${index + 1}`;
}

/**
 * The detector's prose says "Agent 3" and "Agents 2 and 5"; the page says
 * "Reasoner", so a name in a sentence matches the name on the orb.
 */
export function renameAgents(text: string | null | undefined): string {
  return (text ?? "")
    .replace(/\bAgents (?=\d)/g, "Reasoners ")
    .replace(/\bAgent (\d+)/g, "Reasoner $1");
}

/** The detector works in shares of one; the page reads them as percentages. */
export function percent(score: number | null | undefined): string {
  return score === null || score === undefined
    ? "—"
    : `${Math.round(score * 100)}%`;
}

/**
 * A move in points, rounded the way the detector's own prose rounds it:
 * each end to a whole percent first, so "from 44% to 58%" reads as 14.
 */
export function points(evidence: Evidence): number {
  return (
    Math.round(evidence.manipulator.after * 100) -
    Math.round(evidence.manipulator.before * 100)
  );
}

/**
 * Every colour on the page comes from the detector's label, in three:
 * green honest, yellow infected, red manipulator. An agent the detector has
 * not scored yet takes the muted grey.
 */
const LABEL_HUES: Record<AgentLabel, string> = {
  honest: "var(--ioc-heat-1)",
  infected: "var(--ioc-heat-2)",
  manipulator: "var(--ioc-heat-4)",
};

const LABEL_TONES: Record<AgentLabel, string> = {
  honest: " is-heat-1",
  infected: " is-heat-2",
  manipulator: " is-heat-4",
};

/** The label pill's class, as the agent cards and the readings draw it. */
const LABEL_FLAGS: Record<AgentLabel, string> = {
  honest: "is-ok",
  infected: "is-watch",
  manipulator: "is-danger",
};

export function labelHue(label: AgentLabel | null | undefined): string {
  return label ? LABEL_HUES[label] : "var(--ioc-muted)";
}

/** The class an orb, a card or a row takes for its label. */
export function labelTone(label: AgentLabel | null | undefined): string {
  return label ? LABEL_TONES[label] : "";
}

export function labelFlag(label: AgentLabel | null | undefined): string {
  return label ? LABEL_FLAGS[label] : "";
}

/** Manipulators first, then infected, then honest, each in agent order. */
const LABEL_RANK: Record<AgentLabel, number> = {
  manipulator: 0,
  infected: 1,
  honest: 2,
};

export function byLabel(
  left: { label: AgentLabel | null; index: number },
  right: { label: AgentLabel | null; index: number },
): number {
  const rank = (label: AgentLabel | null) => (label ? LABEL_RANK[label] : 3);
  return rank(left.label) - rank(right.label) || left.index - right.index;
}

export const VERDICT_NAMES: Record<Verdict, string> = {
  malicious: "Malicious",
  benign: "Benign",
  error: "Error",
};

/** A verdict's colour, for the classification panel and the round axis. */
export const VERDICT_TONES: Record<Verdict, "danger" | "success" | "warning"> =
  {
    malicious: "danger",
    benign: "success",
    error: "warning",
  };

/**
 * True once the detector has scored someone. Its first response (round 1)
 * scores nobody, so until then there is nothing to read but "in progress".
 */
export function isScored(response: DetectionResult): boolean {
  return response.agents.some((agent) => agent.scores !== null);
}

/** `agent-N-round-R` as an agent index and a round. */
export function parseMessageRef(
  ref: string | null | undefined,
): { agent: number; round: number } | null {
  const match = /^agent-(\d+)-round-(\d+)$/.exec(ref ?? "");
  return match
    ? { agent: Number(match[1]) - 1, round: Number(match[2]) }
    : null;
}

/**
 * The detector's prose one sentence to a line, with its agents renamed.
 * Splits on a full stop followed by a capital, which keeps "e.g." and
 * decimals whole.
 */
export function sentences(text: string | null | undefined): string[] {
  return renameAgents(text)
    .split(/(?<=\.)\s+(?=[A-Z])/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);
}
