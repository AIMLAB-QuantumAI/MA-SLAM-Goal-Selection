"""Batched exact maximum-weight one-to-one assignment by robot-subset DP."""

from __future__ import annotations

from dataclasses import dataclass

import torch


class MatchingError(Exception):
    """Base error for exact matching failures."""


class MatchingInputError(MatchingError):
    """Raised when tensors violate the public matching input contract."""


class MatchingProblemTooLargeError(MatchingError):
    """Raised when the robot-subset state space exceeds the configured limit."""


class InfeasibleMatchingError(MatchingError):
    """Raised when no complete injective assignment exists."""


@dataclass(frozen=True)
class ExactMatchingResult:
    """Discrete optimum and its non-differentiable diagnostic utility."""

    selected_columns: torch.Tensor
    total_utility: torch.Tensor


def _format_indices(indices: torch.Tensor) -> list[object]:
    """Move one bounded index tensor to the host for an error message."""

    if indices.numel() == 0:
        return []
    return indices.detach().cpu().tolist()


def _validate_inputs(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
    max_robots: int,
) -> tuple[int, int, int]:
    """Validate the public tensor contract before allocating DP state."""

    if not isinstance(utilities, torch.Tensor):
        raise MatchingInputError(
            f"utilities must be a torch.Tensor; received {type(utilities).__name__}"
        )
    if not isinstance(valid_mask, torch.Tensor):
        raise MatchingInputError(
            f"valid_mask must be a torch.Tensor; received {type(valid_mask).__name__}"
        )
    if utilities.ndim != 3:
        raise MatchingInputError(
            "utilities must have rank 3 with shape (E, R, M); "
            f"received shape {tuple(utilities.shape)}"
        )
    if valid_mask.shape != utilities.shape:
        raise MatchingInputError(
            "valid_mask.shape must equal utilities.shape; "
            f"received {tuple(valid_mask.shape)} and {tuple(utilities.shape)}"
        )
    if valid_mask.dtype != torch.bool:
        raise MatchingInputError(
            f"valid_mask dtype must be torch.bool; received {valid_mask.dtype}"
        )
    if valid_mask.device != utilities.device:
        raise MatchingInputError(
            "valid_mask and utilities must be on the same device; "
            f"received {valid_mask.device} and {utilities.device}"
        )
    if utilities.dtype not in (torch.float32, torch.float64):
        raise MatchingInputError(
            "utilities dtype must be torch.float32 or torch.float64; "
            f"received {utilities.dtype}"
        )
    if not isinstance(max_robots, int) or isinstance(max_robots, bool):
        raise MatchingInputError(
            f"max_robots must be an integer >= 1; received {max_robots!r}"
        )
    if max_robots < 1:
        raise MatchingInputError(
            f"max_robots must be >= 1; received {max_robots}"
        )

    environments, robots, columns = utilities.shape
    if environments < 1:
        raise MatchingInputError(
            f"batch size E must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if robots < 1:
        raise MatchingInputError(
            f"robot count R must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if columns < 1:
        raise MatchingInputError(
            f"column count M must be >= 1; received shape {tuple(utilities.shape)}"
        )
    if columns < robots:
        raise MatchingInputError(
            "column count M must be >= robot count R for an injective assignment; "
            f"received shape {tuple(utilities.shape)}"
        )
    if robots > max_robots:
        raise MatchingProblemTooLargeError(
            "robot count exceeds the configured subset-DP limit; "
            f"received R={robots}, max_robots={max_robots}"
        )

    nonfinite_valid = valid_mask & ~torch.isfinite(utilities)
    nonfinite_positions = torch.nonzero(nonfinite_valid, as_tuple=False)
    if nonfinite_positions.numel() != 0:
        positions = _format_indices(nonfinite_positions[:16])
        raise MatchingInputError(
            "every utility on a valid edge must be finite; "
            f"received non-finite valid entries at (batch, robot, column) {positions}"
        )

    missing_rows = torch.nonzero(~valid_mask.any(dim=2), as_tuple=False)
    if missing_rows.numel() != 0:
        positions = _format_indices(missing_rows)
        raise MatchingInputError(
            "every robot must have at least one valid edge; "
            f"missing at (batch, robot) {positions}"
        )
    return environments, robots, columns


def solve_exact_max_weight_matching(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
    *,
    max_robots: int = 12,
) -> ExactMatchingResult:
    """Return an exact complete injective assignment for every batch element.

    Search and returned totals are intentionally non-differentiable. The score DP
    keeps ``O(E * 2**R)`` current state, while predecessor metadata uses
    ``O(E * M * 2**R)`` memory for reconstruction.
    """

    environments, robots, columns = _validate_inputs(
        utilities,
        valid_mask,
        max_robots,
    )
    device = utilities.device
    subset_count = 1 << robots
    full_subset = subset_count - 1

    with torch.no_grad():
        scores = torch.full(
            (environments, subset_count),
            -torch.inf,
            dtype=utilities.dtype,
            device=device,
        )
        reachable = torch.zeros(
            (environments, subset_count),
            dtype=torch.bool,
            device=device,
        )
        scores[:, 0] = 0
        reachable[:, 0] = True
        choices = torch.full(
            (columns, environments, subset_count),
            -1,
            dtype=torch.int16,
            device=device,
        )
        subset_ids = torch.arange(subset_count, dtype=torch.int64, device=device)

        for column in range(columns):
            next_scores = scores.clone()
            next_reachable = reachable.clone()
            column_choices = torch.full(
                (environments, subset_count),
                -1,
                dtype=torch.int16,
                device=device,
            )
            for robot in range(robots):
                bit = 1 << robot
                target_states = subset_ids[(subset_ids & bit) != 0]
                previous_states = target_states - bit
                candidate_reachable = (
                    reachable[:, previous_states]
                    & valid_mask[:, robot, column].unsqueeze(1)
                )
                candidate_scores = (
                    scores[:, previous_states]
                    + utilities[:, robot, column].unsqueeze(1)
                )
                retained_scores = next_scores[:, target_states]
                retained_reachable = next_reachable[:, target_states]
                improve = candidate_reachable & (
                    ~retained_reachable | (candidate_scores > retained_scores)
                )
                next_scores[:, target_states] = torch.where(
                    improve,
                    candidate_scores,
                    retained_scores,
                )
                next_reachable[:, target_states] = (
                    retained_reachable | candidate_reachable
                )
                column_choices[:, target_states] = torch.where(
                    improve,
                    torch.full_like(
                        column_choices[:, target_states],
                        robot,
                    ),
                    column_choices[:, target_states],
                )
            scores = next_scores
            reachable = next_reachable
            choices[column] = column_choices

        infeasible = torch.nonzero(~reachable[:, full_subset], as_tuple=False).flatten()
        if infeasible.numel() != 0:
            batch_indices = _format_indices(infeasible)
            raise InfeasibleMatchingError(
                "no complete one-to-one assignment exists for batch indices "
                f"{batch_indices}"
            )

        selected_columns = torch.full(
            (environments, robots),
            -1,
            dtype=torch.int64,
            device=device,
        )
        current_subset = torch.full(
            (environments,),
            full_subset,
            dtype=torch.int64,
            device=device,
        )
        batch_ids = torch.arange(environments, dtype=torch.int64, device=device)
        for column in range(columns - 1, -1, -1):
            decision = choices[column].gather(
                1,
                current_subset.unsqueeze(1),
            ).squeeze(1)
            assigned = decision >= 0
            robot = decision.to(torch.int64).clamp_min(0)
            selected_columns[batch_ids[assigned], robot[assigned]] = column
            assigned_bit = torch.bitwise_left_shift(
                torch.ones_like(current_subset),
                robot,
            )
            current_subset = torch.where(
                assigned,
                torch.bitwise_xor(current_subset, assigned_bit),
                current_subset,
            )

        unfinished = torch.nonzero(current_subset != 0, as_tuple=False).flatten()
        if unfinished.numel() != 0:
            raise MatchingError(
                "internal reconstruction did not finish at the empty subset for "
                f"batch indices {_format_indices(unfinished)}"
            )
        missing_selection = torch.nonzero(
            (selected_columns < 0).any(dim=1),
            as_tuple=False,
        ).flatten()
        if missing_selection.numel() != 0:
            raise MatchingError(
                "internal reconstruction omitted a robot for batch indices "
                f"{_format_indices(missing_selection)}"
            )

        sorted_columns = selected_columns.sort(dim=1).values
        duplicates = torch.nonzero(
            (sorted_columns[:, 1:] == sorted_columns[:, :-1]).any(dim=1),
            as_tuple=False,
        ).flatten()
        if duplicates.numel() != 0:
            raise MatchingError(
                "internal reconstruction reused a column for batch indices "
                f"{_format_indices(duplicates)}"
            )

        selected_edges = valid_mask.gather(
            2,
            selected_columns.unsqueeze(2),
        ).squeeze(2)
        invalid_selected = torch.nonzero(
            ~selected_edges.all(dim=1),
            as_tuple=False,
        ).flatten()
        if invalid_selected.numel() != 0:
            raise MatchingError(
                "internal reconstruction selected an invalid edge for batch indices "
                f"{_format_indices(invalid_selected)}"
            )

        selected_utilities = utilities.gather(
            2,
            selected_columns.unsqueeze(2),
        ).squeeze(2)
        total_utility = selected_utilities.sum(dim=1)
        optimum = scores[:, full_subset]
        tolerance = 1e-5 if utilities.dtype == torch.float32 else 1e-12
        score_mismatch = torch.nonzero(
            ~torch.isclose(
                total_utility,
                optimum,
                rtol=tolerance,
                atol=tolerance,
            ),
            as_tuple=False,
        ).flatten()
        if score_mismatch.numel() != 0:
            raise MatchingError(
                "reconstructed utility does not match the exact DP optimum for "
                f"batch indices {_format_indices(score_mismatch)}"
            )

        return ExactMatchingResult(
            selected_columns=selected_columns,
            total_utility=total_utility,
        )
