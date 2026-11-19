"""``Gen3Env``에서 롤아웃 수집: 에피소드 조건 표본, 모듈 ``build``, 마스크 수정(안전장치), 코덱, 사전형 버퍼.

한 결정의 순서(계약서 3절 그림과 같다)::

    상태(obs, info) --prepare_step--> 코덱 마스크 -> 수정기(로봇별 최소 1칸 검사) -> 관측 모듈 build -> [학습만] critic build
                    --policy(batch)--> 로짓·가치 -> 표본(정책 전용 torch 생성기) -> 코덱 decode -> env.step

``prepare_step``은 상태마다 **한 번**만 부른다(결과를 ``pending``에 두고 bootstrap과 다음 롤아웃이 다시 쓴다). 관측·info
조회는 Gen3Env의 전송 시계를 바꾸지 않지만(E17 수정), 모듈 내부 상태와 난수 소비가 두 번 일어나지 않게 하기 위함이다.

재현성: 에피소드 i의 환경 시드, 조건 난수, 모듈 난수는 학습 시드와 i에서 ``SeedSequence``로 파생한다(정책 표본 난수,
PPO 순열 난수와 분리). 재개: 업데이트 경계에서 현재 에피소드의 (조건, 시드, 지금까지의 환경 칸 행동, 대기 배열, 모듈 상태,
난수 상태)를 저장하고, 재개 때 같은 시드로 reset한 뒤 행동을 다시 실행해 같은 상태를 만든다(관측 해시로 확인).
"""
from __future__ import annotations

import dataclasses
import hashlib
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch

from .buffer import BatchLayout, DictRolloutBuffer
from .capacity import CapacityMeter
from .protocols import EpisodeConditions, MethodBundle, StepContext

SALT_ENV, SALT_COND, SALT_MODULE, SALT_POLICY, SALT_PPO = 101, 202, 303, 404, 505


def derived_seed(seed: int, salt: int, index: int = 0) -> int:
    return int(np.random.SeedSequence([int(seed), int(salt), int(index)]).generate_state(1)[0] % (2 ** 31 - 1))


def name_key(name: str) -> int:
    """모듈 이름에서 파생한 고정 정수(SHA-256 앞 8바이트를 63비트로). 파이썬 ``hash``(실행마다 다름)를 쓰지 않는다."""
    import hashlib
    return int.from_bytes(hashlib.sha256(str(name).encode("utf-8")).digest()[:8], "big") & ((1 << 63) - 1)


def condition_rngs(seed: int, salt: int, index: int, names) -> Tuple[np.random.Generator, Dict[str, np.random.Generator]]:
    """(F2, 감사 A9) 에피소드 조건 난수: 코어 기본 분포는 예전과 같은 스트림 ``[seed, salt, index]``, 학습 분포 모듈은
    이름으로 파생한 **독립 하위 스트림** ``[seed, salt, index, name_key(이름)]``. 한 모듈의 옵션이나 순서를 바꿔도 다른
    모듈의 표본 열과 지도 선택이 바뀌지 않는다."""
    base = np.random.default_rng(np.random.SeedSequence([int(seed), int(salt), int(index)]))
    subs = {str(n): np.random.default_rng(np.random.SeedSequence([int(seed), int(salt), int(index), name_key(n)]))
            for n in names}
    return base, subs


def torch_generator(seed: int, salt: int, device="cpu") -> torch.Generator:
    g = torch.Generator(device=device)
    g.manual_seed(derived_seed(seed, salt))
    return g


def obs_digest(obs: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(obs).tobytes()).hexdigest()


