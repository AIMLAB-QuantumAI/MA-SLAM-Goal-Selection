"""OWNER: ENVOY — vectorized LiDAR ray casting for 3D active exploration (task E1, V-12).

Batched, device-agnostic ray marching in ``torch`` (runs on GPU when tensors are on CUDA). Per-type
beam counts / FOV / range are read from :mod:`isaac_marl.shared_spec` (the canonical Deploy spec) —
**never hardcoded**. The only per-loop iteration is over the (<=2) robot *types* present; casting is
fully vectorized over ``(B, robots, n_beams, n_steps)``.

Grid convention (from the Deploy ``config.py`` docstring): occupancy tensors are ``(B, L, H, W)`` with
``H = row = y`` (up) and ``W = col = x`` (right); ``world -> grid`` maps by ``floor``. ``origin`` is the
world ``(x, y)`` of the ``(row=0, col=0)`` cell's minimum corner.

Outputs feed :mod:`.belief`:

- ``free_obs`` / ``occ_obs`` ``(B, L, H, W)`` — per-scan **ray counts** (deduplicated so a single ray
  contributes at most 1 to any cell). ``free_obs`` is gated by ``floor_support`` so a ray that crosses
  an atrium hole never records FREE for an unsupported cell (V-12).
- ``sector_scan`` ``(B, R, 16)`` — per-robot min hit range / lidar range, binned into 16 body-frame
  sectors (empty sectors default to 1.0). This is the C1 ``scan`` field.

Algorithm idea (occlusion-correct first-hit ray march, sector scan) is standard and cross-checked
against the vendor reference ``environment/rrt_marl/marl_explore/sensing.py`` (read-only); this is an
independent torch reimplementation — no vendor code copied.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch

from ... import shared_spec

__all__ = [
    "WorldGeometry",
    "ScanResult",
    "SCAN_SECTORS",
    "beam_body_angles",
    "lidar_range",
    "sense",
]

# Number of body-frame sectors in the C1 ``scan`` feature (SCAN_SECTORS in the ENVOY spec).
SCAN_SECTORS: int = 16

_TWO_PI: float = 2.0 * 3.141592653589793


@dataclass(frozen=True)
class WorldGeometry:
    """Ground-truth 3D world for perception (ENVOY's perception input contract).

    TERRA's real layered grid (SYNC-1) is adapted to this small structure; until then a synthetic
    ``WorldGeometry`` is used (see tests). All tensors share device; ``solid``/``floor_support`` are
    bool ``(B, L, H, W)``.

    - ``solid`` — a cell is opaque/blocking (wall, furniture). Rays stop at the first solid cell.
    - ``floor_support`` — a cell has walkable floor beneath it. A cell with no floor support can never
      become FREE (an atrium hole must not read as traversable), regardless of rays crossing over it.
    - ``origin`` — world ``(x0, y0)`` of the ``(row=0, col=0)`` cell's min corner.
    - ``cell_size`` — metres per cell (``CELL3D`` = 0.20 for the 3D occupancy).
    """

    solid: torch.Tensor          # (B, L, H, W) bool
    floor_support: torch.Tensor  # (B, L, H, W) bool
    origin: tuple[float, float]  # world (x0, y0) of cell (row=0, col=0) min corner
    cell_size: float

    @property
    def batch_size(self) -> int:
        return int(self.solid.shape[0])

    @property
    def layers(self) -> int:
        return int(self.solid.shape[1])

    @property
    def height(self) -> int:
        return int(self.solid.shape[2])

    @property
    def width(self) -> int:
        return int(self.solid.shape[3])

    @property
    def device(self) -> torch.device:
        return self.solid.device


@dataclass(frozen=True)
class ScanResult:
    """One sensing round's observations (output of :func:`sense`)."""

    free_obs: torch.Tensor     # (B, L, H, W) float — per-scan deduped free ray counts (floor-gated)
    occ_obs: torch.Tensor      # (B, L, H, W) float — per-scan occ ray counts (hit cells)
    sector_scan: torch.Tensor  # (B, R, 16) float in [0,1] — min hit range / lidar range per sector


def beam_body_angles(robot_type: int, *, device=None, dtype=torch.float32) -> torch.Tensor:
    """Body-frame beam angles (radians) for a robot type, read from ``shared_spec.LIDAR``.

    ``angle = angle_min + k * (fov / n_beams)`` for ``k in [0, n_beams)`` — spans ``[angle_min,
    angle_max)`` without duplicating the wrap-around beam of a full-circle LiDAR.
    """

    spec = shared_spec.LIDAR[int(robot_type)]
    n_beams = int(spec["n_beams"])
    angle_min = float(spec["angle_min"])
    fov = float(spec["fov"])
    step = fov / n_beams
    k = torch.arange(n_beams, device=device, dtype=dtype)
    return angle_min + k * step


def lidar_range(robot_type: int) -> float:
    """Max LiDAR range (metres) for a robot type, from ``shared_spec.LIDAR``."""

    return float(shared_spec.LIDAR[int(robot_type)]["range"])


def _n_march_steps(max_range: float, step_size: float) -> int:
    # include d=0 (the robot's own cell) plus enough steps to reach max_range.
    return int(max_range / step_size) + 1


def sense(
    world: WorldGeometry,
    pos: torch.Tensor,
    yaw: torch.Tensor,
    robot_types,
    *,
    robot_layers: torch.Tensor | None = None,
    step_frac: float = 0.5,
) -> ScanResult:
    """Cast every robot's LiDAR against ``world`` and return per-scan observations.

    Args:
        world: ground-truth :class:`WorldGeometry` ``(B, L, H, W)``.
        pos: ``(B, R, 2)`` robot world positions ``(x, y)`` in metres.
        yaw: ``(B, R)`` robot headings in radians.
        robot_types: length-``R`` iterable of robot type ids (``shared_spec.ROBOT_TYPE`` order).
        robot_layers: ``(B, R)`` int layer index per robot, or ``None`` for all-zero (single layer).
        step_frac: ray march step as a fraction of ``cell_size`` (default 0.5 = half-cell).

    Returns:
        :class:`ScanResult` with ``free_obs``/``occ_obs`` ``(B, L, H, W)`` and ``sector_scan``
        ``(B, R, 16)``.
    """

    device = world.device
    solid = world.solid
    floor = world.floor_support
    batch, layers, height, width = solid.shape
    cell = float(world.cell_size)
    ox, oy = float(world.origin[0]), float(world.origin[1])

    pos = pos.to(device=device)
    yaw = yaw.to(device=device)
    robots = int(pos.shape[1])
    dtype = pos.dtype if pos.dtype.is_floating_point else torch.float32
    pos = pos.to(dtype)
    yaw = yaw.to(dtype)

    types = [int(t) for t in robot_types]
    if len(types) != robots:
        raise ValueError(f"robot_types length {len(types)} != R inferred from pos {robots}")

    if robot_layers is None:
        robot_layers = torch.zeros(batch, robots, dtype=torch.long, device=device)
    else:
        robot_layers = robot_layers.to(device=device, dtype=torch.long)

    free_obs = torch.zeros(batch * layers * height * width, device=device, dtype=dtype)
    occ_obs = torch.zeros(batch * layers * height * width, device=device, dtype=dtype)
    sector_scan = torch.ones(batch, robots, SCAN_SECTORS, device=device, dtype=dtype)

    step_size = cell * float(step_frac)

    # Flat (B, L, H, W) view helpers for gather/scatter.
    solid_flat = solid.reshape(-1)
    floor_flat = floor.reshape(-1)

    def _cell_gidx(b_idx, layer_idx, row, col):
        # global flat index into (B, L, H, W)
        return ((b_idx * layers + layer_idx) * height + row) * width + col

    unique_types = sorted(set(types))
    for rtype in unique_types:
        cols_of_type = [r for r in range(robots) if types[r] == rtype]
        m = len(cols_of_type)
        idx_t = torch.tensor(cols_of_type, device=device, dtype=torch.long)

        pos_t = pos[:, idx_t, :]              # (B, m, 2)
        yaw_t = yaw[:, idx_t]                 # (B, m)
        layer_t = robot_layers[:, idx_t]      # (B, m)

        angles = beam_body_angles(rtype, device=device, dtype=dtype)  # (n_beams,) body frame
        n_beams = int(angles.shape[0])
        rng = lidar_range(rtype)
        n_steps = _n_march_steps(rng, step_size)

        world_ang = yaw_t.unsqueeze(-1) + angles.view(1, 1, n_beams)   # (B, m, n_beams)
        dir_x = torch.cos(world_ang)
        dir_y = torch.sin(world_ang)

        d = torch.arange(n_steps, device=device, dtype=dtype) * step_size  # (n_steps,)
        # sample world coords: (B, m, n_beams, n_steps)
        sx = pos_t[..., 0].unsqueeze(-1).unsqueeze(-1) + d.view(1, 1, 1, n_steps) * dir_x.unsqueeze(-1)
        sy = pos_t[..., 1].unsqueeze(-1).unsqueeze(-1) + d.view(1, 1, 1, n_steps) * dir_y.unsqueeze(-1)

        col = torch.floor((sx - ox) / cell).to(torch.long)  # W index
        row = torch.floor((sy - oy) / cell).to(torch.long)  # H index
        in_bounds = (row >= 0) & (row < height) & (col >= 0) & (col < width)

        row_c = row.clamp(0, height - 1)
        col_c = col.clamp(0, width - 1)

        b_idx = torch.arange(batch, device=device).view(batch, 1, 1, 1)
        layer_bc = layer_t.view(batch, m, 1, 1).expand(batch, m, n_beams, n_steps)
        gidx = _cell_gidx(b_idx, layer_bc, row_c, col_c)  # (B, m, n_beams, n_steps)

        solid_sample = solid_flat[gidx.reshape(-1)].reshape(batch, m, n_beams, n_steps)
        # a sample blocks the ray if it is a solid cell (in bounds) or off the world edge.
        blocked = (in_bounds & solid_sample) | (~in_bounds)

        has_hit = blocked.any(dim=-1)                                   # (B, m, n_beams)
        first_blocked = blocked.to(torch.uint8).argmax(dim=-1)          # first True (0 if none)
        hit_step = torch.where(
            has_hit, first_blocked, torch.full_like(first_blocked, n_steps)
        )                                                               # (B, m, n_beams)

        step_ids = torch.arange(n_steps, device=device).view(1, 1, 1, n_steps)
        before_hit = step_ids < hit_step.unsqueeze(-1)

        # ---- free observations (deduped per ray, floor-gated) ----
        # dedup: keep a sample only when its cell differs from the previous sample on the same ray.
        lin_cell = row_c * width + col_c  # (B, m, n_beams, n_steps) cell id within a layer
        same_as_prev = torch.zeros_like(before_hit)
        same_as_prev[..., 1:] = lin_cell[..., 1:] == lin_cell[..., :-1]
        new_cell = ~same_as_prev
        floor_sample = floor_flat[gidx.reshape(-1)].reshape(batch, m, n_beams, n_steps)
        free_keep = before_hit & in_bounds & new_cell & floor_sample
        if bool(free_keep.any()):
            free_obs.index_add_(
                0, gidx[free_keep], torch.ones(int(free_keep.sum()), device=device, dtype=dtype)
            )

        # ---- occ observations (the hit cell of each ray that struck real geometry) ----
        hit_step_c = hit_step.clamp(max=n_steps - 1)                    # (B, m, n_beams)
        gather3 = hit_step_c.unsqueeze(-1)                             # (B, m, n_beams, 1)
        occ_gidx = torch.gather(gidx, 3, gather3).squeeze(-1)          # (B, m, n_beams)
        occ_solid = torch.gather(solid_sample, 3, gather3).squeeze(-1)
        occ_inb = torch.gather(in_bounds, 3, gather3).squeeze(-1)
        occ_valid = has_hit & occ_inb & occ_solid                      # real solid hit (not edge)
        if bool(occ_valid.any()):
            occ_obs.index_add_(
                0, occ_gidx[occ_valid], torch.ones(int(occ_valid.sum()), device=device, dtype=dtype)
            )

        # ---- sector scan (per robot, min hit distance per body-frame sector / range) ----
        beam_range = torch.where(
            has_hit, hit_step.to(dtype) * step_size, torch.full_like(hit_step, rng, dtype=dtype)
        ).clamp(0.0, rng)                                              # (B, m, n_beams)
        body_wrapped = torch.remainder(angles, _TWO_PI)               # (n_beams,) in [0, 2pi)
        sector_of_beam = torch.floor(body_wrapped / _TWO_PI * SCAN_SECTORS).to(torch.long)
        sector_of_beam = sector_of_beam.clamp(0, SCAN_SECTORS - 1).view(1, 1, n_beams).expand(batch, m, n_beams)
        sectors = torch.full((batch, m, SCAN_SECTORS), rng, device=device, dtype=dtype)
        sectors.scatter_reduce_(2, sector_of_beam, beam_range, reduce="amin", include_self=True)
        sector_scan[:, idx_t, :] = (sectors / rng).clamp(0.0, 1.0)

    return ScanResult(
        free_obs=free_obs.reshape(batch, layers, height, width),
        occ_obs=occ_obs.reshape(batch, layers, height, width),
        sector_scan=sector_scan,
    )
