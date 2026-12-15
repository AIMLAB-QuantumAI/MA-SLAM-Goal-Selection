"""Gen.3.9(S5) 0단계 비트 동일 회귀(명세 `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` 6.3절).

기준 코드(S4 평가 시작 커밋, ``git archive`` 사본)와 지금 작업 트리를 같은 표본에서 돌려 비교한다. 에피소드 지문은 동결 하니스
``regress_gen37.run_one``(S2 명세 15.3절 비교 항목)을 그대로 불러 만들고, S4의 ``regress_gen38``이 쓰는 표본 다섯 묶음을 그대로 쓴다.
여기에 B를 켠 경로 두 묶음을 더한다(재감사 MINOR 1).

묶음: C10(102), H37_off(42), H37_shadow(42), HB_HR_HD(54), baselines_r4(24), P5_path(18), P5L_path(18).
P5_path는 P5(H37 + B, ``mod_loss`` 꺼짐, beta 1.15, ``tcp_like``) x train_v2 앞 3장 x 시드 0 x 두 정책 x 목표 세 조건
(rate1e4, loss30, sub_ghz_lowrate)이고 P5L_path는 같은 표본에 ``mod_loss``를 켠다. 기준 258, 새 코드 300, 합 558이다.
S4 평가 시작 커밋이 ``shadow``를 지원하면 ``--shadow-base``로 기준 쪽도 H37_shadow(42)를 돌려 기준 300, 합 600이다
(재감사 NOTE 7). 이때 shadow 묶음은 기준의 같은 묶음과 대조하고, 아니면 옵션 없는 H37_off와 대조한다.
S5 회귀는 ``--shadow-base``의 600 에피소드다(총괄 결정). 대조(``--compare``)는 이를 요구한다(구현 감사 m6): 기준 커밋은 40자
전체 해시여야 하고(접두사는 거부), 두 쪽 기록의 ``shadow_base``가 같은 참이어야 한다. 기록 형식, 지문 계산, 사례 목록, 조각 선택은
바꾸지 않는다.

회귀 보고는 P5 경로 두 묶음의 ``trimmed_sends`` 합(기준 쪽과 새 코드 쪽)을 적는다(재감사 NOTE 1). 이 값은 판정에 쓰지 않는다.

    python scripts/gen3/regress_gen39.py --make-base [--ref-commit HASH] [--dest BASE]
    python scripts/gen3/regress_gen39.py --record base --root BASE --commit HASH [--shadow-base] --out DIR [--shard i/n]
    python scripts/gen3/regress_gen39.py --record new [--shadow-base] --out DIR [--shard i/n]
    python scripts/gen3/regress_gen39.py --compare [--ref-commit HASH] --out DIR

``--ref-commit``을 주지 않으면 S5 사전등록 JSON의 ``base_commit``이 16진 해시일 때 그것을 쓴다(동결 전에는 채워지지 않는다).
``--out``을 주지 않으면 ``MA_SLAM_GEN3_OUT``, 그것도 없으면 ``outputs/gen3/gen39_regress_<YYYYMMDD>/``다. ``--bundles``, ``--limit``,
``--horizon``은 연기 시험용이며, 표본이 모자라거나 지평이 1200이 아닌 대조는 PASS가 될 수 없다(``--allow-partial``이면 불일치가 없을 때
``PARTIAL``).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
R38_PATH = ROOT / "scripts" / "gen3" / "regress_gen38.py"
S5_PREREG = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"
FORMAT = "gen39_regress_v1"
HORIZON = 1200
SIDES = ("base", "new")
P5_BUNDLES = ("P5_path", "P5L_path")
#: 6.3절 표의 묶음별 에피소드 수(새 코드 쪽). 기준 쪽은 H37_shadow를 뺀 258(``--shadow-base``이면 300)이다.
EXPECTED_BUNDLES = {"C10": 102, "H37_off": 42, "H37_shadow": 42, "HB_HR_HD": 54, "baselines_r4": 24, "P5_path": 18, "P5L_path": 18}
NEW_EPISODES, BASE_EPISODES, SHADOW_EPISODES = 300, 258, 42


def _load_g38():
    if "regress_gen38_frozen" not in sys.modules:
        spec = importlib.util.spec_from_file_location("regress_gen38_frozen", R38_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    return sys.modules["regress_gen38_frozen"]


g38 = _load_g38()
r37 = g38.r37
RegressError = r37.RegressError
BUNDLES = tuple(g38.BUNDLES) + P5_BUNDLES
SHADOW = g38.SHADOW


def load_specs() -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    s4, s3 = g38.load_specs()
    return s4, s3, json.loads(S5_PREREG.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ 표본
def target_conditions(s5: Mapping[str, Any]) -> Tuple[str, ...]:
    """P5 경로 표본의 목표 세 조건. 사전등록 ``conditions``에서 ``f1``이 참인 조건(rate1e4, loss30, sub_ghz_lowrate)과 같아야 한다."""
    names = tuple(g38.ABLATION_CONDITIONS)
    if {c for c, v in s5["conditions"].items() if v.get("f1")} != set(names):
        raise RegressError(f"the target conditions {names} differ from the preregistered F1 conditions")
    return names


def p5_arms(s4: Mapping[str, Any], s3: Mapping[str, Any], s5: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """P5와 P5 + L의 (share, protocol, params, options). H37의 설정에 B를 더한다. beta는 동결 순서의 첫 값, 소진 한도는 사양의 고정값이다."""
    grid = s5["tuning"]["grids"]["P5"]
    beta = grid["order"][0][1][0]
    fixed = grid["fixed"]
    h37 = g38.arm_settings(s4, s3)["H37"]
    if fixed["transport"] != h37["protocol"] or fixed["mod_loss"] != "off":
        raise RegressError(f"P5 fixed settings {fixed} differ from the H37 transport {h37['protocol']} or module L off")
    if s5["arms"]["P5"]["options"]["mod_budget"] != "on":
        raise RegressError("the preregistered P5 does not turn module B on")
    budget = {"mod_budget": "on", "budget_beta": beta, "budget_burst_bytes": int(fixed["budget_burst_bytes"])}
    p5 = dict(h37, options={**h37["options"], **budget})
    return {"P5": p5, "P5L": dict(p5, options={**p5["options"], "mod_loss": "on"})}


def cases(side: str, s4: Mapping[str, Any], s3: Mapping[str, Any], s5: Mapping[str, Any], *,
          shadow_base: bool = False) -> List[Dict[str, Any]]:
    """한쪽 코드가 돌릴 사례(순서 고정). S4 표본 뒤에 P5 두 묶음을 붙인다. ``shadow_base``이면 기준 쪽도 H37_shadow를 돌린다."""
    if side not in SIDES:
        raise ValueError(f"side must be one of {SIDES}")
    out = g38.cases("new" if (side == "new" or shadow_base) else "base", s4, s3)
    arms = p5_arms(s4, s3, s5)
    for bundle, name in zip(P5_BUNDLES, ("P5", "P5L")):
        arm = arms[name]
        for cond in target_conditions(s5):
            profile = s5["conditions"][cond]["profile"]
            for rules in g38.RULES_SET:
                for m in range(g38.N_MAPS):
                    out.append({"bundle": bundle, "arm": [f"{name}@{cond}", profile, arm["protocol"], arm["share"], dict(arm["options"])],
                                "params": dict(arm["params"]), "rules": rules, "m": m})
    return out


def reference_key(key: str, shadow_base: bool = False) -> str:
    """새 코드 사례가 비교할 기준 코드 사례. ``shadow``는 기준도 돌렸으면 같은 묶음, 아니면 옵션 없는 같은 설정이다."""
    return key if shadow_base else g38.reference_key(key)


def check_counts(s4: Mapping[str, Any], s3: Mapping[str, Any], s5: Mapping[str, Any], *, shadow_base: bool = False) -> None:
    g38.check_counts(s4, s3)
    new = cases("new", s4, s3, s5)
    got = {b: sum(c["bundle"] == b for c in new) for b in BUNDLES}
    base_n = len(cases("base", s4, s3, s5, shadow_base=shadow_base))
    want_base = BASE_EPISODES + (SHADOW_EPISODES if shadow_base else 0)
    if got != EXPECTED_BUNDLES or len(new) != NEW_EPISODES or base_n != want_base:
        raise RegressError(f"sample counts {got} (new {len(new)}, base {base_n}) differ from the spec "
                           f"{EXPECTED_BUNDLES} (new {NEW_EPISODES}, base {want_base})")
    keys = [g38.case_key(c, {"val_v2": [f"v{k}" for k in range(3)], "train_v2": [f"t{k}" for k in range(3)]}) for c in new]
    if len(set(keys)) != len(keys):
        raise RegressError("duplicate case keys in the sample")


FULL_COMMIT = re.compile(r"[0-9a-f]{40}")


def is_full_commit(value: Any) -> bool:
    """전체 40자 16진 커밋 해시인가(접두사는 아니다)."""
    return isinstance(value, str) and FULL_COMMIT.fullmatch(value.lower()) is not None


def resolve_ref_commit(arg: Optional[str], s5: Mapping[str, Any], *, require_full: bool = False) -> str:
    """기준 커밋. ``require_full``(대조 쪽)이면 40자 전체 해시여야 하고 접두사는 거부한다(구현 감사 m6). 기준 보관본을 만들 때는
    ``git rev-parse``가 접두사를 전체로 풀므로 접두사도 받는다."""
    value = arg
    if not value:
        declared = str(s5.get("base_commit") or "")
        if not re.fullmatch(r"[0-9a-f]{7,40}", declared):
            raise RegressError("pass --ref-commit: the S4 evaluation start commit is not filled in the S5 preregistration yet")
        value = declared
    if require_full and not is_full_commit(value):
        raise RegressError(f"the reference commit {value!r} must be the full 40-character hash (a prefix does not pass); "
                           f"--make-base prints it")
    return value


# ------------------------------------------------------------------------------------------------ 실행
def policy_records(extra: Mapping[str, Any]) -> Dict[str, Any]:
    """``regress_gen38.policy_records``에 B 모듈의 정수 기록(``trimmed_sends`` 등, 가상 초과 표는 뺀다)을 더한다."""
    rec = g38.policy_records(extra)
    budget = ((extra.get("modules") or {}).get("B") or {})
    rec["budget"] = {k: r37._jsonable(v) for k, v in budget.items() if k != "virtual"} if budget else None
    return rec


class _Harness(g38._Harness):
    """``regress_gen38._Harness``와 같고, 닫기 직전에 뽑는 정책 기록에 B 모듈 기록을 더한다."""

    def policy_runtime(self, setup, env):
        close = env.close

        def closing():
            try:
                share = getattr(env, "_gen3_share", None)
                self.records = policy_records(share.extra_summary()) if share is not None else None
            finally:
                close()
        env.close = closing
        return self._h.policy_runtime(setup, env)


def run_case(h, suite, map_id: str, case: Mapping[str, Any]) -> Dict[str, Any]:
    proxy = _Harness(h, case)
    arm = tuple(case["arm"][:4]) + (dict(case["arm"][4]),)
    fingerprint = r37.run_one(proxy, suite, map_id, arm, case["rules"])
    return {"fingerprint": fingerprint, "records": proxy.records}


def _loaded_sources(root: Path, forbid: Optional[Path]) -> Dict[str, str]:
    """``regress_gen37.loaded_sources``에서 세 회귀 도구 자신을 뺀다(작업 트리에 있어 보관본 검사에 걸린다)."""
    mine = {Path(__file__).resolve(), R38_PATH.resolve(), Path(r37.__file__).resolve()}
    held = {n: m for n, m in list(sys.modules.items())
            if getattr(m, "__file__", None) and Path(m.__file__).resolve() in mine}
    for n in held:
        del sys.modules[n]
    try:
        return r37.loaded_sources(root, forbid=forbid)
    finally:
        sys.modules.update(held)


def record_run(side: str, root: Path, commit_arg: Optional[str], shard: str, *, suite_dir: Optional[str] = None,
               bundles: Optional[Sequence[str]] = None, limit: Optional[int] = None, horizon: int = HORIZON,
               shadow_base: bool = False) -> Dict[str, Any]:
    s4, s3, s5 = load_specs()
    check_counts(s4, s3, s5, shadow_base=shadow_base)
    todo = cases(side, s4, s3, s5, shadow_base=shadow_base)
    sel = r37.parse_shard(shard, len(todo))                       # 사례를 돌리거나 모듈을 불러오기 전에 범위를 확인한다
    root = Path(root).resolve()
    foreign = root != ROOT
    if side == "base" and not foreign:
        raise RegressError("--record base needs --root with the extracted reference code")
    if side == "new" and foreign:
        raise RegressError("--record new runs the work tree: do not pass another --root")
    picked = [c for k, c in enumerate(todo) if sel is None or k % sel[1] == sel[0]]
    if bundles:
        if set(bundles) - set(BUNDLES):
            raise ValueError(f"unknown bundle in {bundles}; choose from {BUNDLES}")
        picked = [c for c in picked if c["bundle"] in bundles]
    if limit is not None:
        picked = picked[:limit]
    code = r37.code_commit(root, commit_arg)
    if foreign:
        sys.path[:] = [p for p in sys.path if not r37._under(p, ROOT)]
    for p in (str(root / "scripts"), str(root)):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)
    h = r37._harness(root)
    suite_path = Path(suite_dir) if suite_dir else g38.default_suite_dir()
    suites, maps = {}, {}
    for split in ("val_v2", "train_v2"):
        args = h.make_parser().parse_args(["--split", split, "--policy", "r1_local_window", "--seeds", "0",
                                           "--max-maps", str(g38.N_MAPS), "--suite-dir", str(suite_path)])
        suites[split] = h.build_plan(args)["_suite"]
        maps[split] = sorted(suites[split].ids)[:g38.N_MAPS]
    if maps["train_v2"] != s4["tuning"]["maps"]["ids"][:g38.N_MAPS]:
        raise RegressError(f"train_v2 maps {maps['train_v2']} differ from the spec's first {g38.N_MAPS}")
    r37.HORIZON = int(horizon)
    episodes: Dict[str, Any] = {}
    for case in picked:
        key = g38.case_key(case, maps)
        if key in episodes:
            raise RegressError(f"duplicate case key {key}")
        split = g38.split_of(case)
        t0 = time.time()
        episodes[key] = run_case(h, suites[split], maps[split][case["m"]], case)
        print(f"{len(episodes)}/{len(picked)} {key} ({time.time() - t0:.1f}s)", flush=True)
    meta = {"side": side, "root": str(root), **code,
            "sources": _loaded_sources(root, ROOT if foreign else None),
            "python": sys.version.split()[0], "numpy": r37.np.__version__, "platform": sys.platform,
            "shard": shard or "", "horizon": int(horizon), "suite_dir": str(suite_path), "shadow_base": bool(shadow_base),
            "expected_keys": [g38.case_key(c, maps) for c in todo], "selected_keys": list(episodes)}
    return {"format": FORMAT, "meta": meta, "episodes": episodes}


# ------------------------------------------------------------------------------------------------ 대조
def _dump(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True)


def episode_problems(key: str, new: Mapping[str, Any], ref: Mapping[str, Any], shadow_base: bool = False) -> List[str]:
    """한 사례의 불일치. 비교 항목은 ``regress_gen38``과 같다. 기준도 shadow를 돌렸으면 shadow 묶음을 일반 묶음처럼 대조한다."""
    bundle = key.split("|", 1)[0]
    if not (shadow_base and bundle == SHADOW):
        return g38.episode_problems(key, new, ref)
    problems = [p.replace("H37_shadow_both|", f"{SHADOW}|", 1)
                for p in g38.episode_problems(key.replace(f"{SHADOW}|", "H37_shadow_both|", 1), new, ref)]
    options = dict(((new.get("fingerprint") or {}).get("condition") or {}).get("options") or {})
    given = {k: options.get(k) for k in g38.MODULE_KEYS}
    if any(v != "shadow" for v in given.values()):
        problems.append(f"{key}: the shadow case did not run with all modules shadow ({given})")
    for side, rec in (("new", new), ("base", ref)):
        if "budget" in ((rec.get("records") or {}).get("gate_deferral_keys") or []):
            problems.append(f"{key}: the {side} shadow run has gate_deferrals['budget']")
    return problems


def _merge(records: Sequence[Mapping[str, Any]], side: str, problems: List[str]) -> Dict[str, Any]:
    episodes: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    metas = []
    for k, rec in enumerate(records):
        meta = rec.get("meta") or {}
        if rec.get("format") != FORMAT or meta.get("side") != side:
            problems.append(f"{side} record {k}: wrong format or side")
            continue
        metas.append(meta)
        if sorted(rec.get("episodes") or {}) != sorted(meta.get("selected_keys") or []):
            problems.append(f"{side} record {k}: episodes differ from its selected keys")
        for name, sha in (meta.get("sources") or {}).items():
            if sources.setdefault(name, sha) != sha:
                problems.append(f"{side} records load different versions of {name}")
        for key, v in (rec.get("episodes") or {}).items():
            if key in episodes:
                problems.append(f"{side}: duplicate key {key}")
            elif key not in (meta.get("expected_keys") or []):
                problems.append(f"{side}: unexpected key {key}")
            else:
                episodes[key] = v
    if not metas:
        problems.append(f"no {side} record")
        return {"episodes": episodes, "sources": sources, "commit": None, "dirty": None, "expected": [], "horizon": None,
                "environment": None, "shadow_base": None}
    first = metas[0]
    for field in ("commit", "dirty", "expected_keys", "horizon", "python", "numpy", "platform", "suite_dir", "shadow_base"):
        if any(m.get(field) != first.get(field) for m in metas[1:]):
            problems.append(f"{side} records differ in {field}")
    return {"episodes": episodes, "sources": dict(sorted(sources.items())), "commit": first.get("commit"),
            "dirty": first.get("dirty"), "expected": list(first.get("expected_keys") or []), "horizon": first.get("horizon"),
            "environment": {f: first.get(f) for f in ("python", "numpy", "platform", "suite_dir")},
            "shadow_base": first.get("shadow_base")}


def trimmed_report(base: Mapping[str, Any], new: Mapping[str, Any]) -> Dict[str, Any]:
    """P5 경로 두 묶음의 B 모듈 기록 합. 기록이 없는 쪽(기준 코드가 키를 갖지 않는 경우)은 ``None``이다."""
    out: Dict[str, Any] = {}
    for bundle in P5_BUNDLES:
        row: Dict[str, Any] = {}
        for side, rec in (("base", base), ("new", new)):
            budgets = [((e.get("records") or {}).get("budget")) for k, e in rec["episodes"].items() if k.split("|", 1)[0] == bundle]
            have = [b for b in budgets if b]
            row[side] = {"episodes": len(budgets),
                         **{f: (sum(int(b.get(f, 0)) for b in have) if have else None)
                            for f in ("trimmed_sends", "deferred_map", "deferred_summary")}}
        out[bundle] = row
    return out


def compare_records(base_records: Sequence[Mapping[str, Any]], new_records: Sequence[Mapping[str, Any]], *,
                    ref_commit: str, allow_partial: bool = False, require_shadow_base: bool = True) -> Dict[str, Any]:
    """기준 쪽과 새 코드 쪽 기록을 대조한다. 구현 감사 m6의 대조 쪽 규칙:

    * 기준 커밋은 40자 전체 해시여야 하고(``ref_commit``과 기록의 커밋 모두), 기록의 커밋이 ``ref_commit``과 같아야 한다. 접두사는
      통과하지 못한다.
    * 두 쪽 기록이 ``shadow_base``(불)를 적고 서로 같아야 한다.
    * S5 회귀는 ``--shadow-base``의 600 에피소드(기준 300 + 새 코드 300)다. ``require_shadow_base``가 거짓이면(558 시험용) 해당
      사실을 ``incomplete``에 적어 PASS가 될 수 없다.
    P5 경로 두 묶음의 ``trimmed_sends`` 합은 이전처럼 보고한다(판정 밖)."""
    problems: List[str] = []
    incomplete: List[str] = []
    base, new = _merge(base_records, "base", problems), _merge(new_records, "new", problems)
    for side, rec in (("base", base), ("new", new)):
        if rec["environment"] is not None and not isinstance(rec["shadow_base"], bool):
            problems.append(f"{side} records do not state the shadow mode (shadow_base is {rec['shadow_base']!r})")
    shadow_base = base["shadow_base"] is True
    if (isinstance(base["shadow_base"], bool) and isinstance(new["shadow_base"], bool)
            and base["shadow_base"] != new["shadow_base"]):
        problems.append(f"shadow_base differs: base {base['shadow_base']}, new {new['shadow_base']}")
    if not shadow_base and isinstance(base["shadow_base"], bool):
        note = ("the S5 regression runs 600 episodes with --shadow-base (reference 300 + new 300); this record set has "
                f"shadow_base False (558 episodes)")
        (incomplete if not require_shadow_base else problems).append(note)
    if not is_full_commit(ref_commit):
        problems.append(f"the reference commit {ref_commit!r} is not a full 40-character hash (a prefix does not pass)")
    if base["commit"] is None:
        problems.append("the base records carry no commit")
    elif not is_full_commit(base["commit"]):
        problems.append(f"the base record commit {base['commit']!r} is not a full 40-character hash (a prefix does not pass)")
    elif is_full_commit(ref_commit) and str(base["commit"]).lower() != str(ref_commit).lower():
        problems.append(f"reference commit {base['commit']} is not {ref_commit}")
    if base["environment"] != new["environment"]:
        problems.append(f"environments differ: base {base['environment']} new {new['environment']}")
    if base["horizon"] != new["horizon"]:
        problems.append("base and new horizons differ")
    elif base["horizon"] != HORIZON:
        incomplete.append(f"horizon {base['horizon']} is not {HORIZON}")
    want_base = BASE_EPISODES + (SHADOW_EPISODES if shadow_base else 0)
    if base["expected"] and len(base["expected"]) != want_base:
        problems.append(f"the base sample has {len(base['expected'])} episodes, not {want_base}")
    if new["expected"] and len(new["expected"]) != NEW_EPISODES:
        problems.append(f"the new sample has {len(new['expected'])} episodes, not {NEW_EPISODES}")
    differing = sorted(f for f in set(base["sources"]) | set(new["sources"]) if base["sources"].get(f) != new["sources"].get(f))
    if base["sources"] and new["sources"] and not differing:
        incomplete.append("base and new loaded identical sources: not a pre/post revision comparison")
    for side, rec in (("base", base), ("new", new)):
        missing = [k for k in rec["expected"] if k not in rec["episodes"]]
        if missing:
            incomplete.append(f"{side}: {len(missing)} of {len(rec['expected'])} episodes missing (first {missing[0]})")
    mismatches: List[str] = []
    bundles = {b: {"expected": 0, "compared": 0, "mismatched": 0} for b in BUNDLES}
    for key in new["expected"]:
        bundles[key.split("|", 1)[0]]["expected"] += 1
    compared = 0
    for key, episode in new["episodes"].items():
        ref = base["episodes"].get(reference_key(key, shadow_base))
        if ref is None:
            incomplete.append(f"{key}: no reference episode")
            continue
        compared += 1
        row = bundles[key.split("|", 1)[0]]
        row["compared"] += 1
        found = episode_problems(key, episode, ref, shadow_base)
        if found:
            row["mismatched"] += 1
            mismatches.append(key)
            problems.extend(found)
    if not compared:
        problems.append("empty comparison")
    if problems or (incomplete and not allow_partial):
        state = "FAIL-REGRESS"
    else:
        state = "PARTIAL" if incomplete else "PASS"
    value_notes = []                                           # 판정 밖 참고: 키가 같은 기록의 값 차이
    for key, episode in new["episodes"].items():
        ref = base["episodes"].get(reference_key(key, shadow_base)) or {}
        a = (episode.get("records") or {}).get("extra_values") or {}
        b = (ref.get("records") or {}).get("extra_values") or {}
        diff = sorted(f for f in set(a) & set(b) if _dump(a[f]) != _dump(b[f]))
        if diff:
            value_notes.append(f"{key}: record values differ in {diff}")

    def digest(sources: Mapping[str, str]) -> str:
        return hashlib.sha256("".join(f"{k}\t{v}\n" for k, v in sorted(sources.items())).encode()).hexdigest()

    trimmed = trimmed_report(base, new)
    return {"state": state, "reference_commit": base["commit"], "new_commit": new["commit"], "shadow_base": shadow_base,
            "new_uncommitted": new["dirty"], "has_uncommitted_changes": bool(new["dirty"]),
            "episodes": {"reference_code": len(base["episodes"]), "new_code": len(new["episodes"]), "compared": compared,
                         "total": len(base["episodes"]) + len(new["episodes"])},
            "bundles": bundles, "mismatches": mismatches, "problems": problems, "incomplete": incomplete,
            "p5_trimmed_sends": trimmed,
            "p5_trim_branch_reached": any((v["new"]["trimmed_sends"] or 0) > 0 for v in trimmed.values()),
            "record_value_notes": value_notes, "differing_sources": differing,
            "source_sha256": {"base": digest(base["sources"]), "new": digest(new["sources"])},
            "sources": {"base": base["sources"], "new": new["sources"]}, "environment": new["environment"]}


# ------------------------------------------------------------------------------------------------ CLI
def out_dir(arg: Optional[str]) -> Path:
    v = arg or os.environ.get("MA_SLAM_GEN3_OUT")
    path = Path(v).expanduser() if v else ROOT / "outputs" / "gen3" / f"gen39_regress_{time.strftime('%Y%m%d')}"
    return path.resolve()


def record_name(side: str, shard: str) -> str:
    return f"record_{side}_{shard.replace('/', 'of') if shard else 'all'}.json"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.9 (S5) stage-0 bit-exact regression (spec 6.3)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--make-base", action="store_true", help="extract git archive of the reference commit")
    g.add_argument("--record", choices=SIDES, help="run one side's sample and write its fingerprints")
    g.add_argument("--compare", action="store_true", help="compare all records in --out")
    ap.add_argument("--ref-commit", default=None, help="S4 evaluation start commit (default: base_commit of the S5 preregistration)")
    ap.add_argument("--dest", default=None, help="--make-base target directory (default: system temp)")
    ap.add_argument("--root", default=str(ROOT), help="code root to load (the extracted base for --record base)")
    ap.add_argument("--commit", default=None, help="commit hash of --root when it is not a git work tree")
    ap.add_argument("--shadow-base", action="store_true", help="the reference code supports shadow: run H37_shadow on both sides (600, the S5 regression)")
    ap.add_argument("--shard", default="", help="i/n: every n-th case starting at i")
    ap.add_argument("--out", default=None, help="output directory")
    ap.add_argument("--suite-dir", default=None, help="map suite directory used by both sides")
    ap.add_argument("--bundles", default=None, help="smoke test: comma list of bundles")
    ap.add_argument("--limit", type=int, default=None, help="smoke test: only the first N selected cases")
    ap.add_argument("--horizon", type=int, default=HORIZON, help="smoke test: shorter horizon")
    ap.add_argument("--allow-partial", action="store_true", help="smoke test: PARTIAL instead of FAIL when incomplete")
    ap.add_argument("--allow-no-shadow-base", action="store_true",
                    help="--compare smoke test: records made without --shadow-base (558) are never PASS (PARTIAL with --allow-partial, else FAIL); "
                         "the S5 regression is 600")
    a = ap.parse_args(argv)
    try:
        if a.make_base:
            ref = resolve_ref_commit(a.ref_commit, load_specs()[2])
            path, full = r37.make_base(ref, repo=ROOT, dest=Path(a.dest).expanduser() if a.dest else None)
            print(json.dumps({"base": str(path), "commit": full}))
            return 0
        out = out_dir(a.out)
        if a.record:
            target = out / record_name(a.record, a.shard)
            if target.exists():
                raise RegressError(f"{target} exists; remove it or use another --out")
            record = record_run(a.record, Path(a.root).expanduser(), a.commit, a.shard, suite_dir=a.suite_dir,
                                bundles=a.bundles.split(",") if a.bundles else None, limit=a.limit, horizon=a.horizon,
                                shadow_base=a.shadow_base)
            out.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.part")
            tmp.write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
            tmp.replace(target)
            print(f"recorded {len(record['episodes'])} {a.record} episodes from {record['meta']['commit']} to {target}")
            return 0
        ref = resolve_ref_commit(a.ref_commit, load_specs()[2], require_full=True)
        read = {side: [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob(f"record_{side}_*.json"))]
                for side in SIDES}
        result = compare_records(read["base"], read["new"], ref_commit=ref, allow_partial=a.allow_partial,
                                 require_shadow_base=not a.allow_no_shadow_base)
    except (RegressError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    (out / "regress_summary.json").write_text(json.dumps(result, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    for name, row in result["bundles"].items():
        print(f"{name}: expected {row['expected']}, compared {row['compared']}, mismatched {row['mismatched']}")
    for bundle, row in result["p5_trimmed_sends"].items():
        print(f"{bundle} trimmed_sends sum: base {row['base']['trimmed_sends']}, new {row['new']['trimmed_sends']}")
    for p in (result["problems"] + result["incomplete"])[:50]:
        print("  " + p)
    print(result["state"])
    return {"PASS": 0, "PARTIAL": 3}.get(result["state"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
