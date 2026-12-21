"""Gen.3.10(S6) 비트 동일 회귀(S6 설계 초안 4절, 감사 m8).

Gen.3.10은 ``hybrid_rah``에 중계 범위 옵션(``relay_scope``, ``scope_relay_first``)과 메타 태그 7을 더한다. 기본값(``relay_scope='all'``)의
모든 기존 경로가 S5 무익 검사 커밋 ``3e28faa``와 비트 단위로 같아야 한다. 회귀는 두 부분이다.

1. S5 회귀 600 에피소드: ``regress_gen39.py``를 그대로 ``--shadow-base --ref-commit 3e28faa…``로 돌린다(C10, H37_off, H37_shadow,
   HB_HR_HD, baselines_r4, P5_path, P5L_path).
2. S5 새 기준선 묶음 ``S5_base``(이 도구): KF14, KT00, IK04(셋 다 TCP08)와 IK-B x 목표 세 조건(rate1e4, loss30, sub_ghz_lowrate)
   x 두 정책 규칙 x train_v2 앞 3장 x 시드 0 = 72 에피소드, 기준 쪽과 새 코드 쪽 모두 돌려 144 에피소드다. KF, KT, IK는
   ``HybridRahPolicy``의 송신 경로를 그대로 쓰므로 S5 회귀 표본에 없던 이 경로를 따로 본다.

이 도구는 ``regress_gen39``의 기록, 지문, 대조 함수를 그대로 부르고 표본(사례 목록과 개수)만 바꾼다. 팔 설정은 S5 조정에서 실제로 돈
계획(``~/maslam_out/s5_tune_b_20261218/s5t_<후보>/plans``)의 rate1e4 조건 값을 옮겨 적었고, S5 사전등록 JSON의
``phase2_freeze.selected``와 맞는지 실행 전에 확인한다.

    python scripts/gen3/regress_gen310.py --make-base [--dest BASE]
    python scripts/gen3/regress_gen310.py --record base --root BASE --commit HASH --out DIR [--shard i/n]
    python scripts/gen3/regress_gen310.py --record new --out DIR [--shard i/n]
    python scripts/gen3/regress_gen310.py --compare --out DIR

``--out``의 ``s5base/`` 하위 폴더에 기록과 ``regress_summary.json``을 쓴다(S5 회귀 600의 기록과 섞이지 않는다).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
R39_PATH = ROOT / "scripts" / "gen3" / "regress_gen39.py"
#: S5 무익 검사 커밋(Gen.3.10의 기준).
REF_COMMIT = "3e28faa55cdfcbd078cd95d6ea64f7f7d8c29285"
BUNDLE = "S5_base"
TCP08 = {"tcp_initial_rto_s": 1.0, "tcp_min_rto_s": 0.2, "tcp_max_rto_s": 10.0, "tcp_give_up_s": 100.0}
_SHARED = {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3}
#: S5 조정 계획의 실행 값(선택 후보). IK-B는 사전등록 ``phase2_freeze.selected.IKB``와 같다.
ARMS = {
    "KF": {"share": "kang_fallback", "candidate": "KF14",
           "options": {"fail_limit": 2, "phase_s": 120.0, "retry_s": 40.0, "scope": "pair", **_SHARED}},
    "KT": {"share": "kang_timer", "candidate": "KT00",
           "options": {"fail_limit": 3, "phase_s": 60.0, "retry_s": 20.0, "scope": "pair", **_SHARED}},
    "IK": {"share": "iknap_dist", "candidate": "IK04",
           "options": {"c": 0.5, "ik_bundle": 25, "period_s": 2.0, **_SHARED}},
    "IKB": {"share": "iknap_dist", "candidate": None,
            "options": {"mod_budget": "on", "budget_burst_bytes": 1000, "ik_cap": "budget", "budget_beta": 1.0,
                        "period_s": 2.0, "ik_bundle": 25, **_SHARED}},
}
EPISODES = len(ARMS) * 3 * 2 * 3


def _load_g39():
    if "regress_gen39_frozen" not in sys.modules:
        spec = importlib.util.spec_from_file_location("regress_gen39_frozen", R39_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    return sys.modules["regress_gen39_frozen"]


g39 = _load_g39()
g38 = g39.g38
RegressError = g39.RegressError


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return float(a) == float(b)
    return a == b


def check_selected(s5: Mapping[str, Any]) -> None:
    """팔 설정이 S5 사전등록의 선택값과 맞는가: 후보 이름, 전송 TCP08, 선택 옵션이 팔 옵션의 부분집합(수는 값으로 비교)."""
    sel = (s5.get("phase2_freeze") or {}).get("selected") or {}
    if sel.get("status") != "SELECTED":
        raise RegressError("the S5 preregistration has no SELECTED phase2_freeze.selected")
    for name, arm in ARMS.items():
        got = sel.get(name)
        if not got:
            raise RegressError(f"phase2_freeze.selected has no {name}")
        if got.get("transport") != "TCP08":
            raise RegressError(f"{name}: selected transport {got.get('transport')!r}, not TCP08")
        if arm["candidate"] is not None and got.get("candidate") != arm["candidate"]:
            raise RegressError(f"{name}: selected candidate {got.get('candidate')!r}, not {arm['candidate']!r}")
        for k, v in (got.get("options") or {}).items():
            if k not in arm["options"] or not _same(arm["options"][k], v):
                raise RegressError(f"{name}: selected option {k}={v!r} differs from the regression arm {arm['options'].get(k)!r}")


def cases(side: str, s4: Mapping[str, Any], s3: Mapping[str, Any], s5: Mapping[str, Any], *,
          shadow_base: bool = False) -> List[Dict[str, Any]]:
    """두 쪽이 같은 사례를 돈다(순서 고정)."""
    if side not in g39.SIDES:
        raise ValueError(f"side must be one of {g39.SIDES}")
    out: List[Dict[str, Any]] = []
    for name, arm in ARMS.items():
        for cond in g39.target_conditions(s5):
            profile = s5["conditions"][cond]["profile"]
            for rules in g38.RULES_SET:
                for m in range(g38.N_MAPS):
                    out.append({"bundle": BUNDLE, "arm": [f"{name}@{cond}", profile, "tcp_like", arm["share"], dict(arm["options"])],
                                "params": dict(TCP08), "rules": rules, "m": m})
    return out


def check_counts(s4: Mapping[str, Any], s3: Mapping[str, Any], s5: Mapping[str, Any], *, shadow_base: bool = False) -> None:
    check_selected(s5)
    for side in g39.SIDES:
        todo = cases(side, s4, s3, s5)
        if len(todo) != EPISODES:
            raise RegressError(f"{side}: {len(todo)} cases, not {EPISODES}")
    keys = [g38.case_key(c, {"val_v2": [f"v{k}" for k in range(3)], "train_v2": [f"t{k}" for k in range(3)]})
            for c in cases("new", s4, s3, s5)]
    if len(set(keys)) != len(keys):
        raise RegressError("duplicate case keys in the sample")


def _install() -> None:
    """``regress_gen39``의 표본만 이 묶음으로 바꾼다(기록 형식, 지문, 대조 규칙은 그대로). 두 쪽 모두 같은 사례를 돌리므로
    ``shadow_base``는 참으로 기록하고 기준 사례는 같은 키다. 불러온 소스 기록에서는 이 도구 자신도 뺀다(작업 트리에 있어
    보관본 검사에 걸린다)."""
    g39.cases = cases
    g39.check_counts = check_counts
    g39.BUNDLES = (BUNDLE,)
    g39.NEW_EPISODES = EPISODES
    g39.BASE_EPISODES = EPISODES
    g39.SHADOW_EPISODES = 0
    inner = g39._loaded_sources
    me = Path(__file__).resolve()

    def loaded_sources(root: Path, forbid: Optional[Path]) -> Dict[str, str]:
        held = {n: m for n, m in list(sys.modules.items())
                if getattr(m, "__file__", None) and Path(m.__file__).resolve() == me}
        for n in held:
            del sys.modules[n]
        try:
            return inner(root, forbid)
        finally:
            sys.modules.update(held)
    g39._loaded_sources = loaded_sources


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.10 (S6) regression: the S5 new-baseline bundle (KF, KT, IK, IK-B)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--make-base", action="store_true", help="extract git archive of the reference commit")
    g.add_argument("--record", choices=g39.SIDES, help="run one side's sample and write its fingerprints")
    g.add_argument("--compare", action="store_true", help="compare all records in --out/s5base")
    ap.add_argument("--ref-commit", default=REF_COMMIT, help="reference commit (default: the S5 futility commit 3e28faa)")
    ap.add_argument("--dest", default=None, help="--make-base target directory")
    ap.add_argument("--root", default=str(ROOT), help="code root to load (the extracted base for --record base)")
    ap.add_argument("--commit", default=None, help="commit hash of --root when it is not a git work tree")
    ap.add_argument("--shard", default="", help="i/n: every n-th case starting at i")
    ap.add_argument("--out", required=False, default=None, help="output directory (records go to <out>/s5base)")
    ap.add_argument("--suite-dir", default=None, help="map suite directory used by both sides")
    ap.add_argument("--limit", type=int, default=None, help="smoke test: only the first N selected cases")
    ap.add_argument("--horizon", type=int, default=g39.HORIZON, help="smoke test: shorter horizon")
    ap.add_argument("--allow-partial", action="store_true", help="smoke test: PARTIAL instead of FAIL when incomplete")
    a = ap.parse_args(argv)
    _install()
    try:
        if a.make_base:
            path, full = g39.r37.make_base(a.ref_commit, repo=ROOT, dest=Path(a.dest).expanduser() if a.dest else None)
            print(json.dumps({"base": str(path), "commit": full}))
            return 0
        out = g39.out_dir(a.out) / "s5base"
        if a.record:
            target = out / g39.record_name(a.record, a.shard)
            if target.exists():
                raise RegressError(f"{target} exists; remove it or use another --out")
            record = g39.record_run(a.record, Path(a.root).expanduser(), a.commit, a.shard, suite_dir=a.suite_dir,
                                    limit=a.limit, horizon=a.horizon, shadow_base=True)
            out.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.part")
            tmp.write_text(json.dumps(record, sort_keys=True), encoding="utf-8")
            tmp.replace(target)
            print(f"recorded {len(record['episodes'])} {a.record} episodes from {record['meta']['commit']} to {target}")
            return 0
        if not g39.is_full_commit(a.ref_commit):
            raise RegressError(f"the reference commit {a.ref_commit!r} must be the full 40-character hash")
        read = {side: [json.loads(p.read_text(encoding="utf-8")) for p in sorted(out.glob(f"record_{side}_*.json"))]
                for side in g39.SIDES}
        result = g39.compare_records(read["base"], read["new"], ref_commit=a.ref_commit, allow_partial=a.allow_partial)
    except (RegressError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    result["tool"] = "regress_gen310"
    (out / "regress_summary.json").write_text(json.dumps(result, sort_keys=True, indent=1) + "\n", encoding="utf-8")
    for name, row in result["bundles"].items():
        print(f"{name}: expected {row['expected']}, compared {row['compared']}, mismatched {row['mismatched']}")
    for p in (result["problems"] + result["incomplete"])[:50]:
        print("  " + p)
    print(result["state"])
    return {"PASS": 0, "PARTIAL": 3}.get(result["state"], 1)


if __name__ == "__main__":
    raise SystemExit(main())
