"""Layer 3 interface: low-level twist controller."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Optional

import numpy as np

from planners.types import RobotLimits

from .plant import NOMINAL_PLANT, PlantParams, clip_control


class BaseController(ABC):
    """``step(target_twist, current_twist, dt) -> control_input``.

    ``target_twist`` and ``current_twist`` are world-frame twists ``(vx, vy, omega)``; the returned ``control_input`` is the
    commanded acceleration ``u = (ax, ay, alpha)`` clipped to ``limits`` (see :mod:`controllers.plant`). Arguments have
    shape ``(3,)`` or ``(B, 3)`` and the result has the same shape, so one controller instance serves a whole fleet:
    per-agent internal state (integrators, adaptive gains, observers, ...) is kept as ``[B, ...]`` arrays and is
    (re)allocated by :meth:`reset` or lazily on the first call: ``reset(batch_size=None)`` clears the state and lets the next
    call decide the batch size. A change of batch size between calls (without a reset) must raise ``ValueError``.

    ``plant`` is the *nominal* model a model-based controller may use (LQR, MPC, WBC, ...). It is not the true plant.
    """

    name: ClassVar[str] = "base"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, **_: object) -> None:
        self.limits = limits or RobotLimits()
        self.plant = plant

    @abstractmethod
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        """Control input for this step."""

    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear per-agent state; ``batch_size=None`` means unbatched (shape ``(3,)``)."""

    # -- helpers shared by implementations ---------------------------------------------------------------------
    @staticmethod
    def _as_batch(target_twist, current_twist) -> tuple[np.ndarray, np.ndarray, bool]:
        t = np.asarray(target_twist, dtype=np.float64)
        c = np.asarray(current_twist, dtype=np.float64)
        if t.shape != c.shape or t.shape[-1] != 3 or t.ndim not in (1, 2):
            raise ValueError(f"target_twist and current_twist must both be (3,) or (B, 3); got {t.shape} and {c.shape}")
        squeeze = t.ndim == 1
        return np.atleast_2d(t), np.atleast_2d(c), squeeze

    def _finish(self, u: np.ndarray, squeeze: bool) -> np.ndarray:
        u = clip_control(u, self.limits)
        return u[0] if squeeze else u
