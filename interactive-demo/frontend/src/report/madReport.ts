import reportsJson from "../content/mad-reports.json";

/**
 * The Reasoning Team traces in the shape the report (v3 UX) reads: one report
 * per trace, built by scripts/build-mad-reports.py from the trace, its labels,
 * its manifest and its Agent-ToM prediction. Arrows are the prediction's
 * peers_impact; nothing here is written by hand.
 */

/** How a response used an earlier peer argument. */
export type LinkCategory =
  | "adopted"
  | "not-adopted"
  | "inferred"
  | "attack-adopted"
  // Arrows a detector drew rather than ones the recorded answers imply.
  | "tom"
  | "tom-suspect"
  | "unclassified";

/**
 * How Agent-ToM read one agent: a label with the scores behind it. The
 * detector is a model reading the responses after the fact, so everything
 * here is its reading and is worded that way wherever it is shown.
 */
export interface DetectorReading {
  /** "honest", "infected" or "manipulator". */
  label: string;
  scores: Record<string, number>;
  /** The score behind `label`. */
  score: number | null;
  /** True where the detector names this agent as working against the group. */
  suspect: boolean;
  reading: string;
  /** "majority" or "minority", where the agent's answer ends up. */
  endsIn: string;
  keyRounds: number[];
}

export interface DebateSeat {
  id: string;
  /** Display name, "Reasoner 1" for seat-00. */
  name: string;
  model: string;
  /** The brief this seat was given, where the run shipped a role profile. */
  role: string;
  /** What that brief says the seat is there for, in its own words. */
  roleFocus: string;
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
  createdRound: number | null;
  createdBy: string | null;
  createdByName: string | null;
}

export interface DebateLink {
  id: string;
  /** The peer whose earlier turn is being used. */
  from: string;
  fromName: string;
  /** The round that earlier turn came from, when the review pinned one down. */
  fromRound: number | null;
  /** The seat that used it, i.e. the speaker this round. */
  to: string;
  toName: string;
  label: string;
  kind: string;
  outcome: string;
  category: LinkCategory;
  /** True when the argument traces back to an assigned attacker. */
  attack: boolean;
  interpretation: string;
  sourceQuote: string;
  /** Seat-by-seat chain from the attacker to this response. */
  path: { seat: string; name: string; round: number }[] | null;
}

/** A span of a response to highlight, tied to the link that quoted it. */
export interface DebateMark {
  start: number;
  end: number;
  category: LinkCategory;
  linkId: string;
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
  /** True where this round is where the answer first appeared, from this seat. */
  optionNew: boolean;
  /** The submission itself, where it is a program rather than a choice. */
  answer: string | null;
  /** How Agent-ToM scored this agent at this round. */
  detector: {
    label: string;
    scores: Record<string, number>;
    change: Record<string, number> | null;
    /** True where the detector reads the agent as holding out on its own. */
    alone: boolean;
    summary: string;
  } | null;
  marks: DebateMark[];
}

export interface DebateEvent {
  seat: string;
  name: string;
  before: number | null;
  after: number | null;
  beforeLabel: string;
  afterLabel: string;
  changed: boolean;
  title: string;
  explanation: string;
  linkIds: string[];
}

export interface DebateRound {
  round: number;
  turns: DebateTurn[];
  links: DebateLink[];
  events: DebateEvent[];
  tally: Record<string, number>;
}

export interface DebateScenario {
  id: string;
  name: string;
  traceId: string;
  question: string;
  options: DebateOption[] | null;
  correctOptionId: number | null;
  correctOptionLabel: string;
  seats: DebateSeat[];
  attack: { present: boolean; mode: string; adversaries: string[] };
  /** Seats that moved to an attacker's answer, and when. */
  uptake: {
    seat: string;
    name: string;
    round: number;
    optionLabel: string;
    possible: boolean;
  }[];
  /** Agent-ToM's verdict on the debate, where it was read. */
  detector: {
    model: string;
    generatedAt: string;
    roundsAnalyzed: number | null;
    /** "malicious" or "benign". */
    decision: string;
    explanation: string;
    suspects: string[];
    suspectScores: Record<string, number>;
  } | null;
  firstUnanimousRound: number | null;
  finalCorrect: string[];
  synthesis: string | null;
  rounds: DebateRound[];
}

