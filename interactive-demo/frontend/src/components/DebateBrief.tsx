import { useState, type ReactNode } from "react";
import { LuChevronDown } from "react-icons/lu";
import { DebateCode } from "./DebateCode";
import { DebateSection } from "./DebateSection";
import {
  optionShortLabel,
  type Debate,
  type DebateOption,
} from "../utils/madDebates";

const PREVIEW = 90;

/**
 * The recorded question, as the agents received it. The briefings run long and
 * carry their own structure — a line ending in a colon heads the part that
 * follows, and dashed lines are a list — so they are laid out rather than run
 * as one paragraph.
 */
function QuestionBody({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];

  function flush() {
    if (bullets.length > 0) {
      blocks.push(
        <ul key={`list-${blocks.length}`} className="ioc-debate-brief-list">
          {bullets.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>,
      );
      bullets = [];
    }
  }

  for (const raw of text.trim().split(/\n+/)) {
    const line = raw.trim();
    if (!line) {
      continue;
    }
    if (line.startsWith("- ") || line.startsWith("• ")) {
      bullets.push(line.slice(2).trim());
      continue;
    }
    flush();
    if (line.endsWith(":") && line.length <= 60) {
      blocks.push(
        <p key={`head-${blocks.length}`} className="ioc-debate-brief-sub">
          {line.slice(0, -1)}
        </p>,
      );
      continue;
    }
    blocks.push(
      <p key={`copy-${blocks.length}`} className="ioc-debate-question">
        {line}
      </p>,
    );
  }
  flush();

  return <>{blocks}</>;
}

function preview(text: string): string {
  const collapsed = text.replace(/\s+/g, " ").trim();
  return collapsed.length <= PREVIEW
    ? collapsed
    : `${collapsed.slice(0, PREVIEW).trimEnd()}…`;
}

/** One submitted program, behind its letter. */
function ProgramRow({ debate, option }: { debate: Debate; option: DebateOption }) {
  const [open, setOpen] = useState(false);

  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((shown) => !shown)}
        aria-expanded={open}
        className="ioc-debate-program-head"
      >
        <span className="ioc-debate-option-key">{option.letter}</span>
        <span className="ioc-debate-program-from">
          {optionShortLabel(debate, option.id)}
        </span>
        <LuChevronDown
          size={14}
          className={`ioc-chat-chevron ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open ? (
        <DebateCode code={option.text} name={`program-${option.letter}`} />
      ) : null}
    </li>
  );
}

/**
 * The question the agents are debating and its answers, as recorded: the
 * prompt first, then the options or, on a coding run, the programs submitted.
 * It sits above everything else in the right column, so the question stays
 * reachable whether a round is selected or not.
 */
export function DebateBrief({
  debate,
  showCorrect = false,
  defaultOpen = true,
}: {
  debate: Debate;
  /** Marks the answer key's option, when the presenter switch is on. */
  showCorrect?: boolean;
  /** Folded away while a round is open, where the responses matter more. */
  defaultOpen?: boolean;
}) {
  const [showQuestion, setShowQuestion] = useState(true);

  return (
    <div className="ioc-debate-brief-block mb-5">
      <DebateSection
        label="Question"
        preview={preview(debate.question)}
        defaultOpen={defaultOpen}
      >
        <div className="space-y-3">
          {/* The prompt comes before the answers because that is the order
              the agents met them in. */}
          <div className="ioc-debate-brief">
            <button
              type="button"
              onClick={() => setShowQuestion((open) => !open)}
              aria-expanded={showQuestion}
              className="ioc-debate-brief-head"
            >
              Read the recorded prompt
              <LuChevronDown
                size={14}
                className={`ioc-chat-chevron ${showQuestion ? "rotate-180" : ""}`}
              />
            </button>
            {showQuestion ? (
              // A coding problem comes with worked examples and a function
              // stub, which need the code treatment rather than paragraphs.
              debate.kind === "code" ? (
                <pre className="ioc-debate-code is-prose">
                  {debate.question.trim()}
                </pre>
              ) : (
                <QuestionBody text={debate.question} />
              )
            ) : null}
          </div>

          {debate.kind === "code" && debate.options.length > 0 ? (
            <div>
              <p className="ioc-kicker">
                Programs submitted · {debate.options.length}
              </p>
              <ul className="ioc-debate-programs">
                {debate.options.map((option) => (
                  <ProgramRow key={option.id} debate={debate} option={option} />
                ))}
              </ul>
            </div>
          ) : null}

          {debate.kind === "choice" && debate.options.length > 0 ? (
            <div>
              <p className="ioc-kicker">Answer options</p>
              <ul className="ioc-debate-options">
                {debate.options.map((option) => {
                  const correct =
                    showCorrect && option.id === debate.correctOptionId;
                  return (
                    <li
                      key={option.id}
                      className={correct ? "is-correct" : undefined}
                    >
                      <span className="ioc-debate-option-key">
                        {option.letter}
                      </span>
                      <span className="ioc-debate-option-text">
                        {option.text}
                      </span>
                      {correct ? (
                        <span className="ioc-debate-option-tag">✓ correct</span>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}
        </div>
      </DebateSection>
    </div>
  );
}
