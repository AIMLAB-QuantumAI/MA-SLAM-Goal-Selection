"""명령줄: ``python -m sim2d_gen2.experiment.cli <명령>``.

- ``list-presets``
- ``show <preset> [--set a.b=v ...] [--markdown] [--json]``
- ``validate <spec.json 또는 matrix.json> [--check-files]``
- ``matrix <factors.json> --out <폴더> [--base <preset>] [--mode one_at_a_time|full_factorial|explicit]``
- ``check-registry [--import-modules]``

파일은 ``--out``이 가리키는 곳에만 쓴다(기본값 없음). ``--set``의 값은 JSON으로 읽고, 실패하면 문자열로 쓴다.
콘솔이 cp949여도 깨지지 않도록 출력은 UTF-8로 다시 연다.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import presets as _presets
from . import registry as _registry
from .fairness import validate
from .matrix import ArmMatrix, build_matrix
from .spec import ExperimentSpec


def _parse_set(items: List[str]) -> dict:
    out = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit(f"--set 형식은 경로=값이다: {item!r}")
        k, v = item.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def _utf8_stdout() -> None:
    if hasattr(sys.stdout, "buffer") and (sys.stdout.encoding or "").lower() not in ("utf-8", "utf8"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")


def main(argv: Optional[List[str]] = None) -> int:
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="python -m sim2d_gen2.experiment.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list-presets")
    p = sub.add_parser("show")
    p.add_argument("preset")
    p.add_argument("--set", action="append", default=[])
    p.add_argument("--markdown", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("validate")
    p.add_argument("path")
    p.add_argument("--check-files", action="store_true")
    p = sub.add_parser("matrix")
    p.add_argument("factors")
    p.add_argument("--out", required=True)
    p.add_argument("--base", default="b0_nominal")
    p.add_argument("--mode", default="one_at_a_time", choices=("one_at_a_time", "full_factorial", "explicit"))
    p = sub.add_parser("check-registry")
    p.add_argument("--import-modules", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "list-presets":
        for row in _presets.list_presets():
            print(f"{row['name']:28s} {row['description']}")
        return 0
    if a.cmd == "show":
        spec = ExperimentSpec.preset(a.preset).with_(_parse_set(a.set))
        print(spec.to_json() if a.json else spec.describe(markdown=a.markdown))
        return 0
    if a.cmd == "validate":
        data = json.loads(Path(a.path).read_text(encoding="utf-8"))
        obj = ArmMatrix.from_dict(data) if "arms" in data else ExperimentSpec.from_dict(data)
        rep = validate(obj, check_files=a.check_files)
        print(rep)
        return 0 if rep.ok else 1
    if a.cmd == "matrix":
        factors = json.loads(Path(a.factors).read_text(encoding="utf-8"))
        m = build_matrix(ExperimentSpec.preset(a.base), factors, mode=a.mode)
        path = m.save(a.out)
        rep = m.validate()
        print(m.to_table(as_pandas=False))
        print(rep)
        print(f"saved: {path}")
        return 0 if rep.ok else 1
    if a.cmd == "check-registry":
        findings = _registry.check_registry(import_modules=a.import_modules)
        for row in _registry.status_table():
            print(f"{str(row['plan_id']):6s} {row['name']:28s} {row['slot']:22s} {row['status']:12s} {row['info_class']}")
        for f in findings:
            print(f"{f.severity:7s} {f.check_id}: {f.message}")
        return 1 if any(f.severity == "error" for f in findings) else 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