# ---------------------------------------------------------------------------------------------------- one step
def _check_module_arrays(name: str, out: Any, n: int, hw: Tuple[int, int], channels: int, aux_dim: int,
                         channel_key: str) -> Dict[str, np.ndarray]:
    if not isinstance(out, dict):
        raise TypeError(f"module '{name}'.build must return a dict, got {type(out).__name__}")
    for key, value in out.items():
        if not str(key).startswith(f"{name}."):
            raise ValueError(f"module '{name}' returned key {key!r}; keys must start with '{name}.'")
        arr = np.asarray(value)
        if arr.ndim == 0 or arr.shape[0] != n:
            raise ValueError(f"module '{name}' array {key!r} must have the robot axis first ({n}), got {arr.shape}")
    if channels > 0:
        key = f"{name}.{channel_key}"
        if key not in out:
            raise ValueError(f"module '{name}' declares {channels} channels but returned no '{key}'")
        if np.asarray(out[key]).shape != (n, channels) + tuple(hw):
            raise ValueError(f"'{key}' must have shape {(n, channels) + tuple(hw)}, got {np.asarray(out[key]).shape}")
    if aux_dim > 0:
        key = f"{name}.aux"
        if key not in out or np.asarray(out[key]).shape != (n, aux_dim):
            raise ValueError(f"module '{name}' declares extra_aux_dim={aux_dim}; '{key}' must have shape {(n, aux_dim)}")
    return {k: np.asarray(v) for k, v in out.items()}


def prepare_step(bundle: MethodBundle, ctx: StepContext, *, include_critic: bool,
                 stats: Optional[Dict[str, float]] = None, meter: Optional[CapacityMeter] = None) -> Dict[str, np.ndarray]:
    """현재 상태의 정책 입력 배열(버퍼에 들어갈 것). ``ctx.mask``를 수정기 적용 결과로 바꾼다."""
    stats = stats if stats is not None else {}
    n = ctx.obs.shape[0]
    env_mask = np.asarray(ctx.info["action_mask"], dtype=bool)
    ctx.env_mask = env_mask
    ctx.mask = env_mask
    mask = np.asarray(bundle.codec.mask(ctx), dtype=bool)
    n_actions = int(bundle.codec.n_actions(ctx))
    if mask.shape != (n, n_actions):
        raise ValueError(f"codec mask must have shape {(n, n_actions)}, got {mask.shape}")
    ctx.action_cells = None
    if bundle.mask_modifiers:
        # I1: 정책 행동 -> 창 칸 사상. 수정기가 있을 때만 계산한다(없으면 쓰는 곳이 없다).
        mapper = getattr(bundle.codec, "action_cells", None)
        cells = mapper(ctx) if callable(mapper) else None
        if cells is not None:
            cells = np.asarray(cells, dtype=np.int64)
            if cells.shape != (n, n_actions):
                raise ValueError(f"codec '{bundle.codec.name}'.action_cells must have shape {(n, n_actions)}, "
                                 f"got {cells.shape}")
            if (cells < -1).any() or (cells >= env_mask.shape[1]).any():
                raise ValueError(f"codec '{bundle.codec.name}'.action_cells has cells outside [-1, {env_mask.shape[1]})")
            ctx.action_cells = cells
    for modifier in bundle.mask_modifiers:
        ctx.mask = mask
        t0 = time.perf_counter()
        new = np.asarray(modifier(mask.copy(), ctx))
        if meter is not None:
            meter.add(f"mask:{modifier.name}", time.perf_counter() - t0)
        if new.shape != mask.shape or new.dtype != bool:
            raise ValueError(f"mask modifier '{modifier.name}' must return bool {mask.shape}, got {new.dtype} {new.shape}")
        if (new & ~mask).any():
            raise ValueError(f"mask modifier '{modifier.name}' added actions; modifiers may only remove actions")
        bad = mask.any(axis=1) & ~new.any(axis=1)
        if bad.any():
            # safety net: a robot left without a single valid action keeps its mask from before this modifier
            new = new.copy()
            new[bad] = mask[bad]
            stats["mask_reverts"] = stats.get("mask_reverts", 0) + int(bad.sum())
            stats[f"mask_reverts.{modifier.name}"] = stats.get(f"mask_reverts.{modifier.name}", 0) + int(bad.sum())
        mask = new
    ctx.mask = mask
    arrays: Dict[str, np.ndarray] = {"obs": np.asarray(ctx.obs, dtype=np.float32), "mask": mask}
    if ctx.aux is not None:
        arrays["aux"] = np.asarray(ctx.aux, dtype=np.float32)
    hw = tuple(ctx.obs.shape[2:])
    for module in bundle.observation:
        t0 = time.perf_counter()
        out = module.build(ctx)
        if meter is not None:
            meter.add(f"module:{module.name}", time.perf_counter() - t0)
        channels = int(module.extra_channels)
        arrays.update(_check_module_arrays(module.name, out, n, hw, channels, int(module.extra_aux_dim), "channels"))
    if include_critic and bundle.critic is not None:
        t0 = time.perf_counter()
        out = bundle.critic.build(ctx)
        if meter is not None:
            meter.add(f"module:{bundle.critic.name}", time.perf_counter() - t0)
        arrays.update(_check_module_arrays(bundle.critic.name, out, n, hw, bundle.critic_extra_channels, 0,
                                           "critic_channels"))
    return arrays


