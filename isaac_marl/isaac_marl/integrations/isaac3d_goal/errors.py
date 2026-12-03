"""Public TASK-019 Isaac 3D goal-navigation errors."""


class Isaac3DGoalError(Exception):
    """Base class for project-owned Isaac 3D goal-navigation failures."""


class Isaac3DAssetError(Isaac3DGoalError):
    """Raised when an immutable vendor asset violates its frozen contract."""


class Isaac3DSceneError(Isaac3DGoalError):
    """Raised when the Isaac/PhysX scene cannot be constructed or stepped."""


class Isaac3DSensorError(Isaac3DGoalError):
    """Raised when RayCaster or contact-sensor data violates its contract."""


class Isaac3DCandidateError(Isaac3DGoalError):
    """Raised when the frontier/candidate provider cannot build a valid snapshot."""


class Isaac3DNavigationError(Isaac3DGoalError):
    """Raised when physical goal following violates its bounded contract."""


class Isaac3DContractError(Isaac3DGoalError):
    """Raised when configuration, traces, or cross-component data are invalid."""


__all__ = [
    "Isaac3DAssetError",
    "Isaac3DCandidateError",
    "Isaac3DContractError",
    "Isaac3DGoalError",
    "Isaac3DNavigationError",
    "Isaac3DSceneError",
    "Isaac3DSensorError",
]
