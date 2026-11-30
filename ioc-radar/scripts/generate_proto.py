#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Regenerate the CE gRPC bindings in src/ioc_radar/generated.

Run from anywhere: ``uv run python scripts/generate_proto.py``. With ``--check`` nothing is
written and the exit status is non-zero if a generated file is missing or stale.
"""

import argparse
import tempfile
from pathlib import Path

import grpc_tools
from grpc_tools import protoc

ROOT = Path(__file__).resolve().parents[1]
LICENSE_HEADER = (
    "#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates\n"
    "#  SPDX-License-Identifier: Apache-2.0\n"
)
TARGET = ROOT / "src" / "ioc_radar" / "generated"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the bindings are stale")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary)
        result = protoc.main(
            [
                "grpc_tools.protoc",
                f"-I{ROOT / 'proto'}",
                f"-I{Path(grpc_tools.__file__).parent / '_proto'}",
                f"--python_out={output}",
                f"--grpc_python_out={output}",
                str(ROOT / "proto" / "ce.proto"),
            ]
        )
        if result:
            return result
        for generated in sorted(output.glob("*.py")):
            text = generated.read_text().replace(
                "import ce_pb2 as ce__pb2", "from . import ce_pb2 as ce__pb2"
            )
            # The notice goes after a coding line (which must stay in the first two lines).
            first, _, rest = text.partition("\n")
            if "coding" in first:
                text = f"{first}\n{LICENSE_HEADER}{rest}"
            else:
                text = LICENSE_HEADER + text
            target = TARGET / generated.name
            if args.check:
                if not target.exists() or target.read_text() != text:
                    print(f"{target} is stale; run scripts/generate_proto.py")
                    return 1
            else:
                target.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
