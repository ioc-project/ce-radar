# Quickstart: 016

```bash
git clone <repo> && cd <repo>
make stack-setup                 # creates .env from the merged template; lists keys to fill in
$EDITOR .env                     # OPENAI_API_KEY, AI_GATEWAY_API_KEY, AI_GATEWAY_BASE_URL, NEXTAUTH_SECRET
make stack-up
git submodule status             # empty
make compose-drift               # needs network; exit 0
```

Existing checkout: back up `cognition-fabric/.env`, pull, copy its values into `.env`, delete `cognition-fabric/`.
Refresh the copy: re-copy the files from upstream, set `commit` in `deploy/cognition-fabric.lock`, replace the template block, run `make compose-drift`.
