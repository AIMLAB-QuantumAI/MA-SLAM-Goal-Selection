"""S3 모드 고정 팔(HR: 중계 모드 R 고정, HD: 직접 모드 D 고정)과 하이브리드 H의 비교(사전등록 8.2절 표, 판정과 별개).

모드 고정 팔 14조각(우선순위 3, 시드 0)은 본 평가 대기열에서 시작 18시간 규칙으로 건너뛰었다. 이 스크립트는 같은 동결
계획 파일로 따로 실행한 결과 폴더(``--modelock-root``)와 본 평가 폴더(``--eval-root``)를 함께 읽는다. G3 판정은 다시 계산해
쓰지 않으며(본 평가 폴더의 ``g3_report.json`` 그대로), 이 출력은 원고의 모드 비교 표와 노트북 04의 13절에만 쓴다.

비교 규칙은 판정기와 같다: 지도별(정책 x 시드 0) 평균 D95의 지도 합 비, 지도 계열 층화 부트스트랩 B회, 같은 씨앗.
``H_vs``는 H/고정 팔(1보다 작으면 하이브리드가 빠름), ``judge_mode_lock``은 판정기의 표(고정 팔/H)를 그대로 옮긴 것이다.
``best_fixed``는 조건마다 평균 D95가 작은 고정 모드를 결과를 본 뒤 고른 사후 비교라 기술용이다.

사용:
    python scripts/gen3/analysis/s3_modelock.py --eval-root outputs/gen3/s3_eval_20261204 \
        --modelock-root outputs/gen3/s3_modelock_20261207
산출: ``<modelock-root>/analysis/s3_modelock_report.json``
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import g3_decide as G3  # noqa: E402
import s3_describe as D  # noqa: E402

ARMS = ("H", "HR", "HD")
SEEDS = (0,)
#: 고정 팔과 기존 팔의 비교(감사 W6, 기술용, 비는 고정 팔/기존 팔, 시드 0). 구성요소를 맞춘 짝은 HR과 이웃 중계 구조가 같은
#: NR(RP)·NR+S(RS), HD와 같은 TCP형 전송을 쓰는 TCP다. 조건마다 가장 빠른 기존 팔과의 비교를 위해 여섯 기존 팔 모두와 비교한다.
BASELINES = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")
MATCHED = {"HR": BASELINES, "HD": BASELINES}


def _records(root: Path, prereg: Dict[str, Any]):
    if G3.TEST_PATH.search(str(root).replace("\\", "/")):
        raise RuntimeError(f"sealed split name in the path {root}")
    return G3.read_records(root, prereg)


def report(eval_root: Path, modelock_root: Path, prereg_path: Optional[Path] = None, b: int = G3.B_DEFAULT
           ) -> Dict[str, Any]:
    prereg = G3.s3tune().load_prereg(prereg_path)
    plans = ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    rec_e, prob_e = _records(eval_root, prereg)
    rec_m, prob_m = _records(modelock_root, prereg)
    src = G3.s3queue().source_problems(prereg)
    judged = G3.judge_records(rec_e + rec_m, prereg, out_root=str(modelock_root), source_problems=src,
                              load_problems=prob_e + prob_m, b=b)

    data: Dict[str, Dict[str, Dict[str, List[Dict[str, Any]]]]] = defaultdict(lambda: defaultdict(dict))
    for rec in rec_e + rec_m:
        arm, cond = (arm_of.get(rec["unit"]["condition"]) or [None, None])
        if arm not in ARMS and arm not in {b for v in MATCHED.values() for b in v}:
            continue
        rows = [D._row(r) for r in rec["rows"] if isinstance(r, dict) and int(r.get("seed", -1)) in SEEDS]
        data[arm][cond].setdefault(rec["unit"]["model"], []).extend(rows)

    G = G3.g2()
    maps = sorted((str(m), str(f)) for m, f in (plans.get("map_families") or {}).items())
    map_ids = [m for m, _ in maps]
    idx = G.bootstrap_indices([f for _, f in maps], b=b, seed=G3.SEED)
    d95 = {(a, c, p, r["map_id"], r["seed"]): r["d95"]
           for a, bc in data.items() for c, bp in bc.items() for p, rs in bp.items() for r in rs}

    def complete(arm: str, cond: str, pols: Sequence[str]) -> bool:
        return all((arm, cond, p, m, s) in d95 for p in pols for m in map_ids for s in SEEDS)

    def vals(arm: str, cond: str, pols: Sequence[str]) -> np.ndarray:
        return np.array([np.mean([d95[(arm, cond, p, m, s)] for p in pols for s in SEEDS]) for m in map_ids])

    def cmp(a: str, bb: str, cond: str, pols: Sequence[str]) -> Dict[str, Any]:
        pt, dr = G.ratio_draws(vals(a, cond, pols), vals(bb, cond, pols), idx)
        lo, hi = float(G.quantile_with_inf(dr, 0.025)), float(G.quantile_with_inf(dr, 0.975))
        return {"point": float(pt), "ci": [lo, hi],
                "label": "H faster" if hi < 1.0 else ("H slower" if lo > 1.0 else "not distinguished")}

    conds = list(prereg["evaluation"]["conditions"])
    out: Dict[str, Any] = {
        "scope": "개발 세트(val_v2) 기술 비교, 시드 0, 판정과 별개(사전등록 8.2절 표)",
        "eval_root": eval_root.name, "modelock_root": modelock_root.name, "bootstrap_b": b,
        "source_problems": list(src), "load_problems": [p.get("msg") for p in prob_e + prob_m],
        "judge_mode_lock": judged.get("cells", {}).get("mode_lock", {}),
        "judge_state_unchanged_note": "G3 상태는 본 평가 폴더의 g3_report.json을 따른다",
        "conditions": {},
    }
    for cond in conds:
        row: Dict[str, Any] = {"summary": {}, "H_vs": {}, "H_vs_per_policy": {}}
        for a in ARMS:
            if cond in data.get(a, {}):
                row["summary"][a] = D.summarize(data[a][cond])
        have = [a for a in ARMS if complete(a, cond, G3.POLICIES)]
        if "H" in have:
            for a in have:
                if a == "H":
                    continue
                row["H_vs"][a] = cmp("H", a, cond, G3.POLICIES)
                row["H_vs_per_policy"][a] = {p: cmp("H", a, cond, (p,))["point"] for p in G3.POLICIES}
            fixed = [a for a in ("HR", "HD") if a in have]
            if fixed:
                best = min(fixed, key=lambda a: float(np.mean(vals(a, cond, G3.POLICIES))))
                row["best_fixed"] = {"arm": best, **cmp("H", best, cond, G3.POLICIES)}
        row["matched"] = {}
        for a, others in MATCHED.items():
            if not complete(a, cond, G3.POLICIES):
                continue
            for bb in others:
                if complete(bb, cond, G3.POLICIES):
                    c = cmp(a, bb, cond, G3.POLICIES)
                    c["label"] = c["label"].replace("H ", f"{a} ", 1)
                    row["matched"][f"{a}|{bb}"] = c
        # 조건마다 평균 D95가 가장 작은 기존 팔(시드 0)과 H, HR, HD의 비(사후 선택이라 기술용)
        base = [bb for bb in BASELINES if complete(bb, cond, G3.POLICIES)]
        if len(base) == len(BASELINES):
            fb = min(base, key=lambda x: float(np.mean(vals(x, cond, G3.POLICIES))))
            row["fastest_baseline"] = {"arm": fb}
            for a in ("H", "HR", "HD"):
                if complete(a, cond, G3.POLICIES):
                    c = cmp(a, fb, cond, G3.POLICIES)
                    c["label"] = c["label"].replace("H ", f"{a} ", 1)
                    row["fastest_baseline"][a] = c
        row["complete"] = have
        out["conditions"][cond] = row
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 mode-locked arms against the hybrid (prereg section 8.2 table)")
    ap.add_argument("--eval-root", required=True)
    ap.add_argument("--modelock-root", required=True)
    ap.add_argument("--prereg", default=None)
    ap.add_argument("--b", type=int, default=G3.B_DEFAULT)
    ap.add_argument("--out", default=None, help="default <modelock-root>/analysis/s3_modelock_report.json")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ml = Path(a.modelock_root).expanduser()
    res = report(Path(a.eval_root).expanduser(), ml, Path(a.prereg) if a.prereg else None, b=a.b)
    out = Path(a.out) if a.out else ml / "analysis" / "s3_modelock_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for cond, row in res["conditions"].items():
        cells = ", ".join(f"H/{k} {v['point']:.3f} [{v['ci'][0]:.3f}, {v['ci'][1]:.3f}]" for k, v in row["H_vs"].items())
        print(f"{cond}: {cells or 'incomplete'}")
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
