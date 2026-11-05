"""Standalone decision-indexed spatial union endpoint; no environment integration."""
from __future__ import annotations

import numpy as np

from sim2d.faults import AgentStatus


class SpatialUnion95:
    """Measure one episode from reset (decision 0) through decision H, inclusive.

    Ground truth uses 0=free and -1=occupied; beliefs use 0=unknown,
    1=free, -1=occupied. Record each decision exactly once in order.
    """

    def __init__(self, ground_truth, horizon, *, evaluation_mask=None):
        if isinstance(horizon, (bool, np.bool_)) or not isinstance(horizon, (int, np.integer)) or horizon < 1:
            raise ValueError("horizon must be a positive integer")
        gt = np.asarray(ground_truth)
        if gt.ndim != 2 or not gt.size or not np.isin(gt, (0, -1)).all():
            raise ValueError("ground truth must be a nonempty 2D array containing 0 or -1")
        if evaluation_mask is None:
            mask = np.ones(gt.shape, dtype=bool)
        else:
            mask = np.asarray(evaluation_mask)
            if mask.shape != gt.shape or mask.dtype != np.bool_:
                raise ValueError("evaluation mask must be a boolean array matching ground truth")
        self._free = np.array(gt == 0, copy=True)
        self._eligible = self._free & mask
        self._denominator = int(np.count_nonzero(self._eligible))
        if self._denominator == 0:
            raise ValueError("evaluation region must contain ground-truth free cells")
        self.horizon = int(horizon)
        self._rows = []
        self._first_crossing = None

    def record(self, decision, beliefs, statuses):
        """Record the snapshot after the specified actual decision, or reset at 0."""
        if (isinstance(decision, (bool, np.bool_)) or not isinstance(decision, (int, np.integer))
                or decision != len(self._rows) or decision > self.horizon):
            raise ValueError("decisions must be consecutive integers from 0 through horizon")
        belief = np.asarray(beliefs)
        if (belief.ndim != 3 or belief.shape[0] == 0 or belief.shape[1:] != self._free.shape
                or not np.isin(belief, (-1, 0, 1)).all()):
            raise ValueError("beliefs must have shape (robots, height, width) and legal cell values")
        status = np.asarray(statuses)
        if (status.shape != (belief.shape[0],) or status.dtype.kind not in 'iu'
                or not np.isin(status, [int(s) for s in AgentStatus]).all()):
            raise ValueError("statuses must contain one legal integer status per robot")
        if np.any((belief == 1) & ~self._free) or np.any((belief == -1) & self._free):
            raise ValueError("known beliefs must agree with ground truth")
        live = status != int(AgentStatus.SHUTDOWN)
        union_free = np.any(belief[live] == 1, axis=0)
        count = int(np.count_nonzero(union_free & self._eligible))
        if not 0 <= count <= self._denominator:
            raise ValueError("illegal coverage count")
        if self._first_crossing is None and 20 * count >= 19 * self._denominator:
            self._first_crossing = int(decision)
        row = {'decision': int(decision), 'known_free_count': count,
               'free_count': self._denominator, 'coverage': count / self._denominator}
        self._rows.append(row)
        return row.copy()

    @property
    def rows(self):
        """Return detached JSON-compatible per-decision rows."""
        return [row.copy() for row in self._rows]

    def finish(self):
        """Return first crossing and final coverage; require the H snapshot."""
        if len(self._rows) != self.horizon + 1:
            raise ValueError("all snapshots from decision 0 through horizon are required")
        reached = self._first_crossing is not None
        return {'t_union95': self._first_crossing if reached else self.horizon,
                'reached': reached, 'first_crossing': self._first_crossing,
                'final_coverage': self._rows[-1]['coverage']}
