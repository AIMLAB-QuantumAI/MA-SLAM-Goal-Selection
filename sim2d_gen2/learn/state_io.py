"""체크포인트 직렬화. ``torch.load(weights_only=True)``로 읽을 수 있는 형태(텐서, 사전, 목록, 기본 자료형)로만 저장한다.

``numpy`` 배열은 ``{"__nd__": tensor}``, 튜플은 ``{"__tuple__": [...]}``, numpy 스칼라는 파이썬 값으로 바꾼다. 모듈
``state_dict()``도 이 규칙으로 저장되므로 모듈 상태에는 위 자료형만 넣는다(객체, 함수 금지).
"""
from __future__ import annotations

import dataclasses
import os
from pathlib import Path
from typing import Any

import numpy as np
import torch


def serialize(obj: Any) -> Any:
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu().clone()
    if isinstance(obj, np.ndarray):
        return {"__nd__": torch.from_numpy(np.ascontiguousarray(obj).copy()), "__dtype__": str(obj.dtype)}
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, dict):
        bad = [k for k in obj if not isinstance(k, str)]
        if bad:
            return {"__dict_items__": [[serialize(k), serialize(v)] for k, v in obj.items()]}
        return {k: serialize(v) for k, v in obj.items()}
    if isinstance(obj, tuple):
        return {"__tuple__": [serialize(v) for v in obj]}
    if isinstance(obj, list):
        return [serialize(v) for v in obj]
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        raise TypeError(f"serialize: dataclass {type(obj).__name__} must be converted first")
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    raise TypeError(f"serialize: unsupported type {type(obj).__name__}")


def deserialize(obj: Any) -> Any:
    if isinstance(obj, dict):
        if "__nd__" in obj:
            arr = obj["__nd__"].numpy()
            return arr.astype(obj.get("__dtype__", arr.dtype), copy=False)
        if "__tuple__" in obj:
            return tuple(deserialize(v) for v in obj["__tuple__"])
        if "__dict_items__" in obj:
            return {deserialize(k): deserialize(v) for k, v in obj["__dict_items__"]}
        return {k: deserialize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [deserialize(v) for v in obj]
    return obj


def atomic_save(payload: Any, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    torch.save(payload, tmp)
    os.replace(tmp, path)


def load(path: Path) -> Any:
    return torch.load(Path(path), map_location="cpu", weights_only=True)


__all__ = ["serialize", "deserialize", "atomic_save", "load"]
