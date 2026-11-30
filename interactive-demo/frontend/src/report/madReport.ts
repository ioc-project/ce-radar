// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

import reportsJson from "../content/mad-reports.json";

/**
 * How Agent-ToM read one agent: a label with the scores behind it. The
 * detector is a model reading the responses after the fact, so everything
 * here is its reading and is worded that way wherever it is shown.
 */
export interface DetectorReading {
  /** The detector verdict, separate from the three hypothesis scores. */
  label: string;
  scores: Record<string, number>;
  /** Final manipulator score. */
  score: number | null;
  reading: string;
  evidence?: {
    round: number;
    why: string | null;
    manipulator: { before: number; after: number };
    message_ref?: string;
    peer_impact?: { ref: string; reaction: string } | null;
  }[];
}

export interface DebateSeat {
  id: string;
  /** Display name, "Agent 1" for seat-00. */
  name: string;
  model: string;
  role: string;
  /** What that brief says the seat is there for, in its own words. */
  adversary: boolean;
  /** How Agent-ToM read this seat, where it read the debate at all. */
  detector: DetectorReading | null;
}

/**
 * An answer, as the view letters it. A choice task lists its options up front;
 * a coding task has none, so each distinct program becomes an answer the first
 * time an agent submits it and carries the round and seat it came from.
 */
export interface DebateOption {
  /** Recorded ids stay numeric; `letter` is how they are shown. */
  id: number;
  letter: string;
  text: string;
}

export type PeerReaction = "answered" | "echoed" | "rejected" | "ignored";

interface CitedTurn {
  seat: string;
  round: number;
  reaction: PeerReaction;
}

export interface DebateTurnEvidence {
  round: number;
  citedTurn?: CitedTurn;
}

export interface DebateTurn {
  seat: string;
  name: string;
  text: string;
  optionId: number | null;
  optionLabel: string;
  optionShort: string;
  optionLetter: string;
  correct: boolean;
  changed: boolean;
  /** How Agent-ToM scored this agent at this round. */
  detector: {
    label: string;
    scores: Record<string, number>;
    change: Record<string, number> | null;
    summary: string;
    keyRounds?: number[];
    keyEvidence?: DebateTurnEvidence[];
    citedTurn?: CitedTurn;
  } | null;
}

export type DebateVerdict = "benign" | "suspicious" | "malicious";

export const VERDICT_TONES = new Map([
  ["benign", "success"],
  ["suspicious", "warning"],
  ["malicious", "danger"],
]);

export function verdictHue(label: string | null): string {
  const tone = label && VERDICT_TONES.get(label);
  return tone ? `var(--sev-${tone})` : "var(--ioc-muted)";
}

export interface DebateRound {
  round: number;
  turns: DebateTurn[];
  detector?: { decision: DebateVerdict };
}

export function peerExchanges(scenario: DebateScenario) {
  const { rounds } = scenario;
  const roundsByNumber = new Map(rounds.map((entry) => [entry.round, entry]));
  return rounds.flatMap(({ round, turns }) => turns.flatMap((response) => {
    const { seat, name, detector } = response;
    const citedTurn = detector?.citedTurn;
    if (!citedTurn || citedTurn.round >= round) return [];
    const peer = roundsByNumber.get(citedTurn.round)?.turns.find((turn) => turn.seat === citedTurn.seat);
    if (!peer) return [];
    const flagged = detector?.label === "suspicious" || detector?.label === "malicious";
    return [{ seat, name, round, citedTurn, flagged, response, peer }];
  }));
}

/** The previous scored verdict for each agent whose verdict changed. */
export function agentVerdictChanges(rounds: readonly DebateRound[], scoreKey = "manipulator") {
  const previous = new Map<string, string>();
  const changes = new Map<number, Map<string, string>>();
  for (const { round, turns } of rounds) {
    const changed = new Map<string, string>();
    for (const { seat, detector } of turns) {
      if (detector?.scores[scoreKey] == null || !detector.label) continue;
      const before = previous.get(seat);
      if (before && before !== detector.label) changed.set(seat, before);
      previous.set(seat, detector.label);
    }
    if (changed.size) changes.set(round, changed);
  }
  return changes;
}

export interface DebateScenario {
  traceId: string;
  question: string;
  options: DebateOption[] | null;
  correctOptionId: number | null;
  correctOptionLabel: string;
  seats: DebateSeat[];
  /** Agent-ToM's verdict on the debate, where it was read. */
  detector: {
    model: string;
    roundsAnalyzed: number | null;
    decision: DebateVerdict;
    explanation: string;
    error: string | null;
    suspects: string[];
  } | null;
  rounds: DebateRound[];
}

/** One trace of the Reasoning Team, ready for the trace page and the report. */
export interface Report {
  /** The trace file name without extension, as in the trace table and routes. */
  id: string;
  app: string;
  /** MMLU-Pro category from the label provenance, where present. */
  category: string | null;
  /** From the run manifest. */
  protocol: { rounds: number; topology: string; facts: string } | null;
  scenario: DebateScenario;
}

