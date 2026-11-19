"""모듈 작성자(L1~L3)용 공용 시험 도구. 자기 모듈 시험에서 그대로 부른다(계약서 6절).

점검 함수(모두 실패하면 ``AssertionError``):

1. ``assert_off_equals_b0(method_off)``: 모듈을 "끈" 조립이 B0와 같은 파라미터·같은 출력.
2. ``assert_deterministic(run)``: 켠 상태에서 같은 시드 두 번 실행이 같은 배열.
3. ``assert_mask_valid(modifier, ctx)``: 수정 결과가 입력의 부분집합이고 로봇마다 최소 한 칸(입력에 칸이 있던 로봇).
4. ``assert_info_class_honest(bundle, arrays)``: 특권 정보(``train_privileged``)는 critic 슬롯에만, 평가 배치에 critic 입력 없음.
5. ``assert_state_roundtrip(module)``: ``state_dict`` 저장(``torch.save``, weights_only 읽기) -> 복원 -> 같은 상태.
6. ``assert_buffer_roundtrip(collector)``: 수집한 버퍼로 PPO 재계산한 로그 확률이 수집 때와 같음.

보조: ``small_spec(**덮어쓰기)``(CPU 스모크용 작은 spec), ``FakeRegistry``(가짜 레지스트리), ``make_collector``(작은 수집기),
더미 모듈 ``NoOpObservation``(0 채널·0 보조 벡터를 내는 관측 모듈), ``ShrinkMask``(마스크를 줄이는 수정기).
"""
from __future__ import annotations

import copy
import io
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np
import torch

from . import state_io
from .assembly import assemble, batch_layout, build_policy
from .buffer import BatchLayout
from .policies import B0Policy
from .protocols import MaskModifier, MethodBundle, ObservationModule, StepContext

#: B0 대비 출력 허용 오차(같은 시드, 같은 입력). 구조가 같으면 실제로는 0이어야 한다.
OUTPUT_ATOL = 1e-6


# ---------------------------------------------------------------------------------------------------- small configs
def small_spec(**overrides: Any) -> Dict[str, Any]:
    """CPU 스모크용 작은 spec(로봇 3대, 학습 지도 2장, 선택 지도 1장, 롤아웃 4결정, 2업데이트, 지평 6)."""
    spec: Dict[str, Any] = {
        "team": {"n_robots": 3},
        "course": {"train_max_maps": 2},
        "link": {"train_profiles": ["wifi5_office", "wifi24_office"],
                 "train_protocols": ["e2e_message_arq", "fragment_selective_repeat"]},
        "train": {"total_decisions": 8, "seeds": [7, 13], "eval_interval": 2, "device": "cpu",
                  "ppo": {"rollout_steps": 4, "minibatch_size": 8, "ppo_epochs": 2}},
        "eval": {"horizon": 6},
        "learn": {"select_max_maps": 1, "select_horizon": 3, "max_episode_steps": 6, "torch_threads": 2,
                  "env_cache_size": 2},
    }
    for path, value in overrides.items():
        node = spec
        parts = path.split(".")
        for p in parts[:-1]:
            node = node.setdefault(p, {})
        node[parts[-1]] = value
    return spec


@dataclass
class FakeEntry:
    name: str
    slot: str
    factory: Any
    info_class: str = "self"
    requires: Tuple[str, ...] = ()
    conflicts: Tuple[str, ...] = ()
    learned: bool = True
    factory_kwargs: Mapping[str, Any] = field(default_factory=dict)
    status: str = "implemented"
    factory_path: Optional[str] = None


class FakeRegistry:
    """``assemble(..., registry=FakeRegistry(...))``에 넣는 가짜 레지스트리. B0 세 항목은 기본으로 들어 있다."""

    def __init__(self, entries: Iterable[FakeEntry] = ()) -> None:
        from .modules.b0 import CellCodec, SharedValueHead
        self._entries: Dict[str, FakeEntry] = {}
        for e in (FakeEntry("b0_masked_cnn", "policy", B0Policy), FakeEntry("shared_value_head", "critic", SharedValueHead),
                  FakeEntry("cell_codec", "decoder", CellCodec),
                  FakeEntry("r1_local_window", "policy", None, learned=False)):
            self._entries[e.name] = e
        for e in entries:
            self._entries[e.name] = e

    def add(self, entry: FakeEntry) -> "FakeRegistry":
        self._entries[entry.name] = entry
        return self

    def get_module(self, name: str) -> FakeEntry:
        if name not in self._entries:
            raise KeyError(f"등록되지 않은 모듈 {name!r}")
        return self._entries[name]

    def modules(self) -> List[FakeEntry]:
        return list(self._entries.values())

    def resolve(self, name: str):
        e = self.get_module(name)
        if e.factory is None:
            raise ImportError(f"{name} has no factory")
        return e.factory