def collect_module_stats(bundle: MethodBundle, policy=None) -> Dict[str, float]:
    """I1: 모듈(관측, critic, 코덱, 손실, 마스크 수정기, 학습 분포, 그리고 정책)의 선택 메서드 ``stats()``를 읽어
    ``{"module.<이름>.<키>": 값}``으로. 학습기가 업데이트마다 PPO 뒤 한 번 부른다(읽은 뒤 계수기 처리는 모듈 규약)."""
    out: Dict[str, float] = {}
    objs = [m for _slot, m in bundle.all_modules()]
    if policy is not None:
        objs.append(policy)
    for module in objs:
        fn = getattr(module, "stats", None)
        if not callable(fn):
            continue
        values = fn() or {}
        name = getattr(module, "name", type(module).__name__)
        for key, value in values.items():
            try:
                out[f"module.{name}.{key}"] = float(value)
            except (TypeError, ValueError):
                continue
    return out


def sample_actions(logits: torch.Tensor, generator: Optional[torch.Generator]):
    """``Categorical(logits).sample()``과 같은 절차(``torch.multinomial(probs, 1, True)``)를 전용 생성기로."""
    dist = torch.distributions.Categorical(logits=logits)
    actions = torch.multinomial(dist.probs, 1, True, generator=generator).squeeze(-1)
    return actions, dist.log_prob(actions)


# ---------------------------------------------------------------------------------------------------- conditions
class DefaultTrainingDistribution:
    """코어 기본 표본기: ``course.train_set`` 지도 중 하나, ``link.train_profiles`` 중 하나, ``link.train_protocols`` 중 하나
    (균등, 학습 인코딩), 드롭 0. 학습 분포 모듈(M7a 등)은 이 결과를 ``base``로 받아 바꾼다."""

    name = "core_default"
    info_class = "self"

    def __init__(self, map_ids: Sequence[str], profiles: Sequence[str], protocols: Sequence[str], encoding: str):
        from .env_factory import protocol_config
        self.map_ids = list(map_ids)
        self.profiles = list(profiles)
        self.protocol_names = list(protocols)
        self.encoding = encoding
        self.protocols = [protocol_config(p, encoding) for p in protocols]
        # (프로필, 규약) -> 설정. legacy 프로필이면 ACK 10초(F1 요청 1, I1). 난수 소비 순서는 예전과 같다.
        self._configs = {(pr, q): protocol_config(q, encoding, profile=pr) for pr in self.profiles for q in protocols}

    def sample(self, rng: np.random.Generator, episode_index: int, base=None) -> EpisodeConditions:
        map_id = self.map_ids[int(rng.integers(len(self.map_ids)))]
        profile = self.profiles[int(rng.integers(len(self.profiles)))]
        protocol = self._configs[(profile, self.protocol_names[int(rng.integers(len(self.protocols)))])]
        return EpisodeConditions(map_id=map_id, link_profile=profile, protocol=protocol, map_drop_prob=0.0)


