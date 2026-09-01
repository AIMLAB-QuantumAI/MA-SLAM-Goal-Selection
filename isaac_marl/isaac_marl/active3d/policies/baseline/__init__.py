"""OWNER: PILOT — frontier/greedy revenue-heuristic baseline over ``Decision3DSnapshot`` (C1).

The RRT-band reference floor. It reuses the audited project-owned ``goal_assignment`` algorithms
(``compute_revenue_heuristic_utilities`` + ``assemble_matching_problem`` +
``solve_greedy_sequential_matching`` / ``solve_exact_max_weight_matching`` + ``decode_matching_columns``)
without reimplementing them. No learning, no state, no RNG.

Public API (see :mod:`.policy`):

- :class:`~.policy.HeuristicBaselineConfig`  — strategy + revenue weights + robot order.
- :class:`~.policy.HeuristicBaselinePolicy`   — callable ``snapshot -> (B,R) int64`` actions in ``[0,K]``.
- :class:`~.policy.BaselineDecision`          — telemetry-rich per-decision result (``.decide``).
"""

from .policy import (
    BaselineDecision,
    HeuristicBaselineConfig,
    HeuristicBaselinePolicy,
    HeuristicBaselineError,
)

__all__ = [
    "BaselineDecision",
    "HeuristicBaselineConfig",
    "HeuristicBaselineError",
    "HeuristicBaselinePolicy",
]
