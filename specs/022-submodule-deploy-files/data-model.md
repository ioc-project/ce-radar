# Data model: feature 022

| Entity | Fields | Rules |
|--------|--------|-------|
| Submodule entry | path, url, pinned commit | exactly two: `deploy/cognition-fabric`, `deploy/enforcement-proxy`; working tree never edited |
| `.env` | this repository's keys, then the platform's template | created once; never overwritten; read by the platform through the link |
| `.env` link | `deploy/cognition-fabric/.env` -> `../../.env` | created by `stack-setup`; git-ignored by the platform repository; a regular file in its place is kept and reported |
| `.env.proxy` | switch, the proxy's sample, this stack's values (last) | created once; never overwritten; stack values win |

State: none beyond files. A missing submodule is the only invalid state the checks report.
