"""M3 특권 critic: 학습 때만 critic에 정답 지도 채널을 준다(레지스트리 이름 ``privileged_critic``).

근거 카드: Cao 2024(``cao_2024_large_scale_drl_exploration.md``, critic만 정답 지도 그래프를 받고 정책은 부분 관측만 받음),
HEADER(``cao_2025_header.md``, 같은 저자 계열의 후속). 두 논문은 그래프 정책과 이산 SAC를 쓰고, 이 모듈은 B0의 칸 단위
CNN 정책과 PPO에 같은 생각만 옮긴다(원문 구조를 재현하지 않는다).

정의
----
critic 전용 채널 ``privileged_critic.critic_channels``: float [A, k, W, W]. 좌표계는 정책 관측과 **같은 로컬 창**이다
(봉인 ``sim2d.kernels.build_local_obs``의 규칙: 창 칸 ``(cx, cy)``는 지도 칸 ``(x + cx - W//2, y + cy - W//2)``, 지도 밖은 벽).
채널 구성(``channels`` 인자로 고른다, 순서 유지):

* ``gt_free``: 정답 지도에서 자유 칸이면 1(지도 밖 0).
* ``gt_obstacle``: 정답 지도에서 벽이거나 지도 밖이면 1.
* ``unknown_free``: 정답은 자유인데 이 로봇의 관측(채널 0, 1이 모두 0)에서 아직 모르는 칸이면 1. "창 안에 남은 탐사 대상".
* ``remaining_free_fraction``: 이 로봇의 믿음 지도 전체에서 아직 모르는 정답 자유 칸 수 / 정답 자유 칸 수(창 전체에 같은 값).
  창 밖의 남은 일을 critic이 알게 하는 유일한 채널이다(Cao 2024는 전체 정답 그래프를 critic에 준다. 여기서는 창 크기의
  입력 구조를 바꾸지 않기 위해 전역 정보를 이 스칼라 하나로 줄였다).

정보 등급 ``train_privileged``. 이 모듈은 ``ctx.training``이 참일 때만 ``env.gt_map``을 읽고, 거짓이면 즉시 오류를 낸다.
코어(``rollout.prepare_step``)는 평가(``evaluate.PolicyActor``)에서 critic ``build``를 부르지 않는다. actor는 critic 입력을
받지 않는다(``SpatialPolicyV2``가 critic 전용 인코더를 따로 만든다). 두 성질은 ``tests/gen3/test_m3_privileged.py``가 확인한다.

끄기: ``channels=()``이면 critic 입력이 0채널이 되어 조립 결과가 B0와 같다(``critic_extra_channels=0``이면 코어가 ``B0Policy``를
만든다). 기본 critic ``shared_value_head``를 쓰는 것과 같다.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..protocols import CriticModule, StepContext

CHANNEL_NAMES = ("gt_free", "gt_obstacle", "unknown_free", "remaining_free_fraction")
DEFAULT_CHANNELS = CHANNEL_NAMES
_GT_OCCUPIED = -1          # env.py: 정답 지도는 OCCUPIED(-1)와 0(자유)만 가진다
_UNKNOWN = 0               # env.py: 믿음 지도의 UNKNOWN


def crop_windows(grid: np.ndarray, positions: np.ndarray, window: int, outside: Any) -> np.ndarray:
    """``grid[H, W]``에서 로봇마다 ``window x window`` 창을 자른다(지도 밖은 ``outside``). 반환 [A, window, window].

    좌표 규칙은 ``sim2d.kernels.build_local_obs``·``crop_to_global``과 같다: 창 칸 ``[cy, cx]``는 지도 칸
    ``[y + cy - half, x + cx - half]``다(위치는 ``(x, y)``)."""
    grid = np.asarray(grid)
    pos = np.asarray(positions, dtype=np.int64)
    h, w = grid.shape
    half = int(window) // 2
    offs = np.arange(int(window), dtype=np.int64) - half
    ys = pos[:, 1][:, None] + offs[None, :]            # [A, window]
    xs = pos[:, 0][:, None] + offs[None, :]
    vy = (ys >= 0) & (ys < h)
    vx = (xs >= 0) & (xs < w)
    out = grid[np.clip(ys, 0, h - 1)[:, :, None], np.clip(xs, 0, w - 1)[:, None, :]]
    inside = vy[:, :, None] & vx[:, None, :]
    return np.where(inside, out, np.asarray(outside, dtype=grid.dtype))


class PrivilegedMapCritic(CriticModule):
    """학습 때만 critic에 정답 지도 채널을 주는 critic 모듈(M3)."""

    info_class = "train_privileged"
    is_default_critic = False

    def __init__(self, name: str = "privileged_critic", channels: Sequence[str] = DEFAULT_CHANNELS,
                 context: Optional[Mapping[str, Any]] = None) -> None:
        self.name = name
        chans = tuple(channels)
        unknown = sorted(set(chans) - set(CHANNEL_NAMES))
        if unknown:
            raise ValueError(f"unknown privileged channels {unknown}; allowed {CHANNEL_NAMES}")
        if len(set(chans)) != len(chans):
            raise ValueError(f"duplicate privileged channels in {chans}")
        self.channels: Tuple[str, ...] = chans
        self.critic_extra_channels = len(chans)
        self.builds = 0            # 시험용 계수기(평가 경로에서 0이어야 한다). 체크포인트에는 넣지 않는다.

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "info_class": self.info_class, "channels": list(self.channels),
                "coordinates": "policy local window (sim2d.kernels.build_local_obs rule)",
                "reads": "env.gt_map, env.agent_positions, env.local_window, env.beliefs (training only)"}

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:
        if not ctx.training:
            raise RuntimeError("privileged_critic.build was called outside training: ground truth must never reach "
                               "the evaluation path")
        self.builds += 1
        n, _c, hh, ww = np.asarray(ctx.obs).shape
        if self.critic_extra_channels == 0:
            return {}
        env = ctx.env
        window = int(getattr(env, "local_window", ww))
        if (hh, ww) != (window, window):
            raise ValueError(f"privileged_critic needs a local-window observation of {window}x{window}, got {hh}x{ww}")
        gt = np.asarray(env.gt_map)
        pos = np.asarray(env.agent_positions, dtype=np.int64)
        gt_free_map = gt != _GT_OCCUPIED
        free_win = crop_windows(gt_free_map, pos, window, outside=False)          # bool [A, W, W]
        obs = np.asarray(ctx.obs)
        unknown_win = (obs[:, 0] == 0) & (obs[:, 1] == 0)                          # 이 로봇 관측에서 모르는 칸
        out = np.zeros((n, self.critic_extra_channels, window, window), dtype=np.float32)
        for k, ch in enumerate(self.channels):
            if ch == "gt_free":
                out[:, k] = free_win
            elif ch == "gt_obstacle":
                out[:, k] = ~free_win
            elif ch == "unknown_free":
                out[:, k] = free_win & unknown_win
            else:   # remaining_free_fraction
                total = float(gt_free_map.sum())
                beliefs = np.asarray(env.beliefs)
                if beliefs.shape != (n,) + gt.shape:
                    raise ValueError(f"env.beliefs must be [A, H, W] = {(n,) + gt.shape}, got {beliefs.shape}")
                left = ((beliefs == _UNKNOWN) & gt_free_map[None]).sum(axis=(1, 2)).astype(np.float64)
                frac = left / total if total > 0 else np.zeros(n)
                out[:, k] = frac[:, None, None].astype(np.float32)
        return {f"{self.name}.critic_channels": out}


__all__ = ["PrivilegedMapCritic", "crop_windows", "CHANNEL_NAMES", "DEFAULT_CHANNELS"]
