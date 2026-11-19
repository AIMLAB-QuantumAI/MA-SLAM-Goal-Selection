"""B0 구성 요소: 정책 래퍼, 기본 critic 표지, 칸 코덱(레지스트리 이름 ``b0_masked_cnn``, ``shared_value_head``, ``cell_codec``)."""
from __future__ import annotations

import numpy as np

from ..policies import B0Policy
from ..protocols import ActionCodec, StepContext


class SharedValueHead:
    """기본 critic(actor와 인코더 공유). 조립하면 ``MethodBundle.critic``은 ``None``이 된다(추가 입력 없음)."""

    name = "shared_value_head"
    info_class = "self"
    is_default_critic = True
    critic_extra_channels = 0


class CellCodec(ActionCodec):
    """정책 행동 번호 = 환경 목표 칸(로컬 창 평면 번호 ``y * action_width + x``). 봉인 ``train.flat_to_xy``와 같은 규약."""

    name = "cell_codec"
    info_class = "self"

    def n_actions(self, ctx: StepContext) -> int:
        return int(np.asarray(ctx.env_mask if ctx.env_mask is not None else ctx.mask).shape[1])

    def mask(self, ctx: StepContext) -> np.ndarray:
        source = ctx.env_mask if ctx.env_mask is not None else ctx.mask
        return np.array(source, dtype=bool, copy=True)

    def decode(self, actions: np.ndarray, ctx: StepContext) -> np.ndarray:
        return np.asarray(actions, dtype=np.int64).copy()

    def encode(self, cells: np.ndarray, ctx: StepContext) -> np.ndarray:
        return np.asarray(cells, dtype=np.int64).copy()

    def action_cells(self, ctx: StepContext) -> np.ndarray:
        """항등 사상: 행동 k = 칸 k(I1)."""
        n_robots = int(np.asarray(ctx.obs).shape[0])
        return np.tile(np.arange(self.n_actions(ctx), dtype=np.int64), (n_robots, 1))


__all__ = ["B0Policy", "SharedValueHead", "CellCodec"]
