# Contract: combined site layout and build script

## Published layout

| Address | Content |
|---------|---------|
| `/` and every docs path | MkDocs output, unchanged |
| `/demo/` | the demo's `index.html` (replaces the docs placeholder built from `docs/demo/index.md`); `/demo` redirects to it (Pages directory redirect) |
| `/demo/assets/*` | hashed JS and CSS from the demo build |
| `/demo/app-icon.svg` | demo icon |
| `/demo/#/applications`, `/demo/#/investigations/<id>`, `/demo/#/settings` | demo routes (hash routing, so any of them can be opened or reloaded directly) |
| `/demo/CNAME`, `/demo/404.html` | MUST NOT exist |

## `scripts/docs/build-site.sh <out-dir>`

- Exit 0 only when: the docs strict build passes; the demo type-check and build pass; `<out>/index.html` and `<out>/demo/index.html` exist; `<out>/demo/CNAME` and `<out>/demo/404.html` do not exist; no built demo file references an external `http(s)` script or stylesheet.
- Non-zero exit and a one-line message naming the failed step otherwise. Nothing is published by the script.
- Needs `uv`, `node` (22) and `npm`; no credentials. Does not modify the source tree (`dist/` and `node_modules/` are git-ignored build outputs).

## Docs link form

Relative links to the placeholder page: `[text](demo/index.md)` from `docs/`, `[text](../demo/index.md)` from a folder. `docs/demo/index.md` is in `not_in_nav`.
