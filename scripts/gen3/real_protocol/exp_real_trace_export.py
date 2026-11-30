"""Gen3Env 한 에피소드가 전송 계층에 넣은 메시지 궤적을 JSONL로 내보낸다(개방 루프 재생의 입력).

env.py는 고치지 않는다. ``RealisticTransport.enqueue``와 ``_arrive``를 이 스크립트 안에서만 잠시 감싼다.
궤적 한 줄: ``{"i", "t_s", "src", "dst", "bytes", "key", "sim_delivered", "sim_delivery_t_s", "sim_latency_s"}``.
머리 줄(``{"header": ...}``)에 지도, 시드, 조건, 시뮬레이터 요약을 담는다. 시간은 시뮬레이션 초다.

사용: python exp_real_trace_export.py --out-dir <dir> [--maps 3] [--seed 0] [--horizon 1200]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT, ROOT / "scripts" / "gen3"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import eval_suite as es  # noqa: E402  (scripts/gen3/eval_suite.py)
from sim2d_gen3.transport import RealisticTransport  # noqa: E402


class TraceRecorder:
    """클래스 수준 감싸기를 ``with`` 범위로 한정한다."""

    def __init__(self):
        self.rows, self.index, self.delivered = [], {}, {}

    def __enter__(self):
        self._enq, self._arr = RealisticTransport.enqueue, RealisticTransport._arrive
        rec = self
        enq, arr = self._enq, self._arr

        def enqueue(tr, message):
            ok = enq(tr, message)
            if message.kind.name != "ACK":
                key = tr._key(message)
                if key not in rec.index:
                    rec.index[key] = len(rec.rows)
                    rec.rows.append({"i": len(rec.rows), "t_s": float(message.created_tick), "src": int(message.sender),
                                     "dst": int(message.receiver), "bytes": int(tr._sizes[key]),
                                     "key": [int(k) if not isinstance(k, float) else k for k in key],
                                     "payload": [[int(v) for v in c] for c in message.payload]})
            return ok

        def _arrive(tr, p):
            before = len(tr._seen)
            arr(tr, p)
            if len(tr._seen) > before and p[0].kind.name != "ACK":
                rec.delivered.setdefault(tr._key(p[0]), float(tr.now))

        RealisticTransport.enqueue, RealisticTransport._arrive = enqueue, _arrive
        return self

    def __exit__(self, *exc):
        RealisticTransport.enqueue, RealisticTransport._arrive = self._enq, self._arr

    def finish(self):
        lookup = {tuple(map(_norm, k)): v for k, v in self.delivered.items()}
        for row in self.rows:
            t = lookup.get(tuple(map(_norm, row["key"])))
            row["sim_delivered"] = t is not None
            row["sim_delivery_t_s"] = t
            row["sim_latency_s"] = None if t is None else t - row["t_s"]
        return self.rows


def _norm(v):
    return round(float(v), 9)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--maps", type=int, default=3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--horizon", type=int, default=1200)
    ap.add_argument("--agents", type=int, default=16)
    ap.add_argument("--profile", default="rate1e4")
    ap.add_argument("--protocol", default="e2e_message_arq")
    ap.add_argument("--encoding", default="compact")
    ap.add_argument("--share", default=None, help="지도 변화분 공유 정책(기본 all_pairs)")
    ap.add_argument("--tag", default="", help="궤적 파일 이름에 붙일 표시")
    a = ap.parse_args(argv)
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    args = es.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", str(a.seed),
                                        "--max-maps", str(a.maps), "--agents", str(a.agents),
                                        "--horizon", str(a.horizon), "--encoding", a.encoding,
                                        "--protocol", a.protocol, "--link-profile", a.profile, "--dry-run"])
    plan = es.build_plan(args)
    suite = plan["_suite"]
    args.spawn_mode = plan["spawn_mode"]
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    setup = es.policy_setup("r1_local_window")
    coord = CoordinationConfig(**es.RULES["off"])
    for map_id in suite.ids[:a.maps]:
        loaded = suite.load(map_id)
        env = Gen3Env(map_source=loaded, coordination=coord, link_profile=a.profile,
                      protocol=es.make_protocol(args, a.protocol, a.profile),
                      link_seed_salt=es.map_salt(map_id), **({"share_policy": a.share} if a.share else {}), **es.env_kwargs(args, setup, loaded.metadata))
        policy = es.policy_runtime(setup, env)
        try:
            with TraceRecorder() as rec:
                result = es.run_episode(env, policy, seed=a.seed, horizon=a.horizon)
            rows = rec.finish()
            summary = env.gen3_summary()
        finally:
            env.close()
        path = out_dir / f"trace_{map_id}{a.tag}_seed{a.seed}.jsonl"
        header = {"header": {"map_id": map_id, "seed": a.seed, "profile": a.profile, "protocol": a.protocol,
                             "encoding": a.encoding, "rule": "R1", "share": a.share or "all_pairs", "agents": a.agents, "micro_step_s": 1.0,
                             "decision_s": 5.0, "steps": result["steps"], "d95": result["d95"],
                             "censored": result["censored"], "n_messages": len(rows),
                             "sim_delivered": sum(r["sim_delivered"] for r in rows),
                             "sim_summary": es._jsonable(summary)}}
        with path.open("w", encoding="utf-8") as f:
            f.write(json.dumps(header) + "\n")
            for r in rows:
                f.write(json.dumps(r) + "\n")
        print(f"{map_id}: steps {result['steps']} d95 {result['d95']} msgs {len(rows)} "
              f"delivered {header['header']['sim_delivered']} -> {path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
