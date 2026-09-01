"""Assemble and decode the frozen shared-candidate matching contract."""

from __future__ import annotations

from dataclasses import dataclass

import torch


class MatchingProblemError(Exception):
    """Base error for matching-problem assembly and decoding failures."""


class MatchingProblemInputError(MatchingProblemError):
    """Raised when assembly inputs violate the project tensor contract."""


class MatchingDecodeError(MatchingProblemError):
    """Raised when selected matching columns cannot be decoded safely."""


@dataclass(frozen=True)
class MatchingProblem:
    """Stable matching tensors with shared real and robot-private IDLE columns."""

    utilities: torch.Tensor
    valid_mask: torch.Tensor
    candidate_count: int

    @property
    def batch_size(self) -> int:
        """Return the environment batch size ``E``."""

        return self.utilities.shape[0]

    @property
    def robot_count(self) -> int:
        """Return the robot count ``R``."""

        return self.utilities.shape[1]

    @property
    def column_count(self) -> int:
        """Return the matching column count ``K + R``."""

        return self.utilities.shape[2]

    @property
    def external_idle_action(self) -> int:
        """Return the external environment's IDLE action index ``K``."""

        return self.candidate_count


@dataclass(frozen=True)
class DecodedExternalActions:
    """Validated external actions and the robots that selected private IDLE."""

    actions: torch.Tensor
    idle_mask: torch.Tensor


def _format_indices(indices: torch.Tensor) -> list[object]:
    """Move one bounded index tensor to the host for an error message."""

    if indices.numel() == 0:
        return []
    return indices.detach().cpu().tolist()


def _validate_assembly_inputs(
    candidate_utilities: torch.Tensor,
    idle_utilities: torch.Tensor,
    candidate_valid_mask: torch.Tensor,
) -> tuple[int, int, int]:
    """Validate assembly inputs without casting, reshaping, or transferring them."""

    if not isinstance(candidate_utilities, torch.Tensor):
        raise MatchingProblemInputError(
            "candidate_utilities must be a torch.Tensor; "
            f"received {type(candidate_utilities).__name__}"
        )
    if not isinstance(idle_utilities, torch.Tensor):
        raise MatchingProblemInputError(
            "idle_utilities must be a torch.Tensor; "
            f"received {type(idle_utilities).__name__}"
        )
    if not isinstance(candidate_valid_mask, torch.Tensor):
        raise MatchingProblemInputError(
            "candidate_valid_mask must be a torch.Tensor; "
            f"received {type(candidate_valid_mask).__name__}"
        )
    if candidate_utilities.ndim != 3:
        raise MatchingProblemInputError(
            "candidate_utilities must have rank 3 with shape (E, R, K); "
            f"received shape {tuple(candidate_utilities.shape)}"
        )
    if idle_utilities.ndim != 2:
        raise MatchingProblemInputError(
            "idle_utilities must have rank 2 with shape (E, R); "
            f"received shape {tuple(idle_utilities.shape)}"
        )
    if candidate_valid_mask.ndim != 3:
        raise MatchingProblemInputError(
            "candidate_valid_mask must have rank 3 with shape (E, R, K); "
            f"received shape {tuple(candidate_valid_mask.shape)}"
        )

    environments, robots, candidates = candidate_utilities.shape
    if environments < 1:
        raise MatchingProblemInputError(
            "batch size E must be >= 1; "
            f"received candidate shape {tuple(candidate_utilities.shape)}"
        )
    if robots < 1:
        raise MatchingProblemInputError(
            "robot count R must be >= 1; "
            f"received candidate shape {tuple(candidate_utilities.shape)}"
        )
    if candidates < 1:
        raise MatchingProblemInputError(
            "candidate count K must be >= 1; "
            f"received candidate shape {tuple(candidate_utilities.shape)}"
        )
    expected_idle_shape = (environments, robots)
    if idle_utilities.shape != expected_idle_shape:
        raise MatchingProblemInputError(
            "idle_utilities must have shape (E, R) matching candidate_utilities; "
            f"expected {expected_idle_shape}, received {tuple(idle_utilities.shape)}"
        )
    if candidate_valid_mask.shape != candidate_utilities.shape:
        raise MatchingProblemInputError(
            "candidate_valid_mask must have shape (E, R, K) matching "
            "candidate_utilities; "
            f"expected {tuple(candidate_utilities.shape)}, "
            f"received {tuple(candidate_valid_mask.shape)}"
        )
    if candidate_utilities.dtype != idle_utilities.dtype:
        raise MatchingProblemInputError(
            "candidate_utilities and idle_utilities must have identical dtypes; "
            f"received {candidate_utilities.dtype} and {idle_utilities.dtype}"
        )
    if candidate_utilities.dtype not in (torch.float32, torch.float64):
        raise MatchingProblemInputError(
            "utility dtype must be exactly torch.float32 or torch.float64; "
            f"received {candidate_utilities.dtype}"
        )
    if candidate_utilities.device != idle_utilities.device:
        raise MatchingProblemInputError(
            "candidate_utilities and idle_utilities must be on the same device; "
            f"received {candidate_utilities.device} and {idle_utilities.device}"
        )
    if candidate_valid_mask.dtype != torch.bool:
        raise MatchingProblemInputError(
            "candidate_valid_mask dtype must be exactly torch.bool; "
            f"received {candidate_valid_mask.dtype}"
        )
    if candidate_valid_mask.device != candidate_utilities.device:
        raise MatchingProblemInputError(
            "candidate_valid_mask and utilities must be on the same device; "
            f"received {candidate_valid_mask.device} and {candidate_utilities.device}"
        )

    nonfinite_candidates = candidate_valid_mask & ~torch.isfinite(
        candidate_utilities
    )
    candidate_positions = torch.nonzero(nonfinite_candidates, as_tuple=False)
    if candidate_positions.numel() != 0:
        positions = _format_indices(candidate_positions[:16])
        raise MatchingProblemInputError(
            "every candidate utility whose validity is True must be finite; "
            "received non-finite entries at (batch, robot, candidate) "
            f"{positions}"
        )
    idle_positions = torch.nonzero(
        ~torch.isfinite(idle_utilities),
        as_tuple=False,
    )
    if idle_positions.numel() != 0:
        positions = _format_indices(idle_positions[:16])
        raise MatchingProblemInputError(
            "every IDLE utility must be finite because every private IDLE edge "
            "is valid; received non-finite entries at (batch, robot) "
            f"{positions}"
        )
    return environments, robots, candidates


