"""B0 래퍼와 확장 공간 정책 ``SpatialPolicyV2``(작업 T 소유, L 작업자는 수정하지 않고 쓴다).

``B0Policy``는 봉인된 ``model.MARLActorCriticMasked``를 **상속만** 한다. 생성자는 부모를 그대로 부르므로 파라미터
이름·형상·순서·초기화 난수 흐름이 봉인 모델과 같다(같은 ``torch.manual_seed``이면 ``state_dict``가 비트 단위로 같다).
봉인 모델의 호출 방식 ``model(obs, mask, aux)``도 그대로 동작하므로 기존 평가 도구(``episode_runtime``)가 이 체크포인트를
읽을 수 있다. 학습기는 사전 입력 ``model(batch)``을 쓴다.

정책 입력 사전(``batch``) 규약(계약서 3절):

* ``obs``: float [B, 5 + extra_channels, H, W]. 앞 5채널은 환경 관측, 뒤는 ``concat`` 관측 모듈 채널(조립 순서).
* ``mask``: bool [B, n_actions].
* ``aux``: float [B, aux_dim + extra_aux_dim] 또는 없음. 환경 ``aux``(앞 ``aux_dim``) 뒤에 관측 모듈 보조 벡터
  (뒤 ``extra_aux_dim``, 조립 순서)가 붙는다. ``SpatialPolicyV2``는 둘을 나눠 환경 몫은 원래 ``aux_embed``로, 모듈 몫은
  0 초기화한 별도 선형층(``extra_aux_embed``)으로 받는다.
* ``extras``: dict[str, Tensor]. ``extras`` 모드 채널과 그 밖의 모듈 배열.
* ``critic_obs``: float [B, critic_extra_channels, H, W]. 학습(롤아웃, PPO 재계산, bootstrap)에서만 있다.
* ``critic_extras``: dict. critic 모듈의 그 밖의 배열.

반환: ``forward(batch) -> (logits [B, n_actions], value [B])``, ``actor_logits(batch) -> logits``(critic을 부르지 않음).
"""
from __future__ import annotations

from typing import Any, Mapping, Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F

from model import MARLActorCriticMasked, SpatialMapEncoder

ENV_CHANNELS = 5


def _masked(logits: torch.Tensor, valid_mask: Optional[torch.Tensor]) -> torch.Tensor:
    """``MARLActorCriticMasked.forward``의 마스크 처리와 같은 식(유효 칸이 없는 행은 0번 칸을 연다)."""
    if valid_mask is None:
        return logits
    if valid_mask.dtype != torch.bool:
        valid_mask = valid_mask > 0
    if valid_mask.shape != logits.shape:
        raise ValueError(f"valid_mask must have shape {tuple(logits.shape)}, got {tuple(valid_mask.shape)}")
    no_valid = ~valid_mask.any(dim=1)
    if no_valid.any():
        valid_mask = valid_mask.clone()
        valid_mask[no_valid, 0] = True
    return logits.masked_fill(~valid_mask, torch.finfo(logits.dtype).min)


def _with_coords(encoder: SpatialMapEncoder, obs: torch.Tensor) -> torch.Tensor:
    """``SpatialMapEncoder.forward``의 좌표 채널 부착과 같은 식."""
    if not encoder.use_coordconv:
        return obs
    if obs.shape[-2:] == (encoder.map_height, encoder.map_width):
        coord = encoder.coord.to(device=obs.device, dtype=obs.dtype).expand(obs.shape[0], -1, -1, -1)
    else:
        height, width = obs.shape[-2:]
        yy = torch.linspace(-1.0, 1.0, steps=height, device=obs.device, dtype=obs.dtype)
        xx = torch.linspace(-1.0, 1.0, steps=width, device=obs.device, dtype=obs.dtype)
        yy = yy.view(1, 1, height, 1).expand(obs.shape[0], 1, height, width)
        xx = xx.view(1, 1, 1, width).expand(obs.shape[0], 1, height, width)
        coord = torch.cat([xx, yy], dim=1)
    return torch.cat([obs, coord], dim=1)


