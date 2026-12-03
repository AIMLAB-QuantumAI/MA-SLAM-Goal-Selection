"""OWNER: ENVOY — {UNK, FREE, OCC} occupancy belief with monotone first-reveal (task E1, V-12).

Consumes :class:`~.raymarch.ScanResult` ray counts and maintains a layered belief grid. Reveal rule
(idea from vendor ``MARL_DESIGN.md §5.1``, reimplemented independently): a cell becomes *known* only
after **>= HIT_THRESH (2)** corroborating ray observations, so a single noisy ray cannot reveal area
(and therefore cannot fraudulently earn area reward). The reveal is **monotone** — once known a cell
stays known — which makes the first-reveal event a one-time flip (the basis for the team area reward
in E5). ``free_obs`` from the ray caster is already gated by ``floor_support``, so a floor-unsupported
cell (an atrium hole) can never accumulate FREE observations and never reveals as FREE (V-12).

Belief priority: OCC dominates FREE (a confirmed obstacle wins over grazing free rays). Per-robot
attribution of a reveal (the vendor "count==1 exclusive" difference reward) is left to the caller
(E5), which senses per robot; this module tracks the *team* belief only.
"""

from __future__ import annotations

import torch

from .raymarch import ScanResult, WorldGeometry

__all__ = [
    "UNK",
    "FREE",
    "OCC",
    "HIT_THRESH",
    "BeliefState",
]

UNK: int = 0
FREE: int = 1
OCC: int = 2

# Corroboration threshold: a cell reveals only after this many ray observations (vendor §5.1).
HIT_THRESH: int = 2


class BeliefState:
    """Layered {UNK, FREE, OCC} belief with monotone first-reveal.

    Persistent counters ``free_hits``/``occ_hits`` ``(B, L, H, W)`` accumulate ray observations across
    scans; they only ever grow, so the derived ``known`` mask is monotone. A stored ``_known`` mask is
    OR-accumulated as a defensive guarantee of monotonicity.
    """

    def __init__(
        self,
        batch: int,
        layers: int,
        height: int,
        width: int,
        *,
        device=None,
        dtype: torch.dtype = torch.float32,
    ) -> None:
        shape = (batch, layers, height, width)
        self.batch = int(batch)
        self.layers = int(layers)
        self.height = int(height)
        self.width = int(width)
        self.dtype = dtype
        self.free_hits = torch.zeros(shape, device=device, dtype=dtype)
        self.occ_hits = torch.zeros(shape, device=device, dtype=dtype)
        self._known = torch.zeros(shape, device=device, dtype=torch.bool)

    @classmethod
    def for_world(cls, world: WorldGeometry, *, dtype: torch.dtype = torch.float32) -> "BeliefState":
        """Allocate a belief matching a :class:`~.raymarch.WorldGeometry`'s shape/device."""

        return cls(
            world.batch_size,
            world.layers,
            world.height,
            world.width,
            device=world.device,
            dtype=dtype,
        )

    # -- update ------------------------------------------------------------------------------------
    def update(self, scan: ScanResult) -> torch.Tensor:
        """Fold one scan's ray counts into the belief. Returns the newly-known mask ``(B,L,H,W)`` bool.

        ``free_obs`` is already floor-gated by the ray caster. Counters accumulate (monotone reveal).
        """

        if tuple(scan.free_obs.shape) != (self.batch, self.layers, self.height, self.width):
            raise ValueError(
                f"scan shape {tuple(scan.free_obs.shape)} != belief shape "
                f"{(self.batch, self.layers, self.height, self.width)}"
            )
        known_before = self._known.clone()
        self.free_hits = self.free_hits + scan.free_obs.to(self.free_hits.dtype)
        self.occ_hits = self.occ_hits + scan.occ_obs.to(self.occ_hits.dtype)
        self._known |= self.known_now()  # OR-accumulate -> monotone
        return self._known & ~known_before

    # -- derived masks -----------------------------------------------------------------------------
    def known_now(self) -> torch.Tensor:
        """Cells meeting the reveal threshold from the *current* counters (bool ``(B,L,H,W)``)."""

        return (self.occ_hits >= HIT_THRESH) | (self.free_hits >= HIT_THRESH)

    @property
    def known(self) -> torch.Tensor:
        """Monotone first-reveal mask (bool ``(B,L,H,W)``)."""

        return self._known

    @property
    def occ_mask(self) -> torch.Tensor:
        return self.occ_hits >= HIT_THRESH

    @property
    def free_mask(self) -> torch.Tensor:
        # FREE only where revealed-known, occ has not taken priority.
        return self._known & (self.occ_hits < HIT_THRESH)

    @property
    def unknown_mask(self) -> torch.Tensor:
        return ~self._known

    def belief(self) -> torch.Tensor:
        """Belief grid ``(B,L,H,W)`` int8 with values ``{UNK=0, FREE=1, OCC=2}``."""

        out = torch.full(
            (self.batch, self.layers, self.height, self.width),
            UNK,
            dtype=torch.int8,
            device=self.free_hits.device,
        )
        out[self.free_mask] = FREE
        out[self.occ_mask] = OCC
        return out

    # -- summaries ---------------------------------------------------------------------------------
    def known_count(self) -> torch.Tensor:
        """Number of known cells per env ``(B,)`` (int64)."""

        return self._known.reshape(self.batch, -1).sum(dim=1)

    def free_count(self) -> torch.Tensor:
        """Number of FREE cells per env ``(B,)`` (int64)."""

        return self.free_mask.reshape(self.batch, -1).sum(dim=1)

    def known_frac(self, total_cells: int | None = None) -> torch.Tensor:
        """Fraction of the grid that is known, per env ``(B,)``. For the C1 scalar ``known_frac``."""

        denom = float(total_cells if total_cells is not None else self.layers * self.height * self.width)
        return self.known_count().to(self.dtype) / max(denom, 1.0)