def conditions_to_state(cond: EpisodeConditions) -> Dict[str, Any]:
    from sim2d_gen3.link_profiles import LinkProfile
    from sim2d_gen3.transport import ProtocolConfig
    prof = cond.link_profile
    if isinstance(prof, LinkProfile):
        prof_state = {"kind": "profile", "value": dataclasses.asdict(prof)}
    elif isinstance(prof, str):
        prof_state = {"kind": "name", "value": prof}
    else:
        raise TypeError("an episode link_profile given as a sampler function cannot be saved for resume; "
                        "sample a concrete LinkProfile in the training distribution module instead")
    proto = cond.protocol
    proto_state = dataclasses.asdict(proto) if isinstance(proto, ProtocolConfig) else {"name": str(proto)}
    return {"map_id": cond.map_id, "link_profile": prof_state, "protocol": proto_state,
            "map_drop_prob": float(cond.map_drop_prob), "extra": dict(cond.extra)}


def conditions_from_state(state: Dict[str, Any]) -> EpisodeConditions:
    from sim2d_gen3.link_profiles import LinkProfile
    from sim2d_gen3.transport import ProtocolConfig
    prof = state["link_profile"]
    link_profile = prof["value"] if prof["kind"] == "name" else LinkProfile(**prof["value"])
    return EpisodeConditions(map_id=state["map_id"], link_profile=link_profile,
                             protocol=ProtocolConfig(**state["protocol"]), map_drop_prob=float(state["map_drop_prob"]),
                             extra=dict(state.get("extra", {})))


