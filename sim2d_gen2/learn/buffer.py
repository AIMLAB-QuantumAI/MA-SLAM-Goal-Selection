"""사전형 롤아웃 버퍼와 정책 입력 배치 배치기(layout).

``DictRolloutBuffer``는 봉인 ``train.RolloutBuffer``의 동작(시간 우선 [T, N], ``dones``는 실수, ``active`` 기본값 전부 참,
``aux``는 모든 step에 있거나 없거나)을 그대로 갖고, 모듈 배열을 이름으로 더 담는다. ``to_sealed``/``from_sealed``로
봉인 버퍼와 오갈 수 있어 동치 시험에 쓴다.

예약 키: ``obs``(float32 [N,5,H,W]), ``mask``(bool [N, n_actions], 수정기 적용 뒤 정책 공간), ``aux``(float32, 선택),
``actions``(int64, **정책 행동 번호**), ``log_probs``, ``values``(float32). 그 밖의 키는 모듈 배열(``<모듈>.<이름>``)이다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np
import torch

REQUIRED = ("obs", "mask", "actions", "log_probs", "values")
_DTYPES = {"obs": np.float32, "mask": bool, "aux": np.float32, "actions": np.int64, "log_probs": np.float32,
           "values": np.float32}


class DictRolloutBuffer:
    def __init__(self) -> None:
        self.data: Dict[str, List[np.ndarray]] = {}
        self.rewards: List[np.ndarray] = []
        self.dones: List[float] = []
        self.active: List[np.ndarray] = []
        self._keys: Optional[tuple] = None

    def __len__(self) -> int:
        return len(self.rewards)

    def keys(self) -> tuple:
        return tuple(self._keys or ())

    def append(self, arrays: Mapping[str, Any], rewards, done: bool, active=None) -> None:
        missing = [k for k in REQUIRED if k not in arrays]
        if missing:
            raise ValueError(f"buffer step is missing {missing}")
        keys = tuple(sorted(arrays))
        if self._keys is None:
            self._keys = keys
        elif keys != self._keys:
            # the sealed buffer's rule for aux, extended to every module array: present at every step or at none
            raise ValueError(f"every step of a rollout must carry the same arrays: had {self._keys}, got {keys}")
        for key in keys:
            dtype = _DTYPES.get(key)
            value = np.asarray(arrays[key], dtype=dtype) if dtype is not None else np.array(arrays[key], copy=True)
            self.data.setdefault(key, []).append(value)
        self.rewards.append(np.asarray(rewards, dtype=np.float32))
        self.dones.append(float(done))
        if active is None:
            active = np.ones(self.rewards[-1].shape[0], dtype=bool)
        self.active.append(np.asarray(active, dtype=bool))

    def stack(self, key: str) -> np.ndarray:
        return np.stack(self.data[key])

    def active_array(self) -> np.ndarray:
        if len(self.active) == len(self.rewards):
            return np.stack(self.active)
        return np.ones((len(self.rewards), self.rewards[0].shape[0]), dtype=bool)

    def module_keys(self) -> List[str]:
        return [k for k in self.keys() if k not in _DTYPES]

    # -------------------------------------------------------------- sealed buffer round trip
    def to_sealed(self):
        """봉인 ``train.RolloutBuffer``(모듈 배열은 담지 않는다)."""
        import train
        rb = train.RolloutBuffer()
        has_aux = "aux" in self.data
        for t in range(len(self)):
            rb.append(self.data["obs"][t], self.data["mask"][t], self.data["actions"][t], self.data["log_probs"][t],
                      self.data["values"][t], self.rewards[t], bool(self.dones[t]),
                      aux=self.data["aux"][t] if has_aux else None, active=self.active[t])
        return rb

    @classmethod
    def from_sealed(cls, rb) -> "DictRolloutBuffer":
        out = cls()
        active = rb.active_array()
        for t in range(len(rb)):
            step = {"obs": rb.obs[t], "mask": rb.masks[t], "actions": rb.actions[t], "log_probs": rb.log_probs[t],
                    "values": rb.values[t]}
            if rb.aux:
                step["aux"] = rb.aux[t]
            out.append(step, rb.rewards[t], bool(rb.dones[t]), active=active[t])
        return out

    def state(self) -> Dict[str, Any]:
        return {"data": {k: np.stack(v) for k, v in self.data.items()}, "rewards": np.stack(self.rewards),
                "dones": np.asarray(self.dones), "active": self.active_array()}


@dataclass
class BatchLayout:
    """모듈 배열이 정책 입력의 어디로 가는지. ``assembly``가 조립 결과로 만든다.

    * ``concat_keys``: ``obs`` 뒤에 채널로 붙는 키(조립 순서).
    * ``aux_keys``: 환경 ``aux`` 뒤에 붙는 키(조립 순서).
    * ``critic_channel_keys``: ``critic_obs``로 가는 키. ``critic_prefix``(critic 모듈 이름 + ``.``)로 시작하는 그 밖의
      키는 ``critic_extras``로 간다. critic 키는 **정책 행동 경로(extras)에 절대 들어가지 않는다**.
    * 그 밖의 모듈 키는 모두 ``extras``로 간다.
    """

    concat_keys: List[str] = field(default_factory=list)
    aux_keys: List[str] = field(default_factory=list)
    critic_channel_keys: List[str] = field(default_factory=list)
    critic_prefix: Optional[str] = None

    def is_critic_key(self, key: str) -> bool:
        return key in self.critic_channel_keys or (self.critic_prefix is not None and key.startswith(self.critic_prefix))

    def _routes(self, keys: Sequence[str]):
        reserved = set(_DTYPES)
        special = set(self.concat_keys) | set(self.aux_keys)
        return [k for k in keys if k not in reserved and k not in special and not self.is_critic_key(k)]

    def build(self, get, keys: Sequence[str], *, model=None, include_critic: bool = True,
              cat=torch.cat) -> Dict[str, Any]:
        """``get(key) -> Tensor``로 정책 입력 사전을 만든다(롤아웃 한 step이든 PPO 전체 배치든 같은 규칙)."""
        keys = list(keys)
        obs = get("obs")
        if self.concat_keys:
            obs = cat([obs] + [get(k) for k in self.concat_keys], dim=1)
        batch: Dict[str, Any] = {"obs": obs, "mask": get("mask")}
        use_aux = model is None or getattr(model, "aux_dim", 0) > 0 or getattr(model, "extra_aux_dim", 0) > 0
        if use_aux and ("aux" in keys or self.aux_keys):
            parts = ([get("aux")] if "aux" in keys else []) + [get(k) for k in self.aux_keys]
            batch["aux"] = parts[0] if len(parts) == 1 else cat(parts, dim=1)
        extras = self._routes(keys)
        batch["extras"] = {k: get(k) for k in extras}
        critic_keys = [k for k in keys if self.is_critic_key(k)]
        if include_critic and critic_keys:
            if self.critic_channel_keys:
                parts = [get(k) for k in self.critic_channel_keys]
                batch["critic_obs"] = parts[0] if len(parts) == 1 else cat(parts, dim=1)
            batch["critic_extras"] = {k: get(k) for k in critic_keys if k not in self.critic_channel_keys}
        return batch

    def step_batch(self, arrays: Mapping[str, np.ndarray], device, *, model=None,
                   include_critic: bool = True) -> Dict[str, Any]:
        def get(key):
            value = np.asarray(arrays[key])
            dtype = torch.bool if value.dtype == bool else (torch.long if value.dtype.kind in "iu" else torch.float32)
            return torch.as_tensor(value, dtype=dtype, device=device)
        return self.build(get, list(arrays), model=model, include_critic=include_critic)

    def flatten(self, buffer: DictRolloutBuffer, device, *, model=None) -> Dict[str, Any]:
        """버퍼 전체를 [T*N, ...] 텐서로 펴고 정책 입력 사전을 만든다(PPO 재계산용, critic 입력 포함)."""
        T = len(buffer)
        cache: Dict[str, torch.Tensor] = {}

        def get(key):
            if key not in cache:
                arr = buffer.stack(key)
                dtype = torch.bool if arr.dtype == bool else (torch.long if arr.dtype.kind in "iu" else torch.float32)
                t = torch.as_tensor(arr, dtype=dtype, device=device)
                cache[key] = t.reshape(T * arr.shape[1], *arr.shape[2:])
            return cache[key]
        policy_keys = [k for k in buffer.keys() if k not in ("actions", "log_probs", "values")]
        batch = self.build(get, policy_keys, model=model, include_critic=True)
        return batch

    @staticmethod
    def index(batch: Mapping[str, Any], idx: torch.Tensor) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for key, value in batch.items():
            if isinstance(value, Mapping):
                out[key] = {k: v[idx] for k, v in value.items()}
            else:
                out[key] = value[idx]
        return out


__all__ = ["DictRolloutBuffer", "BatchLayout", "REQUIRED"]
