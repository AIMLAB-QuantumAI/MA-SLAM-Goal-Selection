"""Gen.3.8 0단계 신호 시운전(`docs/research/proposal/20261207_gen38_prereg.md` 6.2절). 판정과 선택에 쓰지 않는다.

``run``: train_v2 앞 2장 x 시드 0 x R1 x 7조건 = 14 에피소드를 S3 시운전과 같은 경로(``eval_suite.main``, 조건마다 한 번)로
H37 설정에 세 모듈 ``shadow``를 주어 돌린다. 하니스의 표준 출력(D95를 찍는다)은 버린다.

``analyze``: 결과 행에서 조건 식별 열과 ``gen2.share.modules``만 읽어 6.2절의 순서 1~3을 적용하고 ``pilot_report.json``과
``pilot_report.md``를 쓴다. JSON의 ``pilot_replacements``를 사양 JSON ``phase2_freeze.pilot_replacements``에 옮겨 적는다.
v1.1: G는 평가 설계에서 빠졌다. G의 통과 값과 분리 판정은 기록으로 남기고(시운전 보고는 그대로), ``pilot_replacements``에는
G를 "excluded (v1.1)"로 적으며 G의 분리 실패는 조정을 막지 않는다. H38 후보는 L 축 x B 격자다.

    python scripts/gen3/gen38_pilot.py run --out DIR [--shard i/n]
    python scripts/gen3/gen38_pilot.py analyze --out DIR

``--out``을 주지 않으면 ``MA_SLAM_GEN3_OUT``, 그것도 없으면 ``outputs/gen3/gen38_pilot_<YYYYMMDD>/``다.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import itertools
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
S4_PREREG = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
HORIZON = 1200
N_MAPS = 2
SEED = 0
MODULE_KEYS = ("mod_loss", "mod_reach", "mod_budget")
#: v1.1에서 평가 설계에서 뺀 모듈(결정 문서 ``20261208_gen38_stage0_pilot.md`` 4절). 시운전은 세 모듈을 모두 ``shadow``로 돌렸으므로
#: 기록과 분리 판정은 남기고, ``pilot_replacements``에는 이 표시를 적으며 이 모듈의 분리 실패는 조정을 막지 않는다.
EXCLUDED_MODULES = {"G": "excluded (v1.1)"}
B_CLASSES = ("summary", "with_relay", "resend_only")
EPS = 1e-9


class PilotError(RuntimeError):
    pass


def load_spec() -> Dict[str, Any]:
    return json.loads(S4_PREREG.read_text(encoding="utf-8"))


def shadow_options(spec: Mapping[str, Any]) -> Dict[str, Any]:
    common = spec["arms"]["proposal_common"]
    return {**common["share_options"], **spec["arms"]["factorial"]["H37"]["added_share_options"],
            **{k: "shadow" for k in MODULE_KEYS}}


# ------------------------------------------------------------------------------------------------ 분석(순수 함수)
def add_hist(a: Optional[Sequence[float]], b: Sequence[float]) -> List[float]:
    if a is None:
        return [float(v) for v in b]
    if len(a) != len(b):
        raise PilotError("histogram lengths differ")
    return [x + float(y) for x, y in zip(a, b)]


def quantile(hist: Sequence[float], q: float) -> Optional[float]:
    """누적 가중치 비율이 처음 ``q`` 이상이 되는 칸의 오른쪽 경계(칸 폭 0.01). 총 가중치 0이면 ``None``.
    101번째 이후가 있는 ρ̂ 막대그림(501칸)의 넘침 칸은 ``inf``."""
    total = float(sum(hist))
    if total <= 0:
        return None
    need = q * total - EPS * total
    acc = 0.0
    for k, w in enumerate(hist):
        acc += w
        if w > 0 and acc >= need:
            return math.inf if len(hist) == 501 and k == 500 else (k + 1) / 100.0
    raise PilotError("quantile not reached")


def unlatch_check(q1_loss30_q25: Optional[float], q1_fast3_q95: Optional[float], psi_lo: float = 0.10) -> bool:
    """순서 1: ψ_lo를 유지(해제 켬)하는가. 분위수가 없으면 조건이 어긋난 것으로 본다."""
    return (q1_loss30_q25 is not None and q1_fast3_q95 is not None
            and q1_loss30_q25 > psi_lo and q1_fast3_q95 < psi_lo)


def passing_values(sweep: Sequence[float], firing: Mapping[str, Mapping[str, Optional[float]]], *, target: str,
                   target_min: float, ceilings: Mapping[str, float], key: str) -> List[float]:
    """순서 2: ``firing[조건][서식 키]`` 발동 비율이 목표 조건에서 하한 이상, 상한 조건마다 상한 이하인 문턱 값."""
    out = []
    for v in sweep:
        k = format(v, key)
        f = firing[target][k]
        if f is None or f < target_min - EPS:
            continue
        if all(firing[c][k] is not None and firing[c][k] <= top + EPS for c, top in ceilings.items()):
            out.append(float(v))
    return out


def _nearest(values: Sequence[float], target: float) -> float:
    """거리 최소, 같은 거리면 더 엄격한(큰) 값."""
    return min(values, key=lambda v: (round(abs(v - target), 12), -v))


def replace_axis(grid: Sequence[float], passing: Sequence[float], a: Optional[float], b: Optional[float], *,
                 descending: bool) -> Dict[str, Any]:
    """순서 3과 분리 실패 판정. ``axis``는 분리 실패면 ``None``."""
    grid = [float(v) for v in grid]
    passing = [float(v) for v in passing]
    failed = [v for v in grid if v not in passing]
    separated = a is not None and b is not None and b > a
    out: Dict[str, Any] = {"grid": grid, "a": a, "b": b, "passing_values": passing, "failed_grid_values": failed,
                           "replacements": [], "separation_failure": False, "reason": None,
                           "interval_note": None if separated else "a or b undefined, or b <= a"}
    if not failed:
        out["axis"] = grid
        return out
    if not separated or not passing:
        out.update(axis=None, separation_failure=True,
                   reason="no passing value" if not passing else "a or b undefined, or b <= a")
        return out
    if len(failed) < len(grid):
        keep = [v for v in grid if v in passing]
        candidates = [v for v in passing if v not in keep]
        if candidates:
            new = _nearest(candidates, (a + b) / 2.0)
            axis = keep + [new]
            out["replacements"] = [{"from": failed[0], "to": new, "target": (a + b) / 2.0}]
        else:
            axis = keep
            out["replacements"] = [{"from": failed[0], "to": None, "target": (a + b) / 2.0}]
    else:
        t1, t2 = a + (b - a) / 3.0, a + 2.0 * (b - a) / 3.0
        first = _nearest(passing, t1)
        rest = [v for v in passing if v != first]
        second = _nearest(rest, t2) if rest else None
        axis = [first] + ([second] if second is not None else [])
        out["replacements"] = [{"from": failed[0], "to": first, "target": t1},
                               {"from": failed[1], "to": second, "target": t2}]
    out["axis"] = sorted(axis, reverse=descending)
    return out


def pool_condition(records: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """한 조건의 에피소드별 ``modules`` 기록을 합한다."""
    out: Dict[str, Any] = {"robot_s_total": 0.0, "hist_fD": None, "hist_q1": None, "hist_kappa": None,
                           "rho_hist": None, "L": {}, "G": {}, "sum_S": 0.0, "sum_A": 0.0,
                           "B": {}}

    def add_map(dst: Dict[str, float], src: Mapping[str, float]) -> None:
        if dst and set(dst) != set(src):
            raise PilotError("virtual threshold keys differ between episodes")
        for k, v in src.items():
            dst[k] = dst.get(k, 0.0) + float(v)

    for m in records:
        states = m.get("states") or {}
        if any(states.get(k) != "shadow" for k in ("L", "G", "B")):
            raise PilotError(f"module states are not all shadow: {states}")
        out["robot_s_total"] += float(m["robot_s_total"])
        out["rho_hist"] = add_hist(out["rho_hist"], m["rho_hist"])
        out["hist_fD"] = add_hist(out["hist_fD"], m["L"]["hist_fD"])
        out["hist_q1"] = add_hist(out["hist_q1"], m["L"]["hist_q1"])
        out["hist_kappa"] = add_hist(out["hist_kappa"], m["G"]["hist_kappa"])
        for setting in ("unlatch", "nounlatch"):
            add_map(out["L"].setdefault(setting, {}), m["L"]["virtual"][setting])
        add_map(out["G"], m["G"]["virtual"])
        out["sum_S"] += float(m["B"]["sum_S"])
        out["sum_A"] += float(m["B"]["sum_A"])
        for beta, classes in m["B"]["virtual"].items():
            for cls in B_CLASSES:
                dst = out["B"].setdefault(beta, {}).setdefault(cls, {"n": 0.0, "bytes": 0.0})
                dst["n"] += float(classes[cls]["n"])
                dst["bytes"] += float(classes[cls]["bytes"])
    return out


def _fractions(counts: Mapping[str, float], total: float) -> Dict[str, Optional[float]]:
    return {k: (v / total if total > 0 else None) for k, v in counts.items()}


def analyze(by_condition: Mapping[str, Sequence[Mapping[str, Any]]], spec: Mapping[str, Any]) -> Dict[str, Any]:
    """조건 -> 에피소드 ``modules`` 목록에서 6.2절 보고를 만든다."""
    pilot = spec["stage0"]["pilot"]
    conditions = spec["tuning"]["conditions"]
    if sorted(by_condition) != sorted(conditions):
        raise PilotError(f"conditions {sorted(by_condition)} differ from {sorted(conditions)}")
    pooled = {c: pool_condition(by_condition[c]) for c in conditions}
    fast4 = pilot["step2_grid_check"]["fast4"]
    fast3 = pilot["step1_unlatch"]["fast3_wireless"]

    def merged(names: Sequence[str], field: str) -> List[float]:
        h = None
        for c in names:
            h = add_hist(h, pooled[c][field])
        return h

    psi = next(o["default"] for o in spec["modules"]["options"] if o["key"] == "loss_psi_lo")
    q1_l30 = quantile(pooled["loss30"]["hist_q1"], 0.25)
    q1_fast = quantile(merged(fast3, "hist_q1"), 0.95)
    unlatch = unlatch_check(q1_l30, q1_fast, psi)
    setting = "unlatch" if unlatch else "nounlatch"

    firing_l = {s: {c: _fractions(pooled[c]["L"][s], pooled[c]["robot_s_total"]) for c in conditions}
                for s in ("unlatch", "nounlatch")}
    firing_g = {c: _fractions(pooled[c]["G"], pooled[c]["robot_s_total"]) for c in conditions}
    check = pilot["step2_grid_check"]
    ceilings = {c: check["fast4_firing_max"] for c in fast4}
    sweep_l = pilot["shadow_records"]["L_virtual_latches"]["phi"]
    sweep_g = pilot["shadow_records"]["G_virtual"]["kappa_min"]
    passing_l = passing_values(sweep_l, firing_l[setting], target="loss30", target_min=check["target_firing_min"],
                               ceilings=ceilings, key=".3f")
    passing_g = passing_values(sweep_g, firing_g, target="sub_ghz_lowrate", target_min=check["target_firing_min"],
                               ceilings=dict(ceilings, rate1e4=check["G_rate1e4_firing_max"]), key=".2f")

    interval = {"L": {"a": quantile(merged(fast4, "hist_fD"), 0.95), "b": quantile(pooled["loss30"]["hist_fD"], 0.25)},
                "G": {"a": quantile(pooled["rate1e4"]["hist_kappa"], 0.95),
                      "b": quantile(pooled["sub_ghz_lowrate"]["hist_kappa"], 0.25)}}
    grid = dict((k, v) for k, v in spec["tuning"]["H38"]["order"])
    # v1.1: G는 평가 설계에서 빠졌다. 시운전 기록(통과 값, 분리 구간)은 v1.0 격자(``modules.G.tuned``)로 그대로 남기되 H38 후보와
    # 조정 차단에는 쓰지 않는다.
    g_grid = spec["modules"]["G"]["tuned"]["reach_kappa_min"]
    axis_l = replace_axis(grid["loss_phi_hi"], passing_l, interval["L"]["a"], interval["L"]["b"], descending=False)
    axis_g = replace_axis(g_grid, passing_g, interval["G"]["a"], interval["G"]["b"], descending=True)
    failure = [m for m, x in (("L", axis_l), ("G", axis_g)) if x["separation_failure"]]
    blocking = [m for m in failure if m not in EXCLUDED_MODULES]
    candidates = None
    if not blocking:
        candidates = []
        for phi, beta in itertools.product(axis_l["axis"], grid["budget_beta"]):
            c = {"loss_phi_hi": phi, "budget_beta": beta}
            if not unlatch:
                c["loss_unlatch"] = False
            candidates.append(c)

    quantiles = {c: {name: {f"q{int(q * 100):02d}": quantile(pooled[c][field], q) for q in (0.25, 0.5, 0.95)}
                     for name, field in (("fD", "hist_fD"), ("q1", "hist_q1"), ("kappa", "hist_kappa"),
                                         ("rho", "rho_hist"))} for c in conditions}
    budget = {}
    for c in conditions:
        p = pooled[c]
        budget[c] = {"sum_S": p["sum_S"], "sum_A": p["sum_A"], "beta": {}}
        for beta, classes in p["B"].items():
            would = sum(classes[k]["bytes"] for k in B_CLASSES)
            budget[c]["beta"][beta] = {
                "would_defer_bytes": would,
                "would_defer_fraction_of_sum_S": would / p["sum_S"] if p["sum_S"] > 0 else None,
                "classes": {k: dict(classes[k], share_of_would_defer=classes[k]["bytes"] / would if would > 0 else None)
                            for k in B_CLASSES}}
    report = {
        "unlatch": {"q1_loss30_q25": q1_l30, "q1_fast3_q95": q1_fast, "psi_lo": psi, "loss_unlatch": unlatch,
                    "virtual_setting": setting},
        "quantiles": quantiles,
        "robot_s_total": {c: pooled[c]["robot_s_total"] for c in conditions},
        "firing": {"L": firing_l, "G": firing_g},
        "L": axis_l, "G": axis_g, "B": budget,
        "separation_failure": failure, "excluded_modules": {m: EXCLUDED_MODULES[m] for m in EXCLUDED_MODULES},
        "tuning_blocked": bool(blocking),
        "H38_candidates": candidates,
    }
    report["pilot_replacements"] = _undefined({
        "quantiles": {"q1_loss30_q25": q1_l30, "q1_fast3_q95": q1_fast, "L": interval["L"], "G": interval["G"]},
        "loss_unlatch": unlatch,
        "passing_values": {"L": passing_l, "G": passing_g},
        "replacements": {"L": axis_l["replacements"]},
        "axes": {"loss_phi_hi": axis_l["axis"], "reach_kappa_min": EXCLUDED_MODULES["G"],
                 "budget_beta": grid["budget_beta"]},
        "excluded_modules": {m: EXCLUDED_MODULES[m] for m in EXCLUDED_MODULES},
        "separation_failure": failure,
        "blocking_failure": blocking,
        "final_H38_candidates": candidates,
    })
    return _finite(report)


def _undefined(obj: Any) -> Any:
    """``pilot_replacements`` 안의 정의되지 않은 값(None: 가중치 0인 분위수, 정의되지 않은 구간 끝)은 문자열
    ``"undefined"``로 쓴다. 실행기와 판정기는 ``phase2_freeze``의 null을 거부하므로 동결 값에 None을 남기지 않는다."""
    if isinstance(obj, dict):
        return {k: _undefined(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_undefined(v) for v in obj]
    return "undefined" if obj is None else obj


def _finite(obj: Any) -> Any:
    """``inf``(ρ̂ 넘침 칸)는 JSON에 문자열 ``"overflow"``로 쓴다."""
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_finite(v) for v in obj]
    return "overflow" if isinstance(obj, float) and math.isinf(obj) else obj


def markdown(report: Mapping[str, Any]) -> str:
    def f(v):
        return "정의 안 됨" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))

    u = report["unlatch"]
    lines = ["# Gen.3.8 신호 시운전 보고 (6.2절, 판정과 선택에 쓰지 않음)", ""]
    if not report.get("official", True):
        lines += ["**공식 시운전 아님**(지평이 1200이 아닌 연기 시험).", ""]
    note = (" (연구 책임자 결정 전 조정 시작 금지)" if report["tuning_blocked"]
            else " (평가 설계에서 뺀 모듈이라 조정을 막지 않음, v1.1)" if report["separation_failure"] else "")
    lines += [f"- 분리 실패: {', '.join(report['separation_failure']) or '없음'}" + note,
              f"- 순서 1: q1(30% 손실) 25% {f(u['q1_loss30_q25'])}, q1(빠른 무선 셋) 95% {f(u['q1_fast3_q95'])}, "
              f"해제 {'유지(psi_lo 0.10)' if u['loss_unlatch'] else '끔'}", ""]
    for m, name, key in (("L", "loss_phi_hi", ".3f"), ("G", "reach_kappa_min", ".2f")):
        x = report[m]
        fire = report["firing"]["L"][u["virtual_setting"]] if m == "L" else report["firing"]["G"]
        conds = list(fire)
        lines += [f"## {m}: {name}", "",
                  f"- 분리 구간 a {f(x['a'])}, b {f(x['b'])}" + (f" ({x['interval_note']})" if x["interval_note"] else ""),
                  f"- 통과 값: {x['passing_values']}", f"- 격자 {x['grid']} → 축 {x['axis']}",
                  f"- 교체: {x['replacements'] or '없음'}", "",
                  "| 문턱 | " + " | ".join(conds) + " |", "|---" * (len(conds) + 1) + "|"]
        for k in sorted(fire[conds[0]]):
            lines.append(f"| {k} | " + " | ".join(f(fire[c][k]) for c in conds) + " |")
        lines.append("")
    lines += ["## B: 미뤘을 바이트 (ΣS_i 대비, 상한 쪽 치우침)", "",
              "| 조건 | β | 비율 | 요약 | 중계 칸 포함 | 재송신 칸만 |", "|---|---|---|---|---|---|"]
    for c, row in report["B"].items():
        for beta, v in sorted(row["beta"].items(), reverse=True):
            lines.append(f"| {c} | {beta} | {f(v['would_defer_fraction_of_sum_S'])} | "
                         + " | ".join(f"{v['classes'][k]['bytes']:.0f} B ({int(v['classes'][k]['n'])})"
                                      for k in B_CLASSES) + " |")
    lines += ["", "## 최종 H38 후보", ""]
    lines += [f"{i + 1}. {c}" for i, c in enumerate(report["H38_candidates"] or [])] or ["없음(분리 실패)"]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ 행 읽기
def read_rows(out: Path, spec: Mapping[str, Any], *, smoke: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    """``rows_<조건>.jsonl``에서 식별 열과 ``gen2.share.modules``만 꺼낸다."""
    maps = spec["tuning"]["maps"]["ids"][:N_MAPS]
    options = shadow_options(spec)
    out_map: Dict[str, List[Dict[str, Any]]] = {}
    for cond in spec["tuning"]["conditions"]:
        path = out / f"rows_{cond}.jsonl"
        if not path.is_file():
            raise PilotError(f"missing {path}")
        seen, records = [], []
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if (row["split"], row["seed"], row["link_profile"], row["rules"]) != \
                    (spec["tuning"]["split"], SEED, spec["conditions"][cond]["profile"], "off"):
                raise PilotError(f"{path.name}: a row is outside the pilot sample")
            if row["horizon"] != HORIZON and not smoke:
                raise PilotError(f"{path.name}: horizon {row['horizon']} (use --smoke only for smoke tests)")
            if row["share_options"] != options:
                raise PilotError(f"{path.name}: share_options {row['share_options']} differ from {options}")
            modules = row["gen2"]["share"].get("modules")
            if modules is None:
                raise PilotError(f"{path.name}: no gen2.share.modules record")
            seen.append(row["map_id"])
            records.append(modules)
        if sorted(seen) != sorted(maps):
            raise PilotError(f"{path.name}: maps {seen} differ from {maps}")
        out_map[cond] = records
    return out_map


# ------------------------------------------------------------------------------------------------ 실행
def harness_argv(spec: Mapping[str, Any], cond: str, out: Path, h, *, horizon: int,
                 suite_dir: Optional[str] = None) -> List[str]:
    common = spec["arms"]["proposal_common"]
    team = spec["common"]
    argv = ["--split", spec["tuning"]["split"], "--policy", "r1_local_window", "--rules", "off",
            "--link-profile", spec["conditions"][cond]["profile"], "--protocol", common["protocol"],
            "--encoding", common["encoding"], "--share", common["share"],
            "--share-opts", h.format_share_opts(shadow_options(spec)),
            "--protocol-params", json.dumps(common["protocol_params"]), "--seeds", str(SEED),
            "--max-maps", str(N_MAPS), "--agents", str(team["n_robots"]), "--map-profile", str(team["map_profile"]),
            "--horizon", str(horizon), "--out", str(out / f"rows_{cond}.jsonl")]
    return argv + (["--suite-dir", suite_dir] if suite_dir else [])


def shard_conditions(conditions: Sequence[str], shard: str) -> List[str]:
    if not shard:
        return list(conditions)
    parts = shard.split("/")
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        raise ValueError(f"shard must be i/n: {shard!r}")
    i, n = int(parts[0]), int(parts[1])
    if not 1 <= n <= len(conditions) or not 0 <= i < n:
        raise ValueError(f"shard {shard!r} out of range: need 0 <= i < n <= {len(conditions)}")
    return [c for k, c in enumerate(conditions) if k % n == i]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(out: Path, shard: str, *, horizon: int = HORIZON, suite_dir: Optional[str] = None,
        conditions: Optional[Sequence[str]] = None) -> None:
    spec = load_spec()
    todo = shard_conditions(spec["tuning"]["conditions"], shard)
    if conditions:
        todo = [c for c in todo if c in conditions]
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    h = _load("gen38_pilot_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    r37 = _load("gen38_pilot_r37", ROOT / "scripts" / "gen3" / "regress_gen37.py")
    out.mkdir(parents=True, exist_ok=True)
    for cond in todo:
        t0 = time.time()
        with open(os.devnull, "w", encoding="utf-8") as null, contextlib.redirect_stdout(null):
            h.main(harness_argv(spec, cond, out, h, horizon=horizon, suite_dir=suite_dir))
        print(f"{cond}: done ({time.time() - t0:.0f}s)", flush=True)
    meta = {**r37.code_commit(ROOT, None), "shard": shard, "conditions": todo, "horizon": horizon,
            "share_options": shadow_options(spec), "python": sys.version.split()[0], "platform": sys.platform}
    name = shard.replace("/", "of") if shard else "all"
    (out / f"pilot_meta_{name}.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")


def out_dir(arg: Optional[str]) -> Path:
    v = arg or os.environ.get("MA_SLAM_GEN3_OUT")
    path = Path(v).expanduser() if v else ROOT / "outputs" / "gen3" / f"gen38_pilot_{time.strftime('%Y%m%d')}"
    return path.resolve()


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.8 stage-0 signal pilot (prereg 6.2)")
    ap.add_argument("cmd", choices=("run", "analyze"))
    ap.add_argument("--out", default=None, help="output directory")
    ap.add_argument("--shard", default="", help="run: i/n over the 7 conditions")
    ap.add_argument("--suite-dir", default=None)
    ap.add_argument("--horizon", type=int, default=HORIZON, help="run: smoke test only")
    ap.add_argument("--conditions", default=None, help="run: smoke test only, comma list")
    ap.add_argument("--smoke", action="store_true", help="analyze: accept a short horizon, report not official")
    a = ap.parse_args(argv)
    out = out_dir(a.out)
    try:
        if a.cmd == "run":
            run(out, a.shard, horizon=a.horizon, suite_dir=a.suite_dir,
                conditions=a.conditions.split(",") if a.conditions else None)
            return 0
        spec = load_spec()
        report = analyze(read_rows(out, spec, smoke=a.smoke), spec)
        report["official"] = not a.smoke
        (out / "pilot_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
                                               encoding="utf-8")
        (out / "pilot_report.md").write_text(markdown(report), encoding="utf-8")
        print(f"wrote pilot_report.json and .md to {out}; separation failure: {report['separation_failure']}")
        return 0
    except (PilotError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
