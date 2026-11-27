# Contract: deploy/cognition-fabric.lock

```text
source=https://github.com/ioc-project/cognition-fabric
commit=36ffa6d89c053cd07b3c87d1f6b729a114751d6f
template=.env.example
files:
deploy/docker-compose.yml
deploy/clickhouse-rabbitmq-config.xml
...
```

Every path in `files:` exists in this repository at the same path and is byte-identical to upstream. `template` names the upstream file whose content is the BEGIN/END block of the root `.env.example`. To update: re-copy, change `commit`, run the check.