def assemble_matching_problem(
    candidate_utilities: torch.Tensor,
    idle_utilities: torch.Tensor,
    candidate_valid_mask: torch.Tensor,
) -> MatchingProblem:
    """Build a stable ``(E, R, K + R)`` exact-matching problem snapshot."""

    environments, robots, candidates = _validate_assembly_inputs(
        candidate_utilities,
        idle_utilities,
        candidate_valid_mask,
    )
    private_valid_mask = torch.eye(
        robots,
        dtype=torch.bool,
        device=candidate_utilities.device,
    ).unsqueeze(0).expand(environments, -1, -1)
    private_utilities = torch.diag_embed(idle_utilities).masked_fill(
        ~private_valid_mask,
        -torch.inf,
    )
    utilities = torch.cat(
        (candidate_utilities, private_utilities),
        dim=2,
    )
    valid_mask = torch.cat(
        (candidate_valid_mask, private_valid_mask),
        dim=2,
    )
    return MatchingProblem(
        utilities=utilities,
        valid_mask=valid_mask,
        candidate_count=candidates,
    )


def _validate_problem_for_decode(problem: MatchingProblem) -> tuple[int, int, int]:
    """Validate the stored problem metadata needed for fail-closed decoding."""

    if not isinstance(problem.utilities, torch.Tensor):
        raise MatchingDecodeError(
            "problem.utilities must be a torch.Tensor; "
            f"received {type(problem.utilities).__name__}"
        )
    if not isinstance(problem.valid_mask, torch.Tensor):
        raise MatchingDecodeError(
            "problem.valid_mask must be a torch.Tensor; "
            f"received {type(problem.valid_mask).__name__}"
        )
    if problem.utilities.ndim != 3:
        raise MatchingDecodeError(
            "problem.utilities must have rank 3 with shape (E, R, K + R); "
            f"received shape {tuple(problem.utilities.shape)}"
        )
    if problem.valid_mask.ndim != 3:
        raise MatchingDecodeError(
            "problem.valid_mask must have rank 3 with shape (E, R, K + R); "
            f"received shape {tuple(problem.valid_mask.shape)}"
        )
    if problem.valid_mask.shape != problem.utilities.shape:
        raise MatchingDecodeError(
            "problem.valid_mask.shape must equal problem.utilities.shape; "
            f"received {tuple(problem.valid_mask.shape)} and "
            f"{tuple(problem.utilities.shape)}"
        )
    if problem.utilities.dtype not in (torch.float32, torch.float64):
        raise MatchingDecodeError(
            "problem.utilities dtype must be torch.float32 or torch.float64; "
            f"received {problem.utilities.dtype}"
        )
    if problem.valid_mask.dtype != torch.bool:
        raise MatchingDecodeError(
            "problem.valid_mask dtype must be torch.bool; "
            f"received {problem.valid_mask.dtype}"
        )
    if problem.valid_mask.device != problem.utilities.device:
        raise MatchingDecodeError(
            "problem utilities and valid_mask must be on the same device; "
            f"received {problem.utilities.device} and {problem.valid_mask.device}"
        )
    if not isinstance(problem.candidate_count, int) or isinstance(
        problem.candidate_count,
        bool,
    ):
        raise MatchingDecodeError(
            "problem.candidate_count must be an integer >= 1; "
            f"received {problem.candidate_count!r}"
        )
    if problem.candidate_count < 1:
        raise MatchingDecodeError(
            "problem.candidate_count must be >= 1; "
            f"received {problem.candidate_count}"
        )

    environments, robots, columns = problem.utilities.shape
    if environments < 1 or robots < 1:
        raise MatchingDecodeError(
            "problem batch and robot dimensions must both be >= 1; "
            f"received shape {tuple(problem.utilities.shape)}"
        )
    expected_columns = problem.candidate_count + robots
    if columns != expected_columns:
        raise MatchingDecodeError(
            "problem column_count must equal candidate_count + robot_count; "
            f"expected {expected_columns}, received {columns} from shape "
            f"{tuple(problem.utilities.shape)}"
        )
    return environments, robots, columns


