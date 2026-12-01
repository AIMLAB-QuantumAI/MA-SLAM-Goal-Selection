"""S1 사전등록 판정 보조(읽기 전용): 저장된 평가 행과 ``benchmark_p1_analysis.py``의 요약에서 G1(S1a)과 E0(S1b) 판정표를 만든다.

사전등록 문서 ``docs/research/proposal/20261201_s1_prereg.md``의 4.5절(G1)과 5.4절(E0) 규칙을 그대로 옮긴 것이다. 문턱을 바꾸지 않는다.
보통은 ``20261201_s1_prereg_run.py analyze``가 부른다. 직접 부를 때:
    python 20261201_s1_prereg_judge.py g1 --summary-a <분석A>/results_summary.json --summary-b <분석B>/results_summary.json \
        --dirs <조각 폴더...> --seeds 0 1 --primary sub_ghz_lowrate cluttered_degraded wifi24_office --out g1_verdict.json
    python 20261201_s1_prereg_judge.py e0 --dirs <조각 폴더...> --seeds 0 1 2 --out e0_verdict.json

``g1``: 프로필마다 (1) 여유 비 H(이상 링크 대비 기준 팔 D95 비), 전파 점유율 U, 평균 성분 수, 전달 비율로 분류(C/K/L/M/N),
(2) 제안(relayprio) 대 기준선 3종(현행, TCP형, DDS형) 각각의 우위, (3) 같은 세 비의 비열등을 판정한다.
분석 요약 A는 프로필마다 팔 ``bcompact``, ``tcp``, ``ddsadj``, ``relayprio``, ``ideal``을, 요약 B는 ``<프로필>|vs_tcp``와
``<프로필>|vs_dds`` 절(기준 ``ref``, 팔 ``relayprio``)을 가져야 한다.
``e0``: 같은 (모델, 지도, 시드) 에피소드끼리 D95 차이의 평균, 표준편차, 표준오차와 설명 비율을 계산해 H1~H5를 판정한다.
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from typing import Dict, List, Tuple

# ---------------------------------------------------------------- 사전등록 문턱(4.5절, 5.4절). 바꾸지 않는다.
H_POINT_MIN = 1.10        # 여유 비 점추정 하한
H_LO_MIN = 1.05           # 여유 비 95% 구간 하한의 하한
U_CAPACITY = 0.30         # 기준 팔 평균 전파 점유율(용량 제한 신호)
COMP_FACTOR = 1.25        # 기준 팔 평균 성분 수 / 이상 링크 평균 성분 수(연결 제한 신호)
DELIV_LOSS = 0.80         # 기준 팔 전달 비율 상한(손실 제한 신호)
GAIN_HI = 0.95            # 우위: relayprio / 기준선(현행, TCP형, DDS형 각각) 구간 상한 < 0.95
DIR_HI = 1.00             # 방향: 구간 상한 < 1.00
NI_HI = 1.05              # 비열등: relayprio / 기준선 구간 상한 < 1.05
PRIMARY = ("sub_ghz_lowrate", "cluttered_degraded", "wifi24_office")
E0_MIN_REF = 5.0          # E0 기준 효과 |a4 - a0| 최소(결정)
E0_SE_K = 2.0             # 2 SE 규칙
E0_FRAC = 0.5             # 설명 비율 문턱
E0_ABS = 4.0              # E0-b 절대 효과 문턱(결정)

MODELS = ("R1", "R1+AB")


def load_rows(dirs: List[str], seeds=None) -> Dict[str, Dict[Tuple[str, str, int], dict]]:
    """조건 -> (모델, 지도, 시드) -> 행. 같은 단위가 여러 폴더에 있으면 앞의 것. ``seeds``가 있으면 그 시드만."""
    out: Dict[str, Dict[Tuple[str, str, int], dict]] = {}
    seen = set()
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "results", "units", "*.jsonl"))):
            meta_path = f[:-len(".jsonl")] + ".meta.json"
            stem = os.path.basename(f)
            if not os.path.isfile(meta_path) or stem in seen:
                continue
            seen.add(stem)
            unit = json.load(open(meta_path, encoding="utf-8"))["unit"]
            if unit["model"] not in MODELS:
                continue
            rows = out.setdefault(unit["condition"], {})
            for line in open(f, encoding="utf-8"):
                if line.strip():
                    r = json.loads(line)
                    if seeds is not None and int(r["seed"]) not in seeds:
                        continue
                    rows.setdefault((unit["model"], r["map_id"], int(r["seed"])), r)
    return out


def comm_signals(rows: Dict[Tuple[str, str, int], dict]) -> dict:
    """에피소드 평균: 전파 점유율 U(무전기 송신 시간 합 / (로봇 수 x 에피소드 시계)), 평균 지연, 전달 비율, 평균 성분 수."""
    util, lat, deliv, comp = [], [], [], []
    for r in rows.values():
        g = r["gen2"]
        t = g["transport"]
        n = int(r.get("num_agents") or 16)
        util.append(t["radio_active_ticks"] / (n * g["clock_s"]))
        lat.append(t["latency_mean_s"])
        deliv.append(t["app_bytes_delivered"] / max(1, t["app_bytes_generated"]))
        comp.append(g["mean_components"])
    m = lambda v: sum(v) / len(v) if v else float("nan")  # noqa: E731
    return {"n": len(rows), "util": m(util), "latency_s": m(lat), "deliv": m(deliv), "components": m(comp)}


def g1(args) -> dict:
    A = json.load(open(args.summary_a, encoding="utf-8"))
    a, conds = A["aux"], A["meta"]["aux_conditions"]
    b = json.load(open(args.summary_b, encoding="utf-8"))["aux"]
    rows = load_rows(args.dirs, args.seeds)
    out = {"profiles": {}, "seeds": args.seeds}
    for prof, sec in a.items():
        ideal_sig = comm_signals(rows.get(conds[prof]["ideal"], {}))
        ideal = sec["ideal"]["pooled"]
        H, H_lo, H_hi = 1 / ideal["ratio"], 1 / ideal["ci_hi"], 1 / ideal["ci_lo"]
        sig = comm_signals(rows.get(conds[prof]["bcompact"], {}))
        headroom = H >= H_POINT_MIN and H_lo >= H_LO_MIN
        if not headroom:
            cat = "N"
        elif sig["util"] >= U_CAPACITY:
            cat = "C"
        elif sig["components"] >= COMP_FACTOR * ideal_sig["components"]:
            cat = "K"
        elif sig["deliv"] < DELIV_LOSS:
            cat = "L"
        else:
            cat = "M"
        rp = sec["relayprio"]["pooled"]
        vs = {"bcompact": rp}
        for ref in ("tcp", "dds"):
            vs[ref] = b[f"{prof}|vs_{ref}"]["relayprio"]["pooled"]
        keys = ("ratio", "ci_lo", "ci_hi", "ratio_excl_censored", "median_map_ratio", "n_maps", "faster", "slower")
        cens = {arm: sec[arm]["pooled"]["censored"] for arm in sec}
        out["profiles"][prof] = {
            "category": cat, "H": H, "H_ci": [H_lo, H_hi], "signals_bcompact": sig, "signals_ideal": ideal_sig,
            "relayprio_vs": {k: {kk: v.get(kk) for kk in keys} for k, v in vs.items()},
            "gain": all(v["ci_hi"] < GAIN_HI for v in vs.values()),
            "gain_vs_bcompact": rp["ci_hi"] < GAIN_HI,
            "direction": all(v["ci_hi"] < DIR_HI for v in vs.values()),
            "noninferior": {k: v["ci_hi"] < NI_HI for k, v in vs.items()},
            "censored_rows": cens,
            "secondary": {arm: {k: sec[arm]["pooled"][k] for k in ("ratio", "ci_lo", "ci_hi")}
                          for arm in ("tcp", "ddsadj") if arm in sec}}
        out["profiles"][prof]["noninferior_all"] = all(out["profiles"][prof]["noninferior"].values())
    prim = {p: v for p, v in out["profiles"].items() if p in args.primary}
    cprof = [p for p, v in prim.items() if v["category"] == "C"]
    if not cprof:
        verdict = "G1 실패-A: 주 프로필 중 용량 제한(C) 없음"
    elif all(prim[p]["gain"] for p in cprof):
        verdict = "G1 통과"
    elif any(prim[p]["gain"] for p in cprof):
        verdict = "G1 부분 통과(일부 C 프로필에서만 기준선 3종 대비 우위)"
    elif any(prim[p]["gain_vs_bcompact"] or prim[p]["direction"] for p in cprof):
        verdict = "G1 부분 통과(현행 대비 우위만, 또는 3종 대비 방향만)"
    else:
        verdict = "G1 실패-B: C 프로필에서 이득 없음"
    cens_dep = any(sum(prim[p]["censored_rows"].get(arm, 0) for arm in ("bcompact", "relayprio")) > 0 for p in cprof)
    out.update(verdict=verdict, c_profiles=cprof, censoring_flag=cens_dep,
               noninferiority_all_profiles=all(v["noninferior_all"] for v in out["profiles"].values()))
    return out


def paired(rows, x: str, y: str) -> dict:
    """D95(x) - D95(y), 같은 (모델, 지도, 시드)끼리."""
    X, Y = rows.get(x, {}), rows.get(y, {})
    keys = sorted(set(X) & set(Y))
    d = [float(X[k]["d95"]) - float(Y[k]["d95"]) for k in keys]
    n = len(d)
    if n < 2:
        return {"n": n, "mean": float("nan"), "sd": float("nan"), "se": float("nan")}
    mu = sum(d) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in d) / (n - 1))
    cens = sum(1 for k in keys if X[k]["censored"] or Y[k]["censored"])
    return {"n": n, "mean": mu, "sd": sd, "se": sd / math.sqrt(n), "censored_pairs": cens,
            "maps": len({k[1] for k in keys})}


def sig(p: dict, sign: int) -> bool:
    """방향(sign=-1: 음, +1: 양)과 2 SE 규칙."""
    return sign * p["mean"] >= E0_SE_K * p["se"] and sign * p["mean"] > 0


def e0(args) -> dict:
    rows = load_rows(args.dirs, args.seeds)
    P = {k: paired(rows, *k.split("-")) for k in (
        "e0_a4-e0_a0", "e0_a1-e0_a0", "e0_a2-e0_a0", "e0_a3-e0_a0", "e0_a5-e0_a4", "e0_a6-e0_a4", "e0_a7-e0_a4",
        "e0_b1-e0_b0", "e0_b1-e0_b6", "e0_b2-e0_b1", "e0_b3-e0_b1", "e0_b2-e0_b3", "e0_b5-e0_b4", "e0_b0-e0_b5",
        "e0_b0-e0_a0", "e0_b6-e0_a4")}
    ref = P["e0_a4-e0_a0"]
    ref_ok = ref["mean"] <= -E0_MIN_REF and sig(ref, -1)
    R = ref["mean"]
    out = {"pairs": P, "reference_effect_ok": ref_ok, "hypotheses": {}, "seeds": args.seeds}
    H = out["hypotheses"]
    if ref_ok:
        f = {k: P[f"{k}-e0_a0"]["mean"] / R for k in ("e0_a1", "e0_a2", "e0_a3")}
        g = {k: P[f"{k}-e0_a4"]["mean"] / (-R) for k in ("e0_a5", "e0_a6", "e0_a7")}
        out["fraction_e2e_side"], out["fraction_tcp_side"] = f, g
        e2e_p = f["e0_a1"] >= E0_FRAC and sig(P["e0_a1-e0_a0"], -1)
        tcp_p = g["e0_a5"] >= E0_FRAC and sig(P["e0_a5-e0_a4"], +1)
        H["H3_persistence"] = "강한 지지" if e2e_p and tcp_p else ("부분 지지" if e2e_p or tcp_p else "지지 안 됨")
        e2e_t = f["e0_a2"] >= E0_FRAC and sig(P["e0_a2-e0_a0"], -1)
        tcp_t = g["e0_a6"] >= E0_FRAC and sig(P["e0_a6-e0_a4"], +1)
        H["H1_timer"] = "강한 지지" if e2e_t and tcp_t else ("부분 지지" if e2e_t or tcp_t else "지지 안 됨")
        if g["e0_a7"] >= E0_FRAC and sig(P["e0_a7-e0_a4"], +1):
            H["H2_cwnd"] = "지지(창 제거 시 TCP형 이득의 절반 이상 상실)"
        elif P["e0_a7-e0_a4"]["mean"] <= -E0_ABS and sig(P["e0_a7-e0_a4"], -1):
            H["H2_cwnd"] = "반대 방향(창 제거 시 더 빠름: 손실 조건에서 혼잡 창이 해롭다)"
        else:
            H["H2_cwnd"] = "지지 안 됨"
        both_alone_weak = f["e0_a1"] < E0_FRAC and f["e0_a2"] < E0_FRAC
        H["interaction_a3"] = bool(both_alone_weak and f["e0_a3"] >= E0_FRAC and sig(P["e0_a3-e0_a0"], -1))
    else:
        H["E0a"] = "기준 효과 재현 안 됨(|a4-a0| < 5 결정 또는 2 SE 미만): 설명 비율을 계산하지 않고 절대 효과만 기록"
        for k, s in (("e0_a1-e0_a0", -1), ("e0_a2-e0_a0", -1), ("e0_a3-e0_a0", -1), ("e0_a5-e0_a4", +1),
                     ("e0_a6-e0_a4", +1), ("e0_a7-e0_a4", +1)):
            H[f"abs_{k}"] = abs(P[k]["mean"]) >= E0_ABS and (sig(P[k], -1) or sig(P[k], +1))
    # E0-b
    b21, b31, b23 = P["e0_b2-e0_b1"], P["e0_b3-e0_b1"], P["e0_b2-e0_b3"]
    mono = b23["mean"] <= 0 and b31["mean"] <= 0
    H["H4_stall"] = "지지" if (mono and b21["mean"] <= -E0_ABS and sig(b21, -1)) else "지지 안 됨"
    h5 = P["e0_b1-e0_b6"]
    H["H5_hold"] = ("지지(대기 10초가 2초보다 느림)" if h5["mean"] >= E0_ABS and sig(h5, +1) else
                    "지지(대기 10초가 2초보다 빠름)" if h5["mean"] <= -E0_ABS and sig(h5, -1) else "지지 안 됨")
    d54 = P["e0_b5-e0_b4"]
    H["H5_dedup_loss"] = ("지지(손실에서 억제가 해롭다)" if d54["mean"] >= E0_ABS and sig(d54, +1) else "지지 안 됨")
    t = P["e0_b1-e0_b0"]
    H["relay_transport_at_hold10"] = ("TCP형이 빠름" if t["mean"] <= -E0_ABS and sig(t, -1) else
                                      "e2e가 빠름" if t["mean"] >= E0_ABS and sig(t, +1) else "구별 안 됨")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("g1")
    p1.add_argument("--summary-a", required=True)
    p1.add_argument("--summary-b", required=True)
    p1.add_argument("--dirs", nargs="+", required=True)
    p1.add_argument("--out", required=True)
    p1.add_argument("--primary", nargs="*", default=list(PRIMARY))
    p1.add_argument("--seeds", nargs="+", type=int)
    p2 = sub.add_parser("e0")
    p2.add_argument("--dirs", nargs="+", required=True)
    p2.add_argument("--out", required=True)
    p2.add_argument("--seeds", nargs="+", type=int)
    a = ap.parse_args(argv)
    res = g1(a) if a.cmd == "g1" else e0(a)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k not in ("pairs", "profiles")}, ensure_ascii=False, indent=1))
    if a.cmd == "g1":
        for p, v in res["profiles"].items():
            print(p, v["category"], f"H={v['H']:.3f} [{v['H_ci'][0]:.3f}, {v['H_ci'][1]:.3f}]",
                  f"U={v['signals_bcompact']['util']:.3f}", "gain" if v["gain"] else "no-gain",
                  "NI-all" if v["noninferior_all"] else f"NI={v['noninferior']}")
    else:
        for k, v in res["pairs"].items():
            print(f"{k}: n={v['n']} mean={v['mean']:+.2f} sd={v['sd']:.1f} se={v['se']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