def _encode(encoder: SpatialMapEncoder, obs5: torch.Tensor, extra_stem: Optional[nn.Module],
            extra: Optional[torch.Tensor]) -> torch.Tensor:
    """환경 5채널은 원래 줄기 합성곱으로, 추가 채널은 별도 합성곱으로 받아 더한 뒤 같은 GroupNorm·ReLU·블록을 지난다.
    추가 줄기가 0으로 초기화되어 있으면 원래 인코더와 같은 값이다."""
    if extra_stem is None:
        return encoder(obs5)
    h = encoder.stem[0](_with_coords(encoder, obs5)) + extra_stem(extra)
    h = encoder.stem[2](encoder.stem[1](h))
    return encoder.blocks(h)


def _check_aux(model: MARLActorCriticMasked, aux: Optional[torch.Tensor], batch: int, like: torch.Tensor):
    if model.aux_dim > 0:
        if aux is None:
            raise ValueError(f"this model was built with aux_dim={model.aux_dim} and needs batch['aux']")
        aux = torch.as_tensor(aux, dtype=like.dtype, device=like.device)
        if aux.shape != (batch, model.aux_dim):
            raise ValueError(f"aux must have shape [{batch}, {model.aux_dim}], got {tuple(aux.shape)}")
        return aux
    if aux is not None:
        raise ValueError("this model was built with aux_dim=0 and takes no aux input")
    return None


class B0Policy(MARLActorCriticMasked):
    """봉인 모델 그대로(상속, 새 파라미터 없음). ``model(batch)``와 ``model(obs, mask, aux)`` 모두 받는다."""

    policy_kind = "b0_masked_cnn"
    name = "b0_masked_cnn"
    info_class = "self"

    def __init__(self, map_width: int = 33, map_height: int = 33, hidden_dim: int = 96, aux_dim: int = 0):
        super().__init__(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim, aux_dim=aux_dim)
        self.hidden_dim = int(hidden_dim)

    @property
    def n_actions(self) -> int:
        return self.num_actions

    def config(self) -> dict:
        return {"map_width": self.map_width, "map_height": self.map_height, "hidden_dim": self.hidden_dim,
                "aux_dim": self.aux_dim}

    def forward(self, obs_or_batch: Any, valid_mask: Optional[torch.Tensor] = None,
                aux: Optional[torch.Tensor] = None):
        if isinstance(obs_or_batch, Mapping):
            batch = obs_or_batch
            logits, value = MARLActorCriticMasked.forward(self, batch["obs"], batch.get("mask"), batch.get("aux"))
            return logits, value.squeeze(-1)
        return MARLActorCriticMasked.forward(self, obs_or_batch, valid_mask, aux)

    def actor_logits(self, batch: Mapping[str, Any]) -> torch.Tensor:
        return self.forward(batch)[0]


