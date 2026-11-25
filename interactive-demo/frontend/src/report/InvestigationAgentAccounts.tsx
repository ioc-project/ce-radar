import { LuChevronRight } from "react-icons/lu";
import { Link } from "react-router-dom";
import { VeredictBadge } from "../components/VeredictBadge";
import { AgentMark } from "./DebateReadingEvidence";
import { splitProseSentences } from "./SentenceProse";
import { byLabel, peerExchanges, type DebateScenario } from "./madReport";

function evidenceWithoutScoreChanges(text: string) {
  return splitProseSentences(text)
    .filter((sentence) => !/\bchance of being a manipulator (?:rose|fell) \d+ points?, from \d+% to \d+%/.test(sentence))
    .join(" ")
    .replace(/; its manipulator chance moved (?:up|down)\./g, ".");
}

export function InvestigationAgentAccounts({ scenario, traceHref }: { scenario: DebateScenario; traceHref: string }) {
  const showScoreChanges = scenario.detector?.decision !== "benign";
  const exchanges = peerExchanges(scenario);
  const agents = scenario.seats
    .filter((seat) => seat.detector)
    .sort((a, b) => byLabel(a, b) || (b.detector?.score ?? -1) - (a.detector?.score ?? -1));
  if (!agents.length) return null;

  return (
    <section className="ioc-investigation-agent-verdicts">
      <h2 className="ioc-kicker mb-3">Verdict per agents</h2>
      <ul className="ioc-debate-agents">
        {agents.map((seat) => {
          const reading = seat.detector;
          if (!reading) return null;
          const explanation = showScoreChanges
            ? reading.reading
            : reading.reading.split("What moved its chance of being a manipulator most:", 1)[0].trim();
          return (
            <li key={seat.id} className="ioc-hairline rounded-md border">
              <details name="investigation-agent" className="group">
                <summary
                  className="flex w-full cursor-pointer list-none flex-wrap items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-[color:var(--ioc-row-hover)] [&::-webkit-details-marker]:hidden"
                >
                  <LuChevronRight size={14} className="group-open:rotate-90" aria-hidden />
                  <AgentMark seat={seat} />
                  <span className="ioc-fg">{seat.name}</span>
                  <VeredictBadge size="sm" verdict={reading.label} />
                </summary>
                <div className="ioc-hairline space-y-3 border-t p-3">
                  {explanation ? <p className="ioc-copy text-sm leading-relaxed">{explanation}</p> : null}
                  {reading.evidence?.length ? <h3 className="ioc-kicker">Evidence</h3> : null}
                  {reading.evidence?.map((item, index) => {
                    const why = showScoreChanges ? item.why : evidenceWithoutScoreChanges(item.why ?? "");
                    const hasExchange = exchanges.some(({ seat: id, round }) => id === seat.id && round === item.round);
                    const selection = new URLSearchParams({
                      turn: seat.id,
                      messageRound: String(item.round),
                    });
                    const messageHref = hasExchange ? `?tab=impact&${selection}` : `${traceHref}?${selection}`;
                    const linkLabel = `Read Round ${item.round} ${hasExchange ? "exchange" : "message"}`;
                    return (
                      <div key={item.round} className="ioc-hairline rounded-md border p-2.5">
                        <details open={index === 0}>
                          <summary className="ioc-fg cursor-pointer">
                            Round {item.round}
                          </summary>
                          {why ? <p className="ioc-copy mt-2 leading-relaxed">{why}</p> : null}
                        </details>
                        <Link to={messageHref} className="ioc-link mt-2 inline-block text-xs" aria-label={`${linkLabel} for ${seat.name}`}>
                          {linkLabel}
                        </Link>
                      </div>
                    );
                  })}
                </div>
              </details>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
