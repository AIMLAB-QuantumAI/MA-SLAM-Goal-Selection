"""Permutation-equivariant unary Q utilities for exact joint assignment."""

from __future__ import annotations

from dataclasses import dataclass
import math

import torch
from torch import nn

from ..integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)


class FactorizedJointQError(Exception):
    """Base class for public factorized joint-Q failures."""


class FactorizedJointQConfigError(FactorizedJointQError):
    """Raised when the network configuration is invalid."""


class FactorizedJointQInputError(FactorizedJointQError):
    """Raised when a forward argument has the wrong public type."""


class FactorizedJointQContractError(FactorizedJointQError):
    """Raised when a decision snapshot violates the network contract."""


@dataclass(frozen=True)
class FactorizedJointQNetworkConfig:
    """Frozen architecture dimensions for the TASK-017 network."""

    embedding_dim: int = 64
    fusion_dim: int = 128
    head_hidden_dim: int = 128
    head_init_scale: float = 1e-3

    def __post_init__(self) -> None:
        for name in ("embedding_dim", "fusion_dim", "head_hidden_dim"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FactorizedJointQConfigError(
                    f"{name} must be an integer greater than or equal to 1; got {value!r}"
                )
        scale = self.head_init_scale
        if isinstance(scale, bool) or not isinstance(scale, (int, float)):
            raise FactorizedJointQConfigError(
                f"head_init_scale must be a finite positive number; got {scale!r}"
            )
        if not math.isfinite(float(scale)) or float(scale) <= 0:
            raise FactorizedJointQConfigError(
                f"head_init_scale must be a finite positive number; got {scale!r}"
            )


@dataclass(frozen=True)
class FactorizedJointQOutput:
    """Unmasked real-candidate and private-IDLE unary Q utilities."""

    candidate_q: torch.Tensor
    idle_q: torch.Tensor


def _embedding_mlp(input_dim: int, hidden_dim: int, output_dim: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Linear(input_dim, hidden_dim),
        nn.LayerNorm(hidden_dim),
        nn.SiLU(),
        nn.Linear(hidden_dim, output_dim),
        nn.LayerNorm(output_dim),
        nn.SiLU(),
    )


def _head(input_dim: int, hidden_dim: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Linear(input_dim, hidden_dim),
        nn.LayerNorm(hidden_dim),
        nn.SiLU(),
        nn.Linear(hidden_dim, 1),
    )


def _require_shape(field: str, tensor: torch.Tensor, shape: tuple[int, ...]) -> None:
    if tuple(tensor.shape) != shape:
        raise FactorizedJointQContractError(
            f"{field} shape must be {shape}; got {tuple(tensor.shape)}"
        )


def _validate_snapshot_contract(
    snapshot: CandidateDecisionSnapshot,
) -> tuple[int, int, int, torch.dtype, torch.device]:
    if not isinstance(snapshot, CandidateDecisionSnapshot):
        raise FactorizedJointQInputError(
            "snapshot must be a CandidateDecisionSnapshot; "
            f"got {type(snapshot).__name__}"
        )
    fields = {
        "pair_features": snapshot.pair_features,
        "candidate_features": snapshot.candidate_features,
        "candidate_slot_mask": snapshot.candidate_slot_mask,
        "candidate_valid_mask": snapshot.candidate_valid_mask,
        "map_features": snapshot.map_features,
        "scalars": snapshot.scalars,
        "robot_type": snapshot.robot_type,
        "scan": snapshot.scan,
    }
    for name, tensor in fields.items():
        if not isinstance(tensor, torch.Tensor):
            raise FactorizedJointQContractError(
                f"{name} must be a torch.Tensor; got {type(tensor).__name__}"
            )
    pair = snapshot.pair_features
    if pair.ndim != 4:
        raise FactorizedJointQContractError(
            f"pair_features rank must be 4; got rank {pair.ndim}"
        )
    batch_size, robot_count, candidate_count = map(int, pair.shape[:3])
    if min(batch_size, robot_count, candidate_count) < 1:
        raise FactorizedJointQContractError(
            "batch, robot, and candidate dimensions must each be at least 1"
        )
    _require_shape("pair_features", pair, (batch_size, robot_count, candidate_count, 6))
    _require_shape(
        "candidate_features",
        snapshot.candidate_features,
        (batch_size, candidate_count, 4),
    )
    _require_shape(
        "candidate_slot_mask",
        snapshot.candidate_slot_mask,
        (batch_size, candidate_count),
    )
    _require_shape(
        "candidate_valid_mask",
        snapshot.candidate_valid_mask,
        (batch_size, robot_count, candidate_count),
    )
    _require_shape("map_features", snapshot.map_features, (batch_size, 4, 128, 128))
    _require_shape("scalars", snapshot.scalars, (batch_size, robot_count, 3))
    _require_shape("robot_type", snapshot.robot_type, (batch_size, robot_count, 2))
    _require_shape("scan", snapshot.scan, (batch_size, robot_count, 16))
    if snapshot.candidate_slot_mask.dtype != torch.bool:
        raise FactorizedJointQContractError(
            "candidate_slot_mask dtype must be torch.bool; "
            f"got {snapshot.candidate_slot_mask.dtype}"
        )
    if snapshot.candidate_valid_mask.dtype != torch.bool:
        raise FactorizedJointQContractError(
            "candidate_valid_mask dtype must be torch.bool; "
            f"got {snapshot.candidate_valid_mask.dtype}"
        )
    floating = {
        name: fields[name]
        for name in (
            "pair_features",
            "candidate_features",
            "map_features",
            "scalars",
            "robot_type",
            "scan",
        )
    }
    dtype = pair.dtype
    if dtype not in (torch.float32, torch.float64):
        raise FactorizedJointQContractError(
            f"floating dtype must be torch.float32 or torch.float64; got {dtype}"
        )
    mismatched_dtypes = {
        name: str(tensor.dtype)
        for name, tensor in floating.items()
        if tensor.dtype != dtype
    }
    if mismatched_dtypes:
        raise FactorizedJointQContractError(
            f"all floating tensors must use dtype {dtype}; mismatches={mismatched_dtypes}"
        )
    device = pair.device
    mismatched_devices = {
        name: str(tensor.device)
        for name, tensor in fields.items()
        if tensor.device != device
    }
    if mismatched_devices:
        raise FactorizedJointQContractError(
            f"all snapshot tensors must be on device {device}; "
            f"mismatches={mismatched_devices}"
        )
    for name, tensor in floating.items():
        invalid = ~torch.isfinite(tensor)
        if bool(invalid.any()):
            indices = torch.nonzero(invalid, as_tuple=False)[:8].cpu().tolist()
            raise FactorizedJointQContractError(
                f"{name} contains non-finite values at indices {indices}"
            )
    subset_violation = snapshot.candidate_valid_mask & ~snapshot.candidate_slot_mask[:, None, :]
    if bool(subset_violation.any()):
        indices = torch.nonzero(subset_violation, as_tuple=False)[:8].cpu().tolist()
        raise FactorizedJointQContractError(
            "candidate_valid_mask must be a subset of candidate_slot_mask; "
            f"offending indices {indices}"
        )
    return batch_size, robot_count, candidate_count, dtype, device


class FactorizedJointQNetwork(nn.Module):
    """Shared unary utility network with robot/candidate equivariance."""

    def __init__(
        self,
        config: FactorizedJointQNetworkConfig = FactorizedJointQNetworkConfig(),
    ) -> None:
        super().__init__()
        if not isinstance(config, FactorizedJointQNetworkConfig):
            raise FactorizedJointQConfigError(
                "config must be a FactorizedJointQNetworkConfig; "
                f"got {type(config).__name__}"
            )
        self.config = config
        embedding = config.embedding_dim
        fusion = config.fusion_dim
        hidden = config.head_hidden_dim
        self.robot_encoder = _embedding_mlp(21, 128, embedding)
        self.candidate_encoder = _embedding_mlp(4, 128, embedding)
        self.pair_encoder = _embedding_mlp(6, 128, embedding)
        self.map_encoder = nn.Sequential(
            nn.Conv2d(4, 16, kernel_size=5, stride=2, padding=2),
            nn.GroupNorm(4, 16),
            nn.SiLU(),
            nn.Conv2d(16, 32, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 32),
            nn.SiLU(),
            nn.Conv2d(32, 64, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 64),
            nn.SiLU(),
            nn.Conv2d(64, 64, kernel_size=3, stride=2, padding=1),
            nn.GroupNorm(8, 64),
            nn.SiLU(),
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(1),
            nn.Linear(64, embedding),
            nn.LayerNorm(embedding),
            nn.SiLU(),
        )
        self.global_context_encoder = _embedding_mlp(3 * embedding, 128, embedding)
        self.pair_fusion = _embedding_mlp(4 * embedding, fusion, fusion)
        self.candidate_head = _head(2 * fusion + embedding, hidden)
        self.idle_head = _head(embedding + fusion + embedding + 1, hidden)
        self._initialize_scalar_heads()

    def _initialize_scalar_heads(self) -> None:
        scale = float(self.config.head_init_scale)
        for head in (self.candidate_head, self.idle_head):
            final = head[-1]
            if not isinstance(final, nn.Linear):
                raise FactorizedJointQContractError("scalar head must end in nn.Linear")
            nn.init.uniform_(final.weight, -scale, scale)
            nn.init.zeros_(final.bias)

    def _validate_parameter_contract(
        self, dtype: torch.dtype, device: torch.device
    ) -> None:
        for name, parameter in self.named_parameters():
            if parameter.dtype != dtype:
                raise FactorizedJointQContractError(
                    f"network parameter {name} dtype is {parameter.dtype}, "
                    f"but snapshot dtype is {dtype}"
                )
            if parameter.device != device:
                raise FactorizedJointQContractError(
                    f"network parameter {name} device is {parameter.device}, "
                    f"but snapshot device is {device}"
                )

    def forward(
        self,
        snapshot: CandidateDecisionSnapshot,
    ) -> FactorizedJointQOutput:
        batch_size, robot_count, candidate_count, dtype, device = (
            _validate_snapshot_contract(snapshot)
        )
        self._validate_parameter_contract(dtype, device)
        robot_input = torch.cat(
            (snapshot.scalars, snapshot.robot_type, snapshot.scan), dim=-1
        )
        robot_embedding = self.robot_encoder(robot_input)
        candidate_embedding = self.candidate_encoder(snapshot.candidate_features)
        pair_embedding = self.pair_encoder(snapshot.pair_features)
        map_embedding = self.map_encoder(snapshot.map_features)

        robot_pool = robot_embedding.mean(dim=1)
        slot_weights = snapshot.candidate_slot_mask.to(dtype=dtype).unsqueeze(-1)
        slot_count = slot_weights.sum(dim=1).clamp_min(1)
        candidate_pool = (candidate_embedding * slot_weights).sum(dim=1) / slot_count
        global_context = self.global_context_encoder(
            torch.cat((map_embedding, robot_pool, candidate_pool), dim=-1)
        )

        robot_broadcast = robot_embedding.unsqueeze(2).expand(
            batch_size, robot_count, candidate_count, -1
        )
        candidate_broadcast = candidate_embedding.unsqueeze(1).expand(
            batch_size, robot_count, candidate_count, -1
        )
        global_pair = global_context[:, None, None, :].expand(
            batch_size, robot_count, candidate_count, -1
        )
        pair_fusion = self.pair_fusion(
            torch.cat(
                (pair_embedding, robot_broadcast, candidate_broadcast, global_pair),
                dim=-1,
            )
        )
        valid_weights = snapshot.candidate_valid_mask.to(dtype=dtype).unsqueeze(-1)
        valid_count = valid_weights.sum(dim=2)
        valid_pair_context = (
            pair_fusion * valid_weights
        ).sum(dim=2) / valid_count.clamp_min(1)
        candidate_context = valid_pair_context.unsqueeze(2).expand(
            batch_size, robot_count, candidate_count, -1
        )
        global_candidate = global_context[:, None, None, :].expand(
            batch_size, robot_count, candidate_count, -1
        )
        candidate_q = self.candidate_head(
            torch.cat((pair_fusion, candidate_context, global_candidate), dim=-1)
        ).squeeze(-1)

        valid_fraction = valid_count / float(candidate_count)
        global_robot = global_context[:, None, :].expand(
            batch_size, robot_count, -1
        )
        idle_q = self.idle_head(
            torch.cat(
                (robot_embedding, valid_pair_context, global_robot, valid_fraction),
                dim=-1,
            )
        ).squeeze(-1)
        if tuple(candidate_q.shape) != (batch_size, robot_count, candidate_count):
            raise FactorizedJointQContractError("candidate head returned an invalid shape")
        if tuple(idle_q.shape) != (batch_size, robot_count):
            raise FactorizedJointQContractError("IDLE head returned an invalid shape")
        if not bool(torch.isfinite(candidate_q).all()):
            raise FactorizedJointQContractError("candidate_q contains non-finite values")
        if not bool(torch.isfinite(idle_q).all()):
            raise FactorizedJointQContractError("idle_q contains non-finite values")
        return FactorizedJointQOutput(candidate_q=candidate_q, idle_q=idle_q)


__all__ = [
    "FactorizedJointQConfigError",
    "FactorizedJointQContractError",
    "FactorizedJointQError",
    "FactorizedJointQInputError",
    "FactorizedJointQNetwork",
    "FactorizedJointQNetworkConfig",
    "FactorizedJointQOutput",
]
