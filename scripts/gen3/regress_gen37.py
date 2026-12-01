"""Gen.3.7 회귀 동결(명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 15.3절, 계약 C10).

기존 공유 정책 팔이 개정 전 코드와 비트 단위로 같은지 본다. ``--record``로 개정 전 코드에서 지문을 저장하고, 개정 뒤
``--compare``로 같은 표본을 다시 돌려 모든 항목이 정확히 같은지 확인한다.

표본(15.3절): val_v2 ``map_id`` 정렬 앞 3장 x 시드 0 x 정책 {R1, R1+AB} x 팔 8개(``all_pairs`` json/compact,
``neighbor_relay``, ``_cap``, ``_dedup``, ``_prio``, ``_sync``(주기 40), ``_syncb``) x 프로필 {rate1e4, wifi5_office}
+ ``_prio`` x ``tcp_like`` x rate1e4 x 3장 x 2정책 = 102 에피소드.

지문: D95, 단계, 탐색률 궤적, 결정별 이동 칸 수, 결정별 로봇마다 아는 칸 수, 응용 장부 4항목, 무선 시도 바이트,
폐기 사유별 수, 재전송과 링크 재시도 수, 에피소드 끝 전송 난수와 환경 난수의 ``bit_generator.state``.

사용:
    python scripts/gen3/regress_gen37.py --record OUT.json [--shard i/n]
    python scripts/gen3/regress_gen37.py --compare REF.json [--shard i/n]   (REF는 여러 파일을 쉼표로)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]

ARMS: List[Tuple[str, str, str, str, Dict[str, Any]]] = []      # (arm id, profile, protocol, share, options)
for _profile in ("rate1e4", "wifi5_office"):
    ARMS += [
        (f"all_pairs_json@{_profile}", _profile, "e2e_message_arq", "all_pairs", {}),
        (f"all_pairs_compact@{_profile}", _profile, "e2e_message_arq", "all_pairs", {}),
        (f"neighbor_relay@{_profile}", _profile, "e2e_message_arq", "neighbor_relay", {}),
        (f"neighbor_relay_cap@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_cap", {}),
        (f"neighbor_relay_dedup@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_dedup", {}),
        (f"neighbor_relay_prio@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_prio", {}),
        (f"neighbor_relay_sync40@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_sync", {"sync_period": 40.0}),
        (f"neighbor_relay_syncb@{_profile}", _profile, "e2e_message_arq", "neighbor_relay_syncb", {}),
    ]
ARMS.append(("neighbor_relay_prio_tcp@rate1e4", "rate1e4", "tcp_like", "neighbor_relay_prio", {}))
RULES_SET = ("off", "ab")
N_MAPS = 3
SEED = 0


def _harness():
    spec = importlib.util.spec_from_file_location("regress_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rng_state(gen) -> Any:
    try:
        return json.loads(json.dumps(gen.bit_generator.state, default=int))
    except Exception:  # noqa: BLE001
        return None


def _encoding(arm_id: str) -> str:
    return "json" if arm_id.startswith("all_pairs_json") else "compact"


def run_one(h, suite, map_id: str, arm, rules: str) -> Dict[str, Any]:
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    arm_id, profile, protocol_name, share, options = arm
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--rules", rules,
                                       "--link-profile", profile, "--protocol", protocol_name,
                                       "--encoding", _encoding(arm_id), "--seeds", str(SEED),
                                       "--max-maps", str(N_MAPS)])
    setup = h.policy_setup("r1_local_window")
    protocol = h.make_protocol(args, protocol_name, profile)
    loaded = suite.load(map_id)
    kw = h.env_kwargs(args, setup, loaded.metadata)
    kw["spawn_mode"] = "random"
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[rules]), link_profile=profile,
                  protocol=protocol, link_seed_salt=h.map_salt(map_id), share_policy=share,
                  share_options=dict(options), **kw)
    policy = h.policy_runtime(setup, env)
    try:
        obs, info = env.reset(seed=SEED)
        trace, moves, known = [], [], []
        for _ in range(1200):
            flat = np.asarray(policy(env, obs, info), dtype=np.int64)
            w = env.action_width
            obs, _r, terminated, truncated, info = env.step([(int(v) % w, int(v) // w) for v in flat])
            trace.append(round(float(info["coverage"]), 6))
            moves.append([int(m) for m in info["gen2"]["travel"]["moves"]])
            known.append([int(k) for k in np.count_nonzero(np.asarray(env.beliefs) != env.UNKNOWN, axis=(1, 2))])
            if terminated or truncated:
                break
        from sim2d_gen3.metrics import d95_with_censoring
        d95, censored = d95_with_censoring(trace, 1200, threshold=0.95)
        tm = env.transport.metrics() if env.transport is not None else {}
        keep = ("app_bytes_generated", "app_bytes_delivered", "app_bytes_dropped", "app_bytes_in_flight",
                "bytes_attempted", "drop_reasons", "retry_count", "link_retry_count")
        tr = env.transport
        return {"d95": d95, "censored": bool(censored), "steps": len(trace), "coverage_trace": trace,
                "moves": moves, "known_cells": known, "transport": {k: tm.get(k) for k in keep},
                "transport_rng": _rng_state(tr._rng) if tr is not None else None,
                "env_rng": _rng_state(env.np_random)}
    finally:
        env.close()


def cases() -> List[Tuple[Any, str, int]]:
    out = []
    for arm in ARMS:
        for rules in RULES_SET:
            for m in range(N_MAPS):
                out.append((arm, rules, m))
    return out


def select_cases(shard: str) -> List[Tuple[Any, str, int]]:
    all_cases = cases()
    if not shard:
        return all_cases
    i, n = (int(v) for v in shard.split("/"))
    return [c for k, c in enumerate(all_cases) if k % n == i]


def key_of(arm, rules: str, map_id: str) -> str:
    return f"{arm[0]}|{rules}|{map_id}|seed{SEED}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--record", default=None, help="write fingerprints to this JSON file")
    g.add_argument("--compare", default=None, help="comma list of reference JSON files")
    ap.add_argument("--shard", default="", help="i/n: run every n-th case starting at i")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "scripts"))
    h = _harness()
    parser_args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                              "--max-maps", str(N_MAPS)])
    plan = h.build_plan(parser_args)
    suite = plan["_suite"]
    maps = sorted(suite.ids)[:N_MAPS]
    results: Dict[str, Any] = {}
    for arm, rules, m in select_cases(args.shard):
        k = key_of(arm, rules, maps[m])
        results[k] = run_one(h, suite, maps[m], arm, rules)
        print(f"{k} d95 {results[k]['d95']} steps {results[k]['steps']}", flush=True)
    if args.record:
        Path(args.record).write_text(json.dumps(results, sort_keys=True), encoding="utf-8")
        print(f"recorded {len(results)} episodes to {args.record}")
        return 0
    ref: Dict[str, Any] = {}
    for p in args.compare.split(","):
        ref.update(json.loads(Path(p).read_text(encoding="utf-8")))
    bad = []
    for k, v in results.items():
        if k not in ref:
            bad.append(f"{k}: missing in reference")
            continue
        if json.dumps(v, sort_keys=True) != json.dumps(ref[k], sort_keys=True):
            diff = [f for f in v if json.dumps(v[f], sort_keys=True) != json.dumps(ref[k].get(f), sort_keys=True)]
            bad.append(f"{k}: differs in {diff}")
    print(f"compared {len(results)} episodes, mismatches {len(bad)}")
    for b in bad:
        print("  " + b)
    print("PASS" if not bad else "FAIL")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
