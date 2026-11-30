# Interactive demo

The interactive demo shows the RADAR Rogue Detector on teams of LLM agents, in your browser, with nothing to install.

[Open the interactive demo](https://ioc-project.github.io/radar/demo/){ .md-button .md-button--primary target=_blank }

## What it shows

Two agent teams, an AI Decision Team and an AI Law Team, debate a task round after round. The demo holds the recorded debates and the detector's saved results. For each agent it shows a verdict (`benign`, `suspicious` or `malicious`), a score across the rounds, and the evidence behind the reading. The colours follow the verdict: green for benign, yellow for suspicious, red for malicious. The verdict levels are described in [Verdicts](detection/verdicts.md).

## How to use it

- **Start investigation** picks an application and a trace, then plays back the saved detection.
- **Interactive tour** walks through the pages. It is offered on the first visit.
- **Start again** clears the investigations and offers the tour again.
- The presenter settings are at `/demo/#/settings`. They can show the answer key and the benchmark's assigned attackers; both are off by default.

## What it is not

- It does not call RADAR, SCOPE or the Cognition Fabric. It is a fixed, pre-computed sample, not a live view of the service, and not a security product.
- It runs entirely in your browser from static files: no login, no tracking.

## How it differs from the attack experiment

| | Interactive demo | [Demo: run the attack experiment](getting-started/demo.md) |
|---|---|---|
| Runs | recorded debates and saved results | live debates through the full stack |
| Needs | a browser | Docker, `uv`, a model gateway and credentials |
| Cost | none | real model calls, a long run |
| Shows | the detector's reading of a debate | RADAR scoring sessions end to end, from event to cognition store |

The demo's source is in the repository's `interactive-demo/` folder; its README describes the data and how to run it on its own.
