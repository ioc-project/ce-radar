// Copyright 2026 Cisco Systems, Inc. and its affiliates
//
// SPDX-License-Identifier: Apache-2.0

export interface AgentTomPage {
  id: string;
  step: string;
  kicker: string;
  title: string;
  body: string;
  points?: string[];
}

export const AGENT_TOM_PAPER_URL = "https://arxiv.org/abs/2605.24216";

// The ids pick each section's illustration in AgentTomShowcase.
export const AGENT_TOM_PAGES: AgentTomPage[] = [
  {
    id: "what",
    step: "What it is",
    kicker: "Meet RADAR, the Rogue Agent Detector",
    title: "Spotting the rogue in your Agent Team",
    body: "It watches your agents work through a task and detects whether any of them has a hidden goal and is playing against the others.",
  },
  {
    id: "learns",
    step: "Adapts to new tasks",
    kicker: "Reasoning over training",
    title: "No labelled attacks, no attack catalogue",
    body: "Instead of matching against examples of known attacks, it reasons about how each agent behaves as the discussion unfolds. This lets it adapt to new tasks without retraining and helps it recognize tactics it hasn't encountered before.",
  },
  {
    id: "reasons",
    step: "How it reasons",
    kicker: "Structured reasoning",
    title: "Evidence, not guesswork",
    body: "Round by round, it weighs whether each agent is benign, suspicious, or malicious. Under each explanation, it predicts how the agent will respond to the other agents’ arguments.",
  },
];
