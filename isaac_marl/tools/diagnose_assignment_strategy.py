"""JSON-only synthetic diagnostic for TASK-012 assignment orchestration."""

from __future__ import annotations

from dataclasses import asdict
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
from types import ModuleType

import torch


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
ASSIGNMENT_DIR = PACKAGE_ROOT / "goal_assignment"
ADAPTER_DIR = PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
PACKAGE = "task012_diagnostic"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load project module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_modules() -> dict[str, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    _namespace(f"{PACKAGE}.goal_assignment", ASSIGNMENT_DIR)
    _namespace(f"{PACKAGE}.integrations", PACKAGE_ROOT / "integrations")
    _namespace(f"{PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
    _namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
    loaded = {}
    for short in ("exact_matching", "greedy_sequential", "matching_problem", "heuristic_utility"):
        loaded[short] = _load(
            f"{PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py"
        )
    for short in ("boundary", "observation_snapshot", "runtime_reset", "runtime_session"):
        loaded[short] = _load(
            f"{PACKAGE}.integrations.rrt_marl_vendor.{short}", ADAPTER_DIR / f"{short}.py"
        )
    loaded["assignment_strategy"] = _load(
        f"{PACKAGE}.evaluation.assignment_strategy",
        EVALUATION_DIR / "assignment_strategy.py",
    )
    loaded["heuristic_rollout"] = _load(
        f"{PACKAGE}.evaluation.heuristic_rollout",
        EVALUATION_DIR / "heuristic_rollout.py",
    )
    return loaded


def _snapshot(modules: dict[str, ModuleType], *, device: torch.device) -> object:
    snapshot = modules["observation_snapshot"]
    dtype = torch.float64
    pair = torch.zeros((1, 2, 2, 6), dtype=dtype, device=device)
    pair[0, :, :, 2] = torch.tensor(
        [[0.90, 0.00], [0.00, 0.09]], dtype=dtype, device=device
    )
    candidate = torch.zeros((1, 2, 4), dtype=dtype, device=device)
    candidate[0, :, 0] = torch.tensor([1.0, 0.09], dtype=dtype, device=device)
    candidate[..., 1] = 1.0
    return snapshot.CandidateDecisionSnapshot(
        pair_features=pair,
        candidate_features=candidate,
        candidate_slot_mask=torch.ones((1, 2), dtype=torch.bool, device=device),
        candidate_valid_mask=torch.ones((1, 2, 2), dtype=torch.bool, device=device),
        map_features=torch.zeros((1, 4, 128, 128), dtype=dtype, device=device),
        scalars=torch.zeros((1, 2, 3), dtype=dtype, device=device),
        robot_type=torch.tensor([[[1, 0], [0, 1]]], dtype=dtype, device=device),
        scan=torch.zeros((1, 2, 16), dtype=dtype, device=device),
    )


class _FakeSession:
    def __init__(self, modules: dict[str, ModuleType], snapshots: list[object]) -> None:
        self.modules = modules
        self.snapshots = snapshots
        self.index = 0
        self.actions: list[list[int]] = []
        self.metadata = modules["runtime_session"].VendorSessionMetadata(
            module_origins=(("synthetic", "project-only"),),
            cache_root=Path("synthetic-cache"),
            runs_root=Path("synthetic-runs"),
            batch_size=1,
            robot_count=2,
            candidate_count=2,
            source_observation_device=str(snapshots[0].device),
        )

    @property
    def current_decision(self) -> object:
        return self.modules["runtime_session"].VendorDecisionState(0, self.snapshots[0])

    def step(self, *, decision_id: int, decoded_actions: object) -> object:
        if decision_id != self.index:
            raise RuntimeError("synthetic decision ID mismatch")
        self.actions.append([int(v) for v in decoded_actions.actions[0].cpu().tolist()])
        device = self.snapshots[self.index].device
        dtype = self.snapshots[self.index].dtype
        self.index += 1
        done = self.index == 3
        terminated = torch.tensor([done], dtype=torch.bool, device=device)
        truncated = torch.tensor([False], dtype=torch.bool, device=device)
        session = self.modules["runtime_session"]
        return session.VendorStepResult(
            consumed_decision_id=decision_id,
            next_decision=session.VendorDecisionState(self.index, self.snapshots[self.index]),
            reward=torch.tensor([[1.0, 0.0]], dtype=dtype, device=device),
            terminated=terminated,
            truncated=truncated,
            auto_reset_mask=terminated.clone(),
            metrics=session.VendorStepMetrics(
                coverage=torch.tensor([0.3 * self.index], dtype=dtype, device=device),
                delta_area=torch.tensor([1.0], dtype=dtype, device=device),
                distance=torch.tensor([[1.0, 2.0]], dtype=dtype, device=device),
                collided=torch.tensor([[False, False]], dtype=torch.bool, device=device),
                frontiers_exist=torch.tensor([True], dtype=torch.bool, device=device),
            ),
        )

    def close(self) -> None:
        return None

    def __enter__(self) -> "_FakeSession":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        self.close()
        return False


def _synthetic_reset_config(reset: ModuleType) -> object:
    value = object.__new__(reset.VendorResetConfig)
    object.__setattr__(value, "num_envs", 1)
    object.__setattr__(value, "expected_robot_count", 2)
    object.__setattr__(value, "expected_candidate_count", 2)
    object.__setattr__(value, "device", "synthetic")
    return value


def _direct_device_cases(modules: dict[str, ModuleType], device: torch.device) -> dict[str, object]:
    strategy = modules["assignment_strategy"]
    exact_kind = strategy.AssignmentStrategyKind.EXACT
    strict = torch.tensor(
        [[[10.0, 9.0], [100.0, 0.0]]], dtype=torch.float64, device=device
    )
    strict_mask = torch.ones_like(strict, dtype=torch.bool)
    strict_result = strategy.solve_paired_assignment(
        strict,
        strict_mask,
        config=strategy.AssignmentStrategyConfig(exact_kind, (0, 1)),
    )
    tied = torch.zeros((1, 2, 2), dtype=torch.float32, device=device)
    tied_result = strategy.solve_paired_assignment(
        tied,
        torch.ones_like(tied, dtype=torch.bool),
        config=strategy.AssignmentStrategyConfig(exact_kind, (0, 1)),
    )
    robots, candidates = 4, 2
    private = torch.full((1, robots, candidates + robots), -10.0, device=device)
    private_mask = torch.zeros_like(private, dtype=torch.bool)
    ids = torch.arange(robots, device=device)
    private_mask[:, ids, candidates + ids] = True
    private[:, ids, candidates + ids] = 0.0
    private_result = strategy.solve_paired_assignment(
        private,
        private_mask,
        config=strategy.AssignmentStrategyConfig(exact_kind, (0, 1, 2, 3)),
    )
    return {
        "device": str(device),
        "strict_exact_utility": float(strict_result.exact_total_utility[0]),
        "strict_greedy_utility": float(strict_result.greedy_total_utility[0]),
        "strict_gap": float(strict_result.exact_minus_greedy_utility[0]),
        "strict_assignment_difference_count": int(strict_result.assignment_difference_count[0]),
        "strict_output_dtype": str(strict_result.exact_total_utility.dtype),
        "strict_output_device": str(strict_result.exact_total_utility.device),
        "equal_score_gap": float(tied_result.exact_minus_greedy_utility[0]),
        "equal_score_assignment_difference_count": int(tied_result.assignment_difference_count[0]),
        "private_idle_exact_columns": private_result.exact_selected_columns[0].cpu().tolist(),
        "private_idle_greedy_columns": private_result.greedy_selected_columns[0].cpu().tolist(),
    }


def _run_synthetic_rollouts(modules: dict[str, ModuleType]) -> dict[str, object]:
    rollout = modules["heuristic_rollout"]
    strategy = modules["assignment_strategy"]
    heuristic = modules["heuristic_utility"]
    reset = modules["runtime_reset"]
    reset_config = _synthetic_reset_config(reset)
    original_validate = rollout._runtime_reset._validate_config
    rollout._runtime_reset._validate_config = lambda value: None
    legacy_config = rollout.HeuristicRolloutConfig(
        reset_config=reset_config,
        heuristic_config=heuristic.RevenueHeuristicConfig(100.0, 100.0, -100.0),
        seed=2026072012,
        maximum_decisions=3,
        experiment_id="SYNTHETIC-TASK-012",
    )
    exact_config = rollout.StrategyNeutralHeuristicRolloutConfig(
        legacy_config,
        strategy.AssignmentStrategyConfig(strategy.AssignmentStrategyKind.EXACT, (0, 1)),
    )
    greedy_config = rollout.StrategyNeutralHeuristicRolloutConfig(
        legacy_config,
        strategy.AssignmentStrategyConfig(
            strategy.AssignmentStrategyKind.GREEDY_SEQUENTIAL, (0, 1)
        ),
    )
    snapshots = [_snapshot(modules, device=torch.device("cpu")) for _ in range(4)]
    exact_session = _FakeSession(modules, snapshots)
    greedy_session = _FakeSession(modules, snapshots)
    legacy_session = _FakeSession(modules, snapshots)
    original_open = rollout.open_vendor_environment_session
    try:
        rollout.open_vendor_environment_session = lambda value: exact_session
        exact = rollout.run_strategy_neutral_revenue_heuristic_rollout(exact_config)
        rollout.open_vendor_environment_session = lambda value: greedy_session
        greedy = rollout.run_strategy_neutral_revenue_heuristic_rollout(greedy_config)
        rollout.open_vendor_environment_session = lambda value: legacy_session
        legacy = rollout.run_revenue_heuristic_rollout(legacy_config)
    finally:
        rollout._runtime_reset._validate_config = original_validate
        rollout.open_vendor_environment_session = original_open

    exact_counterfactual_not_executed = all(
        action != list(step.greedy_selected_matching_columns)
        for action, step in zip(exact_session.actions, exact.steps)
    )
    greedy_counterfactual_not_executed = all(
        action != list(step.exact_selected_matching_columns)
        for action, step in zip(greedy_session.actions, greedy.steps)
    )
    return {
        "initial_fingerprints_equal": (
            exact.summary.initial_decision_fingerprint
            == greedy.summary.initial_decision_fingerprint
        ),
        "initial_decision_fingerprint": exact.summary.initial_decision_fingerprint,
        "exact_per_decision_utilities": [step.exact_total_utility for step in exact.steps],
        "greedy_per_decision_utilities": [step.greedy_total_utility for step in exact.steps],
        "assignment_difference_counts": [
            step.exact_greedy_assignment_difference_count for step in exact.steps
        ],
        "cumulative_exact_minus_greedy": exact.summary.cumulative_exact_minus_greedy_utility,
        "exact_executed_actions": exact_session.actions,
        "greedy_executed_actions": greedy_session.actions,
        "exact_counterfactual_not_executed": exact_counterfactual_not_executed,
        "greedy_counterfactual_not_executed": greedy_counterfactual_not_executed,
        "legacy_exact_actions_match": legacy_session.actions == exact_session.actions,
        "legacy_trajectory_fingerprint_matches": (
            legacy.summary.trajectory_fingerprint
            == exact.summary.legacy_summary.trajectory_fingerprint
        ),
        "exact_result_tensor_free": "tensor(" not in repr(asdict(exact)).lower(),
        "greedy_result_tensor_free": "tensor(" not in repr(asdict(greedy)).lower(),
    }


def main() -> int:
    modules = _load_modules()
    devices = [_direct_device_cases(modules, torch.device("cpu"))]
    if torch.cuda.is_available():
        devices.append(_direct_device_cases(modules, torch.device("cuda:0")))
    payload = {
        "status": "PASS",
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        "devices": devices,
        "synthetic_rollouts": _run_synthetic_rollouts(modules),
    }
    print(json.dumps(payload, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
