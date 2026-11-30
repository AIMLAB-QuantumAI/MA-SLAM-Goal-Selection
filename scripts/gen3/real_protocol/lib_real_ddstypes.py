"""DDS 시험용 IDL 타입. ``from __future__ import annotations``를 쓰면 cyclonedds가 형식을 해석하지 못하므로 따로 둔다."""
from dataclasses import dataclass

from cyclonedds.idl import IdlStruct
from cyclonedds.idl.types import sequence, uint8


@dataclass
class Msg(IdlStruct, typename="rp::Msg"):
    idx: int
    data: sequence[uint8]
