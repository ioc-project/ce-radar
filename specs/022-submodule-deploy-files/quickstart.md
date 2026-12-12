# Quickstart: feature 022

```bash
git clone --recurse-submodules https://github.com/ioc-project/ce-radar   # or: git submodule update --init
make stack-setup      # .env, .env.proxy, identities.yaml, the .env link, the secrets directory
$EDITOR .env          # fill in the required values
make stack-up
```

Existing checkout: `git pull && git submodule update --init`, then `make stack-setup` (it keeps your `.env` and `.env.proxy`). The old copies in `deploy/` disappear with the pull.

Update upstream: `git -C deploy/cognition-fabric fetch && git -C deploy/cognition-fabric checkout <commit>`, commit the moved pointer, run `bash scripts/bash/test-stack.sh`.

Checks: `git submodule status` shows both pins; `git -C deploy/cognition-fabric status --short` prints nothing after setup; rendering with the proxy off differs from before only in platform paths.
