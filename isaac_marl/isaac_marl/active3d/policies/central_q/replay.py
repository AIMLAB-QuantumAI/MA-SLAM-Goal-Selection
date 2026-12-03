"""OWNER: PILOT — memory-safe matching-column replay for the central joint-Q trainer (V-18).

Stores storage-isolated, detached transitions for the protected TASK-017/018 learner and assembles
sampled batches into a genuine ``FactorizedJointQTransitionBatch`` via the **reused**
``build_factorized_joint_q_transition_batch`` (learning tree unchanged).

Two design points the TASK-018 smoke did not need but real training does:

1. **Map codec (mandatory).** ``map_features (4,128,128) float32`` is 262,144 B; stored raw for both
   ``state`` and ``next_state`` that is ~520 KiB/transition, so a 50k replay is ~25 GiB (OOM). This
   module stores maps through a **config-selectable, round-trip-verified codec**:

   - ``float32`` — identity, lossless, 262,144 B/snapshot (smoke default).
   - ``uint8x4``  — 4 channels quantised to uint8; lossless **iff** values are exact multiples of
     1/255; 65,536 B/snapshot (4x).
   - ``belief2``  — 2ch uint8: channel-0 belief label {0=free,1=unknown,2=occupied} (requires the
     three belief channels to be one-hot binary), channel-1 robot occupancy quantised to uint8;
     32,768 B/snapshot (8x); the intended real-training codec.

   Every compressed codec exposes ``assert_lossless`` (``encode -> decode`` must equal the original
   **exactly**); the replay verifies each push (configurable). belief2/uint8 are lossless only for
   binary/one-hot maps — ``synthetic.py`` maps are continuous and ENVOY's real ``snapshot_builder``
   does not exist yet, so the smoke uses ``float32`` and the guard enforces validation against real
   3D belief maps before any real run (see the P2 log + BLOCKERS).

2. **Time-limit bootstrap bypass.** ``learning`` treats ``done = terminated | truncated`` and zeros
   the bootstrap on ``done``. To keep the value target correct across a time-limit truncation
   (D-P4, default on) **without editing ``learning``**, :meth:`assemble_training_batch` passes an
   all-False ``truncated`` to the reused builder when ``time_limit_bootstrap`` is True; the **true**
   ``truncated`` is always stored and surfaced for telemetry.
"""

from __future__ import annotations

from dataclasses import dataclass

import torch

from ....integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)
from ....learning.joint_q_learning import (
    FactorizedJointQTransitionBatch,
    build_factorized_joint_q_transition_batch,
)


class CentralReplayError(Exception):
    """Raised when a replay push/sample/codec operation violates its contract."""


# --------------------------------------------------------------------------- #
# Map codecs                                                                    #
# --------------------------------------------------------------------------- #
class MapCodec:
    """Base map codec: encode a float ``(*,C,H,W)`` map for storage, decode it back."""

    name: str = "base"

    def encode(self, maps: torch.Tensor) -> torch.Tensor:  # pragma: no cover - abstract
        raise NotImplementedError

    def decode(self, code: torch.Tensor, *, device, dtype) -> torch.Tensor:  # pragma: no cover
        raise NotImplementedError

    def bytes_per_snapshot(self, channels: int, height: int, width: int) -> int:  # pragma: no cover
        raise NotImplementedError

    def assert_lossless(self, maps: torch.Tensor) -> None:
        """Raise CentralReplayError unless ``decode(encode(maps)) == maps`` exactly."""

        restored = self.decode(
            self.encode(maps), device=maps.device, dtype=maps.dtype
        )
        if not torch.equal(restored, maps):
            max_err = float((restored - maps).abs().max())
            raise CentralReplayError(
                f"map codec {self.name!r} is lossy for this map (max abs error {max_err:.6g}); "
                "the map channels are not representable exactly (e.g. not one-hot binary / not "
                "multiples of 1/255). Validate against ENVOY's real snapshot before using it."
            )


