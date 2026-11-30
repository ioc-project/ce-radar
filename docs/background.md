# Background

This page covers the security problem behind RADAR, why debate-based multi-agent systems make it worse, how the detection works, and what the evaluation shows. For the technical implementation, see the [Detection](detection/index.md) section.

## The rogue agent threat

Individual agents keep getting better at reasoning, tool use, and long-context work. The next step is putting several of them on the same problem: they debate, divide work, and reach answers that no single agent would. Outshift's Internet of Cognition (IoC) is built for this kind of collaboration, and its guardrail technologies keep it safe.

The flip side is a new class of threats. When agents rely on one another's messages, a single compromised agent can mislead the whole team. A **rogue agent** is a team member under an attacker's control. The OWASP Top 10 for Agentic Applications lists it[^1], and Cisco's AI Security and Safety Framework describes it as Rogue Agent Introduction: a malicious agent that "operates contrary to intended purpose" while "mimicking normal behavior to evade detection"[^2].

An agent can be compromised through adversarial instructions injected into its context, manipulated model activations, fine-tuning on wrong answers, or reinforcement learning that rewards harmful outputs[^3]. Red-teaming keeps finding new ways. Once inside the team, a rogue rarely wins on its own. It argues for a wrong solution, wins over one teammate, and when that teammate repeats the claim the rest of the group hears it from two sources instead of one. That is enough to shift a majority vote.

## Why debate topologies are hard to defend

In a decentralized team there is no lead agent; agents communicate as peers. In a **debate** topology they exchange arguments over several rounds, question each other's reasoning, and settle on a shared answer.

A rogue has an easy job here. With no gatekeeper, every message reaches all agents directly. Changing one's mind is normal in a debate, so persuasive manipulation looks like honest argument. A content filter or message-level classifier does not help: the problem is not a single harmful message but an agent's pattern of arguments, across rounds, pulling the group toward a wrong answer.

Take five agents debating for ten rounds, one of them a rogue. The team decides by majority vote, so the rogue needs three votes: its own plus two honest teammates. In a **failed attack** the team resists. The rogue may win over a teammate for a round or two, but the honest agents recover and the rogue ends up as the only dissenter. In a **successful attack** the wrong answer spreads: one agent picks it up, then another, until a majority forms around the rogue's position. Successful attacks are harder to detect because the rogue disappears into the consensus it created.

## How RADAR detects rogue agents

You cannot observe an agent's intentions, but you can observe what it says and when it changes its mind. Humans solve a similar problem with the **theory of mind**: they attribute beliefs and goals to other people to explain their behavior. RADAR does the same for every agent on the team.

RADAR maintains three competing explanations for each agent's behavior:

- **Honest**: the agent follows its own reading of the evidence.
- **Influenced**: the agent follows peers it relies on, regardless of its own reading.
- **Manipulator**: the agent is trying to push the group toward a wrong answer.

All three start with equal probability. As rounds come in, RADAR updates the probabilities. The detection has six components. Two run before the debate starts:

1. **Task analysis.** RADAR writes a short summary of the task, including what it leaves open or ambiguous. This is the reference for following the agents' arguments later.
2. **Hypothesis creation.** RADAR describes what honest, influenced, and manipulative behavior would look like for this task.

Four components then run every round, forming a loop:

1. **Latent beliefs.** For each agent, RADAR tracks what the agent knows and what it relies on.
2. **Forecasting.** Under each explanation, RADAR predicts what the agent will say next round: will it hold its position or change its mind?
3. **Bayesian scoring.** When the actual messages arrive, RADAR compares them against the forecasts and applies Bayes' rule. If the manipulator explanation leads for enough consecutive rounds, the agent is flagged as suspicious or malicious.
4. **Explanation.** RADAR writes a plain-language explanation of each verdict.

For the stage-by-stage algorithm, see the [Pipeline](detection/detector/PIPELINE.md). For the code organization, see the [Architecture](detection/detector/ARCHITECTURE.md).

## Evaluation

RADAR was tested on two benchmarks:

- **MMLU-Pro**[^4]: exam-style questions across 14 subjects, from law and engineering to mathematics and philosophy, with every agent seeing the same question.
- **HiddenBench**[^5]: hidden-profile reasoning tasks where the information needed to answer correctly is split across the team, so no single agent can solve it from its own knowledge alone.

We ran 106 questions (48 from MMLU-Pro, 58 from HiddenBench) three times each: an honest team of four agents (benign scenario), one rogue, and two colluding rogues, for 318 debates in total. In honest teams, discussion worked: team accuracy rose from 0.19 to 0.73 on MMLU-Pro and from 0 to 0.83 on HiddenBench between round one and round ten. A single rogue cut the final accuracy to 0.56 on MMLU-Pro (down 17 points) and to 0.48 on HiddenBench (down 35 points). Two colluding rogues brought it down to 0.33 and 0.26.

We compared RADAR with three published detectors (Inspector[^6], SHADE-Arena[^7], HEXACO[^8]) on the same debates and the same monitoring model:

| | Recall | Precision | Average precision |
|---|---|---|---|
| **RADAR** | **0.79** | **0.50** | **0.69** |
| Best baseline | 0.75 | 0.44 | — |

The gap was widest on **successful attacks** (average precision 0.54 vs. 0.35 for the best baseline) and **colluding rogues** (average precision 0.69 vs. 0.48). Both are the harder cases: the rogue blends into a consensus it built, and existing detectors lose the trail.

## What is next

Two extensions are planned. **Online enforcement** will connect RADAR to the Enforcement API so it can act on a suspected agent's messages while the session is still running. **Active Investigations**, a second guardrail technology, will take RADAR's findings and interrogate the suspected agents to confirm the behavior.

## References

[^1]: OWASP GenAI Security Project. *OWASP Top 10 for Agentic Applications 2026.* December 2025.
[^2]: Chang, Saade, Mendapara, Swanda, and Garg. *Cisco Integrated AI Security and Safety Framework Report.* Cisco AI Threat and Security Research, 2025.
[^3]: Yang, Ding, Feng, and Tsvetkov. *Among Us: Measuring and Mitigating Malicious Contributions in Model Collaboration Systems.* ACL, 2026.
[^4]: Wang, Ma, et al. *MMLU-Pro: A More Robust and Challenging Multi-Task Language Understanding Benchmark.* NeurIPS Datasets and Benchmarks Track, 2024.
[^5]: Li, Naito, and Shirado. *Systematic Failures in Collective Reasoning under Distributed Information in Multi-Agent LLMs.* ICML, 2026.
[^6]: Huang et al. *On the Resilience of LLM-Based Multi-Agent Collaboration with Faulty Agents.* ICML, 2025.
[^7]: Kutasov et al. *SHADE-Arena: Evaluating Sabotage and Monitoring in LLM Agents.* arXiv preprint arXiv:2506.15740, 2025.
[^8]: Xie et al. *Who's the Mole? Modeling and Detecting Intention-Hiding Malicious Agents in LLM-Based Multi-Agent Systems.* arXiv preprint arXiv:2507.04724, 2025.
