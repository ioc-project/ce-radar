# Data Model: Rename the project to ioc-radar (RADAR)

No new persisted data. The rename changes identifiers only. This file is the mapping that the code, scripts and docs follow.

## Identifier mapping

| Identifier | Old | New | Kept? |
|------------|-----|-----|-------|
| Project folder | `ioc-ce-security-detections/` | `ioc-radar/` | renamed |
| Distribution name, console script, binary | `ioc-ce-security-detections` | `ioc-radar` | renamed |
| Python package | `ioc_ce_security_detections` | `ioc_radar` | renamed |
| Compose service, container host, default `IOCCE_CE_HOST` | `ioc-ce-security-detections` | `ioc-radar` | renamed |
| Default CE name (`IOCCE_CE_NAME`, `DEFAULT_CE_NAME`) | `ioc-ce-security-detections` | `ioc-radar` | renamed |
| CI workflow file and name | `ioc-ce-security-detections.yml` | `ci.yml` (generic) | renamed |
| gRPC `details.schema` | `ioc-ce-security-detections.v1` | `ioc-radar.v1` | renamed (no backward compatibility) |
| Store namespace, `input` kind | `ioc.ce.security-detections.input` | `ioc.ce.radar.input` | renamed |
| Store namespace, `state` kind | `ioc.ce.security-detections.state` | `ioc.ce.radar.state` | renamed |
| Store namespace, `output` kind | `ioc.ce.security-detections.output` | `ioc.ce.radar.output` | renamed |
| Store namespace, `history` kind | `ioc.ce.security-detections.history` | `ioc.ce.radar.history` | renamed |
| Store key | session id | session id | kept |
| Settings prefix | `IOCCE_` | `IOCCE_` | kept |
| gRPC service | `ioc.ce.v1.CognitionEngine` | same | kept |
| CE type at registration | `DETECTIVE` | same | kept |
| Detector submodule | `ioc-governance-security-detections-techniques` | same | kept (separate project) |
| Repository and root compose project name | `ioc-governance-security-detections-ce` | same | kept (spec assumption) |
| API title | `IoC CE Security Detections` | `IoC RADAR` | renamed |

## Store item state transition at upgrade

```text
session running before upgrade
  old namespace items exist (not read, not written, not deleted)
  first round after upgrade: no saved state under ioc.ce.radar.state
    -> session restarts from its whole trace (same path as a discarded state)
    -> new input / state / output (and later history) items are written under ioc.ce.radar.*
```

Rules:

- Key is unchanged (the session id), so a reader moves from one namespace to another with no key change.
- The old namespaces are never written after the upgrade (spec FR-014).
- No schema change to any stored value.
