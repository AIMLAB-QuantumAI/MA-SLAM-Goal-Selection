"""OWNER: ENVOY — active3d perception: sensing, belief, frontier, planning, snapshot assembly.

Isaac-free (contract C7): this subpackage never imports ``isaaclab`` / ``isaacsim`` / ``omni`` /
``pxr``. It reads canonical physical constants from :mod:`isaac_marl.shared_spec` and produces the
C1 ``Decision3DSnapshot`` inputs. Public API grows per ENVOY task (E1..E4).

- E1: :mod:`.raymarch` (``sense``, ``WorldGeometry``, ``ScanResult``), :mod:`.belief`
  (``BeliefState``, ``UNK``/``FREE``/``OCC``).
"""

from __future__ import annotations

from .belief import FREE, HIT_THRESH, OCC, UNK, BeliefState
from .raymarch import (
    SCAN_SECTORS,
    ScanResult,
    WorldGeometry,
    beam_body_angles,
    lidar_range,
    sense,
)

__all__ = [
    # raymarch
    "WorldGeometry",
    "ScanResult",
    "SCAN_SECTORS",
    "beam_body_angles",
    "lidar_range",
    "sense",
    # belief
    "BeliefState",
    "UNK",
    "FREE",
    "OCC",
    "HIT_THRESH",
]