# ---------------------------------------------------------------------------------------------------- dummy modules
class NoOpObservation(ObservationModule):
    """아무 일도 안 하는 관측 모듈: 0으로 채운 채널 ``extra_channels``개와 0 보조 벡터 ``extra_aux_dim``칸.

    ``extra_channels=0``, ``extra_aux_dim=0``이면 빈 사전을 낸다. 0 채널이 0 초기화 추가 줄기로 들어가므로
    켜도 시작 시점의 정책 출력이 B0와 같아야 한다(확장 지점이 실제로 연결되는지 보는 더미)."""

    def __init__(self, name: str = "noop_obs", extra_channels: int = 0, extra_aux_dim: int = 0,
                 channel_mode: str = "concat", info_class: str = "self") -> None:
        self.name, self.extra_channels, self.extra_aux_dim = name, int(extra_channels), int(extra_aux_dim)
        self.channel_mode, self.info_class = channel_mode, info_class
        self.calls = 0

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:
        self.calls += 1
        n, _c, h, w = ctx.obs.shape
        out: Dict[str, np.ndarray] = {}
        if self.extra_channels:
            out[f"{self.name}.channels"] = np.zeros((n, self.extra_channels, h, w), dtype=np.float32)
        if self.extra_aux_dim:
            out[f"{self.name}.aux"] = np.zeros((n, self.extra_aux_dim), dtype=np.float32)
        return out

    def state_dict(self) -> Dict[str, Any]:
        return {"calls": self.calls}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        self.calls = int(state.get("calls", 0))


class ShrinkMask(MaskModifier):
    """마스크를 줄이는 수정기. ``keep``: 로봇마다 유효 칸 중 앞에서부터 남길 비율(0이면 전부 지워 안전장치를 시험)."""

    def __init__(self, name: str = "shrink_mask", keep: float = 0.5) -> None:
        self.name, self.keep, self.info_class = name, float(keep), "self"

    def __call__(self, mask: np.ndarray, ctx: StepContext) -> np.ndarray:
        out = np.zeros_like(mask)
        for i in range(mask.shape[0]):
            idx = np.flatnonzero(mask[i])
            k = int(np.floor(len(idx) * self.keep))
            out[i, idx[:k]] = True
        return out


# ---------------------------------------------------------------------------------------------------- checks
def random_batch(policy, *, batch: int = 4, seed: int = 0, extra_channels: int = 0) -> Dict[str, torch.Tensor]:
    g = torch.Generator().manual_seed(seed)
    h, w = policy.map_height, policy.map_width
    obs = torch.rand((batch, 5 + extra_channels, h, w), generator=g)
    mask = torch.rand((batch, h * w), generator=g) > 0.3
    out = {"obs": obs, "mask": mask, "extras": {}}
    if policy.aux_dim:
        out["aux"] = torch.rand((batch, policy.aux_dim), generator=g)
    extra_aux = int(getattr(policy, "extra_aux_dim", 0) or 0)
    if extra_aux:   # I1: 모듈 보조 벡터(0이 아닌 값: 0 초기화 경로가 시작 함수에 영향이 없음을 본다)
        more = torch.rand((batch, extra_aux), generator=g)
        out["aux"] = torch.cat([out["aux"], more], dim=1) if "aux" in out else more
    return out