def decode_matching_columns(
    problem: MatchingProblem,
    selected_columns: torch.Tensor,
) -> DecodedExternalActions:
    """Validate injective matching columns and map private IDLE to action ``K``."""

    if not isinstance(problem, MatchingProblem):
        raise MatchingDecodeError(
            "problem must be a MatchingProblem; "
            f"received {type(problem).__name__}"
        )
    environments, robots, columns = _validate_problem_for_decode(problem)
    if not isinstance(selected_columns, torch.Tensor):
        raise MatchingDecodeError(
            "selected_columns must be a torch.Tensor; "
            f"received {type(selected_columns).__name__}"
        )
    if selected_columns.ndim != 2:
        raise MatchingDecodeError(
            "selected_columns must have rank 2 with shape (E, R); "
            f"received shape {tuple(selected_columns.shape)}"
        )
    expected_shape = (environments, robots)
    if selected_columns.shape != expected_shape:
        raise MatchingDecodeError(
            "selected_columns must have shape (E, R) matching the problem; "
            f"expected {expected_shape}, received {tuple(selected_columns.shape)}"
        )
    if selected_columns.dtype != torch.int64:
        raise MatchingDecodeError(
            "selected_columns dtype must be torch.int64; "
            f"received {selected_columns.dtype}"
        )
    if selected_columns.device != problem.utilities.device:
        raise MatchingDecodeError(
            "selected_columns and problem tensors must be on the same device; "
            f"received {selected_columns.device} and {problem.utilities.device}"
        )

    out_of_range = (selected_columns < 0) | (selected_columns >= columns)
    range_positions = torch.nonzero(out_of_range, as_tuple=False)
    if range_positions.numel() != 0:
        positions = _format_indices(range_positions[:16])
        raise MatchingDecodeError(
            f"selected columns must be in [0, {columns - 1}]; "
            f"offending (batch, robot) indices {positions}"
        )

    duplicate_pairs = torch.nonzero(
        (selected_columns.unsqueeze(2) == selected_columns.unsqueeze(1))
        & torch.triu(
            torch.ones(
                (robots, robots),
                dtype=torch.bool,
                device=selected_columns.device,
            ),
            diagonal=1,
        ).unsqueeze(0),
        as_tuple=False,
    )
    if duplicate_pairs.numel() != 0:
        pairs = _format_indices(duplicate_pairs[:16])
        raise MatchingDecodeError(
            "selected matching columns must be unique within each environment; "
            "offending (batch, first_robot, second_robot) indices "
            f"{pairs}"
        )

    candidates = problem.candidate_count
    private_selected = selected_columns >= candidates
    robot_ids = torch.arange(
        robots,
        dtype=torch.int64,
        device=selected_columns.device,
    ).unsqueeze(0).expand(environments, -1)
    wrong_private = private_selected & (
        selected_columns != candidates + robot_ids
    )
    private_positions = torch.nonzero(wrong_private, as_tuple=False)
    if private_positions.numel() != 0:
        positions = _format_indices(private_positions[:16])
        raise MatchingDecodeError(
            "robot i may select only its own private IDLE column K + i; "
            f"offending (batch, robot) indices {positions}"
        )

    selected_valid = problem.valid_mask.gather(
        2,
        selected_columns.unsqueeze(2),
    ).squeeze(2)
    invalid_positions = torch.nonzero(~selected_valid, as_tuple=False)
    if invalid_positions.numel() != 0:
        positions = _format_indices(invalid_positions[:16])
        raise MatchingDecodeError(
            "every selected matching edge must be valid; "
            f"offending (batch, robot) indices {positions}"
        )

    actions = torch.where(
        private_selected,
        torch.full_like(selected_columns, candidates),
        selected_columns,
    )
    return DecodedExternalActions(
        actions=actions,
        idle_mask=private_selected,
    )


__all__ = [
    "DecodedExternalActions",
    "MatchingDecodeError",
    "MatchingProblem",
    "MatchingProblemError",
    "MatchingProblemInputError",
    "assemble_matching_problem",
    "decode_matching_columns",
]
