"""Centralized exact-matching joint-Q policy and physical-training components.

This package is implemented: C1 observations are adapted to the protected factorized-Q contract,
joint actions are selected through exact matching, transitions are held in the CPU replay, and the
trainer owns the online/target networks plus optimizer. Simulator launch remains the explicit
responsibility of a project runner.
"""

from .adapter import CentralAdapterError, to_candidate_decision_snapshot
from .replay import CentralJointQReplay, CentralReplayError
from .trainer import CentralJointQTrainer, CentralTrainerConfig, CentralTrainerError

__all__ = [
    "CentralAdapterError",
    "CentralJointQReplay",
    "CentralJointQTrainer",
    "CentralReplayError",
    "CentralTrainerConfig",
    "CentralTrainerError",
    "to_candidate_decision_snapshot",
]
