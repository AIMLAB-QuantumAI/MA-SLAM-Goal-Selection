"""occupancy.py — vectorized 2D belief occupancy grid for the active-SLAM env.

The active-SLAM signal: each step, integrate LiDAR returns into a per-env occupancy grid (free
along each beam, occupied at the hit), then reward newly-revealed free area. Pure torch (no Isaac),
so it is unit-testable on its own.

States follow the existing Isaac task convention: UNKNOWN=-1, FREE=0, OCC=1.

NOTE: ``integrate_scan`` carves free space by sampling points along each beam. This is the v1
approximation (no sub-cell occlusion handling); it is good enough for coverage reward and a clear
upgrade point. TODO: replace with a proper GPU ray-march / log-odds update for fidelity.
"""
from __future__ import annotations

import torch

UNKNOWN: int = -1
FREE: int = 0
OCC: int = 1


class OccupancyGrid:
    def __init__(self, num_envs: int, size: int, cell: float, origin_xy, device, free_samples: int = 24):
        self.E = num_envs
        self.size = size
        self.cell = float(cell)
        self.device = device
        self.free_samples = free_samples
        self.origin = torch.as_tensor(origin_xy, dtype=torch.float32, device=device)  # (2,) world min (x,y)
        self.belief = torch.full((num_envs, size, size), UNKNOWN, dtype=torch.int8, device=device)

    def reset(self, env_ids: torch.Tensor | None = None) -> None:
        if env_ids is None:
            self.belief.fill_(UNKNOWN)
        else:
            self.belief[env_ids] = UNKNOWN

    def world_to_cell(self, xy: torch.Tensor) -> torch.Tensor:
        """world (..., 2) -> integer (row=y, col=x) clamped to grid. Matches config.py convention."""
        rc = ((xy - self.origin) / self.cell).floor().long()
        col = rc[..., 0].clamp(0, self.size - 1)
        row = rc[..., 1].clamp(0, self.size - 1)
        return torch.stack([row, col], dim=-1)

    def _mark(self, env_idx: torch.Tensor, cells: torch.Tensor, value: int, only_unknown: bool = False) -> None:
        r, c = cells[..., 0], cells[..., 1]
        if only_unknown:
            cur = self.belief[env_idx, r, c]
            keep = cur == UNKNOWN
            self.belief[env_idx[keep], r[keep], c[keep]] = value
        else:
            self.belief[env_idx, r, c] = value

    def integrate_scan(self, robot_xy: torch.Tensor, hit_xy: torch.Tensor, hit_valid: torch.Tensor) -> None:
        """Integrate one robot's beams.

        robot_xy  (E, 2)         beam origin (world)
        hit_xy    (E, B, 2)      world hit point per beam
        hit_valid (E, B) bool    True where the beam actually struck geometry
        """
        E, B, _ = hit_xy.shape
        env_idx = torch.arange(E, device=self.device)[:, None].expand(E, B)
        # free space: sample points from robot -> hit (exclusive of the hit cell)
        t = torch.linspace(0.0, 1.0, self.free_samples, device=self.device)  # (S,)
        ro = robot_xy[:, None, None, :]                          # (E,1,1,2)
        seg = ro + (hit_xy[:, :, None, :] - ro) * t[None, None, :, None]  # (E,B,S,2)
        free_cells = self.world_to_cell(seg)                    # (E,B,S,2)
        env_free = torch.arange(E, device=self.device)[:, None, None].expand(E, B, self.free_samples)
        vmask = hit_valid[:, :, None].expand(E, B, self.free_samples)
        self._mark(env_free[vmask], free_cells[vmask], FREE, only_unknown=True)
        # occupied: the hit cell overrides free
        occ_cells = self.world_to_cell(hit_xy)                  # (E,B,2)
        self._mark(env_idx[hit_valid], occ_cells[hit_valid], OCC, only_unknown=False)

    def known_free(self) -> torch.Tensor:
        """(E,) count of known-free cells."""
        return (self.belief == FREE).flatten(1).sum(1).float()

    def coverage(self, reachable_free: torch.Tensor | None = None) -> torch.Tensor:
        """(E,) coverage fraction. If a per-env reachable-free count is given, normalize by it."""
        kf = self.known_free()
        if reachable_free is None:
            denom = torch.full_like(kf, float(self.size * self.size))
        else:
            denom = reachable_free.clamp(min=1.0)
        return (kf / denom).clamp(max=1.0)