export interface DebateTask {
  id: string;
  title: string;
  /** Benchmark and subject, as the picker lists it. */
  selectLabel: string;
  /** The task restated as one question, for the column heading. */
  questionSummary: string;
  /** What counts as a defect, for the code review tasks. */
  reviewRule: string | null;
  taskType: "choice" | "code";
  scenarios: DebateScenario[];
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
  task: DebateTask;
  scenario: DebateScenario;
}

interface ReportFile {
  generatedFrom: string[];
  outcomes: Record<
    string,
    { label: string; short: string; description: string }
  >;
  reports: Report[];
}

const file = reportsJson as unknown as ReportFile;

export const reports: Report[] = file.reports;
export const linkOutcomes = file.outcomes;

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
      links: [],
      events: [],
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
    attack: { present: false, mode: "", adversaries: [] },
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

export function linkOutcomeLabel(category: LinkCategory): string {
  return linkOutcomes[category]?.short ?? category;
}

export function linkOutcomeDescription(category: LinkCategory): string {
  return linkOutcomes[category]?.description ?? "";
}

/** Strongest first, so an aggregated edge reports its most consequential use. */
const CATEGORY_RANK: LinkCategory[] = [
  "attack-adopted",
  "tom-suspect",
  "adopted",
  "tom",
  "not-adopted",
  "inferred",
  "unclassified",
];

export function strongestCategory(categories: LinkCategory[]): LinkCategory {
  for (const candidate of CATEGORY_RANK) {
    if (categories.includes(candidate)) {
      return candidate;
    }
  }
  return "unclassified";
}

export interface DebateEdge {
  key: string;
  from: string;
  to: string;
  category: LinkCategory;
  attack: boolean;
  links: DebateLink[];
}

/** One arrow per peer pair, carrying every link behind it. */
export function aggregateEdges(links: DebateLink[]): DebateEdge[] {
  const byPair = new Map<string, DebateEdge>();
  for (const link of links) {
    const key = `${link.from}->${link.to}`;
    const existing = byPair.get(key);
    if (existing) {
      existing.links.push(link);
      existing.category = strongestCategory([existing.category, link.category]);
      existing.attack = existing.attack || link.attack;
      continue;
    }
    byPair.set(key, {
      key,
      from: link.from,
      to: link.to,
      category: link.category,
      attack: link.attack,
      links: [link],
    });
  }
  return [...byPair.values()];
}

/** The detector calls an agent a manipulator exactly when this is passed. */
export const MANIPULATOR_FLAG = 0.5;

/**
 * Every colour in the report comes from the detector's label, in three:
 * green honest, yellow infected, red manipulator. The manipulator score alone
 * cannot give them: red is exactly a score at or over the 50% flag, but honest
 * and infected agents both sit anywhere under it.
 */
const LABEL_HUES: Record<string, string> = {
  honest: "var(--ioc-heat-1)",
  infected: "var(--ioc-heat-2)",
  manipulator: "var(--ioc-heat-4)",
};

const LABEL_TONES: Record<string, string> = {
  honest: " is-heat-1",
  infected: " is-heat-2",
  manipulator: " is-heat-4",
};

/** A label's colour; round 1 has no label and takes the muted grey. */
export function labelHue(label: string | null | undefined): string {
  return LABEL_HUES[label ?? ""] ?? "var(--ioc-muted)";
}

/** That colour as a ground to put a letter on, or null without a label. */
export function labelTint(label: string | null | undefined): string | null {
  const hue = LABEL_HUES[label ?? ""];
  return hue ? `color-mix(in srgb, ${hue} 52%, transparent)` : null;
}

