"""Project-owned exact goal-assignment algorithms."""

from .exact_matching import (
    ExactMatchingResult,
    InfeasibleMatchingError,
    MatchingError,
    MatchingInputError,
    MatchingProblemTooLargeError,
    solve_exact_max_weight_matching,
)
from .matching_problem import (
    DecodedExternalActions,
    MatchingDecodeError,
    MatchingProblem,
    MatchingProblemError,
    MatchingProblemInputError,
    assemble_matching_problem,
    decode_matching_columns,
)

__all__ = [
    "DecodedExternalActions",
    "ExactMatchingResult",
    "InfeasibleMatchingError",
    "MatchingDecodeError",
    "MatchingError",
    "MatchingInputError",
    "MatchingProblem",
    "MatchingProblemError",
    "MatchingProblemInputError",
    "MatchingProblemTooLargeError",
    "assemble_matching_problem",
    "decode_matching_columns",
    "solve_exact_max_weight_matching",
]
