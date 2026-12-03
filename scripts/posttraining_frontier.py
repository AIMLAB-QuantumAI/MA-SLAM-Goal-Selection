"""Local-frontier heuristic for local component-map policy observations.

Only the policy's observation and unchanged action mask are consumed. The
kernel in sim2d/kernels.py:618-665 defines channels 0/1 as obstacle/free,
with unknown where both are zero, and out-of-map cells as obstacles. Candidate
indices are row-major crop coordinates (kernels.py:851-884). Component masks
force inactive robots to their centre (component_maps.py:573-581); in
particular, their potentially union-derived observations are not used to rank
alternatives. We use neither the auxiliary input nor the KNN channels: those
are available to the policy, but are not required by this heuristic.

Score = count of the four adjacent unknown cells inside the crop minus
``distance_weight`` times the four-connected shortest path through observed
free crop cells. Default weight 0.1 is a fixed, untuned proxy, not sensor
information gain. Ties use lowest row-major index. The crop edge is not
assumed unknown. If no offered candidate is reachable in the visible crop,
the lowest valid index is returned (normally a forced centre). Empty masks
raise ValueError. This is not a faithful Yamauchi reproduction, a full-map
frontier method, or evidence of comparative performance; policy masks may
already include belief-derived frontier information beyond the visible crop.
"""
from collections import deque

import numpy as np


def select_actions(obs, info, *, distance_weight=0.1):
    """Return deterministic masked crop actions as int64[N] without env access."""
    a = np.asarray(obs)
    if a.ndim != 4 or a.shape[1] != 5 or a.shape[2] != a.shape[3] or not a.shape[2] or a.shape[2] % 2 == 0:
        raise ValueError('obs must have shape [N, 5, odd W, W]')
    try:
        if not np.isfinite(a).all():
            raise ValueError('obs must be finite')
        weight = float(distance_weight)
        if not np.isfinite(weight) or weight < 0:
            raise ValueError('distance_weight must be finite and nonnegative')
        raw_mask = np.asarray(info['action_mask'])
        if raw_mask.shape != (a.shape[0], a.shape[2] ** 2) or not np.isfinite(raw_mask).all():
            raise ValueError('action_mask must be finite and have shape [N, W*W]')
    except (TypeError, OverflowError) as exc:
        raise ValueError('obs, mask and distance_weight must be numeric') from exc
    if not np.logical_or(raw_mask == 0, raw_mask == 1).all():
        raise ValueError('action_mask must contain only 0 or 1')
    mask = raw_mask.astype(bool, copy=False)
    if not mask.any(axis=1).all():
        raise ValueError('action_mask contains an empty row')
    n, _, w, _ = a.shape
    c = w // 2
    result = np.empty(n, dtype=np.int64)
    for i in range(n):
        valid = np.flatnonzero(mask[i])
        if valid.size == 1:
            result[i] = valid[0]
            continue
        free = a[i, 1] == 1
        unknown = (a[i, 0] == 0) & (a[i, 1] == 0)
        dist = np.full((w, w), -1, dtype=np.int32)
        if free[c, c]:
            dist[c, c] = 0
            queue = deque([(c, c)])
            while queue:
                y, x = queue.popleft()
                for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < w and 0 <= nx < w and free[ny, nx] and dist[ny, nx] < 0:
                        dist[ny, nx] = dist[y, x] + 1
                        queue.append((ny, nx))
        best, best_score = int(valid[0]), -np.inf
        for action in valid:
            y, x = divmod(int(action), w)
            if dist[y, x] < 0:
                continue
            gain = sum(int(unknown[ny, nx]) for ny, nx in ((y-1, x), (y, x-1), (y, x+1), (y+1, x)) if 0 <= ny < w and 0 <= nx < w)
            score = gain - weight * int(dist[y, x])
            if score > best_score:
                best, best_score = int(action), score
        result[i] = best
    return result