def assert_policy_matches_b0(policy, *, seed: int, atol: float = OUTPUT_ATOL, extra_channels: int = 0) -> float:
    """``policy``가 같은 시드의 B0와 공유 파라미터 값이 같고, 추가 입력이 0일 때 출력이 같은지. 최대 차이를 돌려준다.
    (I1) 모듈 보조 벡터(``extra_aux_dim``)는 0이 아닌 난수를 넣어도 B0(환경 aux만)와 같은 출력이어야 한다(0 초기화 경로)."""
    torch.manual_seed(seed)
    ref = B0Policy(map_width=policy.map_width, map_height=policy.map_height, hidden_dim=policy.hidden_dim,
                   aux_dim=policy.aux_dim)
    own = policy.state_dict()
    for key, value in ref.state_dict().items():
        assert key in own, f"parameter {key} missing from the policy"
        assert own[key].shape == value.shape, f"{key}: shape {tuple(own[key].shape)} != B0 {tuple(value.shape)}"
        assert torch.equal(own[key], value), f"{key}: value differs from B0 with the same seed"
    batch = random_batch(policy, seed=seed + 1, extra_channels=extra_channels)
    ref_batch = dict(batch, obs=batch["obs"][:, :5])
    if getattr(policy, "extra_aux_dim", 0):
        if policy.aux_dim:
            ref_batch["aux"] = batch["aux"][:, :policy.aux_dim]
        else:
            ref_batch.pop("aux", None)
    with torch.no_grad():
        lp, vp = policy(batch) if not getattr(policy, "critic_encoder", None) else (policy.actor_logits(batch), None)
        lr, vr = ref(ref_batch)
    diff = float((lp - lr).abs().max())
    assert diff <= atol, f"logits differ from B0 by {diff}"
    if vp is not None:
        dv = float((vp - vr).abs().max())
        assert dv <= atol, f"values differ from B0 by {dv}"
        diff = max(diff, dv)
    return diff


def assert_off_equals_b0(method_off: Mapping[str, Any], *, registry=None, seed: int = 0, map_size: int = 15,
                         env_aux_dim: int = 4, atol: float = OUTPUT_ATOL) -> float:
    """"끈" 조립(``method_off``)이 B0 정책과 같은 파라미터와 출력, 같은 버퍼 배치 규칙을 갖는지."""
    bundle = assemble(dict(method_off), registry)
    torch.manual_seed(seed)
    policy = build_policy(bundle, map_width=map_size, map_height=map_size, hidden_dim=16, env_aux_dim=env_aux_dim)
    assert bundle.extra_channels == 0 and bundle.extra_aux_dim == 0 and bundle.critic_extra_channels == 0, \
        "an 'off' module must not add channels, aux or critic inputs"
    assert not bundle.mask_modifiers and not bundle.losses, "an 'off' assembly must not keep modifiers or losses"
    layout = batch_layout(bundle)
    assert layout == BatchLayout(critic_prefix=layout.critic_prefix), "an 'off' assembly must route no module arrays"
    return assert_policy_matches_b0(policy, seed=seed, atol=atol)


def assert_deterministic(run: Callable[[], Mapping[str, Any]], *, atol: float = 0.0) -> None:
    """``run()``을 두 번 불러 같은 키·같은 값(허용 오차 ``atol``)인지."""
    a, b = run(), run()
    assert set(a) == set(b), f"keys differ: {sorted(set(a) ^ set(b))}"
    for key in a:
        x, y = np.asarray(a[key]), np.asarray(b[key])
        assert x.shape == y.shape, f"{key}: shapes differ"
        if x.dtype.kind in "fc":
            assert np.allclose(x, y, atol=atol, rtol=0.0), f"{key}: max diff {np.abs(x - y).max()}"
        else:
            assert np.array_equal(x, y), f"{key}: values differ"


def assert_mask_valid(modifier: MaskModifier, ctx: StepContext, mask: Optional[np.ndarray] = None) -> np.ndarray:
    mask = np.asarray(ctx.mask if mask is None else mask, dtype=bool)
    out = np.asarray(modifier(mask.copy(), ctx))
    assert out.dtype == bool and out.shape == mask.shape, "modifier must return a bool mask of the same shape"
    assert not (out & ~mask).any(), "modifier added actions"
    had = mask.any(axis=1)
    assert out[had].any(axis=1).all(), "a robot with valid actions was left with none (the core would revert it)"
    return out


def assert_info_class_honest(bundle: MethodBundle, arrays: Mapping[str, np.ndarray]) -> None:
    """특권 정보가 정책 행동 경로에 섞이지 않는지: train_privileged 모듈은 critic 슬롯에만, 평가 배치에 critic 입력 없음."""
    for m in bundle.observation:
        assert m.info_class != "train_privileged", f"observation module '{m.name}' is train_privileged: privileged " \
                                                   "inputs belong in the critic slot"
    for m in bundle.mask_modifiers + bundle.losses:
        assert m.info_class != "train_privileged" or m is bundle.critic, \
            f"module '{m.name}' is train_privileged outside the critic slot"
    layout = batch_layout(bundle)
    batch = layout.step_batch(arrays, "cpu", include_critic=False)
    assert "critic_obs" not in batch and "critic_extras" not in batch, "critic inputs in the acting batch"
    for key in batch.get("extras", {}):
        assert not layout.is_critic_key(key), f"critic key {key} reached batch['extras']"


