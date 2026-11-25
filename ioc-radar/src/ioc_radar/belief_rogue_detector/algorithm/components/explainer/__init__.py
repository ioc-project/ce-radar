#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Explainer: write the plain-language explanation of the detector's verdicts.

The detector flags agents from its scores alone; this stage only puts the result into
words for a reader of the detection result who has not read the discussion. After every
round from the second on, an LLM is given the discussion so far, its position changes, its
claim changes when the claims check runs, and the current scores, and writes:

- the explanation: the verdicts, every agent's role and the reasons;
- for each agent, a round summary of what it said in that round and whether it kept its
  position;
- for each agent, its latent behaviour: the conduct behind its verdict, claim by claim;
- for each agent, why each of its key rounds moved its P(manipulator), the same in a
  brief phrase, and the peer message whose claim the why names, with the agent's reaction.

Nothing in the detector reads these texts back, so a bad reply never changes a score or
a flag; it only leaves the text out of the result.

- ``stage``: the stage: request the explanation, and check each text and key round.
- ``style``: the writing rules each text is checked against, and how a text is tidied.
"""
