"""Low-level controllers (ten interchangeable ``BaseController`` implementations) and the plant they are tested on."""
from __future__ import annotations

import importlib
from typing import Any

from .base import BaseController
from .plant import NOMINAL_PLANT, PlanarBody, PlantParams, clip_control, clip_twist

# name -> (module, class)
_CONTROLLERS = {
    "pid": ("pid", "PIDController"),
    "lqr": ("lqr", "LQRController"),
    "smc": ("smc", "SMCController"),
    "mrac": ("mrac", "MRACController"),
    "mpc": ("mpc", "MPCController"),
    "wbc": ("wbc", "WBCController"),
    "dob": ("dob", "DOBController"),
    "drl": ("drl", "DRLController"),
    "gp": ("gp", "GPController"),
    "diffusion": ("diffusion", "DiffusionPolicyController"),
}


def available_controllers() -> list[str]:
    return sorted(_CONTROLLERS)


def get_controller(name: str, **kwargs: Any) -> BaseController:
    """Instantiate a controller by registry name (see :func:`available_controllers`)."""
    try:
        module_name, class_name = _CONTROLLERS[name]
    except KeyError:
        raise KeyError(f"unknown controller {name!r}; available: {sorted(_CONTROLLERS)}") from None
    module = importlib.import_module(f"{__name__}.{module_name}")
    return getattr(module, class_name)(**kwargs)
