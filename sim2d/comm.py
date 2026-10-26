"""Communication graph and relay metrics (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 7).

Nodes are the agents that are not SHUTDOWN. An edge joins two nodes at distance ``<= comm_range`` and, with
``require_los``, only if a Bresenham line over the ground-truth map crosses no OCCUPIED cell. ACTUATOR_FAILED agents stay
nodes, so they can keep two otherwise separated groups connected (relays). With ``enabled=False`` the graph is complete
among the non-SHUTDOWN agents.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from numba import njit

from .faults import AgentStatus

OCCUPIED = -1  # gt_map value of a wall cell (env convention)


@dataclass
class CommConfig:
    enabled: bool = False
    comm_range: float = 30.0      # cells
    require_los: bool = False

    def __post_init__(self) -> None:
        if not float(self.comm_range) > 0.0:  # also rejects NaN
            raise ValueError(f"comm_range must be positive, got {self.comm_range!r}")


@dataclass
class CommState:
    """Result of :func:`comm_graph`. ``isolated_ids`` and ``relay_ids`` hold 0-based agent indices (``int32``);
    :func:`metrics` turns them into agent id strings.

    ``component_id`` numbers components by their smallest member index (0, 1, ...) and is -1 for SHUTDOWN agents.
    ``largest_fraction`` is the size of the largest component over the number of nodes (non-SHUTDOWN agents), 0.0 when
    there are none. Isolated agents are nodes whose component has size 1; relays are the ACTUATOR_FAILED agents.
    """

    adjacency: np.ndarray        # bool[N, N], symmetric, False diagonal, False for SHUTDOWN rows/columns
    component_id: np.ndarray     # int32[N]
    num_components: int
    sizes: np.ndarray            # int32[num_components]
    largest_fraction: float
    isolated_ids: np.ndarray     # int32[M]
    relay_ids: np.ndarray        # int32[R]

    @property
    def num_nodes(self) -> int:
        return int(self.sizes.sum())


@njit(cache=True)
def _line_of_sight(gt_map, x0, y0, x1, y1):
    """True if the Bresenham line from ``(x0, y0)`` to ``(x1, y1)`` has no OCCUPIED or out-of-map cell strictly between
    its endpoints. Endpoints are agent cells; they are not tested, only required to lie inside the map."""
    h, w = gt_map.shape
    if x0 < 0 or x0 >= w or y0 < 0 or y0 >= h or x1 < 0 or x1 >= w or y1 < 0 or y1 >= h:
        return False
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x = x0
    y = y0
    while True:
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
        if x == x1 and y == y1:
            return True
        if gt_map[y, x] == -1:
            return False


@njit(cache=True)
def _graph_kernel(pos, alive, range2, use_los, gt_map):
    """Adjacency and connected components. Pair ``(i, j)`` with ``i < j`` is tested once, so the line of sight is
    symmetric by construction; components are numbered by smallest member index."""
    n = pos.shape[0]
    adj = np.zeros((n, n), dtype=np.bool_)
    for i in range(n):
        if not alive[i]:
            continue
        for j in range(i + 1, n):
            if not alive[j]:
                continue
            dx = pos[j, 0] - pos[i, 0]
            dy = pos[j, 1] - pos[i, 1]
            if not (dx * dx + dy * dy <= range2):
                continue
            if use_los:
                if not _line_of_sight(
                    gt_map,
                    int(np.floor(pos[i, 0] + 0.5)), int(np.floor(pos[i, 1] + 0.5)),
                    int(np.floor(pos[j, 0] + 0.5)), int(np.floor(pos[j, 1] + 0.5)),
                ):
                    continue
            adj[i, j] = True
            adj[j, i] = True

    comp = np.full(n, -1, dtype=np.int32)
    queue = np.empty(n, dtype=np.int32)
    count = 0
    for s in range(n):
        if not alive[s] or comp[s] >= 0:
            continue
        head = 0
        tail = 1
        queue[0] = s
        comp[s] = count
        while head < tail:
            u = queue[head]
            head += 1
            for v in range(n):
                if adj[u, v] and comp[v] < 0:
                    comp[v] = count
                    queue[tail] = v
                    tail += 1
        count += 1
    return adj, comp, count


def _writable(a: np.ndarray, dtype) -> np.ndarray:
    """C-contiguous, writable array of ``dtype`` (avoids a second Numba specialisation for read-only views)."""
    return np.require(a, dtype=dtype, requirements=["C", "W"])


def comm_graph(
    positions: np.ndarray,
    statuses: np.ndarray,
    config: CommConfig,
    gt_map: Optional[np.ndarray] = None,
) -> CommState:
    """Build the communication graph. ``positions`` is ``[N, 2]`` ``(x, y)`` in cells (cells are ``round``-ed for the
    line of sight), ``statuses`` the ``int8[N]`` of :class:`AgentStatus`, ``gt_map`` the ``[H, W]`` ground truth
    (``OCCUPIED == -1``), required only when ``config.enabled`` and ``config.require_los``."""
    pos = _writable(np.asarray(positions), np.float64)
    if pos.ndim != 2 or pos.shape[1] != 2:
        raise ValueError(f"positions must have shape [N, 2], got {pos.shape}")
    n = pos.shape[0]
    status = np.asarray(statuses)
    if status.shape != (n,):
        raise ValueError(f"statuses must have shape [{n}], got {status.shape}")
    alive = status != AgentStatus.SHUTDOWN

    if not config.enabled:
        adj = alive[:, None] & alive[None, :]
        np.fill_diagonal(adj, False)
        comp = np.where(alive, 0, -1).astype(np.int32)
        count = 1 if alive.any() else 0
    else:
        use_los = bool(config.require_los)
        if use_los:
            if gt_map is None:
                raise ValueError("require_los needs the ground-truth map (gt_map)")
            gt = np.asarray(gt_map)
            if gt.ndim != 2:
                raise ValueError(f"gt_map must be 2-D [H, W], got shape {gt.shape}")
            gt = _writable(gt, np.int8)
        else:
            gt = np.zeros((1, 1), dtype=np.int8)
        adj, comp, count = _graph_kernel(pos, _writable(alive, np.bool_), float(config.comm_range) ** 2, use_los, gt)

    sizes = np.bincount(comp[comp >= 0], minlength=count).astype(np.int32)
    node_size = np.where(alive, sizes[np.maximum(comp, 0)] if count else 0, 0)
    num_nodes = int(alive.sum())
    return CommState(
        adjacency=adj,
        component_id=comp,
        num_components=int(count),
        sizes=sizes,
        largest_fraction=float(sizes.max()) / num_nodes if num_nodes else 0.0,
        isolated_ids=np.flatnonzero(alive & (node_size == 1)).astype(np.int32),
        relay_ids=np.flatnonzero(status == AgentStatus.ACTUATOR_FAILED).astype(np.int32),
    )


def metrics(state: CommState, agent_ids: Sequence[str]) -> dict:
    """``info["comm"]``: ``num_components``, ``largest_fraction``, ``isolated_ids``, ``relay_ids`` (id strings)."""
    return {
        "num_components": int(state.num_components),
        "largest_fraction": float(state.largest_fraction),
        "isolated_ids": [agent_ids[i] for i in state.isolated_ids],
        "relay_ids": [agent_ids[i] for i in state.relay_ids],
    }
