"""K-nearest-neighbour encoding of the communicating fleet (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4).

``knn_neighbors`` picks, for every agent, the ``k`` nearest other agents that can communicate, share its communication
component and lie within ``radius`` (distance ``<= radius``), sorted by distance with ties broken by agent index.
``encode_knn`` turns that into per-neighbour features and ``build_aux`` appends the own-status one-hot and a frontier
hint to get the auxiliary policy input.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange

KNN_FEATURES = 5     # dx / R, dy / R, dist / R, is_relay, valid
AUX_EXTRA = 6        # one-hot status (3) + frontier hint (3)
NUM_STATUSES = 3


def aux_dim(k: int) -> int:
    """Width of the auxiliary vector for ``k`` neighbours."""
    return int(k) * KNN_FEATURES + AUX_EXTRA


@njit(cache=True, parallel=True)
def _knn_kernel(pos, can, comp, k, r2):
    n = pos.shape[0]
    idx = np.full((n, k), -1, dtype=np.int32)
    rel = np.zeros((n, k, 2), dtype=np.float32)
    dist = np.zeros((n, k), dtype=np.float32)
    for i in prange(n):
        if not can[i]:
            continue
        best = np.empty(k, dtype=np.float64)   # squared distances of the held neighbours, ascending
        count = 0
        for j in range(n):
            if j == i or not can[j] or comp[j] != comp[i]:
                continue
            dx = pos[j, 0] - pos[i, 0]
            dy = pos[j, 1] - pos[i, 1]
            d2 = dx * dx + dy * dy
            if not (d2 <= r2):                  # written so that NaN is rejected too
                continue
            # j ascends, so an equal distance never beats a held (lower-index) neighbour
            if count == k and d2 >= best[k - 1]:
                continue
            p = count if count < k else k - 1
            while p > 0 and best[p - 1] > d2:
                best[p] = best[p - 1]
                idx[i, p] = idx[i, p - 1]
                p -= 1
            best[p] = d2
            idx[i, p] = j
            if count < k:
                count += 1
        for s in range(count):
            j = idx[i, s]
            rel[i, s, 0] = pos[j, 0] - pos[i, 0]
            rel[i, s, 1] = pos[j, 1] - pos[i, 1]
            dist[i, s] = np.sqrt(best[s])
    return idx, rel, dist


def knn_neighbors(
    positions: np.ndarray,
    can_communicate: np.ndarray,
    component_id: np.ndarray,
    k: int,
    radius: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return ``(idx int32[N, k], rel float32[N, k, 2], dist float32[N, k])``.

    ``rel`` is ``pos[j] - pos[i]``. Missing neighbours are padded with ``idx = -1`` and zero ``rel`` / ``dist``. An agent
    that cannot communicate has no neighbours and is nobody's neighbour. ``k = 0`` gives empty arrays.
    """
    pos = np.require(np.asarray(positions), dtype=np.float64, requirements=["C", "W"])
    if pos.ndim != 2 or pos.shape[1] != 2:
        raise ValueError(f"positions must have shape [N, 2], got {pos.shape}")
    n = pos.shape[0]
    can = np.require(np.asarray(can_communicate), dtype=np.bool_, requirements=["C", "W"])
    comp = np.require(np.asarray(component_id), dtype=np.int32, requirements=["C", "W"])
    if can.shape != (n,) or comp.shape != (n,):
        raise ValueError(f"can_communicate and component_id must have shape [{n}], got {can.shape} and {comp.shape}")
    if not isinstance(k, (int, np.integer)) or isinstance(k, (bool, np.bool_)) or k < 0:
        raise ValueError(f"k must be a non-negative integer, got {k!r}")
    if not float(radius) > 0.0:
        raise ValueError(f"radius must be positive, got {radius!r}")
    k = int(k)
    if k == 0 or n == 0:
        return (
            np.full((n, k), -1, dtype=np.int32),
            np.zeros((n, k, 2), dtype=np.float32),
            np.zeros((n, k), dtype=np.float32),
        )
    return _knn_kernel(pos, can, comp, k, float(radius) ** 2)


def encode_knn(
    idx: np.ndarray, rel: np.ndarray, dist: np.ndarray, is_relay: np.ndarray, radius: float
) -> np.ndarray:
    """``float32[N, k, 5]`` with features ``[dx/R, dy/R, dist/R, is_relay, valid]``; padded slots are all zero."""
    idx = np.asarray(idx)
    if idx.ndim != 2:
        raise ValueError(f"idx must have shape [N, k], got {idx.shape}")
    n, k = idx.shape
    rel = np.asarray(rel)
    dist = np.asarray(dist)
    relay = np.asarray(is_relay, dtype=bool)
    if rel.shape != (n, k, 2) or dist.shape != (n, k) or relay.shape != (n,):
        raise ValueError(
            f"shape mismatch: idx {idx.shape}, rel {rel.shape}, dist {dist.shape}, is_relay {relay.shape}"
        )
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"radius must be positive and finite, got {radius!r}")
    valid = idx >= 0
    out = np.zeros((n, k, KNN_FEATURES), dtype=np.float32)
    out[..., 0:2] = np.where(valid[..., None], rel.astype(np.float64) / radius, 0.0)
    out[..., 2] = np.where(valid, dist.astype(np.float64) / radius, 0.0)
    out[..., 3] = valid & relay[np.where(valid, idx, 0)]
    out[..., 4] = valid
    return out


def build_aux(knn: np.ndarray, statuses: np.ndarray, frontier_hint: np.ndarray) -> np.ndarray:
    """``float32[N, k*5 + 6]``: flattened ``knn`` (neighbour-major), own-status one-hot (3), frontier hint (3)."""
    knn = np.asarray(knn, dtype=np.float32)
    if knn.ndim != 3 or knn.shape[2] != KNN_FEATURES:
        raise ValueError(f"knn must have shape [N, k, {KNN_FEATURES}], got {knn.shape}")
    n, k, _ = knn.shape
    status = np.asarray(statuses)
    hint = np.asarray(frontier_hint, dtype=np.float32)
    if status.shape != (n,) or hint.shape != (n, 3):
        raise ValueError(f"statuses must be [{n}] and frontier_hint [{n}, 3], got {status.shape} and {hint.shape}")
    if n and (status.min() < 0 or status.max() >= NUM_STATUSES):
        raise ValueError(f"statuses must lie in [0, {NUM_STATUSES - 1}]")
    aux = np.zeros((n, aux_dim(k)), dtype=np.float32)
    aux[:, : k * KNN_FEATURES] = knn.reshape(n, k * KNN_FEATURES)
    aux[np.arange(n), k * KNN_FEATURES + status.astype(np.intp)] = 1.0
    aux[:, k * KNN_FEATURES + NUM_STATUSES:] = hint
    return aux
