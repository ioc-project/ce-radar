# Quickstart: Drop the ioc-scale-cf-deployment submodule

## Migrating an existing checkout

1. Before pulling this change, note the four values in `ioc-scale-cf-deployment/.env`: `OPENAI_API_KEY`, `AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`, `NEXTAUTH_SECRET`. That untracked file is deleted with the old submodule, and no script copies it for you.
2. Pull the change and update the submodules: `git submodule update --init --recursive`. If git leaves `ioc-scale-cf-deployment/` behind, remove it: `rm -rf ioc-scale-cf-deployment`.
3. `make stack-setup` creates `cognition-fabric/.env` and `cognition-fabric/deploy/.secrets`.
4. Put the four values in `cognition-fabric/.env`.
5. `make stack-up`.

## Verifying a new clone

```bash
git clone --recurse-submodules <repo> && cd <repo>
make stack-setup          # creates .env and cognition-fabric/.env
$EDITOR cognition-fabric/.env
make stack-up             # all services healthy; CE registers with CFN
```

## Checks

```bash
make test-stack                                                    # smoke tests, new layout
git grep -n "ioc-scale-cf-deployment" -- . ':!specs'               # no output
git submodule status                                               # no ioc-scale-cf-deployment
docker compose --env-file .env.example config --services          # needs cognition-fabric/.env to exist
```