# ---------------------------------------------------------------------------------------------------- collector
class Collector:
    """학습 롤아웃 수집기. ``collect()``가 길이 ``rollout_steps``의 버퍼와 bootstrap 값을 돌려준다."""

    def __init__(self, *, bundle: MethodBundle, policy, layout: BatchLayout, factory, device, seed: int,
                 rollout_steps: int, base_distribution, meter: Optional[CapacityMeter] = None) -> None:
        self.bundle, self.policy, self.layout, self.factory = bundle, policy, layout, factory
        self.device, self.seed, self.rollout_steps = device, int(seed), int(rollout_steps)
        self.base_distribution = base_distribution
        self.meter = meter if meter is not None else CapacityMeter()
        self.policy_generator = torch_generator(seed, SALT_POLICY, device=torch.device(device).type)
        self.episode_index = -1
        self.stats: Dict[str, float] = {}
        self.running_rewards: List[float] = []
        self.running_coverages: List[float] = []
        self.current_ep_reward = 0.0
        self.episodes_done = 0
        self.condition_counts: Dict[str, int] = {}
        self._started = False

    # ---------------------------------------------------------------- episode
    def episode_seed(self, index: int) -> int:
        return derived_seed(self.seed, SALT_ENV, index)

    def sample_conditions(self, index: int) -> EpisodeConditions:
        rng, subs = condition_rngs(self.seed, SALT_COND, index, [m.name for m in self.bundle.training_distribution])
        cond = self.base_distribution.sample(rng, index, None)
        for module in self.bundle.training_distribution:
            cond = module.sample(subs[module.name], index, base=cond)   # 모듈마다 독립 하위 스트림(감사 A9)
            if not isinstance(cond, EpisodeConditions):
                raise TypeError(f"training distribution '{module.name}' must return EpisodeConditions")
        if cond.map_id not in self.factory.ids:
            raise ValueError(f"episode map {cond.map_id!r} is not a training map ({self.factory.split}); "
                             "training distributions may only pick maps from course.train_set")
        return cond

    def _ctx(self) -> StepContext:
        return StepContext(env=self.env, obs=self.obs, mask=np.asarray(self.info["action_mask"], dtype=bool),
                           aux=self.info.get("aux"), info=self.info, rng=self.module_rng, agent_active=self.active,
                           step=self.step_in_episode, episode_index=self.episode_index, conditions=self.conditions,
                           training=True, meter=self.meter)

    def _reset_env(self, index: int, cond: EpisodeConditions):
        self.env = self.factory.env(cond.map_id)
        self.env.reselect_fn = None
        obs, info = self.env.reset(seed=self.episode_seed(index), options=cond.env_options())
        return obs, info

    def start_episode(self) -> None:
        self.episode_index += 1
        i = self.episode_index
        self.conditions = self.sample_conditions(i)
        self.obs, self.info = self._reset_env(i, self.conditions)
        self.active = np.asarray(self.info["agent_active"], dtype=bool)
        self.step_in_episode = 0
        self.history: List[np.ndarray] = []
        self.module_rng = np.random.default_rng(np.random.SeedSequence([self.seed, SALT_MODULE, i]))
        ctx = self._ctx()
        for _slot, module in self.bundle.all_modules():
            reset = getattr(module, "reset", None)
            if callable(reset):
                reset(ctx)
        key = f"{self.conditions.describe()['link_profile']}|{self.conditions.describe()['protocol']}"
        self.condition_counts[key] = self.condition_counts.get(key, 0) + 1
        self.pending = self._prepare()
        self._started = True

    def _prepare(self) -> Dict[str, np.ndarray]:
        with self.meter.time("prepare_step"):
            return prepare_step(self.bundle, self._ctx(), include_critic=True, stats=self.stats, meter=self.meter)

    # ---------------------------------------------------------------- rollout
    def collect(self):
        if not self._started:
            self.start_episode()
        buffer = DictRolloutBuffer()
        roll = {"invalid_goals": 0, "collisions": 0, "new_free": 0, "episodes": 0}
        for _ in range(self.rollout_steps):
            t_dec = time.perf_counter()
            arrays = self.pending
            ctx = self._ctx()
            ctx.mask = arrays["mask"]
            batch = self.layout.step_batch(arrays, self.device, model=self.policy, include_critic=True)
            with torch.no_grad(), self.meter.time("policy_forward"):
                logits, values = self.policy(batch)
                actions_t, log_probs_t = sample_actions(logits, self.policy_generator)
            actions = actions_t.cpu().numpy().astype(np.int64)
            cells = np.asarray(self.bundle.codec.decode(actions, ctx), dtype=np.int64)
            env_mask = np.asarray(self.info["action_mask"], dtype=bool)
            n = env_mask.shape[0]
            if cells.shape != (n,) or (cells < 0).any() or (cells >= env_mask.shape[1]).any():
                raise ValueError(f"codec '{self.bundle.codec.name}' decoded cells outside the action grid: {cells}")
            width = self.env.action_width
            with self.meter.time("env_step"):
                next_obs, rewards, terminated, truncated, next_info = self.env.step(
                    [(int(c) % width, int(c) // width) for c in cells])
            import train as _sealed_train
            done = bool(terminated or truncated)
            acted = _sealed_train.acting_mask(self.active, next_info)
            step = dict(arrays)
            step.update(actions=actions, log_probs=log_probs_t.cpu().numpy(), values=values.cpu().numpy())
            buffer.append(step, rewards, done, active=acted)
            self.history.append(cells)
            self.current_ep_reward += float(np.mean(rewards))
            roll["invalid_goals"] += int(next_info["invalid_goals"])
            roll["collisions"] += int(next_info["collisions"])
            roll["new_free"] += int(next_info["new_free"])
            self.meter.decision(n)
            if done:
                for _slot, module in self.bundle.all_modules():
                    hook = getattr(module, "on_episode_end", None)
                    if callable(hook):
                        hook(next_info, self.conditions)
                self.running_rewards.append(self.current_ep_reward)
                self.running_coverages.append(float(next_info["coverage"]))
                self.current_ep_reward = 0.0
                self.episodes_done += 1
                roll["episodes"] += 1
                self.start_episode()
            else:
                self.obs, self.info = next_obs, next_info
                self.active = np.asarray(next_info["agent_active"], dtype=bool)
                self.step_in_episode += 1
                self.pending = self._prepare()
            self.meter.add("decision_total", time.perf_counter() - t_dec)
        batch = self.layout.step_batch(self.pending, self.device, model=self.policy, include_critic=True)
        with torch.no_grad():
            _, last_values = self.policy(batch)
        roll["coverage_now"] = float(self.info.get("coverage", 0.0))
        return buffer, last_values.cpu().numpy(), self.active.copy(), roll

    def recent(self) -> Tuple[float, float]:
        reward = float(np.mean(self.running_rewards[-10:])) if self.running_rewards else self.current_ep_reward
        coverage = (float(np.mean(self.running_coverages[-10:])) if self.running_coverages
                    else float(self.info.get("coverage", 0.0)))
        return reward, coverage

    # ---------------------------------------------------------------- resume
    def state_dict(self) -> Dict[str, Any]:
        if not self._started:
            return {"started": False}
        return {"started": True, "episode_index": self.episode_index,
                "conditions": conditions_to_state(self.conditions),
                "history": np.stack(self.history) if self.history else np.zeros((0, self.obs.shape[0]), np.int64),
                "step_in_episode": self.step_in_episode, "pending": dict(self.pending), "active": self.active.copy(),
                "obs_sha256": obs_digest(self.obs), "module_rng": self.module_rng.bit_generator.state,
                "module_states": self.bundle.module_states(), "policy_generator": self.policy_generator.get_state(),
                "stats": dict(self.stats), "running_rewards": list(self.running_rewards),
                "running_coverages": list(self.running_coverages), "current_ep_reward": self.current_ep_reward,
                "episodes_done": self.episodes_done, "condition_counts": dict(self.condition_counts),
                "meter": self.meter.state_dict()}

    def load_state_dict(self, state: Dict[str, Any]) -> None:
        self.stats = dict(state.get("stats", {}))
        if not state.get("started"):
            return
        self.episode_index = int(state["episode_index"])
        self.conditions = conditions_from_state(state["conditions"])
        self.obs, self.info = self._reset_env(self.episode_index, self.conditions)
        width = self.env.action_width
        history = np.asarray(state["history"], dtype=np.int64)
        for k, cells in enumerate(history):
            self.obs, _r, terminated, truncated, self.info = self.env.step(
                [(int(c) % width, int(c) // width) for c in cells])
            if (terminated or truncated) and k != len(history) - 1:
                raise RuntimeError("resume replay: the episode ended before the saved boundary (environment changed?)")
        if obs_digest(self.obs) != state["obs_sha256"]:
            raise RuntimeError("resume replay reproduced a different observation than the saved one (the environment, "
                               "the map suite or a module changed since the checkpoint)")
        self.history = [row for row in history]
        self.step_in_episode = int(state["step_in_episode"])
        self.active = np.asarray(state["active"], dtype=bool)
        self.pending = dict(state["pending"])
        self.module_rng = np.random.default_rng()
        self.module_rng.bit_generator.state = state["module_rng"]
        self.bundle.load_module_states(state["module_states"])
        self.policy_generator.set_state(state["policy_generator"])
        self.running_rewards = list(state["running_rewards"])
        self.running_coverages = list(state["running_coverages"])
        self.current_ep_reward = float(state["current_ep_reward"])
        self.episodes_done = int(state["episodes_done"])
        self.condition_counts = dict(state["condition_counts"])
        self.meter.load_state_dict(state.get("meter", {}))
        self._started = True


__all__ = ["prepare_step", "sample_actions", "collect_module_stats", "DefaultTrainingDistribution", "Collector",
           "derived_seed",
           "torch_generator", "conditions_to_state", "conditions_from_state", "obs_digest", "SALT_PPO"]
