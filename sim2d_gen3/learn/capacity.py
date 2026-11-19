"""용량 기록(공정성 F6): 학습 가능 파라미터 수, 결정당 추론 시간, 구성 요소별 시간, 비학습 계획기 호출 수와 시간.

모듈은 ``ctx.meter``(``CapacityMeter`` 또는 None)로 계획기 비용을 알린다::

    t0 = time.perf_counter(); goals = r1_select(...);
    if ctx.meter is not None: ctx.meter.planner("r1_local_window", time.perf_counter() - t0)
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from .policies import B0Policy, count_trainable


class CapacityMeter:
    def __init__(self) -> None:
        self.seconds: Dict[str, float] = defaultdict(float)
        self.counts: Dict[str, int] = defaultdict(int)
        self.planner_seconds: Dict[str, float] = defaultdict(float)
        self.planner_calls: Dict[str, int] = defaultdict(int)
        self.decisions = 0
        self.robot_decisions = 0

    @contextmanager
    def time(self, component: str):
        t0 = time.perf_counter()
        try:
            yield
        finally:
            self.seconds[component] += time.perf_counter() - t0
            self.counts[component] += 1

    def add(self, component: str, seconds: float, count: int = 1) -> None:
        self.seconds[component] += float(seconds)
        self.counts[component] += int(count)

    def planner(self, name: str, seconds: float, calls: int = 1) -> None:
        self.planner_seconds[name] += float(seconds)
        self.planner_calls[name] += int(calls)

    def decision(self, n_robots: int) -> None:
        self.decisions += 1
        self.robot_decisions += int(n_robots)

    def summary(self) -> Dict[str, Any]:
        d = max(1, self.decisions)
        per = {k: v / d for k, v in self.seconds.items()}
        loop = self.seconds.get("decision_total", 0.0)
        return {"decisions": self.decisions, "robot_decisions": self.robot_decisions,
                "per_decision_s": per, "component_seconds": dict(self.seconds), "component_counts": dict(self.counts),
                "policy_inference_s_per_decision": per.get("policy_forward", 0.0),
                "throughput_decisions_per_s": (self.decisions / loop) if loop > 0 else None,
                "planner_calls_per_decision": {k: v / d for k, v in self.planner_calls.items()},
                "planner_seconds_per_decision": {k: v / d for k, v in self.planner_seconds.items()}}

    def state_dict(self) -> Dict[str, Any]:
        return {"seconds": dict(self.seconds), "counts": dict(self.counts),
                "planner_seconds": dict(self.planner_seconds), "planner_calls": dict(self.planner_calls),
                "decisions": self.decisions, "robot_decisions": self.robot_decisions}

    def load_state_dict(self, state: Dict[str, Any]) -> None:
        self.seconds = defaultdict(float, state.get("seconds", {}))
        self.counts = defaultdict(int, state.get("counts", {}))
        self.planner_seconds = defaultdict(float, state.get("planner_seconds", {}))
        self.planner_calls = defaultdict(int, state.get("planner_calls", {}))
        self.decisions = int(state.get("decisions", 0))
        self.robot_decisions = int(state.get("robot_decisions", 0))


#: 실행(행동)에 쓰지 않는 critic 전용 파라미터의 이름 접두사(정책 클래스의 ``critic_only_parameter_prefixes``가 있으면 그것).
#: B0·SpatialPolicyV2: ``critic_head``(가치 머리), ``critic_encoder``·``critic_extra_stem``(M3 critic 전용 경로).
#: NodeAttentionPolicy(M1): ``value_hidden``, ``value_out``.
CRITIC_ONLY_PREFIXES = ("critic_head", "critic_encoder", "critic_extra_stem", "value_hidden", "value_out")


def param_scopes(policy) -> Dict[str, Any]:
    """F6 용량 표기(X4a-07). ``trainable_params``: 학습 때 갱신되는 전체(actor + 학습용 critic, 기존 ``params``와 같은 값),
    ``actor_params``: 실행 정책(``actor_logits``)이 쓰는 파라미터, ``critic_only_params``: 학습에만 쓰는 critic 전용,
    ``params_scope``: ``actor_plus_train_critic``(critic 전용이 있으면) 또는 ``actor_only``."""
    prefixes = tuple(getattr(policy, "critic_only_parameter_prefixes", CRITIC_ONLY_PREFIXES))
    total = critic = 0
    for name, p in policy.named_parameters():
        if not p.requires_grad:
            continue
        total += p.numel()
        if name.split(".")[0] in prefixes:
            critic += p.numel()
    return {"trainable_params": int(total), "actor_params": int(total - critic), "critic_only_params": int(critic),
            "params_scope": "actor_plus_train_critic" if critic else "actor_only"}


def parameter_record(policy, *, map_width: int, map_height: int, hidden_dim: int, env_aux_dim: int) -> Dict[str, Any]:
    """학습 가능 파라미터 수와 같은 크기 B0 대비 비(F6: 2배 넘게 다르면 경고). 비는 학습 전체(``trainable_params``) 기준이며,
    실행 정책 크기(``actor_params``)와 그 B0 대비 비도 함께 남긴다(X4a-07)."""
    ref = B0Policy(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim, aux_dim=env_aux_dim)
    own, b0 = count_trainable(policy), count_trainable(ref)
    scopes, ref_scopes = param_scopes(policy), param_scopes(ref)
    ratio = own / b0 if b0 else None
    return {"trainable_params": own, "b0_trainable_params": b0, "param_ratio_vs_b0": ratio,
            "f6_warning": bool(ratio is not None and (ratio > 2.0 or ratio < 0.5)),
            "policy_class": type(policy).__name__, "actor_params": scopes["actor_params"],
            "critic_only_params": scopes["critic_only_params"], "params_scope": scopes["params_scope"],
            "b0_actor_params": ref_scopes["actor_params"],
            "actor_ratio_vs_b0": scopes["actor_params"] / ref_scopes["actor_params"] if ref_scopes["actor_params"] else None}


def write_capacity(path: Path, record: Dict[str, Any]) -> None:
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(path)


__all__ = ["CapacityMeter", "parameter_record", "write_capacity", "param_scopes", "CRITIC_ONLY_PREFIXES"]
