"""Deterministic fixed-order greedy matching over generic assignment tensors."""

from __future__ import annotations

from dataclasses import dataclass

import torch


class GreedySequentialError(Exception):
    """Base error for greedy sequential assignment failures."""


class GreedySequentialInputError(GreedySequentialError):
    """Raised when tensors violate the public input contract."""


class GreedySequentialOrderError(GreedySequentialInputError):
    """Raised when the explicit robot order is not an exact permutation."""


class InfeasibleGreedySequentialError(GreedySequentialInputError):
    """Raised when the requested order cannot complete a greedy assignment."""


@dataclass(frozen=True)
class GreedySequentialResult:
    """One tensor-only fixed-order greedy assignment."""

    selected_columns: torch.Tensor
    total_utility: torch.Tensor
    robot_order: tuple[int, ...]


def _format_indices(indices: torch.Tensor, *, limit: int = 16) -> list[object]:
    """Transfer one bounded set of diagnostic indices to the host."""

    return indices[:limit].detach().cpu().tolist()


def _validate_tensor_inputs(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
) -> tuple[int, int, int]:
    """Validate generic matching tensors without repairing either input."""

    if not isinstance(utilities, torch.Tensor):
        raise GreedySequentialInputError(
            f"utilities must be a torch.Tensor; received {type(utilities).__name__}"
        )
    if not isinstance(valid_mask, torch.Tensor):
        raise GreedySequentialInputError(
            f"valid_mask must be a torch.Tensor; received {type(valid_mask).__name__}"
        )
    if utilities.ndim != 3:
        raise GreedySequentialInputError(
            "utilities must have rank 3 with shape (E, R, M); "
            f"received shape {tuple(utilities.shape)}"
        )
    if valid_mask.shape != utilities.shape:
        raise GreedySequentialInputError(
            "valid_mask.shape must equal utilities.shape; "
            f"received {tuple(valid_mask.shape)} and {tuple(utilities.shape)}"
        )
    if valid_mask.dtype != torch.bool:
        raise GreedySequentialInputError(
            f"valid_mask dtype must be torch.bool; received {valid_mask.dtype}"
        )
    if valid_mask.device != utilities.device:
        raise GreedySequentialInputError(
            "valid_mask and utilities must be on the same device; "
            f"received {valid_mask.device} and {utilities.device}"
        )
    if utilities.dtype not in (torch.float32, torch.float64):
        raise GreedySequentialInputError(
            "utilities dtype must be exactly torch.float32 or torch.float64; "
            f"received {utilities.dtype}"
        )

    environments, robots, columns = utilities.shape
    if environments < 1:
        raise GreedySequentialInputError(
            f"batch size E must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if robots < 1:
        raise GreedySequentialInputError(
            f"robot count R must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if columns < 1:
        raise GreedySequentialInputError(
            f"column count M must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if columns < robots:
        raise GreedySequentialInputError(
            "column count M must be >= robot count R for an injective assignment; "
            f"received shape {tuple(utilities.shape)}"
        )

    nonfinite_valid = valid_mask & ~torch.isfinite(utilities)
    nonfinite_positions = torch.nonzero(nonfinite_valid, as_tuple=False)
    if nonfinite_positions.numel() != 0:
        positions = _format_indices(nonfinite_positions)
        raise GreedySequentialInputError(
            "every utility on a valid edge must be finite; non-finite valid "
            "entries at (batch, robot, column) "
            f"{positions}"
        )
    return environments, robots, columns


def _validate_robot_order(
    robot_order: tuple[int, ...],
    robots: int,
) -> None:
    """Require one explicit immutable permutation of all robot indices."""

    if not isinstance(robot_order, tuple):
        raise GreedySequentialOrderError(
            "robot_order must be a tuple containing every robot index exactly "
            f"once; received {type(robot_order).__name__} {robot_order!r}"
        )
    if len(robot_order) != robots:
        raise GreedySequentialOrderError(
            "robot_order length must equal robot count R; "
            f"received len={len(robot_order)}, R={robots}, order={robot_order!r}"
        )
    invalid_types = [
        value
        for value in robot_order
        if isinstance(value, bool) or not isinstance(value, int)
    ]
    if invalid_types:
        raise GreedySequentialOrderError(
            "every robot_order entry must be an integer excluding bool; "
            f"received order={robot_order!r}, invalid entries={invalid_types!r}"
        )
    expected = set(range(robots))
    received = set(robot_order)
    if received != expected or len(received) != robots:
        missing = sorted(expected - received)
        duplicate = sorted(
            value for value in received if robot_order.count(value) > 1
        )
        out_of_range = sorted(received - expected)
        raise GreedySequentialOrderError(
            "robot_order must contain every integer in [0, R-1] exactly once; "
            f"R={robots}, order={robot_order!r}, missing={missing}, "
            f"duplicate={duplicate}, out_of_range={out_of_range}"
        )


def _raise_initial_infeasibility(
    valid_mask: torch.Tensor,
    robot_order: tuple[int, ...],
) -> None:
    """Reject an initially empty robot row using order-aware diagnostics."""

    order = torch.tensor(robot_order, dtype=torch.int64, device=valid_mask.device)
    ordered_nonempty = valid_mask.any(dim=2).index_select(1, order)
    missing = _format_indices(
        torch.nonzero(~ordered_nonempty.transpose(0, 1), as_tuple=False)
    )
    if missing:
        position = int(missing[0][0])
        batches = [int(batch) for pos, batch in missing if int(pos) == position]
        robot = robot_order[position]
        raise InfeasibleGreedySequentialError(
            "every robot must initially have at least one valid edge; "
            f"current robot index={robot}, robot-order position={position}, "
            f"failing batch indices={batches}"
        )


def solve_greedy_sequential_matching(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
    *,
    robot_order: tuple[int, ...],
) -> GreedySequentialResult:
    """Select the best unclaimed valid column for each robot in explicit order.

    ``torch.argmax`` supplies the baseline tie convention: the smallest matching
    column wins among exactly equal maximum utilities. There is no lookahead,
    backtracking, reassignment, objective perturbation, or global optimization.

    Complexity is ``O(E * R * M)`` time and ``O(E * M + E * R)`` memory.
    """

    environments, robots, columns = _validate_tensor_inputs(utilities, valid_mask)
    _validate_robot_order(robot_order, robots)
    _raise_initial_infeasibility(valid_mask, robot_order)

    with torch.no_grad():
        claimed_columns = torch.zeros(
            (environments, columns), dtype=torch.bool, device=utilities.device
        )
        selected_columns = torch.full(
            (environments, robots), -1, dtype=torch.int64, device=utilities.device
        )
        remaining_edge_by_position: list[torch.Tensor] = []

        for robot in robot_order:
            available = valid_mask[:, robot, :] & ~claimed_columns
            has_available = available.any(dim=1)
            remaining_edge_by_position.append(has_available)
            masked_utilities = utilities[:, robot, :].masked_fill(
                ~available, -torch.inf
            )
            best_valid = masked_utilities.argmax(dim=1)
            fallback_unclaimed = (~claimed_columns).to(torch.int8).argmax(dim=1)
            selected = torch.where(has_available, best_valid, fallback_unclaimed)
            selected_columns[:, robot] = selected
            claimed_columns.scatter_(1, selected.unsqueeze(1), True)

        unavailable = _format_indices(
            torch.nonzero(
                ~torch.stack(remaining_edge_by_position, dim=0),
                as_tuple=False,
            )
        )
        if unavailable:
            position = int(unavailable[0][0])
            batches = [
                int(batch)
                for pos, batch in unavailable
                if int(pos) == position
            ]
            robot = robot_order[position]
            raise InfeasibleGreedySequentialError(
                "no valid unclaimed column remains for greedy selection; "
                f"current robot index={robot}, robot-order position={position}, "
                f"failing batch indices={batches}"
            )

        selected_edges = valid_mask.gather(
            2, selected_columns.unsqueeze(2)
        ).squeeze(2)
        sorted_columns = selected_columns.sort(dim=1).values
        duplicate_rows = (
            (sorted_columns[:, 1:] == sorted_columns[:, :-1]).any(dim=1)
            if robots > 1
            else torch.zeros(environments, dtype=torch.bool, device=utilities.device)
        )
        selected_utilities = utilities.gather(
            2, selected_columns.unsqueeze(2)
        ).squeeze(2)
        total_utility = selected_utilities.sum(dim=1)
        verification = torch.stack(
            (
                ~selected_edges.all(dim=1),
                duplicate_rows,
                total_utility != selected_utilities.sum(dim=1),
            ),
            dim=1,
        )
        verification_failures = _format_indices(
            torch.nonzero(verification, as_tuple=False)
        )
        if verification_failures:
            raise GreedySequentialError(
                "internal validity, uniqueness, or gathered-utility verification "
                f"failed at (batch, check) indices {verification_failures}"
            )

        return GreedySequentialResult(
            selected_columns=selected_columns,
            total_utility=total_utility,
            robot_order=robot_order,
        )


__all__ = [
    "GreedySequentialError",
    "GreedySequentialInputError",
    "GreedySequentialOrderError",
    "GreedySequentialResult",
    "InfeasibleGreedySequentialError",
    "solve_greedy_sequential_matching",
]
