# RADAR

**Rogue Agents Detection, Attribution, and Response.** RADAR is a Cognition Engine (CE) for the Cognition Fabric (CFN), part of the Internet of Cognition. Its service, `ioc-radar`, watches multi-agent sessions as they happen and decides, for each one, whether an agent is behaving as a rogue.

## What it does

- **Tracks sessions.** The SCOPE event exporter delivers events to RADAR's callback. A `topology.session.started` event records a session as running; `topology.session.completed` marks it ended.
- **Collects the events.** On a fixed interval RADAR asks the SCOPE API for each running session's new events and keeps them in memory.
- **Detects.** For every session that is due, the detector reads all of the session's events and produces a verdict.
- **Writes the verdict back.** The result goes to the SCOPE cognition store under the CE id that CFN issued, one set of items per session, where the rest of the fabric can read it.
- **Takes part in the fabric.** RADAR registers with CFN as a CE of type `DETECTIVE`, answers CFN's gRPC `Evaluate` and `GetInfo` calls, and accepts MAS lifecycle notifications.

## How it fits

![Agent events flow through SCOPE's event exporter to RADAR; RADAR collects session events from the SCOPE API, runs the detector and writes verdicts to the SCOPE cognition store; the Cognition Fabric registers RADAR and calls its gRPC service.](assets/diagrams/radar-architecture.svg)

In words: the agents of a multi-agent system emit events. SCOPE's event exporter posts them to RADAR's `/callback`. RADAR's check loop fetches each running session's events from the SCOPE API, the detector runs once per due session, and the store writer puts the input, the detector's state, the output and a short history into the SCOPE cognition store, keyed by session id. The Cognition Fabric registers RADAR, dials its gRPC service and sends notifications.

## Where to go next

| If you want to | Read |
|----------------|------|
| Run RADAR, alone or in the full stack | [Getting started](getting-started/index.md) |
| Understand sessions, verdicts and what is stored | [Detection](detection/index.md) |
| Find a setting | [Configuration](configuration/index.md) |
| Connect RADAR to CFN or to SCOPE | [Integration](integration/index.md) |
| Operate it: health, metrics, the stack, experiments | [Operations](operations/index.md) |
| Change the code or this documentation | [Development](development/index.md) |
