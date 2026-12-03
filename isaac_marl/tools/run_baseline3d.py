"""Smoke-run the P1 revenue-heuristic 3D baseline and emit C4 telemetry.

OWNER: PILOT. This is a **pipeline-qualification** smoke, not an experiment: it drives contract-valid
synthetic ``Decision3DSnapshot`` tensors (``active3d/synthetic.py``) through the baseline policy,
because ENVOY's ``active3d/envs/rollout_core.py`` does not exist yet (SYNC-3). It writes the three
C4 telemetry artifacts (``run_manifest.json`` / ``metrics.jsonl`` / ``episodes.jsonl``) under
``runs/active_exploration_3d/<exp>/<RUN_ID>/`` and makes **no** performance claim.

Modules are loaded by absolute path under a private namespace root so importing the heavy top-level
``isaac_marl`` package (which registers Gym tasks on import) is avoided; Isaac is never touched.

Usage::

    python isaac_marl/tools/run_baseline3d.py --help
    python isaac_marl/tools/run_baseline3d.py \
        --config isaac_marl/configs/active_exploration/baseline3d_v1.json
    python isaac_marl/tools/run_baseline3d.py --strategy exact
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
from types import ModuleType

import torch


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT_PACKAGE_ROOT = REPOSITORY_ROOT / "isaac_marl" / "isaac_marl"
ENVIRONMENT_ROOT = REPOSITORY_ROOT / "environment"
ROLE = "PILOT"
NAMESPACE_ROOT = "baseline3d_runtime"
DEFAULT_CONFIG = (
    REPOSITORY_ROOT
    / "isaac_marl"
    / "configs"
    / "active_exploration"
    / "baseline3d_v1.json"
)

# Smoke caps (PILOT prohibition #10). A run that would exceed these must be proposed, not executed.
SMOKE_NUM_ENVS_MAX = 2
SMOKE_DECISIONS_MAX = 20
SMOKE_EPISODES_MAX = 6


# --------------------------------------------------------------------------- #
# Isolated module loading (bypass the heavy top-level isaac_marl __init__)      #
# --------------------------------------------------------------------------- #
def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load module {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_runtime() -> dict[str, ModuleType]:
    root = NAMESPACE_ROOT
    _namespace(root, PROJECT_PACKAGE_ROOT)
    _namespace(f"{root}.active3d", PROJECT_PACKAGE_ROOT / "active3d")
    _namespace(f"{root}.goal_assignment", PROJECT_PACKAGE_ROOT / "goal_assignment")
    _namespace(f"{root}.active3d.policies", PROJECT_PACKAGE_ROOT / "active3d" / "policies")
    _namespace(
        f"{root}.active3d.policies.baseline",
        PROJECT_PACKAGE_ROOT / "active3d" / "policies" / "baseline",
    )

    modules: dict[str, ModuleType] = {}
    modules["contracts"] = _load(
        f"{root}.active3d.contracts", PROJECT_PACKAGE_ROOT / "active3d" / "contracts.py"
    )
    modules["synthetic"] = _load(
        f"{root}.active3d.synthetic", PROJECT_PACKAGE_ROOT / "active3d" / "synthetic.py"
    )
    for short in ("heuristic_utility", "matching_problem", "exact_matching", "greedy_sequential"):
        modules[short] = _load(
            f"{root}.goal_assignment.{short}",
            PROJECT_PACKAGE_ROOT / "goal_assignment" / f"{short}.py",
        )
    modules["policy"] = _load(
        f"{root}.active3d.policies.baseline.policy",
        PROJECT_PACKAGE_ROOT / "active3d" / "policies" / "baseline" / "policy.py",
    )
    return modules


# --------------------------------------------------------------------------- #
# Helpers                                                                        #
# --------------------------------------------------------------------------- #
def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_under_environment(path: Path) -> bool:
    path_key = os.path.normcase(str(path.resolve(strict=False)))
    env_key = os.path.normcase(str(ENVIRONMENT_ROOT.resolve(strict=False)))
    try:
        return os.path.commonpath((path_key, env_key)) == env_key
    except ValueError:
        return False


def _write_json(path: Path, payload: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True, allow_nan=False))
            stream.write("\n")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Smoke-run the revenue-heuristic 3D baseline and write C4 telemetry."
    )
    parser.add_argument(
        "--config", type=Path, default=DEFAULT_CONFIG, help="path to a baseline3d_*.json config"
    )
    parser.add_argument(
        "--strategy",
        choices=("greedy_sequential", "exact"),
        default=None,
        help="override the config strategy",
    )
    parser.add_argument("--seed", type=int, default=None, help="override the snapshot seed")
    parser.add_argument("--run-id", type=str, default=None, help="explicit RUN_ID (else timestamped)")
    parser.add_argument(
        "--out-root",
        type=Path,
        default=None,
        help="override the runs/ root (default: <repo>/runs/active_exploration_3d)",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    modules = _load_runtime()
    contracts = modules["contracts"]
    synthetic = modules["synthetic"]
    policy_module = modules["policy"]

    config_path = args.config.resolve(strict=True)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config_sha256 = _sha256_file(config_path)

    env_cfg = config["environment"]
    policy_cfg = config["policy"]
    rollout_cfg = config["rollout"]

    strategy = args.strategy if args.strategy is not None else policy_cfg["strategy"]
    num_envs = int(env_cfg["num_envs"])
    layers = int(env_cfg["layers"])
    device = str(env_cfg.get("device", "cpu"))
    decisions = int(rollout_cfg["decisions_per_episode"])
    episodes = int(rollout_cfg["episodes"])
    base_seed = int(args.seed) if args.seed is not None else int(config["seed_roles"]["snapshot"])

    # Enforce the PILOT smoke caps.
    if num_envs > SMOKE_NUM_ENVS_MAX:
        raise RuntimeError(f"num_envs {num_envs} exceeds smoke cap {SMOKE_NUM_ENVS_MAX}")
    if decisions > SMOKE_DECISIONS_MAX:
        raise RuntimeError(f"decisions {decisions} exceeds smoke cap {SMOKE_DECISIONS_MAX}")
    if episodes > SMOKE_EPISODES_MAX:
        raise RuntimeError(f"episodes {episodes} exceeds smoke cap {SMOKE_EPISODES_MAX}")

    robot_order = policy_cfg.get("robot_order")
    if robot_order is not None:
        robot_order = tuple(int(value) for value in robot_order)
    baseline_config = policy_module.HeuristicBaselineConfig(
        strategy=strategy,
        information_gain_weight=float(policy_cfg["information_gain_weight"]),
        path_cost_weight=float(policy_cfg["path_cost_weight"]),
        idle_utility=float(policy_cfg["idle_utility"]),
        robot_order=robot_order,
    )
    policy = policy_module.HeuristicBaselinePolicy(baseline_config)

    idle_action = int(contracts.IDLE_ACTION)

    # --- RUN_ID + output paths (must not resolve under environment/**) ---
    started = datetime.now(timezone.utc)
    timestamp = started.strftime("%Y%m%dT%H%M%SZ")
    run_id = args.run_id if args.run_id is not None else f"{timestamp}_{strategy}_{os.getpid()}"
    experiment_id = str(config.get("experiment_id", "baseline3d_smoke"))
    out_root = (
        args.out_root.resolve(strict=False)
        if args.out_root is not None
        else (REPOSITORY_ROOT / "runs" / "active_exploration_3d").resolve(strict=False)
    )
    run_dir = out_root / experiment_id / run_id
    if _resolve_under_environment(run_dir):
        raise RuntimeError(f"telemetry output must not resolve under environment/: {run_dir}")
    if run_dir.exists():
        raise RuntimeError(f"run directory already exists (choose a new RUN_ID): {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "checkpoints").mkdir(exist_ok=False)  # C4 layout (baseline writes none)

    # --- drive the synthetic rollout ---
    metrics_rows: list[dict] = []
    # per-env episode accumulators
    team_return = [0.0] * num_envs
    total_distance = [0.0] * num_envs
    collision_events = [0] * num_envs
    idle_selections = [0] * num_envs
    duplicate_selections = [0] * num_envs
    final_coverage = [0.0] * num_envs
    total_invalid = 0
    monotonic_t = 0

    for decision_index in range(decisions):
        snap = synthetic.make_synthetic_snapshot(
            batch=num_envs, layers=layers, seed=base_seed + decision_index, device=device
        )
        contracts.validate_decision3d_snapshot(snap, layers=layers)
        result = policy.decide(snap)
        actions = result.external_actions

        # Hard checks: contract-valid action tensor, zero invalid selections.
        if tuple(actions.shape) != (num_envs, snap.robot_count):
            raise RuntimeError(f"actions shape {tuple(actions.shape)} != {(num_envs, snap.robot_count)}")
        if actions.dtype != torch.int64:
            raise RuntimeError(f"actions dtype must be int64; got {actions.dtype}")
        if bool(((actions < 0) | (actions > idle_action)).any()):
            raise RuntimeError("actions out of [0, K] range")
        invalid_here = int(result.invalid_selection_count)
        total_invalid += invalid_here

        # duplicate real-candidate selections within an env (should be 0 — matching is injective).
        real_actions = actions.masked_fill(result.idle_mask, -1)  # ignore IDLE for dup check
        dup_per_env = []
        for b in range(num_envs):
            row = real_actions[b]
            real = row[row >= 0]
            dup = int(real.numel() - torch.unique(real).numel())
            dup_per_env.append(dup)
            duplicate_selections[b] += dup

        # synthetic step result for reward/coverage/metrics telemetry (explicitly synthetic).
        step = synthetic.make_synthetic_step_result(
            batch=num_envs, robots=snap.robot_count, seed=base_seed + 10_000 + decision_index, device=device
        )
        reward = step.reward_per_robot
        coverage = step.metrics["coverage"]
        distance = step.metrics["distance_per_robot"]
        collision = step.metrics["collision_per_robot"]
        idle_per_env = result.idle_count_per_env

        for b in range(num_envs):
            team_return[b] += float(reward[b].sum())
            total_distance[b] += float(distance[b].sum())
            collision_events[b] += int(round(float(collision[b].sum())))
            idle_selections[b] += int(idle_per_env[b])
            final_coverage[b] = float(coverage[b])

        metrics_rows.append(
            {
                "t": monotonic_t,
                "kind": "decision",
                "decision_index": decision_index,
                "strategy": strategy,
                "num_envs": num_envs,
                "robot_count": int(snap.robot_count),
                "candidate_count": int(snap.candidate_count),
                "invalid_selection_count": invalid_here,
                "duplicate_selection_count": int(sum(dup_per_env)),
                "idle_count": int(idle_per_env.sum()),
                "idle_count_per_env": [int(x) for x in idle_per_env.tolist()],
                "action_min": int(actions.min()),
                "action_max": int(actions.max()),
                "reward_team_mean": float(reward.sum(dim=1).mean()),
                "coverage_mean": float(coverage.mean()),
                "synthetic": True,
            }
        )
        monotonic_t += 1

    if total_invalid != 0:
        raise RuntimeError(f"smoke requires zero invalid selections; got {total_invalid}")

    episode_rows: list[dict] = []
    for b in range(num_envs):
        episode_rows.append(
            {
                "episode": b,
                "scenario_id": f"synthetic-{b}",
                "decisions": decisions,
                "final_coverage": final_coverage[b],
                "team_return": team_return[b],
                "distance": total_distance[b],
                "collision_events": collision_events[b],
                "idle_selections": idle_selections[b],
                "duplicate_selections": duplicate_selections[b],
                "end_reason": "synthetic_decision_budget",
            }
        )

    manifest = {
        "run_id": run_id,
        "experiment_id": experiment_id,
        "role": ROLE,
        "git_sha": None,
        "config_path": config_path.relative_to(REPOSITORY_ROOT).as_posix(),
        "config_sha256": config_sha256,
        "seed_roles": {"snapshot": base_seed},
        "device": device,
        "world_sdf_sha256": None,
        "split_id": str(config.get("split_id", "synthetic-dev")),
        "contract_versions": config.get("contract_versions", contracts.CONTRACT_VERSIONS),
        "policy": {
            "model_id": str(config.get("model_id", "REVENUE-HEURISTIC-BASELINE-V1")),
            "strategy": strategy,
            "information_gain_weight": float(policy_cfg["information_gain_weight"]),
            "path_cost_weight": float(policy_cfg["path_cost_weight"]),
            "idle_utility": float(policy_cfg["idle_utility"]),
            "robot_order": list(robot_order) if robot_order is not None else None,
            "learned": False,
        },
        "rollout": {
            "snapshot_source": "synthetic",
            "decisions_per_episode": decisions,
            "episodes": episodes,
            "num_envs": num_envs,
            "layers": layers,
        },
        "synthetic_rollout": True,
        "runtime": {
            "python_version": platform.python_version(),
            "pytorch_version": torch.__version__,
            "device": device,
        },
        "limitations": [
            "Pipeline-qualification smoke over synthetic Decision3DSnapshots; not a real environment.",
            "ENVOY active3d/envs/rollout_core.py is not implemented (SYNC-3); reconcile when it lands.",
            "Reward/coverage/distance/collision values are synthetic (make_synthetic_step_result), "
            "not measured; no performance is claimed.",
            "idle_selections and duplicate/invalid counts are real policy outputs.",
        ],
    }

    _write_json(run_dir / "run_manifest.json", manifest)
    _write_jsonl(run_dir / "metrics.jsonl", metrics_rows)
    _write_jsonl(run_dir / "episodes.jsonl", episode_rows)

    completion = {
        "status": "PASS",
        "run_id": run_id,
        "experiment_id": experiment_id,
        "strategy": strategy,
        "num_envs": num_envs,
        "decisions": decisions,
        "episodes_written": len(episode_rows),
        "metrics_rows": len(metrics_rows),
        "total_invalid_selections": total_invalid,
        "run_dir": run_dir.relative_to(REPOSITORY_ROOT).as_posix(),
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
