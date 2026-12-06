"""S3 일곱 주 팔을 조정과 개발 평가에 쓰지 않은 train_v2 지도에서 다시 재는 기술 점검(판정과 별개).

TMC 원고 독립 감사(2026-12-07)의 W4(개발 지도 반복 사용)에 대한 보강 실험이다. G3 판정은 다시 하지 않으며, 결과는 원고의
보충 표와 노트북 04의 13절에만 쓴다.

지도 규칙(실행 전 고정): 평가 실행기는 분할의 ``map_id`` 정렬 앞 N장만 받는다(``run_benchmark.check_maps``). 그래서 train_v2
정렬 앞 ``6 + K``장(기본 K = 12, 모두 공장 계열)을 돌리고, 조정에 쓴 앞 6장(사전등록 ``tuning.maps``)을 뺀 K장만 비교에
쓴다. 이 K장은 조정과 개발 평가(val_v2 30장) 어디에도 쓰이지 않았다. 조정 6장의 결과는 참고로만 따로 둔다. 봉인 분할
(test_*)은 읽지 않는다.

설정 규칙: 동결 평가 계획(``s3_eval_20261204/s3e_<팔>_<조건>_s0/plans/<사전등록 계획 번호>.json``)의 조건, 모델, 팀, 지평,
배치, 경로를 그대로 쓰고 분할과 지도만 바꾼다(조각 49개). ``plans``는 원래 지도를 넣어 다시 만든 단위 이름이 동결 계획과
같은지 먼저 확인한다(설정 복원 검사).

비교 규칙(``report``): 판정기와 같은 엔진(지도별 정책 x 시드 평균 D95의 지도 합 비, 지도 부트스트랩 B회, 같은 씨앗. 지도가
한 계열이라 층화는 한 층이다)과 원고 원장(``tools/ledger_s3.py``)과 같은 기술 통계(CAP 정규화 비로 잰 조건별 최속 팔 대비
부족분).

사용:
    python scripts/gen3/analysis/s3_unseen.py plans --eval-root outputs/gen3/s3_eval_20261204 \
        --out-root outputs/gen3/s3_unseen_20261207
    python scripts/gen3/analysis/s3_unseen.py report --out-root outputs/gen3/s3_unseen_20261207
산출: ``<out-root>/analysis/s3_unseen_report.json``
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
ROOT = HERE.parents[2]
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import g3_decide as G3  # noqa: E402
import s3_describe as D  # noqa: E402

MAIN_ARMS = ("H", "CUR", "TCP", "DDS", "E2E", "RP", "RS")
ALLPAIRS = ("CUR", "TCP", "DDS", "E2E")
RELAYS = ("RP", "RS")
CONDS = ("r4", "r5", "l30", "sg", "cl", "w24", "w5")
CAP_CONDS = ("r4", "sg")
SPLIT = "train_v2"
SEEDS = (0,)
POLICIES = ("R1", "R1+AB")


def run_and_unseen_maps(k: int) -> Dict[str, Any]:
    """실행 지도(실행기 규칙의 train_v2 앞 6 + k장)와 비교 지도(조정 6장을 뺀 k장, 계열 포함)."""
    import importlib.util
    from sim2d_gen3.map_suite import load_suite_catalog
    spec = importlib.util.spec_from_file_location("_eval_suite_ro", ROOT / "scripts" / "gen3" / "eval_suite.py")
    es = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(es)
    prereg = G3.s3tune().load_prereg(None)
    tuning = list(((prereg.get("tuning") or {}).get("maps") or {}).get("ids") or [])
    if len(tuning) != 6:
        raise RuntimeError(f"expected 6 tuning maps in the prereg, found {len(tuning)}")
    run = list(es.Suite(es._default_suite(), SPLIT, 16, len(tuning) + int(k)).ids)
    if run[:len(tuning)] != tuning:
        raise RuntimeError("the first train_v2 maps are not the tuning maps")
    cat = load_suite_catalog()
    val = set(cat.ids("val_v2"))
    unseen = [m for m in run if m not in set(tuning)]
    if len(unseen) != int(k) or any(m in val for m in unseen):
        raise RuntimeError("unseen maps are not disjoint from tuning and val_v2")
    return {"run": run, "tuning": tuning, "unseen": unseen,
            "family": {m: str(cat.records[m].get("family")) for m in run}}


def _frozen_plan(eval_root: Path, arm: str, cond: str) -> Dict[str, Any]:
    """사전등록 ``phase2_freeze.plans.eval.shards``의 계획 번호로 고른 동결 계획(폴더에 옛 계획이 함께 있을 수 있다)."""
    prereg = G3.s3tune().load_prereg(None)
    shards = {s["shard"]: s for s in ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval", {})
              .get("shards", [])}
    name = f"s3e_{arm}_{cond}_s0"
    if name not in shards:
        raise RuntimeError(f"{name} is not a frozen shard")
    path = eval_root / name / "plans" / f"{shards[name]['plan_id']}.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("plan_id") != shards[name]["plan_id"]:
        raise RuntimeError(f"plan id mismatch in {path}")
    return plan


def _remake(plan: Dict[str, Any], *, split: str, maps: Sequence[str]) -> Dict[str, Any]:
    from sim2d_gen3.experiment.levels import get_condition
    from sim2d_gen3.nbtools.benchmark import ModelSpec, make_plan
    custom = plan.get("custom_conditions") or {}
    conds = [get_condition(c["name"], custom) for c in plan["conditions"]]
    models = [ModelSpec(**m) for m in plan["models"]]
    return make_plan(models=models, conditions=conds, split=split, maps=list(maps), seeds=list(plan["seeds"]),
                     n_robots=int(plan["n_robots"]), horizon=int(plan["horizon"]), spawn_mode=plan["spawn_mode"],
                     map_profile=int(plan["map_profile"]), target_coverage=float(plan["target_coverage"]),
                     routing=plan["routing"], suite_dir=plan.get("suite_dir"), custom_conditions=custom)


def make_plans(eval_root: Path, out_root: Path, k: int) -> Dict[str, Any]:
    from sim2d_gen3.nbtools.benchmark import write_plan
    if G3.TEST_PATH.search(str(out_root).replace("\\", "/")):
        raise RuntimeError(f"sealed split name in the path {out_root}")
    maps = run_and_unseen_maps(k)
    shards = []
    for arm in MAIN_ARMS:
        for cond in CONDS:
            frozen = _frozen_plan(eval_root, arm, cond)
            check = _remake(frozen, split=frozen["split"], maps=frozen["maps"])
            if [u["unit_id"] for u in check["units"]] != [u["unit_id"] for u in frozen["units"]]:
                raise RuntimeError(f"settings of {arm}/{cond} are not reproduced from the frozen plan")
            plan = _remake(frozen, split=SPLIT, maps=maps["run"])
            name = f"s3u_{arm}_{cond}"
            path = write_plan(plan, out_root / name)
            shards.append({"shard": name, "arm": arm, "cond": cond, "plan_id": plan["plan_id"],
                           "plan": f"{name}/plans/{path.name}",
                           "units": {u["unit_id"]: u["model"] for u in plan["units"]}})
    manifest = {"rule": f"train_v2 map_id sorted, first {len(maps['run'])} (the runner takes the first N maps of a "
                        f"split); the first 6 are the S3 tuning maps and are left out of the comparison, the other "
                        f"{k} are used; seeds {list(SEEDS)}; settings copied from the frozen S3 eval plans (unit ids "
                        "reproduced before the split and maps were replaced)",
                "split": SPLIT, "maps": maps, "eval_root": eval_root.name, "shards": shards}
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "unseen_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    return manifest


def _load_rows(out_root: Path) -> Dict[str, Dict[str, Dict[str, List[Dict[str, Any]]]]]:
    man = json.loads((out_root / "unseen_manifest.json").read_text(encoding="utf-8"))
    data: Dict[str, Dict[str, Dict[str, List[Dict[str, Any]]]]] = defaultdict(lambda: defaultdict(dict))
    for s in man["shards"]:
        units = out_root / s["shard"] / "results" / "units"
        for uid, model in s["units"].items():
            f = units / f"{uid}.jsonl"
            if not f.is_file():
                continue
            rows = [D._row(json.loads(x)) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
            rows = [r for r in rows if r["seed"] in SEEDS]
            data[s["arm"]][s["cond"]].setdefault(model, []).extend(rows)
    return data


def report(out_root: Path, b: int = G3.B_DEFAULT, which: str = "unseen") -> Dict[str, Any]:
    """``which``: ``unseen``(비교 지도 K장) 또는 ``tuning``(조정 6장, 참고)."""
    man = json.loads((out_root / "unseen_manifest.json").read_text(encoding="utf-8"))
    keep = set(man["maps"][which])
    data = _load_rows(out_root)
    for bc in data.values():
        for bp in bc.values():
            for p in list(bp):
                bp[p] = [r for r in bp[p] if r["map_id"] in keep]
    maps = sorted((m, man["maps"]["family"][m]) for m in keep)
    map_ids = [m for m, _ in maps]
    G = G3.g2()
    idx = G.bootstrap_indices([f for _, f in maps], b=b, seed=G3.SEED)
    d95 = {(a, c, p, r["map_id"], r["seed"]): r["d95"]
           for a, bc in data.items() for c, bp in bc.items() for p, rs in bp.items() for r in rs}

    def complete(arm: str, cond: str) -> bool:
        return all((arm, cond, p, m, s) in d95 for p in POLICIES for m in map_ids for s in SEEDS)

    def vals(arm: str, cond: str, pols: Sequence[str] = POLICIES) -> np.ndarray:
        return np.array([np.mean([d95[(arm, cond, p, m, s)] for p in pols for s in SEEDS]) for m in map_ids])

    def cmp(a: str, bb: str, cond: str, pols: Sequence[str] = POLICIES) -> Dict[str, Any]:
        pt, dr = G.ratio_draws(vals(a, cond, pols), vals(bb, cond, pols), idx)
        lo, hi = float(G.quantile_with_inf(dr, 0.025)), float(G.quantile_with_inf(dr, 0.975))
        return {"point": float(pt), "ci": [lo, hi],
                "label": "H faster" if hi < 1.0 else ("H slower" if lo > 1.0 else "not distinguished")}

    scope = ("train_v2 지도(조정·개발 평가 밖) 기술 점검" if which == "unseen" else "train_v2 조정 지도(참고)")
    out: Dict[str, Any] = {"scope": f"{scope}, 시드 0, 판정과 별개", "which": which, "maps": map_ids,
                           "bootstrap_b": b, "conditions": {}}
    gaps: Dict[str, List] = {a: [] for a in MAIN_ARMS}
    for cond in CONDS:
        row: Dict[str, Any] = {"summary": {}, "H_vs": {}, "H_vs_per_policy": {}, "complete": []}
        for a in MAIN_ARMS:
            if cond in data.get(a, {}):
                row["summary"][a] = D.summarize(data[a][cond])
        have = [a for a in MAIN_ARMS if complete(a, cond)]
        row["complete"] = have
        if "H" in have:
            for a in have:
                if a != "H":
                    row["H_vs"][a] = cmp("H", a, cond)
                    row["H_vs_per_policy"][a] = {p: cmp("H", a, cond, (p,))["point"] for p in POLICIES}
        if len(have) == len(MAIN_ARMS):
            cur = float(np.sum(vals("CUR", cond)))
            r = {a: float(np.sum(vals(a, cond))) / cur for a in MAIN_ARMS}
            lo = min(r.values())
            row["gap_to_fastest_pct"] = {a: (r[a] / lo - 1.0) * 100.0 for a in MAIN_ARMS}
            row["fastest"] = min(r, key=r.get)
            for a in MAIN_ARMS:
                gaps[a].append(row["gap_to_fastest_pct"][a])
        out["conditions"][cond] = row
    if all(len(v) == len(CONDS) for v in gaps.values()):
        worst = {a: max(v) for a, v in gaps.items()}
        out["worst_gap_pct"] = worst
        out["gap_h"] = worst["H"]
        out["gap_allpairs_min"] = min(worst[a] for a in ALLPAIRS)
        out["gap_relay_min"] = min(worst[a] for a in RELAYS)
    cg = [(1.0 - out["conditions"][c]["H_vs"][a]["point"]) * 100.0 for c in CAP_CONDS for a in ALLPAIRS
          if a in out["conditions"][c]["H_vs"]]
    if cg:
        out["capgain_min"], out["capgain_max"] = min(cg), max(cg)
    l30 = out["conditions"]["l30"]["H_vs"].get("CUR")
    if l30:
        out["gain_cur_l30"] = (1.0 - l30["point"]) * 100.0
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 main arms on train_v2 maps outside tuning and development")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("plans")
    p1.add_argument("--eval-root", required=True)
    p1.add_argument("--out-root", required=True)
    p1.add_argument("--k", type=int, default=12)
    p2 = sub.add_parser("report")
    p2.add_argument("--out-root", required=True)
    p2.add_argument("--b", type=int, default=G3.B_DEFAULT)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    out_root = Path(a.out_root).expanduser()
    if a.cmd == "plans":
        man = make_plans(Path(a.eval_root).expanduser(), out_root, a.k)
        print(f"shards {len(man['shards'])}, run maps {len(man['maps']['run'])}, unseen {len(man['maps']['unseen'])}")
        print("unseen", man["maps"]["unseen"][0], "...", man["maps"]["unseen"][-1])
        return 0
    res = {w: report(out_root, b=a.b, which=w) for w in ("unseen", "tuning")}
    path = out_root / "analysis" / "s3_unseen_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for w, r in res.items():
        print(f"== {w} ({len(r['maps'])} maps)")
        for cond, row in r["conditions"].items():
            cells = ", ".join(f"H/{k} {v['point']:.3f}" for k, v in row["H_vs"].items())
            print(f"{cond}: complete {len(row['complete'])}/7; {cells}")
        for k in ("gap_h", "gap_allpairs_min", "gap_relay_min", "capgain_min", "capgain_max", "gain_cur_l30"):
            if k in r:
                print(f"{k}: {r[k]:.1f}")
    print(f"report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
