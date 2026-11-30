"""논문용 요약 JSON: {"allpairs"|"prio": {스택: {프로필: {deliv_pct, delay_mean_s, delay_p95_s, thru_kbps, wire_ratio, n_runs, profile}}}}.

allpairs 부하는 ``sim_*.json``, ``quic_*``, ``tcp_*``, ``mqtt1_*``, ``dds_*``(1/16 변형 ``*_src1_*`` 제외), prio 부하는 ``simprio_*.json``과 ``prio_*``를 읽는다.
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np

SIM = {"sim:e2e_message_arq": "sim_e2e", "sim:tcp_like": "sim_tcp", "sim:dds_reliable_like": "sim_dds"}
REAL = {"quic": "quic", "tcp": "tcp", "mqtt_qos1": "mqtt", "dds_reliable": "dds"}


def collect(files, mapping):
    out = {}
    for f in files:
        for r in json.loads(Path(f).read_text(encoding="utf-8")):
            if r.get("src_filter") is not None or r["stack"] not in mapping:
                continue
            out.setdefault((mapping[r["stack"]], r["condition"]), []).append(r)
    res = {}
    for (stack, cond), rs in out.items():
        def m(k):
            v = [x[k] for x in rs if x.get(k) is not None]
            return float(np.mean(v)) if v else None
        res.setdefault(stack, {})[cond] = {
            "profile": cond, "deliv_pct": 100 * m("delivery_ratio"), "delay_mean_s": m("latency_mean_s"),
            "delay_p95_s": m("latency_p95_s"), "thru_kbps": m("throughput_bps") / 1000, "wire_ratio": m("wire_to_app_ratio"),
            "n_runs": len(rs)}
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    d = Path(a.results_dir)
    g = lambda *pats: [f for p in pats for f in sorted(glob.glob(str(d / p))) if "smoke" not in f and "_src1" not in f]
    allp = collect(g("sim_all.json", "sim_new.json", "quic_*.json", "tcp_*.json", "mqtt1_*.json", "dds_*.json"), {**SIM, **REAL})
    prio = collect(g("simprio_all.json", "prio_*.json"), {**SIM, **REAL})
    Path(a.out).write_text(json.dumps({"allpairs": allp, "prio": prio}, indent=1), encoding="utf-8")
    print(json.dumps({"allpairs": allp, "prio": prio}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
