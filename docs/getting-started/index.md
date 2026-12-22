# Getting started

You can try the detector without installing anything, or run RADAR in one of two ways.

- The [interactive demo](../interactive-demo.md) ([open it](../demo/index.md)) plays back recorded agent debates and the detector's saved results in your browser. It is offline and does not run the service.

- [Run the container](standalone.md) builds the `ioc-radar` image and runs it alone. Use it to try the service against a SCOPE API you already have.
- [Run the full stack](full-stack.md) starts the Cognition Fabric platform, SCOPE and RADAR together with Docker Compose. Use it to see RADAR register with the fabric and score sessions from generated traffic.

- [Demo with the attack experiment](demo.md) is the live counterpart of the interactive demo. It runs the test app `mad_attack_env` against the full stack, so you can watch RADAR judge debates that include colluding attackers.

## Prerequisites

| Requirement | Container alone | Full stack |
|-------------|-----------------|------------|
| Docker with Compose | yes | yes, Compose 2.24 or newer |
| GNU Make and Bash | no | yes |
| A reachable SCOPE API | yes, its base URL | no, the stack runs it |
| Model key `OPENAI_API_KEY`, and endpoint `OPENAI_BASE_URL` unless it is api.openai.com | yes | yes, set in `.env` |
| `uv` | no | only for `make stack-experiment` and `make docs-serve` |
| Docker memory | not measured | about 8 GiB recommended |

Settings are described in [Configuration](../configuration/index.md).