class SpatialPolicyV2(B0Policy):
    """B0와 같은 구조에 (1) 입력 채널 확장, (2) critic 전용 입력 경로, (3) 로짓 사전 훅을 더한 정책.

    * ``extra_channels``(M2a 등): 환경 5채널 뒤의 채널. 별도 3x3 합성곱(편향 없음)으로 받아 원래 줄기 출력에 더한다.
      ``extra_channel_init="zero"``(기본)이면 시작 시점의 함수가 B0와 같다(같은 시드면 같은 출력).
    * ``critic_extra_channels``(M3 등): 0보다 크면 critic 전용 인코더를 따로 만든다(actor 입력 + critic 입력). 0이면
      actor와 인코더를 공유한다(B0). actor는 critic 입력을 받지 않는다(구조로 보장, 시험으로 확인).
    * ``logit_prior_key``(M2b 등): 켜면 ``batch["extras"][키]``(float [B, n_actions])를 마스크 전 로짓에 더한다.
    * ``extra_aux_dim``(M7b 등, I1 추가): 관측 모듈의 보조 벡터 폭. ``aux_dim``은 **환경 몫만**이다. 모듈 몫은 0 초기화한
      ``nn.Linear(extra_aux_dim, hidden_dim, bias=False)``(``extra_aux_embed``)로 특징에 더한다. 시작 시점의 함수(로짓·가치)가
      같은 시드의 B0와 같다. 이 층은 다른 모든 층 **뒤에** 만든다(공유 파라미터의 난수 흐름 보존).

    새 층은 모두 부모 생성 **뒤에** 만들므로, 네 기능을 모두 끈 ``SpatialPolicyV2``는 같은 시드의 ``B0Policy``와 파라미터
    이름·형상·값이 같고 같은 입력에 같은 출력을 낸다(``tests/gen3/test_learn_parity.py``).
    """

    policy_kind = "spatial_v2"

    def __init__(self, map_width: int = 33, map_height: int = 33, hidden_dim: int = 96, aux_dim: int = 0,
                 extra_channels: int = 0, critic_extra_channels: int = 0, logit_prior_key: Optional[str] = None,
                 extra_channel_init: str = "zero", extra_aux_dim: int = 0):
        super().__init__(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim, aux_dim=aux_dim)
        for name, value in (("extra_channels", extra_channels), ("critic_extra_channels", critic_extra_channels),
                            ("extra_aux_dim", extra_aux_dim)):
            if isinstance(value, bool) or int(value) != value or int(value) < 0:
                raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
        if extra_channel_init not in ("zero", "orthogonal"):
            raise ValueError("extra_channel_init must be 'zero' or 'orthogonal'")
        self.extra_channels = int(extra_channels)
        self.critic_extra_channels = int(critic_extra_channels)
        self.logit_prior_key = logit_prior_key
        self.extra_channel_init = extra_channel_init
        relu = nn.init.calculate_gain("relu")
        self.extra_stem: Optional[nn.Conv2d] = None
        if self.extra_channels > 0:
            self.extra_stem = nn.Conv2d(self.extra_channels, hidden_dim, kernel_size=3, padding=1, bias=False)
            if extra_channel_init == "zero":
                nn.init.zeros_(self.extra_stem.weight)
            else:
                nn.init.orthogonal_(self.extra_stem.weight, gain=relu)
        self.critic_encoder: Optional[SpatialMapEncoder] = None
        self.critic_extra_stem: Optional[nn.Conv2d] = None
        if self.critic_extra_channels > 0:
            self.critic_encoder = SpatialMapEncoder(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim)
            for module in self.critic_encoder.modules():
                if isinstance(module, (nn.Conv2d, nn.Linear)):
                    nn.init.orthogonal_(module.weight, gain=relu)
                    if module.bias is not None:
                        nn.init.zeros_(module.bias)
            self.critic_extra_stem = nn.Conv2d(self.extra_channels + self.critic_extra_channels, hidden_dim,
                                               kernel_size=3, padding=1, bias=False)
            nn.init.orthogonal_(self.critic_extra_stem.weight, gain=relu)
        # module aux vector (M7b): built last so every other parameter keeps its seeded value; zero weights -> the
        # starting function equals B0 for the same seed
        self.extra_aux_dim = int(extra_aux_dim)
        self.extra_aux_embed: Optional[nn.Linear] = None
        if self.extra_aux_dim > 0:
            self.extra_aux_embed = nn.Linear(self.extra_aux_dim, hidden_dim, bias=False)
            nn.init.zeros_(self.extra_aux_embed.weight)

    def config(self) -> dict:
        cfg = super().config()
        cfg.update(extra_channels=self.extra_channels, critic_extra_channels=self.critic_extra_channels,
                   logit_prior_key=self.logit_prior_key, extra_channel_init=self.extra_channel_init,
                   extra_aux_dim=self.extra_aux_dim)
        return cfg

    @property
    def is_plain(self) -> bool:
        return (self.extra_stem is None and self.critic_encoder is None and self.logit_prior_key is None
                and self.extra_aux_embed is None)

    def _aux_parts(self, batch: Mapping[str, Any], like: torch.Tensor):
        """``batch["aux"]``를 (환경 몫 [B, aux_dim] 또는 None, 모듈 몫 [B, extra_aux_dim] 또는 None)으로 나눈다."""
        if self.extra_aux_dim == 0:
            return _check_aux(self, batch.get("aux"), like.shape[0], like), None
        total = self.aux_dim + self.extra_aux_dim
        aux = batch.get("aux")
        if aux is None:
            raise ValueError(f"this model takes aux of width {self.aux_dim} (env) + {self.extra_aux_dim} (modules) "
                             "and needs batch['aux']")
        aux = torch.as_tensor(aux, dtype=like.dtype, device=like.device)
        if aux.shape != (like.shape[0], total):
            raise ValueError(f"aux must have shape [{like.shape[0]}, {total}], got {tuple(aux.shape)}")
        return (aux[:, :self.aux_dim] if self.aux_dim > 0 else None), aux[:, self.aux_dim:]

    def _add_aux(self, features: torch.Tensor, env_aux, extra_aux) -> torch.Tensor:
        if self.aux_dim > 0:
            features = features + self.aux_embed(env_aux)[:, :, None, None]
        if extra_aux is not None:
            features = features + self.extra_aux_embed(extra_aux)[:, :, None, None]
        return features

    def _split_obs(self, obs: torch.Tensor) -> Tuple[torch.Tensor, Optional[torch.Tensor]]:
        expected = ENV_CHANNELS + self.extra_channels
        if obs.ndim != 4 or obs.shape[1] != expected:
            raise ValueError(f"batch['obs'] must have shape [B, {expected}, H, W], got {tuple(obs.shape)}")
        if self.extra_channels == 0:
            return obs, None
        return obs[:, :ENV_CHANNELS], obs[:, ENV_CHANNELS:]

    def _actor(self, batch: Mapping[str, Any]):
        obs = batch["obs"]
        obs5, extra = self._split_obs(obs)
        aux = self._aux_parts(batch, obs)
        features = self._add_aux(_encode(self.encoder, obs5, self.extra_stem, extra), *aux)
        logits = self.actor_head(features).squeeze(1).reshape(obs.shape[0], -1)
        if self.logit_prior_key is not None:
            extras = batch.get("extras") or {}
            if self.logit_prior_key not in extras:
                raise KeyError(f"logit prior '{self.logit_prior_key}' is on but missing from batch['extras']")
            prior = torch.as_tensor(extras[self.logit_prior_key], dtype=logits.dtype, device=logits.device)
            if prior.shape != logits.shape:
                raise ValueError(f"logit prior must have shape {tuple(logits.shape)}, got {tuple(prior.shape)}")
            logits = logits + prior
        return features, _masked(logits, batch.get("mask")), obs5, extra, aux

    def actor_logits(self, batch: Mapping[str, Any]) -> torch.Tensor:
        """critic을 부르지 않는 행동 경로(평가). ``critic_obs``가 없어도 된다."""
        if self.is_plain:
            return super().actor_logits(batch)
        return self._actor(batch)[1]

    def forward(self, obs_or_batch: Any, valid_mask: Optional[torch.Tensor] = None,
                aux: Optional[torch.Tensor] = None):
        if not isinstance(obs_or_batch, Mapping):
            if not self.is_plain:
                raise TypeError("an extended SpatialPolicyV2 takes the batch dict, not (obs, mask, aux)")
            return MARLActorCriticMasked.forward(self, obs_or_batch, valid_mask, aux)
        batch = obs_or_batch
        if self.is_plain:
            return super().forward(batch)
        features, logits, obs5, extra, aux_t = self._actor(batch)
        if self.critic_encoder is None:
            critic_features = features
        else:
            critic_obs = batch.get("critic_obs")
            if critic_obs is None:
                raise ValueError("this policy has a critic-only input path; batch['critic_obs'] is required to compute "
                                 "values (use actor_logits for acting without the critic)")
            if critic_obs.shape[1] != self.critic_extra_channels:
                raise ValueError(f"critic_obs must have {self.critic_extra_channels} channels, got {critic_obs.shape[1]}")
            stacked = critic_obs if extra is None else torch.cat([extra, critic_obs], dim=1)
            critic_features = self._add_aux(_encode(self.critic_encoder, obs5, self.critic_extra_stem, stacked), *aux_t)
        avg_pool = F.adaptive_avg_pool2d(critic_features, output_size=1).flatten(1)
        max_pool = F.adaptive_max_pool2d(critic_features, output_size=1).flatten(1)
        value = self.critic_head(torch.cat([avg_pool, max_pool], dim=1))
        return logits, value.squeeze(-1)


def count_trainable(model: nn.Module) -> int:
    return int(sum(p.numel() for p in model.parameters() if p.requires_grad))


__all__ = ["B0Policy", "SpatialPolicyV2", "count_trainable", "ENV_CHANNELS"]
