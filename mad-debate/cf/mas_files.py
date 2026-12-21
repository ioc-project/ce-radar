#!/usr/bin/env python3
# Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
# SPDX-License-Identifier: Apache-2.0
"""Write the file that needs the MAS id CF issued when cf/mas.json was registered.

    make cf-files      (from mad-debate/)

.local/identities.json        the canonical identities of the proxy (OpenShell, project mad-debate)
.local/identities-envoy.json  the same for the Envoy deployment (project mad-debate-envoy)
                              Compose service -> agent id; a reference names its Compose project

It is specific to one CF stack, so it is generated, in git-ignored .local/.
Environment: MGMT_URL (management API, default http://localhost:9000).
"""
import json
import os
import urllib.request

MGMT_URL = os.environ.get("MGMT_URL", "http://localhost:9000")
PROJECTS = {"identities.json": "mad-debate",  # name in app/compose.yaml
            "identities-envoy.json": "mad-debate-envoy"}  # name in proxy/compose.envoy.yaml
LLM_SETTING = "OPENAI_BASE_URL"  # the connection setting that points at the model


def get(path: str) -> dict:
    with urllib.request.urlopen(MGMT_URL + path, timeout=10) as response:
        return json.load(response)


def write(path: str, value: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as out:
        json.dump(value, out, indent=2)
        out.write("\n")
    print(f"wrote {path}")


declaration = json.load(open("cf/mas.json"))
members = [a["agent_id"] for a in declaration["agents"]]
llm = "llm"
workloads = [m for m in members if m != llm]

workspace = next(w["id"] for w in get("/api/workspaces")["workspaces"] if w["name"] == "Default Workspace")
base = f"/api/workspaces/{workspace}/multi-agentic-systems"
found = [s for s in get(base)["systems"] if s["name"] == declaration["name"]]
if len(found) != 1:
    raise SystemExit(f"expected one MAS named {declaration['name']!r}, found {len(found)}: make stack-mas-onboard first")
mas_id = found[0]["id"]
registered = {a["agent_id"] for a in get(f"{base}/{mas_id}")["agents"]}
if registered != set(members):
    raise SystemExit(f"CF has {sorted(registered)}, cf/mas.json has {sorted(members)}: MAS_UPDATE=1 make stack-mas-onboard")

for name, project in PROJECTS.items():
    write(f".local/{name}", {
        "workspace": "default",
        "mas_id": mas_id,
        "workloads": [{"workload_ref": f"compose:{project}/service:{m}", "kind": "agent", "agent_id": m}
                      for m in workloads],
        "external_destinations": [{"setting": LLM_SETTING, "agent_id": llm}],
    })
