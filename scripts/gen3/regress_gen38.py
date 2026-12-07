"""Gen.3.8 0단계 비트 동일 회귀(`docs/research/proposal/20261207_gen38_prereg.md` 6.1절).

기준 코드 ``d9c37f2``(``git archive`` 사본)와 지금 작업 트리를 같은 표본에서 돌려 비교한다. 에피소드 지문은 동결 하니스
``regress_gen37.run_one``(S2 명세 15.3절 비교 항목)을 그대로 불러 만들고, 그 밖에 ``extra_summary``와 ``gate_deferrals``의 키를
남긴다. 팔과 조건 설정은 사양 JSON(S4, S3)에서 읽는다.

묶음: C10(102), H37_off(42), HB_HR_HD(54), baselines_r4(24)는 양쪽, H37_shadow(42)는 새 코드만. 기준 222, 새 코드 264, 합 486.

    python scripts/gen3/regress_gen38.py --make-base [--dest BASE]
    python scripts/gen3/regress_gen38.py --record base --root BASE --commit HASH --out DIR [--shard i/n]
    python scripts/gen3/regress_gen38.py --record new --out DIR [--shard i/n]
    python scripts/gen3/regress_gen38.py --compare --out DIR

``--out``을 주지 않으면 ``MA_SLAM_GEN3_OUT``, 그것도 없으면 ``outputs/gen3/gen38_regress_<YYYYMMDD>/``다. ``--bundles``,
``--limit``, ``--horizon``은 연기 시험용이며, 표본이 모자라거나 지평이 1200이 아닌 대조는 PASS가 될 수 없다(``--allow-partial``이면
불일치가 없을 때 ``PARTIAL``).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
R37_PATH = ROOT / "scripts" / "gen3" / "regress_gen37.py"
S4_PREREG = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
S3_PREREG = ROOT / "docs" / "research" / "proposal" / "20261202_s3_prereg.json"
FORMAT = "gen38_regress_v1"
HORIZON = 1200
SIDES = ("base", "new")
BUNDLES = ("C10", "H37_off", "H37_shadow", "HB_HR_HD", "baselines_r4")
SHADOW, SHADOW_REF = "H37_shadow", "H37_off"
MODULE_KEYS = ("mod_loss", "mod_reach", "mod_budget")
#: 6.1절 표의 HB·HR·HD 조건과 기준선 조건(사양 JSON ``conditions``의 이름).
ABLATION_CONDITIONS = ("rate1e4", "loss30", "sub_ghz_lowrate")
BASELINE_CONDITION = "rate1e4"
RULES_SET = ("off", "ab")
N_MAPS = 3
T1_PROTOCOL = "e2e_message_arq"


def _load_r37():
    if "regress_gen37_frozen" not in sys.modules:
        spec = importlib.util.spec_from_file_location("regress_gen37_frozen", R37_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    return sys.modules["regress_gen37_frozen"]


r37 = _load_r37()
RegressError = r37.RegressError


def load_specs() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    return (json.loads(S4_PREREG.read_text(encoding="utf-8")), json.loads(S3_PREREG.read_text(encoding="utf-8")))


# ------------------------------------------------------------------------------------------------ 표본
def arm_settings(s4: Mapping[str, Any], s3: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """H37, shadow, HB, HR, HD, 기존 방법 네 종의 (share, protocol, protocol_params, share_options)."""
    common = s4["arms"]["proposal_common"]
    h37 = {"share": common["share"], "protocol": common["protocol"], "params": dict(common["protocol_params"]),
           "options": {**common["share_options"], **s4["arms"]["factorial"]["H37"]["added_share_options"]}}
    out = {"H37": h37, "H37shadow": dict(h37, options={**h37["options"], **{k: "shadow" for k in MODULE_KEYS}})}
    hb = s3["arms"]["HB"]
    out["HB"] = {"share": hb["share"], "protocol": hb["protocol"], "params": dict(hb["protocol_params"]),
                 "options": dict(hb["share_options"])}
    for name in ("HR", "HD"):
        aux = s4["arms"]["auxiliary"][name]
        if aux["base"] != "H37":
            raise RegressError(f"{name}: unexpected base {aux['base']!r} in the spec")
        out[name] = dict(h37, options={**h37["options"], **aux["added_share_options"]})
    for name in ("MB", "MO", "DC", "SH"):
        share = s4["arms"]["literature_baselines"][name]["share"]
        out[name] = {"share": share, "protocol": T1_PROTOCOL, "params": {}, "options": {}}
    return out


def cases(side: str, s4: Mapping[str, Any], s3: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """한쪽 코드가 돌릴 사례(순서 고정, 지도는 번호 ``m``)."""
    if side not in SIDES:
        raise ValueError(f"side must be one of {SIDES}")
    arms = arm_settings(s4, s3)
    conds = s4["conditions"]
    out: List[Dict[str, Any]] = [{"bundle": "C10", "arm": list(arm), "rules": rules, "m": m}
                                 for arm, rules, m in r37.cases()]

    def add(bundle: str, name: str, cond: str) -> None:
        a = arms[name]
        profile = conds[cond]["profile"]
        arm_id = f"{name.replace('shadow', '')}@{cond}"
        for rules in RULES_SET:
            for m in range(N_MAPS):
                out.append({"bundle": bundle, "arm": [arm_id, profile, a["protocol"], a["share"], dict(a["options"])],
                            "params": dict(a["params"]), "rules": rules, "m": m})

    for cond in s4["tuning"]["conditions"]:
        add("H37_off", "H37", cond)
    if side == "new":
        for cond in s4["tuning"]["conditions"]:
            add(SHADOW, "H37shadow", cond)
    for name in ("HB", "HR", "HD"):
        for cond in ABLATION_CONDITIONS:
            add("HB_HR_HD", name, cond)
    for name in ("MB", "MO", "DC", "SH"):
        add("baselines_r4", name, BASELINE_CONDITION)
    return out


def split_of(case: Mapping[str, Any]) -> str:
    return "val_v2" if case["bundle"] == "C10" else "train_v2"


def case_key(case: Mapping[str, Any], maps: Mapping[str, Sequence[str]]) -> str:
    return f"{case['bundle']}|{case['arm'][0]}|{case['rules']}|{maps[split_of(case)][case['m']]}|seed{r37.SEED}"


def reference_key(key: str) -> str:
    """새 코드 사례가 비교할 기준 코드 사례(``shadow``는 옵션 없는 같은 설정)."""
    bundle, rest = key.split("|", 1)
    return f"{SHADOW_REF if bundle == SHADOW else bundle}|{rest}"


def check_counts(s4: Mapping[str, Any], s3: Mapping[str, Any]) -> None:
    want = s4["stage0"]["regression"]
    new = cases("new", s4, s3)
    got = {b: sum(c["bundle"] == b for c in new) for b in BUNDLES}
    if got != want["bundles"] or len(cases("base", s4, s3)) != want["episodes"]["reference_code"] \
            or len(new) != want["episodes"]["new_code"]:
        raise RegressError(f"sample counts {got} differ from the spec {want['bundles']} / {want['episodes']}")


# ------------------------------------------------------------------------------------------------ 실행
class _Harness:
    """평가 하니스를 감싸 ``regress_gen37.run_one``에 규약 매개변수와 원시 관측 설정을 넣고, 닫기 직전에 정책 기록을 뽑는다."""

    def __init__(self, h, case: Mapping[str, Any]) -> None:
        self._h, self._case, self.records = h, case, None

    def __getattr__(self, name: str):
        return getattr(self._h, name)

    def make_protocol(self, args, name, profile=None):
        if self._case.get("params"):
            args.protocol_params = json.dumps(self._case["params"])
        return self._h.make_protocol(args, name, profile)

    def env_kwargs(self, args, setup, metadata):
        kw = self._h.env_kwargs(args, setup, metadata)
        _arm_id, _profile, _protocol, share, options = self._case["arm"]
        if self._h.raw_obs_needed(share, dict(options)):
            kw = dict(kw, raw_obs=True)
        return kw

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


def policy_records(extra: Mapping[str, Any]) -> Dict[str, Any]:
    gate = extra.get("gate_deferrals")
    return {"extra_summary_keys": sorted(extra),
            "gate_deferral_keys": sorted(gate) if gate is not None else None,
            "extra_values": r37._jsonable({k: v for k, v in extra.items() if k != "modules"})}


def run_case(h, suite, map_id: str, case: Mapping[str, Any]) -> Dict[str, Any]:
    proxy = _Harness(h, case)
    arm = tuple(case["arm"][:4]) + (dict(case["arm"][4]),)
    fingerprint = r37.run_one(proxy, suite, map_id, arm, case["rules"])
    return {"fingerprint": fingerprint, "records": proxy.records}


def _loaded_sources(root: Path, forbid: Optional[Path]) -> Dict[str, str]:
    """``regress_gen37.loaded_sources``에서 두 회귀 도구 자신을 뺀다(작업 트리에 있어 보관본 검사에 걸린다)."""
    mine = {Path(__file__).resolve(), R37_PATH.resolve()}
    held = {n: m for n, m in list(sys.modules.items())
            if getattr(m, "__file__", None) and Path(m.__file__).resolve() in mine}
    for n in held:
        del sys.modules[n]
    try:
        return r37.loaded_sources(root, forbid=forbid)
    finally:
        sys.modules.update(held)


def default_suite_dir() -> Path:
    """양쪽이 같은 지도 묶음(작업 트리)을 읽는다. 보관본의 줄바꿈 차이로 묶음 해시가 어긋나지 않게 한다."""
    v = os.environ.get("MA_SLAM_SUITE_V2_ROOT")
    return Path(v).expanduser() if v else ROOT / "assets" / "map" / "scale_suite_v2_20261118"


def record_run(side: str, root: Path, commit_arg: Optional[str], shard: str, *, suite_dir: Optional[str] = None,
               bundles: Optional[Sequence[str]] = None, limit: Optional[int] = None,
               horizon: int = HORIZON) -> Dict[str, Any]:
    s4, s3 = load_specs()
    check_counts(s4, s3)
    todo = cases(side, s4, s3)
    sel = r37.parse_shard(shard, len(todo))                       # range check before any import or run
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
    suite_path = Path(suite_dir) if suite_dir else default_suite_dir()
    suites, maps = {}, {}
    for split in ("val_v2", "train_v2"):
        args = h.make_parser().parse_args(["--split", split, "--policy", "r1_local_window", "--seeds", "0",
                                           "--max-maps", str(N_MAPS), "--suite-dir", str(suite_path)])
        suites[split] = h.build_plan(args)["_suite"]
        maps[split] = sorted(suites[split].ids)[:N_MAPS]
    if maps["train_v2"] != s4["tuning"]["maps"]["ids"][:N_MAPS]:
        raise RegressError(f"train_v2 maps {maps['train_v2']} differ from the spec's first {N_MAPS}")
    r37.HORIZON = int(horizon)
    episodes: Dict[str, Any] = {}
    for case in picked:
        key = case_key(case, maps)
        if key in episodes:
            raise RegressError(f"duplicate case key {key}")
        split = split_of(case)
        t0 = time.time()
        episodes[key] = run_case(h, suites[split], maps[split][case["m"]], case)
        print(f"{len(episodes)}/{len(picked)} {key} ({time.time() - t0:.1f}s)", flush=True)
    meta = {"side": side, "root": str(root), **code,
            "sources": _loaded_sources(root, ROOT if foreign else None),
            "python": sys.version.split()[0], "numpy": r37.np.__version__, "platform": sys.platform,
            "shard": shard or "", "horizon": int(horizon), "suite_dir": str(suite_path),
            "expected_keys": [case_key(c, maps) for c in todo], "selected_keys": list(episodes)}
    return {"format": FORMAT, "meta": meta, "episodes": episodes}


# ------------------------------------------------------------------------------------------------ 대조
def _dump(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True)


def episode_problems(key: str, new: Mapping[str, Any], ref: Mapping[str, Any]) -> List[str]:
    """한 사례의 불일치. 6.1절 비교 항목은 모두 같아야 하고, 기록 키 집합은 묶음 규칙을 따른다."""
    shadow = key.split("|", 1)[0] == SHADOW
    problems: List[str] = []
    a, b = dict(new.get("fingerprint") or {}), dict(ref.get("fingerprint") or {})
    if not a or not b:
        return [f"{key}: missing fingerprint"]
    if shadow:                                                 # shadow 옵션만 조건에서 뺀다(기준은 옵션 없음)
        cond = dict(a.get("condition") or {})
        options = dict(cond.get("options") or {})
        given = {k: options.pop(k, None) for k in MODULE_KEYS}
        if any(v != "shadow" for v in given.values()):
            problems.append(f"{key}: the shadow case did not run with all modules shadow ({given})")
        cond["options"] = options
        a["condition"] = cond
    diff = sorted(f for f in set(a) | set(b) if _dump(a.get(f)) != _dump(b.get(f)))
    if diff:
        problems.append(f"{key}: differs in {diff}")
    ra, rb = new.get("records"), ref.get("records")
    if not ra or not rb:
        problems.append(f"{key}: missing policy records")
        return problems
    keys_new, keys_ref = set(ra["extra_summary_keys"]), set(rb["extra_summary_keys"])
    want = keys_ref | {"modules"} if shadow else keys_ref
    if keys_new != want:
        problems.append(f"{key}: extra_summary keys differ (added {sorted(keys_new - keys_ref)}, "
                        f"removed {sorted(keys_ref - keys_new)})")
    if ra["gate_deferral_keys"] != rb["gate_deferral_keys"]:
        problems.append(f"{key}: gate_deferrals keys {ra['gate_deferral_keys']} differ from {rb['gate_deferral_keys']}")
    if shadow and "budget" in (ra["gate_deferral_keys"] or []):
        problems.append(f"{key}: shadow run has gate_deferrals['budget']")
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
        return {"episodes": episodes, "sources": sources, "commit": None, "dirty": None, "expected": [],
                "horizon": None, "environment": None}
    first = metas[0]
    for field in ("commit", "dirty", "expected_keys", "horizon", "python", "numpy", "platform", "suite_dir"):
        if any(m.get(field) != first.get(field) for m in metas[1:]):
            problems.append(f"{side} records differ in {field}")
    return {"episodes": episodes, "sources": dict(sorted(sources.items())), "commit": first.get("commit"),
            "dirty": first.get("dirty"), "expected": list(first.get("expected_keys") or []),
            "horizon": first.get("horizon"),
            "environment": {f: first.get(f) for f in ("python", "numpy", "platform", "suite_dir")}}


def compare_records(base_records: Sequence[Mapping[str, Any]], new_records: Sequence[Mapping[str, Any]], *,
                    ref_commit: str, allow_partial: bool = False) -> Dict[str, Any]:
    problems: List[str] = []
    incomplete: List[str] = []
    base, new = _merge(base_records, "base", problems), _merge(new_records, "new", problems)
    if base["commit"] is None or not str(base["commit"]).startswith(ref_commit):
        problems.append(f"reference commit {base['commit']} is not {ref_commit}")
    if base["environment"] != new["environment"]:
        problems.append(f"environments differ: base {base['environment']} new {new['environment']}")
    if base["horizon"] != new["horizon"]:
        problems.append("base and new horizons differ")
    elif base["horizon"] != HORIZON:
        incomplete.append(f"horizon {base['horizon']} is not {HORIZON}")
    differing = sorted(f for f in set(base["sources"]) | set(new["sources"])
                       if base["sources"].get(f) != new["sources"].get(f))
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
        ref = base["episodes"].get(reference_key(key))
        if ref is None:
            incomplete.append(f"{key}: no reference episode")
            continue
        compared += 1
        row = bundles[key.split("|", 1)[0]]
        row["compared"] += 1
        found = episode_problems(key, episode, ref)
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
        ref = base["episodes"].get(reference_key(key)) or {}
        a = (episode.get("records") or {}).get("extra_values") or {}
        b = (ref.get("records") or {}).get("extra_values") or {}
        diff = sorted(f for f in set(a) & set(b) if _dump(a[f]) != _dump(b[f]))
        if diff:
            value_notes.append(f"{key}: record values differ in {diff}")

    def digest(sources: Mapping[str, str]) -> str:
        return hashlib.sha256("".join(f"{k}\t{v}\n" for k, v in sorted(sources.items())).encode()).hexdigest()

    return {"state": state, "reference_commit": base["commit"], "new_commit": new["commit"],
            "new_uncommitted": new["dirty"], "has_uncommitted_changes": bool(new["dirty"]),
            "episodes": {"reference_code": len(base["episodes"]), "new_code": len(new["episodes"]),
                         "compared": compared},
            "bundles": bundles, "mismatches": mismatches, "problems": problems, "incomplete": incomplete,
            "record_value_notes": value_notes, "differing_sources": differing,
            "source_sha256": {"base": digest(base["sources"]), "new": digest(new["sources"])},
            "sources": {"base": base["sources"], "new": new["sources"]}, "environment": new["environment"]}


# ------------------------------------------------------------------------------------------------ CLI
def out_dir(arg: Optional[str]) -> Path:
    v = arg or os.environ.get("MA_SLAM_GEN3_OUT")
    path = Path(v).expanduser() if v else ROOT / "outputs" / "gen3" / f"gen38_regress_{time.strftime('%Y%m%d')}"
    return path.resolve()


def record_name(side: str, shard: str) -> str:
    return f"record_{side}_{shard.replace('/', 'of') if shard else 'all'}.json"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.8 stage-0 bit-exact regression (prereg 6.1)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--make-base", action="store_true", help="extract git archive of the reference commit")
    g.add_argument("--record", choices=SIDES, help="run one side's sample and write its fingerprints")
    g.add_argument("--compare", action="store_true", help="compare all records in --out")
    ap.add_argument("--dest", default=None, help="--make-base target directory (default: system temp)")
    ap.add_argument("--root", default=str(ROOT), help="code root to load (the extracted base for --record base)")
    ap.add_argument("--commit", default=None, help="commit hash of --root when it is not a git work tree")
    ap.add_argument("--shard", default="", help="i/n: every n-th case starting at i")
    ap.add_argument("--out", default=None, help="output directory")
    ap.add_argument("--suite-dir", default=None, help="map suite directory used by both sides")
    ap.add_argument("--bundles", default=None, help="smoke test: comma list of bundles")
    ap.add_argument("--limit", type=int, default=None, help="smoke test: only the first N selected cases")
    ap.add_argument("--horizon", type=int, default=HORIZON, help="smoke test: shorter horizon")
    ap.add_argument("--allow-partial", action="store_true", help="smoke test: PARTIAL instead of FAIL when incomplete")
    a = ap.parse_args(argv)
    try:
        ref = load_specs()[0]["stage0"]["regression"]["reference_commit"]
        if a.make_base:
            path, full = r37.make_base(ref, repo=ROOT, dest=Path(a.dest).expanduser() if a.dest else None)
            print(json.dumps({"base": str(path), "commit": full}))
            return 0
        out = out_dir(a.out)
        if a.record:
            target = out / record_name(a.record, a.shard)
            if target.exists():
                raise RegressError(f"{target} exists; remove it or use another --out")
            record = record_run(a.record, Path(a.root).expanduser(), a.commit, a.shard, suite_dir=a.suite_dir,
                                bundles=a.bundles.split(",") if a.bundles else None, limit=a.limit,
                                horizon=a.horizon)
            out.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.part")
            tmp.write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
            tmp.replace(target)
            print(f"recorded {len(record['episodes'])} {a.record} episodes from {record['meta']['commit']} to {target}")
            return 0
        read = {side: [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob(f"record_{side}_*.json"))]
                for side in SIDES}
        result = compare_records(read["base"], read["new"], ref_commit=ref, allow_partial=a.allow_partial)
    except (RegressError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    (out / "regress_summary.json").write_text(json.dumps(result, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    for name, row in result["bundles"].items():
        print(f"{name}: expected {row['expected']}, compared {row['compared']}, mismatched {row['mismatched']}")
    for p in (result["problems"] + result["incomplete"])[:50]:
        print("  " + p)
    print(result["state"])
    return {"PASS": 0, "PARTIAL": 3}.get(result["state"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
