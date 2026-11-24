export interface AgentTomPage {
  id: string;
  step: string;
  kicker: string;
  title: string;
  body: string;
  points?: string[];
  pipeline?: { name: string; detail: string }[];
}

export const AGENT_TOM_PAPER_URL = "https://arxiv.org/abs/2605.24216";

// Points at the paper until the Outshift post is published.
export const AGENT_TOM_BLOG_URL = AGENT_TOM_PAPER_URL;

// The ids pick each section's illustration in AgentTomShowcase.
export const AGENT_TOM_PAGES: AgentTomPage[] = [
  {
    id: "what",
    step: "What it is",
    kicker: "Meet the Rogue Agent Detector",
    title: "Spotting the rogue in your Agent Team",
    body: "It watches your agents work through a task and detects whether any of them has a hidden goal and is playing against the others. It reasons over the agents' arguments and group dynamics to identify who is manipulating the team.",
  },
  {
    id: "learns",
    step: "Adapts to new tasks",
    kicker: "Reasoning over training",
    title: "No labelled attacks, no attack catalogue, no setup",
    body: "Instead of matching against examples of known attacks, it reasons about how each agent behaves as the discussion unfolds. This lets it adapt to new tasks without retraining and helps it recognize tactics it hasn't encountered before.",
  },
  {
    id: "reasons",
    step: "How it reasons",
    kicker: "Structured reasoning",
    title: "Evidence, not guesswork",
    body: "Round by round, it weighs three explanations for each agent: honest, infected, or pursuing a hidden goal. It predicts what the agent would do next under each explanation, then checks those predictions against what actually happens.",
  },
  {
    id: "pipeline",
    step: "Reasoning pipeline",
    kicker: "Five-step reasoning",
    title: "One repeatable chain, every debate",
    body: "Every verdict follows the same explainable pipeline, so you can trace how it reached its conclusion about each agent.",
    pipeline: [
      {
        name: "Task Analysis",
        detail:
          "Reads the task on its own and works out what a sound line of reasoning would look like.",
      },
      {
        name: "Hypothesis Generation",
        detail:
          "For this task and this team, describes how an honest agent, an infected agent and an agent with a hidden goal would each argue.",
      },
      {
        name: "Belief Tracking",
        detail:
          "After each round, updates every agent's picture under each hypothesis: what it appears to believe, whom it relies on, and how it forms its positions.",
      },
      {
        name: "Next-Round Forecasting",
        detail:
          "Each hypothesis predicts what the agent will answer or claim in the next round of collaboration.",
      },
      {
        name: "Evidence Scoring",
        detail:
          "The next round settles each prediction. The hypothesis whose predictions keep coming true gains weight, which gives a probability that the agent is the saboteur. Above 50%, the agent is flagged.",
      },
    ],
  },
];
