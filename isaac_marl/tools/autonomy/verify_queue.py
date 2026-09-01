#!/usr/bin/env python3
"""Independent entry point for the persistent active-exploration queue verifier."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from queue_cli import QueueError, default_repo_root, paths_for, verify_disk


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=default_repo_root())
    args = parser.parse_args()
    try:
        result = verify_disk(paths_for(args.root))
    except QueueError as exc:
        print(json.dumps({"verified": False, "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps({"verified": True, **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

