#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2]
TEMPLATE_PROTO = APP_DIR.parent / "ioc-scale-cf-demo-ce/template-ce/proto/ce.proto"


def test_generated_bindings_match_the_proto():
    result = subprocess.run(
        [sys.executable, str(APP_DIR / "scripts/generate_proto.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(not TEMPLATE_PROTO.exists(), reason="template CE submodule not checked out")
def test_proto_is_identical_to_the_template_contract():
    assert (APP_DIR / "proto/ce.proto").read_bytes() == TEMPLATE_PROTO.read_bytes()


def test_service_exposes_the_contract_operations():
    from ioc_ce_security_detections.generated import ce_pb2

    service = ce_pb2.DESCRIPTOR.services_by_name["CognitionEngine"]
    assert service.full_name == "ioc.ce.v1.CognitionEngine"
    assert {m.name for m in service.methods} == {"Evaluate", "GetInfo"}