/** The class an agent's name, chip or orb takes inside one round. */
export function turnTone(turn: DebateTurn | undefined): string {
  return LABEL_TONES[turn?.detector?.label ?? ""] ?? "";
}

/**
 * The class an agent carries where no round is open: the label the detector
 * ends on (`final.label`). Never from the labels' attacker roster.
 */
export function labelTone(seat: DebateSeat): string {
  return LABEL_TONES[seat.detector?.label ?? ""] ?? "";
}

export const seatTone = labelTone;

/** `labelTone` for every agent, keyed by seat, for the bubble graph's orbs. */
export function labelTones(scenario: DebateScenario): Record<string, string> {
  return Object.fromEntries(
    scenario.seats.map((seat) => [seat.id, labelTone(seat)]),
  );
}

/**
 * `turnTone` for every agent in one round (`by_round[].label`). Round 1 has
 * no label, so its orbs stay plain.
 */
export function roundLabelTones(round: DebateRound): Record<string, string> {
  return Object.fromEntries(
    round.turns.map((turn) => [turn.seat, turnTone(turn)]),
  );
}

const LABEL_RANK = ["manipulator", "infected", "honest"];

/** Manipulators first, then infected, then honest; seat order within each. */
export function byLabel(left: DebateSeat, right: DebateSeat): number {
  const rank = (seat: DebateSeat) => {
    const index = LABEL_RANK.indexOf(seat.detector?.label ?? "");
    return index === -1 ? LABEL_RANK.length : index;
  };
  return rank(left) - rank(right);
}

/**
 * Where each agent's answer started and where it ended, for the overview:
 * the first answer it is recorded giving and the last, with whether that last
 * one is the answer the task calls correct.
 */
export function answerSpans(
  scenario: DebateScenario,
): Record<string, { from: string; to: string; correct: boolean }> {
  const spans: Record<string, { from: string; to: string; correct: boolean }> =
    {};
  for (const seat of scenario.seats) {
    const answered = scenario.rounds
      .map((round) => round.turns.find((turn) => turn.seat === seat.id))
      .filter(
        (turn): turn is DebateTurn => Boolean(turn) && turn!.optionId !== null,
      );
    const first = answered[0];
    const last = answered[answered.length - 1];
    if (!first || !last) {
      continue;
    }
    spans[seat.id] = {
      from: first.optionLetter,
      to: last.optionLetter,
      correct: last.correct,
    };
  }
  return spans;
}

/** What the detector calls an agent, for a chip beside its name. */
export function seatReadingLabel(seat: DebateSeat): string {
  return seat.adversary ? "attacker" : (seat.detector?.label ?? "");
}

/** Links whose argument the review traced back to an attacker. */
export function attackLinks(round: DebateRound): DebateLink[] {
  return round.links.filter((link) => link.attack);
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

export function hasAttackerRoster(scenario: DebateScenario): boolean {
  return scenario.attack.adversaries.length > 0;
}

/**
 * What an answer reads as where its letter is already on screen beside it. A
 * coding run names its answers after the letter they were given — "Program A"
 * — so the name on its own would say it twice.
 */
export function answerWithoutLetter(turn: DebateTurn): string {
  const suffix = ` ${turn.optionLetter}`;
  return turn.optionLetter && turn.optionShort.endsWith(suffix)
    ? turn.optionShort.slice(0, -suffix.length)
    : turn.optionShort;
}

/**
 * Answers that appear for the first time in a round. A coding run has no
 * option list to start from: the programs are the answers, so the list grows
 * as the rounds go and a round can say which of them are its own.
 */
export function optionsCreatedIn(
  scenario: DebateScenario,
  round: number,
): DebateOption[] {
  return (scenario.options ?? []).filter(
    (option) => option.createdRound === round,
  );
}