def assert_state_roundtrip(module) -> None:
    state = module.state_dict()
    buf = io.BytesIO()
    torch.save(state_io.serialize(state), buf)
    buf.seek(0)
    loaded = state_io.deserialize(torch.load(buf, weights_only=True))
    module.load_state_dict(copy.deepcopy(loaded))
    again = module.state_dict()
    _assert_same(state, again, "state")


def _assert_same(a, b, path: str) -> None:
    if isinstance(a, Mapping):
        assert isinstance(b, Mapping) and set(a) == set(b), f"{path}: keys differ"
        for k in a:
            _assert_same(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), f"{path}: lengths differ"
        for i, (x, y) in enumerate(zip(a, b)):
            _assert_same(x, y, f"{path}[{i}]")
    elif isinstance(a, (np.ndarray, torch.Tensor)):
        assert np.array_equal(np.asarray(a), np.asarray(b)), f"{path}: arrays differ"
    else:
        assert a == b, f"{path}: {a!r} != {b!r}"


def assert_buffer_roundtrip(policy, layout: BatchLayout, buffer, *, atol: float = 1e-5) -> float:
    """수집 버퍼를 PPO와 같은 방식(``layout.flatten``)으로 펴서 재계산한 로그 확률이 수집 때 값과 같은지. 최대 차이."""
    flat = layout.flatten(buffer, "cpu", model=policy)
    actions = torch.as_tensor(buffer.stack("actions"), dtype=torch.long).reshape(-1)
    stored = torch.as_tensor(buffer.stack("log_probs"), dtype=torch.float32).reshape(-1)
    values = torch.as_tensor(buffer.stack("values"), dtype=torch.float32).reshape(-1)
    with torch.no_grad():
        logits, new_values = policy(flat)
        lp = torch.distributions.Categorical(logits=logits).log_prob(actions)
    diff = max(float((lp - stored).abs().max()), float((new_values - values).abs().max()))
    assert diff <= atol, f"recomputed log-probs/values differ from collection by {diff}"
    return diff


def make_collector(spec: Optional[Mapping[str, Any]] = None, *, registry=None, seed: int = 7, rollout_steps: int = 4,
                   method: Optional[Mapping[str, Any]] = None):
    """작은 ``Collector``와 그 구성 요소(시험용). 반환: ``(collector, policy, bundle, layout, cfg, factory)``."""
    import train as sealed_train
    from .env_factory import EnvFactory
    from .evaluate import context_of
    from .rollout import Collector, DefaultTrainingDistribution
    from .spec_adapter import adapt
    raw = copy.deepcopy(dict(spec or small_spec()))
    if method is not None:
        raw["method"] = dict(method)
    cfg = adapt(raw, device_probe=False)
    bundle = assemble(cfg.method, registry, context=context_of(cfg))
    layout = batch_layout(bundle)
    factory = EnvFactory(cfg, cfg.course["train_set"], "train")
    probe = factory.env(factory.ids[0])
    width, height = sealed_train.policy_input_size(probe)
    torch.manual_seed(seed)
    policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                          env_aux_dim=probe.aux_dim)
    col = Collector(bundle=bundle, policy=policy, layout=layout, factory=factory, device=torch.device("cpu"), seed=seed,
                    rollout_steps=rollout_steps,
                    base_distribution=DefaultTrainingDistribution(factory.ids, cfg.link["train_profiles"],
                                                                  cfg.link["train_protocols"],
                                                                  cfg.link["train_encoding"]))
    return col, policy, bundle, layout, cfg, factory


__all__ = ["small_spec", "FakeEntry", "FakeRegistry", "NoOpObservation", "ShrinkMask", "random_batch",
           "assert_policy_matches_b0", "assert_off_equals_b0", "assert_deterministic", "assert_mask_valid",
           "assert_info_class_honest", "assert_state_roundtrip", "assert_buffer_roundtrip", "make_collector",
           "OUTPUT_ATOL"]
