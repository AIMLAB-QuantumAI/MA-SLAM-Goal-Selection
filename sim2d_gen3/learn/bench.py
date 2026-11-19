"""아주 작은 처리량 측정: ``python -m sim2d_gen3.learn.bench --spec <json> --decisions 20 [--robots N] [--with-update]``.

예산(``train.total_decisions``)을 정하기 위한 숫자(결정당 초, 구성 요소별 시간)를 만든다. 무작위 초기화 정책으로
학습 지도에서 ``--decisions``번 결정하고, ``--with-update``면 그 버퍼로 PPO 갱신 한 번의 시간도 잰다. 파일을 쓰지 않는다
(``--out``을 주면 JSON을 쓴다). 작은 설정의 값은 실제 학습 처리량과 다를 수 있다(지도 크기, 팀 크기, 장치, 스레드 수).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def bench(spec: Any, *, decisions: int = 20, robots: Optional[int] = None, with_update: bool = False,
          seed: Optional[int] = None, device: str = "cpu", registry: Any = None) -> Dict[str, Any]:
    import torch
    import torch.optim as optim

    import train as sealed_train
    from sim2d_gen3.learn.assembly import assemble, batch_layout, build_policy
    from sim2d_gen3.learn.capacity import CapacityMeter, parameter_record
    from sim2d_gen3.learn.env_factory import EnvFactory
    from sim2d_gen3.learn.evaluate import context_of
    from sim2d_gen3.learn.ppo import compute_gae_buffer, ppo_update
    from sim2d_gen3.learn.rollout import SALT_PPO, Collector, DefaultTrainingDistribution, torch_generator
    from sim2d_gen3.learn.spec_adapter import adapt, ppo_hyper

    raw = dict(spec)
    if robots is not None:
        raw["team"] = dict(raw.get("team") or {}, n_robots=int(robots))
    learn = dict(raw.get("learn") or {})
    learn.setdefault("total_updates", 1)
    raw["learn"] = learn
    cfg = adapt(raw, device_probe=False)
    if cfg.learn.get("torch_threads"):
        torch.set_num_threads(int(cfg.learn["torch_threads"]))
    seed = int(cfg.train["seeds"][0] if seed is None else seed)
    bundle = assemble(cfg.method, registry, context=context_of(cfg), info_structure=cfg.link["info_structure"])
    layout = batch_layout(bundle)
    t0 = time.perf_counter()
    factory = EnvFactory(cfg, cfg.course["train_set"], "train")
    probe = factory.env(factory.ids[0])
    env_build_s = time.perf_counter() - t0
    width, height = sealed_train.policy_input_size(probe)
    sealed_train.set_seed(seed)
    dev = torch.device(device)
    policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                          env_aux_dim=probe.aux_dim).to(dev)
    meter = CapacityMeter()
    col = Collector(bundle=bundle, policy=policy, layout=layout, factory=factory, device=dev, seed=seed,
                    rollout_steps=int(decisions), meter=meter,
                    base_distribution=DefaultTrainingDistribution(factory.ids, cfg.link["train_profiles"],
                                                                  cfg.link["train_protocols"],
                                                                  cfg.link["train_encoding"]))
    t1 = time.perf_counter()
    buffer, last_values, last_active, _roll = col.collect()
    collect_s = time.perf_counter() - t1
    out: Dict[str, Any] = {"note": "small-setting rough values; not a budget basis",
                           "decisions": int(decisions), "n_robots": cfg.n_robots, "device": str(dev),
                           "torch_threads": torch.get_num_threads(), "first_env_build_s": env_build_s,
                           "collect_s": collect_s, "seconds_per_decision": collect_s / max(1, int(decisions)),
                           "capacity": meter.summary(),
                           "params": parameter_record(policy, map_width=width, map_height=height,
                                                      hidden_dim=int(cfg.ppo["hidden_dim"]), env_aux_dim=probe.aux_dim)}
    if with_update:
        hp = ppo_hyper(cfg, 1)
        opt = optim.Adam(policy.parameters(), lr=hp.lr, eps=1e-5)
        adv, ret = compute_gae_buffer(buffer, last_values, hp, dev, last_active=last_active)
        t2 = time.perf_counter()
        ppo_update(policy, opt, buffer, adv, ret, hp, dev, 1, layout=layout, losses=bundle.losses,
                   generator=torch_generator(seed, SALT_PPO, device=dev.type))
        out["ppo_update_s"] = time.perf_counter() - t2
    factory.close()
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="tiny gen3 learner throughput probe")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--decisions", type=int, default=20)
    ap.add_argument("--robots", type=int, default=None)
    ap.add_argument("--with-update", action="store_true")
    ap.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    result = bench(spec, decisions=args.decisions, robots=args.robots, with_update=args.with_update,
                   device=args.device)
    text = json.dumps(result, indent=1, ensure_ascii=True, default=str)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
