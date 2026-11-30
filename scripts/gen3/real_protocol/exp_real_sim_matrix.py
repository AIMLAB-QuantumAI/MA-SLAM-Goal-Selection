"""시뮬레이터 측 행렬: 궤적 x 조건 x 규약 x 시드를 돌려 JSON으로 쓴다(시뮬레이터 환경에서 실행).

``--src -1``이면 가장 많이 보낸 출발지의 메시지만 쓴다(부하 약 1/16 변형). 규약 목록은 인자이므로 새 규약이 병합되면
``--protocols``에 이름만 더하면 된다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exp_real_sim_compare import simulate_trace  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S  # noqa: E402
from lib_real_trace import load_trace  # noqa: E402

DEFAULT_PROTOCOLS = "e2e_message_arq,fragment_selective_repeat,hop_arq_only,unreliable"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--traces", nargs="+", required=True)
    ap.add_argument("--conditions", default="nominal,rate1e4,loss30")
    ap.add_argument("--protocols", default=DEFAULT_PROTOCOLS)
    ap.add_argument("--seeds", default="0-4")
    ap.add_argument("--drain-s", type=float, default=DEFAULT_DRAIN_S)
    ap.add_argument("--src", type=int, default=None)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    lo, _, hi = a.seeds.partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    results = []
    for path in a.traces:
        header, rows = load_trace(path, a.src)
        for cond in a.conditions.split(","):
            for proto in a.protocols.split(","):
                for seed in seeds:
                    r = simulate_trace(rows, cond, proto, header["encoding"], seed, a.drain_s)
                    r.update(stack=f"sim:{proto}", condition=cond, map_id=header["map_id"], src_filter=a.src)
                    results.append(r)
                    print(f"{header['map_id']} {cond} {proto} seed {seed}: delivered {r['delivery_ratio']:.3f} "
                          f"lat {r['latency_mean_s']}", flush=True)
    Path(a.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
