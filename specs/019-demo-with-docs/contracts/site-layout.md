# Contract: combined site layout and build script

## Published layout

| Address | Content |
|---------|---------|
| `/` and every docs path | MkDocs output, unchanged |
| `/demo/` | the demo's `index.html`; `/demo` redirects to it (Pages directory redirect) |
| `/demo/assets/*` | hashed JS and CSS from the demo build |
| `/demo/app-icon.svg` | demo icon |
| `/demo/#/applications`, `/demo/#/investigations/<id>`, `/demo/#/settings` | demo routes (hash routing, so any of them can be opened or reloaded directly) |
| `/demo/CNAME`, `/demo/404.html` | MUST NOT exist |

## `scripts/docs/build-site.sh <out-dir>`

- Exit 0 only when: the docs strict build passes; the demo type-check and build pass; `<out>/index.html` and `<out>/demo/index.html` exist; `<out>/demo/CNAME` and `<out>/demo/404.html` do not exist; no built demo file references an external `http(s)` script or stylesheet; every `/demo/` URL in `docs/` and `mkdocs.yml` starts with `site_url`.
- Non-zero exit and a one-line message naming the failed step otherwise. Nothing is published by the script.
- Needs `uv`, `node` (22) and `npm`; no credentials. Does not modify the source tree (`dist/` and `node_modules/` are git-ignored build outputs).

## Docs link form

`[text](https://ioc-project.github.io/radar/demo/)`; the prefix must equal `site_url` in `mkdocs.yml`.
