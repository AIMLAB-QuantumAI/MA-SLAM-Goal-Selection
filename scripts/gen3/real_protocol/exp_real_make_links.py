"""조건별 링크 값(``LinkParams``)을 JSON으로 쓴다(시뮬레이터 환경에서 실행). 실제 스택 재생기는 이 파일만 읽는다."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib_real_conditions import CONDITIONS, condition_link  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = {}
    for name in CONDITIONS:
        profile, state, params, overrides = condition_link(name)
        out[name] = {"params": asdict(params), "profile": profile.name, "protocol_overrides": overrides,
                     "snr_db": float(state.snr_db[0, 1]), "distance_m": float(state.dist_m[0, 1]),
                     "walls": int(state.n_walls[0, 1])}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