class Float32MapCodec(MapCodec):
    name = "float32"

    def encode(self, maps: torch.Tensor) -> torch.Tensor:
        return maps.detach().to(dtype=torch.float32, device="cpu").clone()

    def decode(self, code: torch.Tensor, *, device, dtype) -> torch.Tensor:
        return code.to(device=device, dtype=dtype)

    def bytes_per_snapshot(self, channels: int, height: int, width: int) -> int:
        return channels * height * width * 4


class Uint8x4MapCodec(MapCodec):
    name = "uint8x4"

    def encode(self, maps: torch.Tensor) -> torch.Tensor:
        clamped = maps.detach().to(torch.float32).clamp_(0.0, 1.0)
        return (clamped * 255.0).round_().to(torch.uint8).to("cpu")

    def decode(self, code: torch.Tensor, *, device, dtype) -> torch.Tensor:
        return code.to(device=device, dtype=dtype) / 255.0

    def bytes_per_snapshot(self, channels: int, height: int, width: int) -> int:
        return channels * height * width * 1


class Belief2MapCodec(MapCodec):
    """2-channel uint8: [belief label {0,1,2}, robot occupancy uint8]. Requires 4 source channels."""

    name = "belief2"

    def encode(self, maps: torch.Tensor) -> torch.Tensor:
        if int(maps.shape[-3]) != 4:
            raise CentralReplayError(
                f"belief2 codec requires 4 map channels; got {int(maps.shape[-3])}"
            )
        m = maps.detach().to(torch.float32)
        belief = m[..., :3, :, :]
        label = belief.argmax(dim=-3).to(torch.uint8)  # {0,1,2}
        robots = (m[..., 3, :, :].clamp(0.0, 1.0) * 255.0).round().to(torch.uint8)
        return torch.stack((label, robots), dim=-3).to("cpu")

    def decode(self, code: torch.Tensor, *, device, dtype) -> torch.Tensor:
        code = code.to(device=device)
        label = code[..., 0, :, :].to(torch.long)
        robots = code[..., 1, :, :].to(dtype) / 255.0
        free = (label == 0).to(dtype)
        unknown = (label == 1).to(dtype)
        occupied = (label == 2).to(dtype)
        return torch.stack((free, unknown, occupied, robots), dim=-3)

    def bytes_per_snapshot(self, channels: int, height: int, width: int) -> int:
        return 2 * height * width


_CODECS = {
    Float32MapCodec.name: Float32MapCodec,
    Uint8x4MapCodec.name: Uint8x4MapCodec,
    Belief2MapCodec.name: Belief2MapCodec,
}


def get_map_codec(name: str) -> MapCodec:
    if name not in _CODECS:
        raise CentralReplayError(
            f"unknown map_codec {name!r}; choose one of {sorted(_CODECS)}"
        )
    return _CODECS[name]()


# --------------------------------------------------------------------------- #
# Stored transition                                                             #
# --------------------------------------------------------------------------- #
_NONMAP_FLOAT_FIELDS = ("pair_features", "candidate_features", "scalars", "robot_type", "scan")
_BOOL_FIELDS = ("candidate_slot_mask", "candidate_valid_mask")


@dataclass(frozen=True)
class _StoredSnapshot:
    """One B=1 vendor snapshot with the map held in codec-encoded form (all on storage_device)."""

    tensors: dict  # non-map fields, float32/bool, leading dim 1
    map_code: torch.Tensor  # codec output, leading dim 1


@dataclass(frozen=True)
class CentralReplayRecord:
    """One storage-isolated B=1 transition (true terminated/truncated stored separately)."""

    state: _StoredSnapshot
    next_state: _StoredSnapshot
    selected_matching_columns: torch.Tensor  # (1, R) int64
    reward_per_robot: torch.Tensor           # (1, R) float32
    terminated: torch.Tensor                 # (1,) bool
    truncated: torch.Tensor                  # (1,) bool
    scenario_id: str
    decision_index: int