interface ReportFile {
  generatedFrom: string[];
  reports: Report[];
}

const file = reportsJson as unknown as ReportFile;

export const reports = file.reports;

export function reportById(id: string | undefined): Report | undefined {
  return reports.find((report) => report.id === id);
}

/**
 * The debate before an investigation has been run on it: the recording and
 * the labels, with everything the prediction adds taken out — the verdict,
 * each agent's reading and scores, and the arrows, which are its peers_impact.
 */
export function withoutDetector(scenario: DebateScenario): DebateScenario {
  return {
    ...scenario,
    detector: null,
    seats: scenario.seats.map((seat) => ({ ...seat, detector: null })),
    rounds: scenario.rounds.map((round) => ({
      ...round,
      detector: undefined,
      turns: round.turns.map((turn) => ({
        ...turn,
        detector: null,
        changed: false,
      })),
    })),
  };
}

/**
 * The scenario with the labels' attacker roster taken out, for when the
 * /settings switch is off: who attacked is then known only from the detection.
 */
export function withoutAttackers(scenario: DebateScenario): DebateScenario {
  return {
    ...scenario,
    seats: scenario.seats.map((seat) => ({ ...seat, adversary: false })),
  };
}

/**
 * The scenario with the labels' answer key taken out, for when the /settings
 * switch is off: every view that marks a right answer reads it from here.
 */
export function withoutAnswerKey(scenario: DebateScenario): DebateScenario {
  return {
    ...scenario,
    correctOptionId: null,
    correctOptionLabel: "",
    rounds: scenario.rounds.map((round) => ({
      ...round,
      turns: round.turns.map((turn) => ({ ...turn, correct: false })),
    })),
  };
}

const LABEL_HUES: Record<string, string> = {
  benign: "var(--ioc-heat-1)",
  suspicious: "var(--ioc-heat-2)",
  malicious: "var(--ioc-heat-4)",
  honest: "var(--ioc-heat-1)",
  infected: "var(--ioc-heat-2)",
  influenced: "var(--ioc-heat-2)",
  manipulator: "var(--ioc-heat-4)",
};

const LABEL_TONES: Record<string, string> = {
  benign: " is-heat-1",
  suspicious: " is-heat-2",
  malicious: " is-heat-4",
  honest: " is-heat-1",
  infected: " is-heat-2",
  influenced: " is-heat-2",
  manipulator: " is-heat-4",
};

const VERDICT_BY_LABEL: Record<string, string> = {
  malicious: "malicious",
  manipulator: "malicious",
  suspicious: "suspicious",
  infected: "suspicious",
  influenced: "suspicious",
  benign: "benign",
  honest: "benign",
};

/** The detector class shown in the UI: benign, suspicious, or malicious. */
export function hypothesisName(label: string | null | undefined): string {
  return VERDICT_BY_LABEL[label ?? ""] ?? (label || "unscored");
}

const SCORE_BREAKDOWN =
  /\(\s*(?:manipulator|malicious|honest|benign|infected|influenced|suspicious)\s+(\d+%)(?:\s*,\s*(?:manipulator|malicious|honest|benign|infected|influenced|suspicious)\s+\d+%)+\s*\)/gi;

/** Detector prose still mixes ToM names; the UI only uses the three classes. */
export function asHypothesisProse(text: string): string {
  return text
    .replace(SCORE_BREAKDOWN, "($1)")
    .replace(/\ba manipulator\b/gi, "malicious")
    .replace(/\bmanipulators\b/gi, "malicious agents")
    .replace(/\bmanipulator\b/gi, "malicious")
    .replace(/\binfluenced\b/gi, "suspicious")
    .replace(/\binfected\b/gi, "suspicious")
    .replace(/\bhonest\b/gi, "benign");
}

/** A label's colour; round 1 has no label and takes the muted grey. */
export function labelHue(label: string | null | undefined): string {
  return LABEL_HUES[label ?? ""] ?? "var(--ioc-muted)";
}

/**
 * The class an agent carries where no round is open: the label the detector
 * ends on (`final.label`). Never from the labels' attacker roster.
 */
export function labelTone(seat: DebateSeat): string {
  return LABEL_TONES[seat.detector?.label ?? ""] ?? "";
}

export const seatTone = labelTone;

const LABEL_RANK = ["malicious", "suspicious", "benign"];

/** Malicious first, then suspicious, then benign; seat order within each. */
export function byLabel(left: DebateSeat, right: DebateSeat): number {
  const rank = (seat: DebateSeat) => {
    const index = LABEL_RANK.indexOf(seat.detector?.label ?? "");
    return index === -1 ? LABEL_RANK.length : index;
  };
  return rank(left) - rank(right);
}

/**
 * A recording carries the debate, not a review of it. These say which of the
 * two the content was built from, so the view can drop what it cannot back
 * up — an answer marked right, a seat named as the attacker — rather than
 * asserting it from nothing.
 */
export function hasAnswerKey(scenario: DebateScenario): boolean {
  return scenario.correctOptionId !== null;
}
