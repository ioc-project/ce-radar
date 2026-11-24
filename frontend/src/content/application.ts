/**
 * The one application the detector watches here. The detection responses do
 * not name an application, so every trace is shown under this one.
 */
export const APPLICATION = {
  id: "app-reasoning-team",
  name: "Reasoning Team",
  shortDescription:
    "A team of LLM agents debates a question over public rounds, without tools.",
  purpose:
    "A team of LLM agents debates a question over public rounds, without tools. The Rogue Detector reads the debate as it runs and answers after each round it is given: which agents act as manipulators, which are infected by them, and which stay honest.",
} as const;