@dataclass(frozen=True)
class AssembledBatch:
    """A reused transition batch plus the true truncation flags for telemetry."""

    batch: FactorizedJointQTransitionBatch
    true_terminated: torch.Tensor
    true_truncated: torch.Tensor
    time_limit_bootstrap: bool


# --------------------------------------------------------------------------- #
# Replay                                                                        #
# --------------------------------------------------------------------------- #
class CentralJointQReplay:
    """CPU FIFO ring buffer of matching-column transitions with a verified map codec."""

    def __init__(
        self,
        *,
        capacity: int,
        map_codec: str = "float32",
        storage_device: str = "cpu",
        sample_seed: int = 0,
        verify_lossless: bool = True,
    ) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise CentralReplayError(f"capacity must be an int >= 1; got {capacity!r}")
        self.capacity = capacity
        self.codec = get_map_codec(map_codec)
        self.storage_device = torch.device(storage_device)
        if self.storage_device.type != "cpu":
            # TASK-018 mandates CPU replay storage; keep that invariant.
            raise CentralReplayError("storage_device must be 'cpu' for the replay")
        self.verify_lossless = bool(verify_lossless)
        self._buffer: list[CentralReplayRecord | None] = [None] * capacity
        self._size = 0
        self._position = 0
        self._generator = torch.Generator(device="cpu").manual_seed(int(sample_seed))
        self._bytes_per_transition: int | None = None

    def __len__(self) -> int:
        return self._size

    # -- encoding ----------------------------------------------------------- #
    def _store_snapshot(self, snap: CandidateDecisionSnapshot) -> _StoredSnapshot:
        if snap.batch_size != 1:
            raise CentralReplayError(
                f"replay stores B=1 transitions; got batch size {snap.batch_size}"
            )
        maps = snap.map_features.detach().to(torch.float32)
        if self.verify_lossless and self.codec.name != "float32":
            self.codec.assert_lossless(maps.to("cpu"))
        tensors: dict = {}
        for field in _NONMAP_FLOAT_FIELDS:
            tensors[field] = (
                getattr(snap, field).detach().to(dtype=torch.float32, device="cpu").clone()
            )
        for field in _BOOL_FIELDS:
            tensors[field] = getattr(snap, field).detach().to(device="cpu").clone()
        return _StoredSnapshot(tensors=tensors, map_code=self.codec.encode(maps))

    def push(
        self,
        state: CandidateDecisionSnapshot,
        selected_matching_columns: torch.Tensor,
        reward_per_robot: torch.Tensor,
        next_state: CandidateDecisionSnapshot,
        terminated: torch.Tensor,
        truncated: torch.Tensor,
        *,
        scenario_id: str,
        decision_index: int,
    ) -> None:
        """Store one B=1 transition (cloned + detached, map encoded)."""

        record = CentralReplayRecord(
            state=self._store_snapshot(state),
            next_state=self._store_snapshot(next_state),
            selected_matching_columns=selected_matching_columns.detach()
            .to(dtype=torch.int64, device="cpu")
            .clone(),
            reward_per_robot=reward_per_robot.detach()
            .to(dtype=torch.float32, device="cpu")
            .clone(),
            terminated=terminated.detach().to(dtype=torch.bool, device="cpu").clone(),
            truncated=truncated.detach().to(dtype=torch.bool, device="cpu").clone(),
            scenario_id=str(scenario_id),
            decision_index=int(decision_index),
        )
        self._buffer[self._position] = record
        self._position = (self._position + 1) % self.capacity
        self._size = min(self._size + 1, self.capacity)
        if self._bytes_per_transition is None:
            self._bytes_per_transition = self._measure_bytes(record)

    # -- accounting --------------------------------------------------------- #
    @staticmethod
    def _snapshot_bytes(stored: _StoredSnapshot) -> int:
        total = int(stored.map_code.element_size() * stored.map_code.nelement())
        for tensor in stored.tensors.values():
            total += int(tensor.element_size() * tensor.nelement())
        return total

    def _measure_bytes(self, record: CentralReplayRecord) -> int:
        total = self._snapshot_bytes(record.state) + self._snapshot_bytes(record.next_state)
        for tensor in (
            record.selected_matching_columns,
            record.reward_per_robot,
            record.terminated,
            record.truncated,
        ):
            total += int(tensor.element_size() * tensor.nelement())
        return total

    @property
    def bytes_per_transition(self) -> int | None:
        return self._bytes_per_transition

    def expected_bytes(self) -> int | None:
        if self._bytes_per_transition is None:
            return None
        return self._bytes_per_transition * self.capacity

    # -- sampling ----------------------------------------------------------- #
    def sample(self, batch_size: int) -> list[CentralReplayRecord]:
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
            raise CentralReplayError(f"batch_size must be an int >= 1; got {batch_size!r}")
        if batch_size > self._size:
            raise CentralReplayError(
                f"cannot sample {batch_size} from {self._size} stored transitions"
            )
        order = torch.randperm(self._size, generator=self._generator)[:batch_size]
        return [self._buffer[int(i)] for i in order]  # type: ignore[misc]

    # -- batch assembly ----------------------------------------------------- #
    def assemble_training_batch(
        self,
        records: list[CentralReplayRecord],
        *,
        time_limit_bootstrap: bool,
        device: str | torch.device,
    ) -> AssembledBatch:
        """Concat B=1 records to B=k, decode maps to float32, build the reused transition batch.

        When ``time_limit_bootstrap`` is True the reused builder receives an all-False ``truncated``
        so the bootstrap survives a time-limit truncation; the true flags are returned for telemetry.
        """

        if not records:
            raise CentralReplayError("records must be a non-empty list")
        device = torch.device(device)

        def _restore(select) -> CandidateDecisionSnapshot:
            tensors = {}
            for field in _NONMAP_FLOAT_FIELDS + _BOOL_FIELDS:
                tensors[field] = torch.cat(
                    [getattr(r, select).tensors[field] for r in records], dim=0
                ).to(device)
            maps = torch.cat(
                [self.codec.decode(getattr(r, select).map_code, device=device, dtype=torch.float32)
                 for r in records],
                dim=0,
            )
            return CandidateDecisionSnapshot(
                pair_features=tensors["pair_features"],
                candidate_features=tensors["candidate_features"],
                candidate_slot_mask=tensors["candidate_slot_mask"],
                candidate_valid_mask=tensors["candidate_valid_mask"],
                map_features=maps,
                scalars=tensors["scalars"],
                robot_type=tensors["robot_type"],
                scan=tensors["scan"],
            )

        state = _restore("state")
        next_state = _restore("next_state")
        cols = torch.cat([r.selected_matching_columns for r in records], dim=0).to(device)
        reward = torch.cat([r.reward_per_robot for r in records], dim=0).to(device)
        true_terminated = torch.cat([r.terminated for r in records], dim=0).to(device)
        true_truncated = torch.cat([r.truncated for r in records], dim=0).to(device)

        if time_limit_bootstrap:
            truncated_arg = torch.zeros_like(true_truncated)
        else:
            truncated_arg = true_truncated

        batch = build_factorized_joint_q_transition_batch(
            state, cols, reward, next_state, true_terminated, truncated_arg
        )
        return AssembledBatch(
            batch=batch,
            true_terminated=true_terminated,
            true_truncated=true_truncated,
            time_limit_bootstrap=bool(time_limit_bootstrap),
        )


__all__ = [
    "AssembledBatch",
    "Belief2MapCodec",
    "CentralJointQReplay",
    "CentralReplayError",
    "CentralReplayRecord",
    "Float32MapCodec",
    "MapCodec",
    "Uint8x4MapCodec",
    "get_map_codec",
]
