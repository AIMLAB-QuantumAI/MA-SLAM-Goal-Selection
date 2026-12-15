"""S4 판정기: 관문 G4, G3r, G2r(`docs/research/proposal/20261207_gen38_prereg.md` 9절, 사양 JSON ``statistics``, ``g4``,
``g3r``, ``g2r``). 결과 행을 읽기만 한다.

재사용(두 파일은 고치지 않는다)
- ``g2_decide``: 색인 행렬, 비와 재표집 분포, +∞ 분위수, p값, Holm, 무악화 칸, 교환 완료율 형 검사.
- ``g3_decide``: 값 규칙(``flatten_row``), 실효 설정과 팔 식별 대조, 사전 지정 ρ 재계산, 출력 폴더 읽기, 그리고 G3r의
  통계 전체(``decide_table``에 H38 행을 H로 넣는다. 칸과 문턱은 S3 사양 JSON ``g3`` 그대로다).

색인 행렬은 (계열, B, 씨앗)의 결정 함수라 G3r이 S3 엔진 안에서 만드는 행렬은 G4, G2r의 행렬과 같다(해시를 대조한다).

순서: 조정 상태 → (대기열 종료 확인) → 동결 대조(FAIL-FREEZE) → 값 규칙 → 관문별 입력 완전성 → 통계.

사용:
    python scripts/gen3/analysis/g4_decide.py judge [--out-root <평가 출력>] [--prereg <사양>] [--out <보고 JSON>]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
S3_PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261202_s3_prereg.json"
B_DEFAULT = 10_000
SEED = 20261201
ALPHA = 0.025
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
BYTES_LIMIT = 1.20
BCENS_LIMIT = 0.25
XCHG_LIMIT = 0.50
CENS_SLACK, CENS_CAP = 0.02, 0.05
SENS_MIN_MAPS = 24
HORIZON = 1200
XCHG_CONDITION = "rate1e4"
POLICIES = ("R1", "R1+AB")
POLICY_SETS = (("R1", ("R1",)), ("R1+AB", ("R1+AB",)), ("pooled", POLICIES))
GATES = ("G4", "G3r", "G2r")
#: 평가 설계의 모듈(v1.1: L과 B의 2² 요인 배치). G(``mod_reach``)는 모든 요인 팔에서 ``off``다(:func:`spec_problems`).
MODULES = {"L": "mod_loss", "B": "mod_budget"}
EXCLUDED_MODULES = {"G": "mod_reach"}
FACTORIAL = ("H38", "H37", "H-L", "H-B")
COMPARATORS = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")
LITERATURE = ("MB", "MO", "DC", "SH")
AUXILIARY = ("NM", "HR", "HD")
PRIMARY = FACTORIAL + COMPARATORS + LITERATURE
#: 조정에서 끝나 평가를 시작하지 않는 상태(사전등록 6.1, 7.3절, 9.3절 코드 표).
STOP_STATES = ("FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE")
FAIL_ORDER = {
    "G4": ("FAIL-FREEZE", "FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE",
           "FAIL-GAIN", "FAIL-MOD-L", "FAIL-MOD-B", "FAIL-BYTES", "FAIL-REG", "FAIL-CENS", "FAIL-MISFIRE"),
    "G3r": ("FAIL-FREEZE", "FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE",
            "FAIL-BCENS", "FAIL-SUP", "FAIL-NEG", "FAIL-CENS", "FAIL-BYTES"),
    "G2r": ("FAIL-FREEZE", "FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE",
            "FAIL-BCENS", "FAIL-XCHG", "FAIL-PERF", "FAIL-NEG", "FAIL-CENS", "FAIL-KNOW")}
LABEL = "개발 세트(val_v2) 새 시드 비교"

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"g4_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def g3():
    return _module("g3_decide", "scripts/gen3/analysis/g3_decide.py")


def g2():
    return g3().g2()


def s3tune():
    return g3().s3tune()


def s4tune():
    return _module("s4_tune", "scripts/gen3/benchmark_s4_tune.py")


def load_prereg(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


#: 요인 팔마다 켠 모듈 집합(9.2절). 사양 JSON의 모듈 상태가 이와 다르면 요인 효과의 팔 대응이 뒤바뀐다.
FACTORIAL_MODULES = {"H38": frozenset("LB"), "H37": frozenset(), "H-L": frozenset("L"), "H-B": frozenset("B")}
#: G4 부분별 칸 수(9.3절, v1.1). ``g4.cell_count``와 사양 구조에서 센 판정기의 칸 수를 이 값과 대조한다.
G4_CELL_COUNT = {"a": 1, "b_L": 4, "b_B": 2, "c": 14, "d": 21, "d_cens": 14, "e": 13, "total": 69}


def g4_cell_counts(prereg: Mapping[str, Any]) -> Dict[str, int]:
    """:func:`gate_g4`가 이 사양으로 만들 칸 수(부분별과 합계). 조건 목록과 G4 칸 정의에서 센다."""
    g4, conds = prereg["g4"], list(prereg["evaluation"]["conditions"])
    counts = {"a": len(g4["a_gain"]["cells"]),
              "b_L": 1 + len(POLICIES) + 1,                       # ME_L 풀링 + 정책별 ME_L + 하나 빼기 비
              "b_B": len(g4["b_B"]["cells"]),
              "c": len(conds) * 2,                                # 에피소드 바이트와 C11 25
              "d": len(conds) * len(POLICY_SETS),
              "d_cens": len(conds) * len(POLICIES),
              "e": sum(len(t) for t in g4["e_misfire"]["cells"].values())}
    counts["total"] = sum(counts.values())
    return counts


def spec_problems(prereg: Mapping[str, Any]) -> List[str]:
    """사양 JSON(v1.1)과 이 판정기의 상수가 어긋난 곳. 팔 집합, 팔별 모듈 집합, G 제외, 실패 코드 순서, G4 필수 팔, G4 칸 수
    (``g4.cell_count``와 사양 구조에서 센 칸 수)를 대조한다. 어긋난 사양으로 다른 함수가 예외를 내기 전에 여기서 걸러
    FAIL-FREEZE로 보고하도록 키가 없어도 예외를 내지 않는다."""
    out: List[str] = []
    arms = prereg["arms"]["factorial"]
    if tuple(arms) != FACTORIAL:
        out.append(f"arms.factorial {tuple(arms)} differs from the judge's {FACTORIAL}")
    for arm, spec in arms.items():
        for mod, key in EXCLUDED_MODULES.items():
            if spec.get(key) != "off" or key in (spec.get("added_share_options") or {}):
                out.append(f"arm {arm}: {key} must be off and not passed (module {mod} is excluded from the evaluation)")
        states = {m: spec.get(key) for m, key in MODULES.items()}
        if any(s not in ("on", "off") for s in states.values()):
            out.append(f"arm {arm}: module states {states} must each be 'on' or 'off'")
        elif arm in FACTORIAL_MODULES and frozenset(m for m, s in states.items() if s == "on") != FACTORIAL_MODULES[arm]:
            out.append(f"arm {arm}: modules on {sorted(m for m, s in states.items() if s == 'on')} differ from the "
                       f"judge's {sorted(FACTORIAL_MODULES[arm])}")
    g4 = prereg["g4"]
    if tuple(g4["fail_codes"]) != FAIL_ORDER["G4"]:
        out.append("g4.fail_codes differ from the judge's G4 code order")
    if tuple(g4["input_completeness"]["G4"]) != FACTORIAL + ("CUR",):
        out.append("g4.input_completeness.G4 differs from the factorial arms plus CUR")
    if "b_G" in g4 or any(k[3:] not in MODULES for k in g4["e_misfire"]["cells"]):
        out.append("g4 still carries cells of an excluded module")
    if dict(g4.get("cell_count") or {}) != G4_CELL_COUNT:
        out.append(f"g4.cell_count {g4.get('cell_count')} differs from the judge's {G4_CELL_COUNT}")
    try:
        counted = g4_cell_counts(prereg)
    except (KeyError, TypeError) as exc:
        out.append(f"g4 cells cannot be counted: {exc!r}")
    else:
        if counted != G4_CELL_COUNT:
            out.append(f"g4 cells counted from the spec {counted} differ from the judge's {G4_CELL_COUNT}")
    return out


def table_keys() -> Tuple[str, ...]:
    """판정 행의 키: S3 판정 행 + 기존 방법의 교환 완료율 [분자, 분모](없으면 None)."""
    return tuple(g3().TABLE_KEYS) + ("exchange",)


# ------------------------------------------------------------------------------------------------ 자료와 통계 부품
class Data:
    """판정 행의 색인과 지도 값 벡터, 비의 재표집. 색인 행렬 하나를 모든 칸에 쓴다."""

    def __init__(self, rows: Mapping[tuple, Mapping[str, Any]], maps: Sequence[Tuple[str, str]],
                 seeds: Sequence[int], idx: np.ndarray, b: int):
        self.rows, self.seeds, self.idx, self.b = rows, list(seeds), idx, b
        self.map_ids = [m for m, _ in maps]
        self.family = dict(maps)
        self._values: Dict[tuple, np.ndarray] = {}
        self._sub: Dict[Tuple[str, ...], np.ndarray] = {}

    def row(self, arm, cond, policy, m, s) -> Mapping[str, Any]:
        return self.rows[(arm, cond, policy, m, s)]

    def values(self, arm: str, cond: str, pols: Sequence[str], field: str, seeds: Optional[Sequence[int]] = None
               ) -> np.ndarray:
        """지도 값 Y_a(조건, 정책 집합, 지도) = 정책 x 시드 평균. D95는 min(D95, 1200)."""
        ss = tuple(self.seeds if seeds is None else seeds)
        key = (arm, cond, tuple(pols), field, ss)
        if key not in self._values:
            def get(m, p, s):
                v = self.row(arm, cond, p, m, s)[field]
                return float(min(v, HORIZON)) if field == "d95" else float(v)
            self._values[key] = np.array([np.mean([get(m, p, s) for p in pols for s in ss]) for m in self.map_ids])
        return self._values[key]

    def ratio(self, num: Sequence[str], den: Sequence[str], cond: str, pols: Sequence[str], field: str = "d95",
              seeds: Optional[Sequence[int]] = None) -> Tuple[float, np.ndarray]:
        """Σ_팔 Σ_m Y(num) / Σ_팔 Σ_m Y(den). 재표집 표본마다 분자와 분모를 다시 합한다."""
        a = sum(self.values(x, cond, pols, field, seeds) for x in num)
        c = sum(self.values(x, cond, pols, field, seeds) for x in den)
        return g2().ratio_draws(a, c, self.idx)

    def censor_rate(self, arm: str, cond: str, policy: str) -> float:
        n = len(self.map_ids) * len(self.seeds)
        return sum(bool(self.row(arm, cond, policy, m, s)["censored"]) for m in self.map_ids for s in self.seeds) / n

    def sensitivity(self, num: Sequence[str], den: Sequence[str], cond: str, pols: Sequence[str], field: str = "d95") -> Any:
        """S3 7.7절: 비교에 들어간 팔의 어느 에피소드든 검열된 지도를 뺀 비(남은 지도 24장 미만이면 계산 불가)."""
        arms = tuple(num) + tuple(den)
        bad = {m for m in self.map_ids for a in arms for p in pols for s in self.seeds
               if self.row(a, cond, p, m, s)["censored"]}
        keep = [k for k, m in enumerate(self.map_ids) if m not in bad]
        if len(keep) < min(SENS_MIN_MAPS, len(self.map_ids)):
            return "계산 불가(남은 지도 부족)"
        idx = self.idx
        if len(keep) < len(self.map_ids):
            names = tuple(self.map_ids[k] for k in keep)
            if names not in self._sub:
                self._sub[names] = g2().bootstrap_indices([self.family[m] for m in names], b=self.b, seed=SEED)
            idx = self._sub[names]
        a = sum(self.values(x, cond, pols, field) for x in num)[keep]
        c = sum(self.values(x, cond, pols, field) for x in den)[keep]
        point, draws = g2().ratio_draws(a, c, idx)
        lo, hi = interval(draws)
        return {"maps": len(keep), "point": point, "ci": [lo, hi], "label": gain_label(lo, hi)}


def interval(draws: np.ndarray) -> List[float]:
    return [g2().quantile_with_inf(draws, 0.025), g2().quantile_with_inf(draws, 0.975)]


def gain_label(lo: float, hi: float) -> str:
    return g3()._label_gain(lo, hi)


def effect(point: float, draws: np.ndarray) -> Dict[str, Any]:
    G = g2()
    lo, hi = interval(draws)
    return {"point": point, "ci": [lo, hi], "q975": hi, "p_sup": G.p_at_least(draws, 1.0),
            "p_ni": G.p_at_least(draws, NI_MARGIN), "p_worse": G.p_at_most(draws, 1.0), "label": gain_label(lo, hi)}


def cell(data: Data, num: Sequence[str], den: Sequence[str], cond: str, pols: Sequence[str], field: str = "d95",
         sensitivity: bool = True) -> Dict[str, Any]:
    out = effect(*data.ratio(num, den, cond, pols, field))
    if sensitivity and field == "d95":
        sens = data.sensitivity(num, den, cond, pols, field)
        dep = (sens["label"] != out["label"]) if isinstance(sens, dict) else None
        out.update(excl_censored=sens, censor_dependent=dep, remark="검열 의존" if dep else None)
    return out


# ------------------------------------------------------------------------------------------------ 요인 효과(9.2절)
def factorial_arms(prereg: Mapping[str, Any]) -> Dict[frozenset, str]:
    """켠 모듈 집합 -> 팔 이름(사양 JSON ``arms.factorial``)."""
    return {frozenset(m for m, key in MODULES.items() if spec[key] == "on"): arm
            for arm, spec in prereg["arms"]["factorial"].items()}


def main_effect_arms(prereg: Mapping[str, Any], x: str) -> Tuple[List[str], List[str]]:
    """(X를 켠 두 팔, 같은 배경(다른 모듈의 두 상태)에서 끈 두 팔). L은 (H-L, H38) 대 (H37, H-B)."""
    by = factorial_arms(prereg)
    backgrounds = [s for s in by if x not in s]
    return [by[s | {x}] for s in backgrounds], [by[s] for s in backgrounds]


def factorial_tables(data: Data, prereg: Mapping[str, Any], conds: Sequence[str]) -> Dict[str, Any]:
    """D95r와 바이트의 요인 효과 표. 배경이 다른 모듈의 두 상태뿐이라 하나 더하기(다른 모듈 꺼짐)와 하나 빼기(다른 모듈
    켬)가 두 배경의 대비다(9.2절)."""
    by = factorial_arms(prereg)
    full = frozenset(MODULES)
    out: Dict[str, Any] = {}
    for metric, field in (("d95r", "d95"), ("bytes", "bapp")):
        table: Dict[str, Any] = {}
        for x in MODULES:
            on, off = main_effect_arms(prereg, x)
            contrasts = {"main_effect": (on, off), "add_one": ([by[frozenset(x)]], [by[frozenset()]]),
                         "leave_one_out": ([by[full]], [by[full - {x}]])}
            table[x] = {c: {label: {name: cell(data, n, d, c, pols, field, sensitivity=False)
                                    for name, (n, d) in contrasts.items()}
                            for label, pols in POLICY_SETS} for c in conds}
        table["interaction"] = {}
        names = list(MODULES)
        for i, x in enumerate(names):
            for y in names[i + 1:]:
                per: Dict[str, Any] = {}
                for c in conds:
                    per[c] = {}
                    for label, pols in POLICY_SETS:
                        p1, d1 = data.ratio([by[frozenset((x, y))]], [by[frozenset(y)]], c, pols, field)
                        p2, d2 = data.ratio([by[frozenset(x)]], [by[frozenset()]], c, pols, field)
                        with np.errstate(divide="ignore", invalid="ignore"):
                            draws = np.nan_to_num(d1 / d2, nan=1.0, posinf=np.inf)
                        point = p1 / p2 if p2 else (1.0 if p1 == 0 else float("inf"))
                        lo, hi = interval(draws)
                        per[c][label] = {"point": point, "ci": [lo, hi], "label": gain_label(lo, hi)}
                table["interaction"][x + y] = per
        out[metric] = table
    return out


# ------------------------------------------------------------------------------------------------ G4(9.3절)
def gate_g4(data: Data, prereg: Mapping[str, Any], conds: Sequence[str]) -> Tuple[List[str], Dict[str, Any]]:
    spec = prereg["g4"]
    cells: Dict[str, Dict[str, Any]] = {k: {} for k in ("a_gain", "b_L", "b_B", "c_bytes", "d_no_regression",
                                                        "d_censoring", "e_misfire")}
    by = factorial_arms(prereg)
    full = frozenset(MODULES)
    # (a) 개정 이득
    for cond, _pooled in spec["a_gain"]["cells"]:
        c = cell(data, ["H38"], ["H37"], cond, POLICIES)
        per = {p: cell(data, ["H38"], ["H37"], cond, (p,)) for p in POLICIES}
        ok = c["p_sup"] <= ALPHA and all(per[p]["point"] <= 1.0 for p in POLICIES)
        cells["a_gain"][cond] = dict(c, per_policy=per, **{"pass": bool(ok)})
    # (b-L) 모듈 기여(G는 v1.1에서 평가 설계 밖이라 (b-G)가 없다)
    for part, x in (("b_L", "L"),):
        cond = spec[part]["condition"]
        on, off = main_effect_arms(prereg, x)
        pooled = cell(data, on, off, cond, POLICIES)
        cells[part][f"{cond}|ME_{x}|pooled"] = dict(pooled, **{"pass": bool(pooled["p_sup"] <= ALPHA)})
        for p in POLICIES:
            c = cell(data, on, off, cond, (p,))
            cells[part][f"{cond}|ME_{x}|{p}"] = dict(c, **{"pass": bool(c["point"] <= 1.0)})
        without = by[full - {x}]
        c = cell(data, ["H38"], [without], cond, POLICIES)
        cells[part][f"{cond}|H38:{without}|pooled"] = dict(c, **{"pass": bool(c["point"] <= 1.0)})
    # (b-B) 바이트 하나 빼기 비
    without = by[full - {"B"}]
    for cond, _pooled in spec["b_B"]["cells"]:
        c = cell(data, ["H38"], [without], cond, POLICIES, "bapp")
        cells["b_B"][f"{cond}|H38:{without}|pooled"] = dict(c, **{"pass": bool(c["q975"] < 1.0)})
    # (c) 바이트, (d) 무회귀, (d-cens) 검열
    for cond in conds:
        for field in ("bapp", "bapp25"):
            c = cell(data, ["H38"], ["CUR"], cond, POLICIES, field)
            cells["c_bytes"][f"{cond}|{field}"] = dict(c, **{"pass": bool(c["point"] <= BYTES_LIMIT)})
        for label, pols in POLICY_SETS:
            c = cell(data, ["H38"], ["H37"], cond, pols)
            cells["d_no_regression"][f"{cond}|{label}"] = dict(
                c, **{"pass": bool(g2().no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
        for p in POLICIES:
            ch, cb = data.censor_rate("H38", cond, p), data.censor_rate("H37", cond, p)
            cells["d_censoring"][f"{cond}|{p}"] = {"c_H38": ch, "c_H37": cb,
                                                   "pass": bool(ch <= min(cb + CENS_SLACK, CENS_CAP) + 1e-12)}
    # (e) 오작동 없음(점추정 조건 없음)
    for key, targets in spec["e_misfire"]["cells"].items():
        x = key.split("_")[1]
        on, off = main_effect_arms(prereg, x)
        for cond in targets:
            c = cell(data, on, off, cond, POLICIES)
            cells["e_misfire"][f"{cond}|{key}"] = dict(c, **{"pass": bool(c["p_ni"] <= ALPHA and c["p_worse"] > ALPHA)})
    codes = [code for part, code in (("a_gain", "FAIL-GAIN"), ("b_L", "FAIL-MOD-L"), ("b_B", "FAIL-MOD-B"),
                                     ("c_bytes", "FAIL-BYTES"), ("d_no_regression", "FAIL-REG"),
                                     ("d_censoring", "FAIL-CENS"), ("e_misfire", "FAIL-MISFIRE"))
             if not all(v["pass"] for v in cells[part].values())]
    return codes, cells


# ------------------------------------------------------------------------------------------------ G3r(9.4절)
def gate_g3r(rows: Mapping[tuple, Mapping[str, Any]], maps: Sequence[Tuple[str, str]], prereg: Mapping[str, Any],
             b: int, resample_sha: str) -> Tuple[List[str], Dict[str, Any]]:
    """S3 판정 함수를 그대로 부른다. H38 행을 H로 넣고, S3 엔진이 요구하는 설계 A 제거 팔 HB 자리에는 같은 행을 넣어 그
    보고 칸(``ablation``)을 버린다."""
    s3 = json.loads(S3_PREREG_PATH.read_text(encoding="utf-8"))
    view = {"g3": s3["g3"], "evaluation": {"conditions": prereg["evaluation"]["conditions"],
                                           "seeds": prereg["evaluation"]["seeds"]}}
    if list(s3["g3"]["no_harm"]["comparators"]) != list(prereg["g3r"]["comparators"]):
        raise ValueError("g3r comparators differ from the S3 g3 comparators")
    keys = g3().TABLE_KEYS
    table = []
    for (arm, *_rest), r in rows.items():
        if arm == "H38":
            flat = {k: r[k] for k in keys}
            table += [dict(flat, arm="H"), dict(flat, arm="HB")]
        elif arm in COMPARATORS:
            table.append({k: r[k] for k in keys})
    res = g3().decide_table(table, maps, view, b=b)
    if res["resample_sha256"] not in (None, resample_sha):
        raise ValueError("the G3r index matrix differs from the S4 index matrix")
    cells = {k: v for k, v in res["cells"].items() if k not in ("ablation", "mode_lock", "auxiliary")}
    return list(res["codes"]), cells


# ------------------------------------------------------------------------------------------------ G2r(9.5절)
def gate_g2r(data: Data, prereg: Mapping[str, Any], conds: Sequence[str], feasible: Sequence[str],
             proposed: str = "H38") -> Tuple[List[str], Dict[str, Any], List[str], Dict[str, Any]]:
    """9.5절 칸. ``proposed``는 제안 팔이다(기본 H38, v1.3의 9.7절 경로는 H37). 칸, 문턱, 코드는 같다."""
    spec = prereg["g2r"]
    G = g2()
    P = proposed
    cells: Dict[str, Dict[str, Any]] = {k: {} for k in ("superiority", "no_harm", "censoring", "knowledge",
                                                        "baseline_censoring", "exchange")}
    xchg_bad = []
    cond1 = spec["superiority"]["condition"]
    for base in feasible:
        tot = [0, 0]
        per = {}
        for p in POLICIES:
            ex = [data.row(base, spec["exchange"]["condition"], p, m, s)["exchange"]
                  for m in data.map_ids for s in data.seeds]
            per[p] = {"num": int(sum(v[0] for v in ex)), "den": int(sum(v[1] for v in ex))}
            tot = [tot[0] + per[p]["num"], tot[1] + per[p]["den"]]
        ok = tot[1] > 0 and tot[0] / tot[1] >= XCHG_LIMIT
        cells["exchange"][base] = {"num": tot[0], "den": tot[1], "rate": tot[0] / tot[1] if tot[1] else None,
                                   "per_policy": per, "pass": bool(ok)}
        if not ok:
            xchg_bad.append(base)
        c = cell(data, [P], [base], cond1, POLICIES)
        cells["superiority"][base] = dict(c, per_policy={p: cell(data, [P], [base], cond1, (p,)) for p in POLICIES},
                                          **{"pass": bool(c["p_sup"] <= ALPHA)})
        for cond in conds:
            for label, pols in POLICY_SETS:
                c = cell(data, [P], [base], cond, pols)
                cells["no_harm"][f"{cond}|{base}|{label}"] = dict(
                    c, **{"pass": bool(G.no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
                kp, kd = data.ratio([P], [base], cond, pols, "k25")
                p_kni = G.p_at_most(kd, KNOW_MARGIN)
                cells["knowledge"][f"{cond}|{base}|{label}"] = {"point": kp, "ci": interval(kd), "p_kni": p_kni,
                                                                "pass": bool(p_kni <= ALPHA)}
            for p in POLICIES:
                ch, cb = data.censor_rate(P, cond, p), data.censor_rate(base, cond, p)
                cells["censoring"][f"{cond}|{base}|{p}"] = {f"c_{P}": ch, "c_B": cb,
                                                            "pass": bool(ch <= min(cb + CENS_SLACK, CENS_CAP) + 1e-12)}
                cells["baseline_censoring"][f"{cond}|{base}|{p}"] = {"c_B": cb, "pass": bool(cb <= BCENS_LIMIT)}
    codes = [code for part, code in (("baseline_censoring", "FAIL-BCENS"), ("exchange", "FAIL-XCHG"),
                                     ("superiority", "FAIL-PERF"), ("no_harm", "FAIL-NEG"), ("censoring", "FAIL-CENS"),
                                     ("knowledge", "FAIL-KNOW"))
             if not all(v["pass"] for v in cells[part].values())]
    p_sup = {base: cells["superiority"][base]["p_sup"] if base in feasible else 1.0 for base in LITERATURE}
    statements = [x for x in G.holm(p_sup, LITERATURE) if x not in xchg_bad]
    # 사전 지정 보조 가설(8칸 Holm, 판정 아님)
    sec: Dict[str, Any] = {}
    for cond in spec["secondary"]["conditions"]:
        for base in LITERATURE:
            sec[f"{cond}|{base}"] = (cell(data, [P], [base], cond, POLICIES) if base in feasible
                                     else {"point": None, "p_sup": 1.0, "remark": "실행 불가(조정)"})
    rejected = [k for k in G.holm({k: v["p_sup"] for k, v in sec.items()}, list(sec))
                if k.split("|")[1] not in xchg_bad]
    return codes, cells, statements, {"cells": sec, "rejected": rejected, "gating": False}


# ------------------------------------------------------------------------------------------------ 판정
def feasible_literature(selected: Optional[Mapping[str, Any]]) -> List[str]:
    if selected is None:
        return list(LITERATURE)
    lit = selected.get("literature") or {}
    return [a for a in LITERATURE if (lit.get(a) or {}).get("status") == "SELECTED"]


def required_arms(selected: Optional[Mapping[str, Any]], route: str = "full") -> Dict[str, Tuple[str, ...]]:
    """관문별 필수 팔(9.3절 표, 사양 JSON ``g4.input_completeness``). v1.3의 9.7절 경로(``g2r_h37``)에서는 G4와 G3r를
    돌리지 않으므로 필수 팔이 없고, G2r은 H37과 실행 가능한 기존 방법이다(``g2r.futile_route``)."""
    lit = tuple(feasible_literature(selected))
    if route == s4tune().ROUTE_G2R_H37:
        return {"G4": (), "G3r": (), "G2r": (s4tune().FUTILE_ROUTE_ARM,) + lit}
    return {"G4": FACTORIAL + ("CUR",), "G3r": ("H38",) + COMPARATORS, "G2r": ("H38",) + lit}


def route_of(prereg: Mapping[str, Any]) -> Optional[str]:
    """``benchmark_s4_tune.eval_route``: ``full``, ``g2r_h37``(v1.3, 9.7절) 또는 None(평가하지 않는 상태)."""
    return s4tune().eval_route(prereg)


def _verdict(gate: str, codes: Iterable[str], cells: Mapping[str, Any], note: str = "", **extra: Any) -> Dict[str, Any]:
    ordered = [c for c in FAIL_ORDER[gate] if c in set(codes)]
    state = "PASS" if not ordered else "FAIL"
    return {"state": state, "codes": ordered,
            "first_line": f"{gate}: {state} ({', '.join(ordered)}) [{note + '; ' if note else ''}{LABEL}]",
            "cells": dict(cells), **extra}


#: v1.3 경로의 첫 줄 표지(9.6절의 첫 세 줄 형식은 그대로 두고 대괄호 안에 덧붙인다).
ROUTE_NOTES = {"G4": "평가 안 함, 9.7절", "G3r": "평가 안 함, 9.7절", "G2r": "제안 팔 H37, 9.7절 경로(v1.3)"}
#: v1.3 경로의 범위 문장(사양 JSON ``g2r.futile_route.statement_scope``, 감사 v1.3 MINOR-3). 첫 세 줄 다음에 둔다.
ROUTE_SCOPE = (f"{LABEL}; 경로 g2r_h37(9.7절, v1.3): 제안 팔 H37(S3 RAH, 모듈 L과 B 꺼짐) 대 기존 방법, "
               "Gen.3.8 모듈에 대한 주장 없음")


def arm_table(data: Data, arms: Mapping[str, Sequence[int]], conds: Sequence[str]) -> Dict[str, Any]:
    """모든 팔의 조건 x 정책 집합 평균(지도 평균의 평균)과 검열률."""
    out: Dict[str, Any] = {}
    for arm, seeds in arms.items():
        out[arm] = {}
        for cond in conds:
            out[arm][cond] = {}
            for label, pols in POLICY_SETS:
                row = {f: float(np.mean(data.values(arm, cond, pols, f, seeds))) for f in ("d95", "bapp", "bapp25", "k25")}
                n = len(data.map_ids) * len(seeds) * len(pols)
                row["censored"] = sum(bool(data.row(arm, cond, p, m, s)["censored"]) for p in pols
                                      for m in data.map_ids for s in seeds) / n
                out[arm][cond][label] = row
    return out


def decide(table: Sequence[Mapping[str, Any]], maps: Sequence[Tuple[str, str]], prereg: Mapping[str, Any], *,
           b: int = B_DEFAULT, selected: Optional[Mapping[str, Any]] = None,
           pre_codes: Optional[Mapping[str, Sequence[str]]] = None, errors: Optional[List[str]] = None,
           present_keys: Iterable[tuple] = (), aux_errors: Optional[Mapping[str, str]] = None,
           route: str = "full") -> Dict[str, Any]:
    """판정 행(:func:`table_keys`)의 G4, G3r, G2r. 관문마다 필수 팔의 완전성과 유일성을 보고, 그 관문에 코드가 없을 때만
    통계를 계산한다. ``pre_codes``는 앞 단계(동결, 값)에서 관문별로 이미 정해진 코드, ``present_keys``는 행은 있었으나
    걸러진 키(결측으로 다시 세지 않는다)다. ``b``는 시험 전용이다. ``route``가 ``g2r_h37``(v1.3, 9.7절)이면 G4와 G3r은
    FAIL-FUTILE(동결 문제가 있으면 FAIL-FREEZE를 더함)로 통계 없이 두고, G2r만 H37을 제안 팔로 9.5절 칸을 계산한다."""
    errors = list(errors or [])
    futile_route = route == s4tune().ROUTE_G2R_H37
    proposed = s4tune().FUTILE_ROUTE_ARM if futile_route else "H38"
    codes = {g: list((pre_codes or {}).get(g, ())) for g in GATES}
    drift = spec_problems(prereg)                       # 사양과 판정기 상수의 어긋남은 동결 불일치(통계를 내지 않는다)
    if drift:
        errors += [f"prereg spec: {m}" for m in drift]
        for g in GATES:
            codes[g].append("FAIL-FREEZE")
    conds = list(prereg["evaluation"]["conditions"])
    seeds = [int(s) for s in prereg["evaluation"]["seeds"]]
    maps = sorted((str(m), str(f)) for m, f in maps)
    family = dict(maps)
    required = required_arms(selected, route)
    aux_seeds = {a: [int(s) for s in prereg["arms"]["auxiliary"][a].get("seeds", seeds)] for a in AUXILIARY}
    aux_bad = dict(aux_errors or {})
    seen: Dict[tuple, Mapping[str, Any]] = {}
    bad_arms = set()
    keys_expected = set(table_keys())

    def flag(arm: Optional[str], code: str, msg: str) -> None:
        if arm in AUXILIARY:
            aux_bad.setdefault(str(arm), msg)
            return
        errors.append(msg)
        for g in GATES:
            if arm not in PRIMARY or arm in required[g]:
                codes[g].append(code)

    for n, r in enumerate(table):
        if not isinstance(r, Mapping) or set(r) != keys_expected:
            flag(None, "FAIL-KEYS", f"table row {n}: keys")
            continue
        arm = r["arm"]
        key = (arm, r["cond"], r["policy"], r["map_id"], int(r["seed"]))
        ss = aux_seeds.get(arm, seeds)
        if (arm not in PRIMARY + AUXILIARY or r["cond"] not in conds or r["policy"] not in POLICIES
                or key[4] not in ss or r["family"] != family.get(r["map_id"]) or key in seen):
            flag(arm, "FAIL-KEYS", f"table row {n}: key {key} duplicate or outside the plan")
            bad_arms.add(arm)
            continue
        seen[key] = r

    def full(arm: str, ss: Sequence[int]) -> set:
        return {(arm, c, p, m, s) for c in conds for p in POLICIES for m, _ in maps for s in ss}

    for g in GATES:
        expected = set().union(*[full(a, seeds) for a in required[g]])
        missing = expected - set(seen) - set(present_keys)
        if missing:
            errors.append(f"{g}: missing {len(missing)} keys, first {sorted(missing)[:3]}")
            codes[g].append("FAIL-DATA")
    feasible = feasible_literature(selected)
    if selected is not None and len(feasible) < len(LITERATURE):
        codes["G2r"].append("FAIL-INFEAS")
        errors.append(f"G2r: infeasible in tuning {sorted(set(LITERATURE) - set(feasible))}")
    if futile_route:                                   # 9.7절: 같은 자료로 G4를 다시 판정하지 않고, G3r은 돌리지 않는다
        for g in ("G4", "G3r"):
            codes[g] = ["FAIL-FUTILE"] + (["FAIL-FREEZE"] if "FAIL-FREEZE" in codes[g] else [])

    idx = g2().bootstrap_indices([f for _m, f in maps], b=b, seed=SEED)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()
    data = Data(seen, maps, seeds, idx, b)

    def computable(g: str) -> bool:
        """통계를 낼 수 있는지: 앞 단계 코드가 없고 필수 팔의 행이 모두 있다. G2r의 실행 불가는 남은 기준선을 기술한다."""
        blocked = set(codes[g]) - ({"FAIL-INFEAS"} if g == "G2r" else set())
        return not blocked and all(full(a, seeds) <= set(seen) for a in required[g])

    gates: Dict[str, Any] = {}
    factorial: Dict[str, Any] = {}
    cells: Dict[str, Any] = {}
    if computable("G4"):
        more, cells = gate_g4(data, prereg, conds)
        codes["G4"] += more
        factorial = factorial_tables(data, prereg, conds)
    notes = ROUTE_NOTES if futile_route else {}
    gates["G4"] = _verdict("G4", codes["G4"], cells, notes.get("G4", ""))
    cells = {}
    if computable("G3r"):
        more, cells = gate_g3r(seen, maps, prereg, b, resample_sha)
        codes["G3r"] += more
    gates["G3r"] = _verdict("G3r", codes["G3r"], cells, notes.get("G3r", ""),
                            role="reporting verdict; does not decide Gen.3.8 adoption")
    cells, statements, secondary = {}, [], {"cells": {}, "rejected": [], "gating": False}
    if computable("G2r") and feasible:
        more, cells, statements, secondary = gate_g2r(data, prereg, conds, feasible, proposed)
        if "FAIL-INFEAS" not in codes["G2r"]:                # S2 12.3: 실행 불가면 통계 사유를 더하지 않는다
            codes["G2r"] += more
        else:
            statements = []
    gates["G2r"] = _verdict("G2r", codes["G2r"], cells, notes.get("G2r", ""), individual_statements=statements,
                            secondary=secondary, proposed_arm=proposed)

    # 모든 팔의 표와 모드 고정 팔(행이 완전한 팔만, 동결 문제가 있으면 내지 않는다)
    arms: Dict[str, Any] = {}
    mode_lock: Dict[str, Any] = {}
    if not any("FAIL-FREEZE" in codes[g] for g in GATES):
        complete = {a: (aux_seeds.get(a, seeds)) for a in PRIMARY + AUXILIARY
                    if a not in aux_bad and a not in bad_arms and full(a, aux_seeds.get(a, seeds)) <= set(seen)}
        arms = arm_table(data, complete, conds)
        for a in ("HR", "HD"):
            if a in complete and "H37" in complete:
                for cond in conds:
                    pt, dr = data.ratio([a], ["H37"], cond, POLICIES, seeds=complete[a])
                    mode_lock[f"{a}|{cond}"] = {"point": pt, "ci": interval(dr), "seeds": complete[a]}
    for arm, why in aux_bad.items():
        errors.append(f"auxiliary arm {arm} omitted: {why}")
    for arm in AUXILIARY:
        if arm not in arms and arm not in aux_bad and any(k[0] == arm for k in seen):
            errors.append(f"auxiliary arm {arm} omitted: keys incomplete")

    def count(g: str) -> int:
        c = gates[g]["cells"]
        parts = {"G4": list(c), "G3r": list(c), "G2r": [k for k in c if k != "exchange"]}[g]
        return sum((2 if (g == "G3r" and k == "bytes") else 1) * len(c[k]) for k in parts)

    return {"gates": gates, "factorial": factorial, "arms": arms, "mode_lock": mode_lock, "modules": {},
            "cell_counts": {g: count(g) for g in GATES}, "resample_sha256": resample_sha, "errors": errors, "b": b,
            "statement_scope": ROUTE_SCOPE if futile_route else LABEL, "route": route}


# ------------------------------------------------------------------------------------------------ 원 행: 동결, 값, 모듈 기록
def phase2_problems(prereg: Mapping[str, Any]) -> List[str]:
    """FAIL-FREEZE (1): ``phase`` 2, ``phase2_freeze``의 필수 필드(``benchmark_s4_tune.PHASE2_FIELDS``)가 모두 있고 null 없음."""
    out = []
    if prereg.get("phase") != 2:
        out.append(f"prereg phase is {prereg.get('phase')!r}, not 2")
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return out + ["phase2_freeze is missing or not an object"]
    out += [f"phase2_freeze.{k} is missing" for k in s4tune().PHASE2_FIELDS if k not in p2]
    out += [f"phase2_freeze.{path} is null" for path in s3tune().null_paths(dict(p2))]
    return out


def add_modules(acc: Dict[str, Any], rec: Mapping[str, Any]) -> None:
    """``gen2.share.modules`` 하위 사전을 키 구조 그대로 더한다(수는 합, 목록은 칸별 합, 그 밖의 값은 버린다)."""
    for k, v in rec.items():
        if isinstance(v, Mapping):
            add_modules(acc.setdefault(k, {}), v)
        elif isinstance(v, (list, tuple)) and all(g3().is_number(x) for x in v):
            old = acc.get(k) or [0] * len(v)
            if len(old) == len(v):
                acc[k] = [a + x for a, x in zip(old, v)]
        elif g3().is_number(v):
            acc[k] = acc.get(k, 0) + v


def flatten_row(row: Mapping[str, Any], arm: str, cond: str, policy: str, family: str
                ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """S3 값 규칙에 기존 방법의 교환 완료율 규칙을 더한다(``rate1e4`` 행은 필수, 다른 조건은 있으면 검사)."""
    flat, bad = g3().flatten_row(row, arm, cond, policy, family)
    if bad:
        return None, bad
    share = g3().dig(row, "gen2", "share")
    ex = None
    if arm in LITERATURE:
        has = isinstance(share, dict) and "exchange_completion" in share
        if not has and cond == XCHG_CONDITION:
            return None, "exchange_completion missing in a rate1e4 baseline row"
        if has:
            if not g2().exchange_ok(share["exchange_completion"]):
                return None, "exchange_completion is not [numerator, denominator] with 0 <= num <= den"
            ex = [int(v) for v in share["exchange_completion"]]
    return dict(flat, exchange=ex), None


def judge_records(records: Sequence[Mapping[str, Any]], prereg: Mapping[str, Any], *, out_root: str = "",
                  source_problems: Sequence[str] = (), load_problems: Sequence[Mapping[str, Any]] = (),
                  b: int = B_DEFAULT) -> Dict[str, Any]:
    """``records``는 ``g3_decide.read_records``의 단위 기록. 동결 불일치(필수 팔 행, 봉인 분할)는 세 관문 모두의
    FAIL-FREEZE, 키·값 문제는 그 팔을 쓰는 관문에만, 보조 팔(NM, HR, HD)의 문제는 그 표만 생략한다."""
    sealed = g3().TEST_PATH
    p2 = prereg.get("phase2_freeze") or {}
    selected = p2.get("selected") or {}
    status = selected.get("status")
    freeze: List[str] = phase2_problems(prereg)
    if sealed.search(str(out_root).replace("\\", "/")):
        freeze.append(f"sealed split name in the output path {out_root}")
    freeze += list(source_problems) + g3().designation_problems(prereg)
    route = route_of(prereg)
    plans = (p2.get("plans") or {}).get("eval") or {}
    if status in STOP_STATES and route != s4tune().ROUTE_G2R_H37:
        spec_bad = [f"prereg spec: {m}" for m in s4tune().futile_route_problems(prereg)]
        if status == "FAIL-FUTILE":                     # 감사 v1.3 MINOR-1: 경로 사양과 도구 상수의 어긋남은 동결 불일치
            freeze += spec_bad
            spec_bad = []
        if plans:                                       # 평가 계획이 동결된 뒤 경로가 꺼지거나 상태가 바뀜
            freeze.append(f"a frozen evaluation plan exists but tuning status {status} gives no evaluation route")
        errors = freeze + [f"tuning status {status}: {selected.get('reason', '')}; the evaluation is not judged"]
        errors += spec_bad
        codes = [status] + (["FAIL-FREEZE"] if freeze and prereg.get("phase") == 2 else [])
        gates = {g: _verdict(g, codes, {}) for g in GATES}
        gates["G2r"].update(individual_statements=[], secondary={"cells": {}, "rejected": [], "gating": False})
        return {"gates": gates, "factorial": {}, "arms": {}, "mode_lock": {}, "modules": {},
                "cell_counts": {g: 0 for g in GATES}, "resample_sha256": None, "errors": errors, "b": b,
                "statement_scope": LABEL, "route": None}
    expect = (p2.get("expect") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    source = p2.get("arm_source_sha256")
    maps = sorted((plans.get("map_families") or {}).items())
    if [m for m, _ in maps] != sorted(prereg["evaluation"]["maps"]["ids"]):
        freeze.append("frozen evaluation maps differ from the prereg evaluation maps")
    if status in ("SELECTED", "FAIL-FUTILE") and not selected.get("literature"):
        freeze.append("phase2_freeze.selected.literature is missing")
    if route is None:                                   # 선택 상태가 없거나 알 수 없는 값: 평가 계획이 성립하지 않는다
        freeze.append(f"phase2_freeze.selected.status {status!r} has no evaluation route")
        route = "full"
    required = required_arms(selected, route)
    plan_arms = {v[0] for v in arm_of.values() if isinstance(v, (list, tuple)) and v}
    if route == s4tune().ROUTE_G2R_H37:                 # 감사 v1.3 MINOR-1: 동결 계획의 팔 집합이 경로와 같아야 한다
        if plan_arms != set(required["G2r"]):
            freeze.append(f"frozen evaluation plan arms {sorted(plan_arms)} differ from the route arms "
                          f"{sorted(required['G2r'])}")
    elif not set().union(*required.values()) <= plan_arms or not plan_arms <= set(PRIMARY + AUXILIARY):
        freeze.append(f"frozen evaluation plan arms {sorted(plan_arms)} do not hold the required arms of the full route")
    pre: Dict[str, List[str]] = {g: [] for g in GATES}
    errors: List[str] = []
    aux_bad: Dict[str, str] = {}
    present: set = set()
    modules: Dict[str, Dict[str, Dict[str, Any]]] = {}
    table: List[Dict[str, Any]] = []

    def problem(arm: Optional[str], code: str, msg: str, keys: Iterable[tuple] = ()) -> None:
        if arm in AUXILIARY and code != "FAIL-FREEZE":
            aux_bad.setdefault(str(arm), msg)
            return
        errors.append(msg)
        present.update(keys)
        for g in GATES:
            if code == "FAIL-FREEZE" and arm not in AUXILIARY or arm not in PRIMARY + AUXILIARY or arm in required[g]:
                pre[g].append(code)
        if arm in AUXILIARY:
            aux_bad.setdefault(str(arm), msg)

    for lp in load_problems:
        if lp.get("code"):
            problem(lp.get("arm"), str(lp["code"]), str(lp["msg"]))
        elif lp.get("arm") in AUXILIARY:
            aux_bad.setdefault(str(lp["arm"]), str(lp["msg"]))
        else:                                                    # 읽을 수 없는 단위: 그 키가 결측이 되어 FAIL-DATA
            errors.append(str(lp["msg"]))

    def row_key(r: Any, arm: str, cond: str, model: str) -> Optional[tuple]:
        return (arm, cond, model, str(r.get("map_id")), r.get("seed")) if isinstance(r, Mapping) else None

    fam = dict(maps)
    for rec in records:
        unit, shard = rec["unit"], rec["shard"]
        cname = unit["condition"]
        arm, cond = (arm_of.get(cname) or [None, None])
        if arm is None:
            problem(None, "FAIL-KEYS", f"{shard}/{rec['unit_id']}: condition {cname!r} is not in the frozen plan")
            continue
        all_keys = [k for k in (row_key(r, arm, cond, unit["model"]) for r in rec["rows"]) if k is not None]
        if sealed.search(shard) or not rec.get("plan_ok", True):
            problem(arm, "FAIL-FREEZE", f"{shard}: plan file or shard name differs from the freeze", all_keys)
            continue
        meta = rec.get("meta") or {}
        if (meta.get("plan_id") != rec.get("plan_id") or meta.get("harness_sha256") != expect.get("harness_sha256")
                or list(meta.get("maps") or []) != list(plans.get("maps") or [])):
            problem(arm, "FAIL-FREEZE", f"{shard}/{rec['unit_id']}: meta plan id, harness hash or maps differ", all_keys)
            continue
        for row in rec["rows"]:
            key = row_key(row, arm, cond, unit["model"])
            if key is None:
                problem(arm, "FAIL-VALUE", f"{shard}/{rec['unit_id']}: a row is not a JSON object")
                continue
            where = f"{shard}/{rec['unit_id']} {row.get('map_id')}"
            if any(sealed.search(str(row.get(k, ""))) for k in ("split", "role")):
                freeze.append(f"{where}: sealed split in the row")
                present.add(key)
                continue
            try:
                bad = (g3().settings_problem(row, unit, expect, prereg)
                       or g3().identity_problem(row, expect["by_condition"][cname], source))
            except KeyError as exc:
                bad = f"no frozen expectation for {exc}"
            if bad:
                problem(arm, "FAIL-FREEZE", f"{where}: {bad}", [key])
                continue
            flat, bad = flatten_row(row, arm, cond, unit["model"], fam.get(row["map_id"], ""))
            if bad:
                problem(arm, "FAIL-VALUE", f"{where}: {bad}", [key])
                continue
            table.append(flat)
            mod = g3().dig(row, "gen2", "share", "modules")
            if isinstance(mod, Mapping):
                acc = modules.setdefault(arm, {}).setdefault(cond, {"episodes": 0})
                acc["episodes"] += 1
                add_modules(acc, mod)
    if freeze:
        errors = freeze + errors
        for g in GATES:
            pre[g].append("FAIL-FREEZE")
    res = decide(table, maps, prereg, b=b, selected=selected or None, pre_codes=pre, errors=errors, present_keys=present,
                 aux_errors=aux_bad, route=route)
    res["modules"] = modules
    return res


def judge(out_root: Path, prereg_path: Optional[Path] = None, b: int = B_DEFAULT) -> Dict[str, Any]:
    """운영 경로. 대기열 종료 기록(``ended`` 참) 전에는 결과 행을 읽지 않는다. 조정에서 중단된 상태와 봉인 분할 이름의
    경로는 행을 읽지 않고 판정한다."""
    prereg = load_prereg(prereg_path)
    status = ((prereg.get("phase2_freeze") or {}).get("selected") or {}).get("status")
    stopped = status in STOP_STATES and route_of(prereg) != s4tune().ROUTE_G2R_H37      # v1.3 경로는 행을 읽는다
    if stopped or g3().TEST_PATH.search(str(out_root).replace("\\", "/")):
        return judge_records([], prereg, out_root=str(out_root), b=b)
    state_path = Path(out_root) / "queue_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if state.get("ended") is not True:
        raise RuntimeError("the evaluation queue has not ended; G4 is computed only after the queue end record")
    records, problems = g3().read_records(Path(out_root), prereg)
    src = g3().s3queue().source_problems(prereg)
    return judge_records(records, prereg, out_root=str(out_root), source_problems=src, load_problems=problems, b=b)


# ------------------------------------------------------------------------------------------------ 보고(9.6절)
def _est(c: Mapping[str, Any]) -> str:
    return f"{c['point']:.3f} [{c['ci'][0]:.3f}, {c['ci'][1]:.3f}]"


def _mark(ok: bool) -> str:
    return "통과" if ok else "불통과"


def module_summary(res: Mapping[str, Any]) -> Dict[str, Dict[str, str]]:
    """모듈마다 한 줄 문자열: D95r 기여, 바이트 기여, 비목표 조건 오작동 검사(노트북 계약)."""
    gate = res["gates"]["G4"]
    cells, fx = gate["cells"], res.get("factorial") or {}
    if not cells:
        text = f"계산 안 함(G4 {', '.join(gate['codes'])}) · {LABEL}"
        return {m: {"d95r": text, "bytes": text, "misfire": text} for m in MODULES}
    out: Dict[str, Dict[str, str]] = {}
    for x in MODULES:
        mis = {k.split("|")[0]: v for k, v in cells["e_misfire"].items() if k.endswith(f"ME_{x}")}
        worst = max(mis, key=lambda c: mis[c]["point"])
        n_ok = sum(v["pass"] for v in mis.values())
        misfire = (f"ME_{x} {len(mis)}조건 중 {n_ok}개 통과, 최대 점추정 {mis[worst]['point']:.3f}({worst}), "
                   f"{_mark(n_ok == len(mis))}")
        if x == "L":
            part = cells[f"b_{x}"]
            key = next(k for k in part if k.endswith(f"ME_{x}|pooled"))
            cond = key.split("|")[0]
            main = part[key]
            loo = next(v for k, v in part.items() if "|H38:" in k)
            d95 = (f"{cond} ME_{x} {_est(main)}, p_sup {main['p_sup']:.4f}, 하나 빼기 {loo['point']:.3f}, "
                   f"{_mark(all(v['pass'] for v in part.values()))}")
            b = fx["bytes"][x][cond]["pooled"]["main_effect"]
            bytes_ = f"{cond} 바이트 ME_{x} {_est(b)}(보고만)"
        else:
            conds = fx["d95r"][x]
            points = {c: conds[c]["pooled"]["main_effect"]["point"] for c in conds}
            lo, hi = min(points, key=points.get), max(points, key=points.get)
            d95 = f"D95r ME_{x} {points[lo]:.3f}({lo})~{points[hi]:.3f}({hi}) (보고만)"
            bytes_ = "; ".join(f"{k.split('|')[0]} 하나 빼기 {_est(v)} {_mark(v['pass'])}"
                               for k, v in cells["b_B"].items())
        out[x] = {"d95r": f"{d95} · {LABEL}", "bytes": f"{bytes_} · {LABEL}", "misfire": f"{misfire} · {LABEL}"}
    return out


def build_report(res: Mapping[str, Any]) -> Dict[str, Any]:
    return {"first_lines": [res["gates"][g]["first_line"] for g in GATES], "module_summary": module_summary(res),
            **{k: res[k] for k in ("gates", "factorial", "arms", "mode_lock", "modules", "cell_counts",
                                   "resample_sha256", "errors", "b", "statement_scope")},
            "route": res.get("route")}


def _fmt(v: Any) -> str:
    if isinstance(v, bool):
        return "예" if v else "아니오"
    if isinstance(v, float):
        return f"{v:.4f}"
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, float) for x in v):
        return f"[{v[0]:.4f}, {v[1]:.4f}]"
    return "-" if v is None else str(v).replace("|", " / ")


def _md_table(rows: Mapping[str, Mapping[str, Any]]) -> List[str]:
    """칸 사전 -> 표. 중첩 사전(정책별, 검열 민감도)은 JSON에만 둔다."""
    cols = list(dict.fromkeys(k for v in rows.values() for k, x in v.items() if not isinstance(x, dict)))
    out = ["| 칸 | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    out += ["| " + _fmt(name) + " | " + " | ".join(_fmt(v.get(c)) for c in cols) + " |" for name, v in rows.items()]
    return out


def report_markdown(rep: Mapping[str, Any]) -> str:
    route = rep.get("route") == s4tune().ROUTE_G2R_H37
    lines = list(rep["first_lines"]) + ([ROUTE_SCOPE] if route else []) + ["", f"# S4 판정 보고 ({LABEL})", ""]
    lines += [f"## 모듈 기여 요약 ({LABEL})", "", "| 모듈 | D95r | 바이트 | 오작동 |", "|---|---|---|---|"]
    lines += [f"| {m} | {_fmt(v['d95r'])} | {_fmt(v['bytes'])} | {_fmt(v['misfire'])} |"
              for m, v in rep["module_summary"].items()]
    for g in GATES:
        gate = rep["gates"][g]
        who = f" {gate.get('proposed_arm') or s4tune().FUTILE_ROUTE_ARM} 대 기존 방법" if route and g == "G2r" else ""
        for part, cells in gate["cells"].items():
            lines += ["", f"## {g}{who} {part} {len(cells)}칸 ({LABEL})", ""] + _md_table(cells)
        if g == "G2r":
            lines += ["", f"## G2r 개별 우위 문장 대상: {', '.join(gate['individual_statements']) or '없음'} ({LABEL})"]
            sec = gate["secondary"]
            if sec["cells"]:
                lines += ["", f"## G2r 보조 가설 8칸 Holm, 판정 아님, 기각: {', '.join(sec['rejected']) or '없음'} ({LABEL})",
                          ""] + _md_table(sec["cells"])
    for metric, table in (rep["factorial"] or {}).items():
        lines += ["", f"## 요인 효과 {metric} ({LABEL})", "",
                  "| 효과 | 조건 | 정책 | 대비 | 점추정 | 구간 | 표시 |", "|---|---|---|---|---|---|---|"]
        for x, per_cond in table.items():
            if x == "interaction":
                flat = [(f"상호작용 {pair}", c, p, "비의 비", v) for pair, cc in per_cond.items()
                        for c, pp in cc.items() for p, v in pp.items()]
            else:
                flat = [(f"ME_{x}" if name == "main_effect" else f"{x}", c, p, name, v) for c, pp in per_cond.items()
                        for p, vv in pp.items() for name, v in vv.items()]
            lines += [f"| {e} | {c} | {p} | {n} | {v['point']:.4f} | {_fmt(v['ci'])} | {v['label']} |"
                      for e, c, p, n, v in flat]
    if rep["arms"]:
        lines += ["", f"## 팔별 값 ({LABEL})", "", "| 팔 | 조건 | 정책 | D95r | 검열률 | 생성 바이트 | 25결정 바이트 | K25 |",
                  "|---" * 8 + "|"]
        lines += [f"| {a} | {c} | {p} | {v['d95']:.1f} | {v['censored']:.3f} | {v['bapp']:.0f} | {v['bapp25']:.0f} | "
                  f"{v['k25']:.3f} |" for a, cc in rep["arms"].items() for c, pp in cc.items() for p, v in pp.items()]
    if rep["mode_lock"]:
        lines += ["", f"## 모드 고정 팔 대 H37 ({LABEL})", ""] + _md_table(rep["mode_lock"])
    if rep["modules"]:
        lines += ["", f"## 모듈 발동 기록, 에피소드 합 ({LABEL})", "",
                  "막대그림(κ 분포 등)과 가상 계수는 JSON ``modules``에 있다.", "", "| 팔 | 조건 | 항목 | 값 |", "|---|---|---|---|"]

        def walk(prefix: str, v: Any):
            if isinstance(v, Mapping):
                for k, x in v.items():
                    if k not in ("virtual",):
                        yield from walk(f"{prefix}.{k}" if prefix else str(k), x)
            elif not isinstance(v, list):
                yield prefix, v
        lines += [f"| {a} | {c} | {k} | {_fmt(v)} |" for a, cc in rep["modules"].items() for c, rec in cc.items()
                  for k, v in walk("", rec)]
    if rep["errors"]:
        lines += ["", "## 오류와 생략", ""] + [f"- {e}" for e in rep["errors"][:100]]
    return "\n".join(lines) + "\n"


def write_report(rep: Mapping[str, Any], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    path.with_suffix(".md").write_text(report_markdown(rep), encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S4 judge: G4, G3r, G2r (prereg section 9)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("judge")
    p.add_argument("--out-root", default=None, help="evaluation queue output (default MA_SLAM_GEN3_OUT)")
    p.add_argument("--prereg", default=None)
    p.add_argument("--out", default=None, help="report JSON (default <out-root>/analysis/g4_report.json)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    root = str(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", ""))
    if not root:
        print("refused: give --out-root or MA_SLAM_GEN3_OUT", file=sys.stderr)
        return 3
    out_root = Path(root).expanduser()
    try:
        res = judge(out_root, a.prereg)
    except RuntimeError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    out = Path(a.out) if a.out else out_root / "analysis" / "g4_report.json"
    rep = build_report(res)
    write_report(rep, out)
    print("\n".join(rep["first_lines"]))
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
