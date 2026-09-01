"""isaac_marl — low-level continuous-control multi-robot active-SLAM Isaac Lab task.

Importing this package registers its Gym task(s). Registration uses string entry points, so it does
NOT import ``isaaclab`` — that only happens when the env is actually instantiated (e.g. by the skrl
trainer). ``shared_spec`` and ``world_sdf`` are importable on their own without Isaac.
"""
from . import tasks  # noqa: F401  (registers gym environments on import)

__all__ = ["tasks", "shared_spec", "world_sdf"]
