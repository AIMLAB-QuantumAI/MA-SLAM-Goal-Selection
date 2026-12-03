"""Safety filters (control barrier function QP)."""
from __future__ import annotations

import importlib
from typing import Any

from .base import BaseSafetyFilter

_FILTERS = {"cbf": ("cbf", "CBFSafetyFilter")}


def available_safety_filters() -> list[str]:
    return sorted(_FILTERS)


def get_safety_filter(name: str, **kwargs: Any) -> BaseSafetyFilter:
    try:
        module_name, class_name = _FILTERS[name]
    except KeyError:
        raise KeyError(f"unknown safety filter {name!r}; available: {sorted(_FILTERS)}") from None
    module = importlib.import_module(f"{__name__}.{module_name}")
    return getattr(module, class_name)(**kwargs)
