"""모드 고정 팔 이득의 시드 확장 점검(시드 1~4, 판정과 별개, 2026-12-07).

시드 0 모드 고정 비교(``s3_modelock.py``)에서 규칙이 고르지 않은 모드가 빨랐던 두 칸만 다시 잰다.

- 30% 손실(l30): RAH(H)는 모든 시간을 D 모드로 보내므로 H와 HD가 같다. 비교는 H 대 HR(R 고정)이다.
- sub-GHz(sg): H는 모든 시간을 R 모드로 보내므로 H와 HR이 같다. 비교는 H 대 HD(D 고정)다.

시드 0은 이 차이를 처음 찾은 시드이므로, 확인 판단의 주 대상은 시드 1~4(발견에 쓰지 않은 시드)이고 시드 0~4 합산은
보조로 둔다. 판단 기준은 실행 전에 ``docs/research/proposal/20261207_s3_modelock_seeds_protocol.md``에 고정했다.

계획 규칙: 동결 평가 계획 ``s3e_<팔>_<조건>_s0``(사전등록 ``phase2_freeze.plans.eval.shards``)의 설정을 그대로 두고
에피소드 시드만 바꾼다. 시드 교체 절차는 같은 조건의 H 동결 계획 ``s3e_H_<조건>_s<k>``를 H 시드 0 계획에서 다시 만들어
단위 이름이 모두 같은지로 먼저 검사한다. 단위 이름은 내용 해시라서 한 모델만 담은 계획도 같은 단위 이름을 낸다. 병렬
실행을 위해 (팔, 조건, 시드, 정책)마다 단일 모델 조각을 쓰고, 두 모델 계획의 단위 이름과 같은지 확인한다.

비교 규칙(``report``): 판정기와 같은 엔진(지도별 정책 x 시드 평균 D95의 지도 합 비, 지도 계열 층화 부트스트랩 B회, 같은
씨앗). H와 기존 팔은 본 평가 폴더(시드 0~4), 고정 팔 시드 0은 ``s3_modelock_20261207``, 시드 1~4는 이 실행 폴더에서 읽는다.

사용:
    python scripts/gen3/analysis/s3_modelock_seeds.py plans --eval-root outputs/gen3/s3_eval_20261204 \
        --out-root outputs/gen3/s3_modelock_seeds_20261207
    python scripts/gen3/analysis/s3_modelock_seeds.py report --eval-root outputs/gen3/s3_eval_20261204 \
        --seed0-root outputs/gen3/s3_modelock_20261207 --out-root outputs/gen3/s3_modelock_seeds_20261207
산출: ``<out-root>/seeds_manifest.json``, ``<out-root>/analysis/s3_modelock_seeds_report.json``
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import g3_decide as G3  # noqa: E402
import s3_describe as D  # noqa: E402

#: (고정 팔, 조건, H와 같은 고정 팔): 규칙이 고르지 않은 모드가 시드 0에서 빨랐던 두 칸
TARGETS: Tuple[Tuple[str, str, str], ...] = (("HR", "l30", "HD"), ("HD", "sg", "HR"))
NEW_SEEDS = (1, 2, 3, 4)
ALL_SEEDS = (0, 1, 2, 3, 4)
POLICIES = G3.POLICIES
BASELINES = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")
SLUG = {"R1": "R1", "R1+AB": "R1AB"}
# 계획 이름의 조건 약칭과 본 평가 기록(condition_arm)의 조건 이름
COND_NAME = {"l30": "loss30", "sg": "sub_ghz_lowrate"}


def _prereg() -> Dict[str, Any]:
    return G3.s3tune().load_prereg(None)


def _frozen_shards(prereg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {s["shard"]: s for s in ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval", {})
            .get("shards", [])}


def _frozen_plan(eval_root: Path, shards: Dict[str, Dict[str, Any]], name: str) -> Dict[str, Any]:
    if name not in shards:
        raise RuntimeError(f"{name} is not a frozen shard")
    path = eval_root / name / "plans" / f"{shards[name]['plan_id']}.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    if plan.get("plan_id") != shards[name]["plan_id"]:
        raise RuntimeError(f"plan id mismatch in {path}")
    return plan


def _remake(plan: Dict[str, Any], *, seeds: Sequence[int], models: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    from sim2d_gen3.experiment.levels import get_condition
    from sim2d_gen3.nbtools.benchmark import ModelSpec, make_plan
    custom = plan.get("custom_conditions") or {}
    conds = [get_condition(c["name"], custom) for c in plan["conditions"]]
    specs = [ModelSpec(**m) for m in plan["models"]]
    if models is not None:
        specs = [m for m in specs if m.label in set(models)]
    return make_plan(models=specs, conditions=conds, split=plan["split"], maps=list(plan["maps"]),
                     seeds=[int(s) for s in seeds], n_robots=int(plan["n_robots"]), horizon=int(plan["horizon"]),
                     spawn_mode=plan["spawn_mode"], map_profile=int(plan["map_profile"]),
                     target_coverage=float(plan["target_coverage"]), routing=plan["routing"],
                     suite_dir=plan.get("suite_dir"), custom_conditions=custom)


def _uids(plan: Dict[str, Any]) -> List[str]:
    return [u["unit_id"] for u in plan["units"]]


def make_plans(eval_root: Path, out_root: Path) -> Dict[str, Any]:
    from sim2d_gen3.nbtools.benchmark import write_plan
    if G3.TEST_PATH.search(str(out_root).replace("\\", "/")):
        raise RuntimeError(f"sealed split name in the path {out_root}")
    prereg = _prereg()
    shards = _frozen_shards(prereg)
    checks: List[str] = []
    out_shards: List[Dict[str, Any]] = []
    for arm, cond, _same in TARGETS:
        # (1) 설정 복원: 고정 팔 시드 0 계획을 그대로 다시 만든다
        frozen = _frozen_plan(eval_root, shards, f"s3e_{arm}_{cond}_s0")
        if _uids(_remake(frozen, seeds=frozen["seeds"])) != _uids(frozen):
            raise RuntimeError(f"settings of {arm}/{cond} are not reproduced from the frozen plan")
        checks.append(f"{arm}/{cond} s0 settings reproduced")
        # (2) 시드 교체 절차: H 시드 0 동결 계획에서 시드만 바꾼 계획이 H 시드 k 동결 계획과 같은가
        h0 = _frozen_plan(eval_root, shards, f"s3e_H_{cond}_s0")
        for s in NEW_SEEDS:
            hk = _frozen_plan(eval_root, shards, f"s3e_H_{cond}_s{s}")
            if _uids(_remake(h0, seeds=[s])) != _uids(hk):
                raise RuntimeError(f"seed replacement does not reproduce the frozen H plan of {cond} seed {s}")
        checks.append(f"H/{cond} seeds {list(NEW_SEEDS)} reproduced from the seed-0 plan")
        # (3) 시드 1~4 계획, 병렬 실행용 단일 모델 조각
        for s in NEW_SEEDS:
            full = _remake(frozen, seeds=[s])
            for model in POLICIES:
                one = _remake(frozen, seeds=[s], models=[model])
                want = [u["unit_id"] for u in full["units"] if u["model"] == model]
                if _uids(one) != want or len(want) != 1:
                    raise RuntimeError(f"single-model plan of {arm}/{cond}/s{s}/{model} differs from the full plan")
                name = f"s3e_{arm}_{cond}_s{s}_{SLUG[model]}"
                path = write_plan(one, out_root / name)
                out_shards.append({"shard": name, "arm": arm, "cond": cond, "seed": s, "model": model,
                                   "plan_id": one["plan_id"], "plan": f"{name}/plans/{path.name}",
                                   "unit_id": want[0], "full_plan_id": full["plan_id"]})
    manifest = {"rule": "settings of the frozen S3 eval plans s3e_<arm>_<cond>_s0 with the episode seed replaced by "
                        "1..4; seed replacement checked against the frozen H plans of the same condition; one model "
                        "per shard for parallel runs (unit ids are content hashes and equal those of the two-model "
                        "plan)",
                "targets": [{"arm": a, "cond": c, "equal_to_h": e} for a, c, e in TARGETS],
                "seeds": list(NEW_SEEDS), "eval_root": eval_root.name, "checks": checks, "shards": out_shards}
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "seeds_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    order = sorted(out_shards, key=lambda x: (x["cond"] != "l30", x["model"] != "R1", x["seed"]))
    (out_root / "shard_order.txt").write_text("".join(f"{x['shard']}\n" for x in order), encoding="utf-8",
                                              newline="\n")
    return manifest


def _rows_from_units(units_dir: Path, uid: str) -> List[Dict[str, Any]]:
    f = units_dir / f"{uid}.jsonl"
    if not f.is_file():
        return []
    return [D._row(json.loads(x)) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def _load(eval_root: Path, seed0_root: Path, out_root: Path, prereg: Dict[str, Any]):
    """data[arm][cond][policy] = 행 목록(시드 0~4). H와 기존 팔은 본 평가, 고정 팔은 시드 0 폴더와 이 실행 폴더."""
    plans = ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    data: Dict[str, Dict[str, Dict[str, List[Dict[str, Any]]]]] = defaultdict(lambda: defaultdict(dict))
    problems: List[str] = []
    for root in (eval_root, seed0_root):
        if G3.TEST_PATH.search(str(root).replace("\\", "/")):
            raise RuntimeError(f"sealed split name in the path {root}")
        recs, probs = G3.read_records(root, prereg)
        problems += [p.get("msg") for p in probs]
        for rec in recs:
            arm, cond = (arm_of.get(rec["unit"]["condition"]) or [None, None])
            if arm not in ("H", "HR", "HD") + BASELINES:
                continue
            if root == seed0_root and arm not in ("HR", "HD"):
                continue
            rows = [D._row(r) for r in rec["rows"] if isinstance(r, dict)]
            data[arm][cond].setdefault(rec["unit"]["model"], []).extend(rows)
    man = json.loads((out_root / "seeds_manifest.json").read_text(encoding="utf-8"))
    for s in man["shards"]:
        rows = _rows_from_units(out_root / s["shard"] / "results" / "units", s["unit_id"])
        if not rows:
            problems.append(f"missing {s['shard']}")
        data[s["arm"]][COND_NAME.get(s["cond"], s["cond"])].setdefault(s["model"], []).extend(rows)
    return data, problems, plans


def report(eval_root: Path, seed0_root: Path, out_root: Path, b: int = G3.B_DEFAULT) -> Dict[str, Any]:
    prereg = _prereg()
    data, problems, plans = _load(eval_root, seed0_root, out_root, prereg)
    G = G3.g2()
    maps = sorted((str(m), str(f)) for m, f in (plans.get("map_families") or {}).items())
    map_ids = [m for m, _ in maps]
    idx = G.bootstrap_indices([f for _, f in maps], b=b, seed=G3.SEED)
    d95: Dict[tuple, float] = {}
    for a, bc in data.items():
        for c, bp in bc.items():
            for p, rs in bp.items():
                for r in rs:
                    d95[(a, c, p, r["map_id"], r["seed"])] = r["d95"]

    def complete(arm: str, cond: str, seeds: Sequence[int], pols: Sequence[str] = POLICIES) -> bool:
        return all((arm, cond, p, m, s) in d95 for p in pols for m in map_ids for s in seeds)

    def vals(arm: str, cond: str, seeds: Sequence[int], pols: Sequence[str] = POLICIES) -> np.ndarray:
        return np.array([np.mean([d95[(arm, cond, p, m, s)] for p in pols for s in seeds]) for m in map_ids])

    def cmp(a: str, bb: str, cond: str, seeds: Sequence[int], pols: Sequence[str] = POLICIES) -> Dict[str, Any]:
        pt, dr = G.ratio_draws(vals(a, cond, seeds, pols), vals(bb, cond, seeds, pols), idx)
        lo, hi = float(G.quantile_with_inf(dr, 0.025)), float(G.quantile_with_inf(dr, 0.975))
        return {"point": float(pt), "ci": [lo, hi]}

    def rows_for(arm: str, cond: str, seeds: Sequence[int]) -> Dict[str, List[Dict[str, Any]]]:
        return {p: [r for r in data[arm][cond].get(p, []) if r["seed"] in seeds] for p in POLICIES}

    sets = {"seeds_1_4": NEW_SEEDS, "seeds_0_4": ALL_SEEDS, "seed_0": (0,)}
    out: Dict[str, Any] = {"scope": "개발 세트(val_v2) 기술 점검, 판정과 별개. 주 대상은 시드 1~4(발견에 쓰지 않은 시드)",
                           "eval_root": eval_root.name, "seed0_root": seed0_root.name, "out_root": out_root.name,
                           "bootstrap_b": b, "problems": problems, "targets": {}}
    for arm, short, same in TARGETS:
        cond = COND_NAME[short]
        t: Dict[str, Any] = {"locked_arm": arm, "equal_to_h": same, "condition": cond, "sets": {}}
        for key, seeds in sets.items():
            if not (complete("H", cond, seeds) and complete(arm, cond, seeds)):
                t["sets"][key] = {"complete": False}
                continue
            row: Dict[str, Any] = {"complete": True}
            row["h_over_locked"] = cmp("H", arm, cond, seeds)
            row["h_over_locked_per_policy"] = {p: cmp("H", arm, cond, seeds, (p,))["point"] for p in POLICIES}
            row["h_over_locked_per_seed"] = {str(s): cmp("H", arm, cond, (s,))["point"] for s in seeds}
            ci = row["h_over_locked"]["ci"]
            row["confirmed"] = bool(ci[0] > 1.0 and all(v > 1.0 for v in row["h_over_locked_per_policy"].values()))
            row["summary"] = {a: D.summarize(rows_for(a, cond, seeds)) for a in ("H", arm)
                              if complete(a, cond, seeds)}
            # 기존 팔과의 비(고정 팔/기존 팔), 조건마다 가장 빠른 기존 팔 포함
            base = [x for x in BASELINES if complete(x, cond, seeds)]
            row["locked_vs"] = {x: cmp(arm, x, cond, seeds) for x in base}
            row["h_vs"] = {x: cmp("H", x, cond, seeds) for x in base}
            if base:
                fb = min(base, key=lambda x: float(np.sum(vals(x, cond, seeds))))
                row["fastest_baseline"] = fb
            for x in base:
                row["summary"][x] = D.summarize(rows_for(x, cond, seeds))
            gen = {a: (row["summary"].get(a) or {}).get("mb") for a in ("H", arm, "CUR")}
            if all(v for v in gen.values()):
                row["bytes"] = {"locked_over_h": gen[arm] / gen["H"], "locked_over_cap": gen[arm] / gen["CUR"],
                                "h_over_cap": gen["H"] / gen["CUR"]}
            t["sets"][key] = row
        out["targets"][short] = t
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 mode-locked arms, seeds 1-4 check of the two seed-0 gains")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("plans")
    p1.add_argument("--eval-root", required=True)
    p1.add_argument("--out-root", required=True)
    p2 = sub.add_parser("report")
    p2.add_argument("--eval-root", required=True)
    p2.add_argument("--seed0-root", required=True)
    p2.add_argument("--out-root", required=True)
    p2.add_argument("--b", type=int, default=G3.B_DEFAULT)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    out_root = Path(a.out_root).expanduser()
    if a.cmd == "plans":
        man = make_plans(Path(a.eval_root).expanduser(), out_root)
        for c in man["checks"]:
            print("check:", c)
        print(f"shards {len(man['shards'])}")
        return 0
    res = report(Path(a.eval_root).expanduser(), Path(a.seed0_root).expanduser(), out_root, b=a.b)
    path = out_root / "analysis" / "s3_modelock_seeds_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for cond, t in res["targets"].items():
        for key, row in t["sets"].items():
            if not row.get("complete"):
                print(f"{cond} {key}: incomplete")
                continue
            h = row["h_over_locked"]
            print(f"{cond} {key}: H/{t['locked_arm']} {h['point']:.3f} [{h['ci'][0]:.3f}, {h['ci'][1]:.3f}] "
                  f"per policy {row['h_over_locked_per_policy']} confirmed={row['confirmed']}")
    if res["problems"]:
        print("problems:", res["problems"][:5])
    print(f"report: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
