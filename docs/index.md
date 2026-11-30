# RADAR

**Rogue Agents Detection, Attribution, and Response.**

When several AI agents work together, a single compromised agent (a rogue) can mislead the whole group. The threat is listed in the OWASP Top 10 for Agentic Applications and in Cisco's AI Security and Safety Framework. In debate-style topologies, where agents argue over several rounds and changing one's mind is normal, manipulation looks like honest persuasion.

RADAR watches multi-agent sessions as they happen and decides, for each agent, whether it is behaving as a rogue. For every agent on the team it maintains three competing explanations (honest, influenced, or manipulating) and updates their likelihoods round by round with Bayesian scoring. The result is a verdict (benign, suspicious or malicious), a score and a plain-language explanation.

RADAR ships as a [Cognition Engine](https://ioc-project.github.io/cognition-engines/) (CE) for the [Cognition Fabric](https://ioc-project.github.io/cognition-fabric/) (CF), part of Outshift's Internet of Cognition (IoC). Its service, `ioc-radar`, is one of the IoC guardrail technologies. For the research motivation and evaluation results, see [Background](background.md).

## What it does

- **Tracks sessions.** The SCOPE event exporter delivers events to RADAR's callback. A `topology.session.started` event records a session as running; `topology.session.completed` marks it ended.
- **Collects the events.** On a fixed interval RADAR asks the SCOPE API for each running session's new events and keeps them in memory.
- **Detects.** For every session that is due, the detector reads all of the session's events and produces a verdict.
- **Writes the verdict back.** The result goes to the SCOPE cognition store under the CE id that CF issued, one set of items per session, where the rest of the fabric can read it.
- **Takes part in the fabric.** RADAR registers with CF as a CE of type `DETECTIVE`, answers CF's gRPC `Evaluate` and `GetInfo` calls, and accepts MAS lifecycle notifications.

## How it fits

The architecture diagram for RADAR within the Cognition Fabric environment.

![Agent events flow through SCOPE's event exporter to RADAR; RADAR collects session events from the SCOPE API, runs the detector and writes verdicts to the SCOPE cognition store; the Cognition Fabric registers RADAR and calls its gRPC service.](assets/diagrams/radar-architecture.svg)

## Where to go next

| If you want to | Read |
|----------------|------|
| Understand the problem and the approach | [Background](background.md) |
| Try the detector in your browser, with nothing to install | [Interactive demo](interactive-demo.md) ([open it](demo/index.md)) |
| Run RADAR, alone or in the full stack | [Getting started](getting-started/index.md) |
| Understand sessions, verdicts and what is stored | [Detection](detection/index.md) |
| Find a setting | [Configuration](configuration/index.md) |
| Connect RADAR to CF or to SCOPE | [Integration](integration/index.md) |
| Operate it: health, metrics, the stack, experiments | [Operations](operations/index.md) |
| Change the code or this documentation | [Development](development/index.md) |
