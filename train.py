import argparse
import csv
import json
import logging
import math
import os
import random
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn.functional as F  # kept for convenient custom extensions
import torch.optim as optim

from env import EXECUTION_MODES, NEIGHBOR_OBS_MODES, OBS_MODES, MultiAgentExplorationEnv
from model import MARLActorCriticMasked
from run_naming import run_name_for
from sim2d import knn as _knn
from sim2d import presets as _presets
from sim2d.faults import FaultConfig
from sim2d.ids import MAX_AGENTS, parse_agent_id, validate_num_agents
from sim2d.maps import BASE_HEIGHT, BASE_WIDTH, tiled_shape

ROLLOUT_LIMIT_GIB = 8.0  # a rollout buffer estimated above this is refused, in map and local mode alike (docs/large_scale/SPEC_LARGE_SCALE_ENV.md sections 4, 9)
_GIB = 1024 ** 3
_OBS_CHANNELS = 5  # channels of an environment observation [N, 5, H, W]
_RUN_LOGGER_PREFIX = "train_run."  # keeps a run name such as "root" from selecting the root logger
_RUN_NAME_FORBIDDEN = set('<>:"/\\|?*')

# map size a PPOConfig starts with; a config that still holds it while asking for more tiles means "size not given"
_DEFAULT_MAP_WIDTH = 50
_DEFAULT_MAP_HEIGHT = 30

RELAY_POLICIES = ("none", "greedy_cds")


def _relay_policy_instance(name: str):
    """A ``sim2d.relay_policy`` instance for ``PPOConfig.relay_policy``, or ``None`` for ``"none"`` (today's default:
    only hardware-forced relays, no policy-assigned ones)."""
    if name == "none":
        return None
    if name == "greedy_cds":
        from sim2d.relay_policy import GreedyCDSPolicy

        return GreedyCDSPolicy()
    raise ValueError(f"relay_policy must be one of {RELAY_POLICIES}, got {name!r}")


@dataclass
class PPOConfig:
    num_agents: int = 4
    map_width: int = 50
    map_height: int = 30
    max_episode_steps: int = 120
    target_coverage: float = 0.95
    spawn_mode: str = "random"  # "clustered" is harder and tests symmetry breaking more clearly.

    total_updates: int = 50000
    rollout_steps: int = 128
    ppo_epochs: int = 4
    minibatch_size: int = 512
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_coef: float = 0.20
    value_clip_coef: float = 0.20
    value_loss_coef: float = 0.50
    entropy_coef_start: float = 0.030
    entropy_coef_end: float = 0.006
    lr: float = 3e-4
    max_grad_norm: float = 0.50
    target_kl: float = 0.035

    hidden_dim: int = 96
    eval_interval: int = 25
    num_eval_episodes: int = 5
    seed: int = 7
    cuda: bool = True
    run_name: str = "masked_ippo_frontier"

    # Large-scale environment options (docs/large_scale/SPEC_LARGE_SCALE_ENV.md). The defaults reproduce the original 4-agent 50x30 setup.
    map_tiles_x: int = 1
    map_tiles_y: int = 1
    obs_mode: str = "map"  # "map" | "local"
    local_window: int = 33
    neighbor_obs: str = "all"  # "all" | "knn"
    knn_k: int = 8
    aux_obs: bool = False
    reward_preset: str = "legacy"
    fault_preset: str = "none"
    comm_preset: str = "ideal"
    reward_json: Optional[str] = None  # JSON object of RewardConfig fields laid over the preset
    fault_json: Optional[str] = None
    comm_json: Optional[str] = None
    execution_mode: str = "grid"  # "grid" | "kinematic"
    global_planner: str = "astar"  # the four below matter for execution_mode="kinematic" only
    local_planner: str = "orca"
    safety_filter: str = "cbf"  # "none" switches the filter off
    controller: str = "pid"
    robot_limits_json: Optional[str] = None  # RobotLimits (planners/types.py) overrides; kinematic mode only
    relay_policy: str = "none"  # "none" | "greedy_cds" (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md P3)
    map_manifest: Optional[str] = None  # opt-in external 2D maps; isolated launcher/notebook only
    env_variant: str = 'shared'  # shared | component | task_assignment (evaluation-only)
    delivery_mode: str = 'instant'
    transport_json: Optional[str] = None
    comm_range_m: Optional[float] = None  # converted per external map; None keeps comm_json cell units
    sensor_range_m: Optional[float] = None
    travel_distance_m: Optional[float] = None
    allow_inferred_map_resolution: bool = False
    task_json: Optional[str] = None
    allow_oracle_baseline: bool = False
    exploration_mechanism: str = "none"  # opt-in unvalidated UCB, Q mean-only or Q-free random tilt
    ensemble_size: int = 5
    ensemble_beta: float = 1.0
    exploration_strength_start: float = 1.0
    exploration_strength_end: float = 0.0
    exploration_actor_only_tail_updates: int = 0  # requested last N zero-bias updates; 0 = legacy endpoint only
    ensemble_lr: float = 3e-4
    ensemble_bootstrap_prob: float = 0.8
    exploration_boundary_kl: float = 0.035  # max exact reference-row KL; separate from PPO early stopping
    exploration_reference_size: int = 64
    exploration_diagnostics: bool = False  # record only; never feeds policy, Q loss or guard
    exploration_diagnostics_reference: Optional[str] = None  # never-fit validation obs/mask[/aux] NPZ
    ensemble_batch_size: int = 128  # Q fit AND no-grad inference chunks; independent of PPO minibatch
    ensemble_memory_budget_gib: float = 2.0  # Q-only allowance; not a total-VRAM/OOM guarantee
    ensemble_macs_budget: float = 2e12  # conservative per-update Q forward/backward MAC allowance


class RolloutBuffer:
    """Time-major rollout storage. ``aux`` stays empty when the environment has no auxiliary vector.

    ``active`` marks the (step, agent) rows that carry a learning signal: an agent that was ACTIVE when it chose its
    action. The others (failed agents) are kept so that shapes stay [T, N], but ``ppo_update`` leaves them out.
    """

    def __init__(self):
        self.obs = []
        self.masks = []
        self.actions = []
        self.log_probs = []
        self.values = []
        self.rewards = []
        self.dones = []
        self.aux = []
        self.active = []

    def __len__(self) -> int:
        return len(self.rewards)

    @property
    def agent_active(self) -> list:
        """The per-step flags under the name docs/large_scale/SPEC_LARGE_SCALE_ENV.md uses (``info["agent_active"]``); the same list as ``active``."""
        return self.active

    def append(self, obs, masks, actions, log_probs, values, rewards, done: bool, aux=None, active=None, *,
               agent_active=None) -> None:
        if agent_active is not None:  # ``agent_active`` is the spec's name for ``active``
            if active is not None and not np.array_equal(np.asarray(active, dtype=bool), np.asarray(agent_active, dtype=bool)):
                raise ValueError("active and agent_active name the same flags but were given different values")
            active = agent_active
        if (aux is None and self.aux) or (aux is not None and len(self.aux) != len(self.rewards)):
            raise ValueError("aux must be given at every step of a rollout or at none")
        self.obs.append(np.asarray(obs, dtype=np.float32))
        self.masks.append(np.asarray(masks, dtype=bool))
        self.actions.append(np.asarray(actions, dtype=np.int64))
        self.log_probs.append(np.asarray(log_probs, dtype=np.float32))
        self.values.append(np.asarray(values, dtype=np.float32))
        self.rewards.append(np.asarray(rewards, dtype=np.float32))
        self.dones.append(float(done))
        if aux is not None:
            self.aux.append(np.asarray(aux, dtype=np.float32))
        if active is None:
            active = np.ones(self.rewards[-1].shape[0], dtype=bool)
        self.active.append(np.asarray(active, dtype=bool))

    def active_array(self) -> np.ndarray:
        """``bool[T, N]`` learning-signal mask (all True for a buffer that never recorded one)."""
        if len(self.active) == len(self.rewards):
            return np.stack(self.active)
        return np.ones((len(self.rewards), self.rewards[0].shape[0]), dtype=bool)


def check_run_name(run_name: Any) -> str:
    """``run_name`` prefixes the run directory and the log file, so it must be a usable, non-empty file name part."""
    if not isinstance(run_name, str) or not run_name.strip():
        raise ValueError(f"run_name must be a non-empty string, got {run_name!r}")
    bad = sorted({ch for ch in run_name if ch in _RUN_NAME_FORBIDDEN or ord(ch) < 32})
    if bad:
        raise ValueError(
            f"run_name {run_name!r} contains characters that cannot be part of a file name ({''.join(bad)!r}); it prefixes "
            f"the run directory and the log file, so path separators are not allowed"
        )
    return run_name


def setup_logging(run_name: str, cfg: Optional[PPOConfig] = None) -> Tuple[logging.Logger, str]:
    """Log to ``runs/<run_name>_<ts>/train.log`` and to ``logs/<shared name>/train.log``, where the shared name
    (``run_naming.run_name_for``: ``<ts>_<W>x<H>_<N>agents[_<run_name>]``) is the one ``model/`` and ``outputs/``
    use for the same run. ``cfg`` supplies the map size and agent count (PPOConfig defaults when omitted)."""
    check_run_name(run_name)  # before any directory exists
    os.makedirs("logs", exist_ok=True)
    os.makedirs("checkpoints", exist_ok=True)
    os.makedirs("runs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join("runs", f"{run_name}_{timestamp}")
    os.makedirs(run_dir, exist_ok=True)
    run_log_path = os.path.join(run_dir, "train.log")
    source = cfg if cfg is not None else PPOConfig(run_name=run_name)
    width, height = resolved_map_size(source)
    shared_dir = os.path.join("logs", run_name_for(
        timestamp, {"map_width": width, "map_height": height, "num_agents": source.num_agents}, run_name))
    os.makedirs(shared_dir, exist_ok=True)
    shared_log_path = os.path.join(shared_dir, "train.log")

    logger = logging.getLogger(_RUN_LOGGER_PREFIX + run_name)
    logger.setLevel(logging.INFO)
    close_logger(logger)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    for handler in (logging.FileHandler(run_log_path), logging.FileHandler(shared_log_path), logging.StreamHandler()):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.propagate = False
    return logger, run_dir


def close_logger(logger: logging.Logger) -> None:
    """Detach and close every handler (an open log file would otherwise stay locked on Windows)."""
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


class MetricWriter:
    """CSV/JSONL metric writer for later analysis.

    The text log remains human-readable, while metrics.csv is machine-readable.
    Each row is one training update or one evaluation point.
    """

    FIELDNAMES = [
        "mode", "update", "total_updates", "episode_count", "reward", "coverage", "steps",
        "new_free", "invalid_goals", "collisions", "policy_loss", "value_loss", "entropy",
        "approx_kl", "clip_frac", "entropy_coef", "lr", "best_eval_coverage", "best_eval_reward",
    ]

    def __init__(self, run_dir: str, cfg: PPOConfig):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "config.json").write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
        self.csv_path = self.run_dir / "metrics.csv"
        self.jsonl_path = self.run_dir / "metrics.jsonl"
        self._csv_file = self.csv_path.open("w", encoding="utf-8", newline="")
        self._jsonl_file = self.jsonl_path.open("w", encoding="utf-8")
        self._writer = csv.DictWriter(self._csv_file, fieldnames=self.FIELDNAMES)
        self._writer.writeheader()

    def write(self, row: Dict[str, object]) -> None:
        normalized = {key: row.get(key, "") for key in self.FIELDNAMES}
        self._writer.writerow(normalized)
        self._csv_file.flush()
        self._jsonl_file.write(json.dumps(normalized, ensure_ascii=False) + "\n")
        self._jsonl_file.flush()

    def close(self) -> None:
        self._csv_file.close()
        self._jsonl_file.close()


class FaultMetricsWriter:
    """``fault_metrics.jsonl`` next to ``metrics.csv``, written only for runs with faults or communication enabled.

    One line per training update (fault events of the rollout by ``cause/kind``, the share of (step, agent) samples PPO
    trained on, communication components) and one per evaluation (fault events per episode, outcomes, inactive robots at
    the end, episodes that reached the fault cap). ``metrics.csv`` keeps its original columns.
    """

    def __init__(self, run_dir: str):
        self.path = Path(run_dir) / "fault_metrics.jsonl"
        self._file = self.path.open("w", encoding="utf-8")

    def write(self, row: Dict[str, object]) -> None:
        self._file.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def count_fault_events(counts: Dict[str, int], info: Mapping[str, Any]) -> None:
    """Add ``info["fault_events"]`` to ``counts`` under ``"<cause>/<kind>"`` keys (e.g. ``"random/ACTUATOR_FAILED"``)."""
    for event in info.get("fault_events", ()):
        key = f"{event.get('cause', '?')}/{event.get('kind', '?')}"
        counts[key] = counts.get(key, 0) + 1


def format_fault_counts(counts: Mapping[str, float], digits: int = 0) -> str:
    return ", ".join(f"{key} {value:.{digits}f}" for key, value in sorted(counts.items())) or "none"


def fault_cap(fault: Optional[FaultConfig], num_agents: int) -> Optional[int]:
    """Robots the random/collision/wear faults may take down together (``max_failed_fraction``), or None without faults."""
    if fault is None or not fault.enabled:
        return None
    return int(np.floor(fault.max_failed_fraction * num_agents))


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True


# ==========================================
# Configuration -> environment
# ==========================================

def parse_map_tiles(text: str) -> Tuple[int, int]:
    """``"5x5"`` -> ``(5, 5)`` (tiles in x, tiles in y). Raises ``ValueError`` for anything else."""
    parts = str(text).lower().split("x")
    if len(parts) != 2 or not all(p.strip().isdigit() and int(p) >= 1 for p in parts):
        raise ValueError(f"map tiles must look like '5x5' (positive integers, tiles_x x tiles_y), got {text!r}")
    return int(parts[0]), int(parts[1])


def _json_overrides(value: Any, option: str) -> Optional[Dict[str, Any]]:
    """The mapping a ``--*-json`` option carries: ``None`` for an unset option, ``ValueError`` for anything but an object."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, Mapping):
        return dict(value)
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{option} is not valid JSON ({exc}): {value!r}") from None
    if not isinstance(parsed, dict):
        raise ValueError(f"{option} must be a JSON object mapping field names to values, got {type(parsed).__name__}: {value!r}")
    return parsed


def resolved_map_size(cfg: PPOConfig) -> Tuple[int, int]:
    """``(width, height)`` of the map: the tile grid times the 50x30 base tile.

    ``cfg.map_width/height`` may be left at the PPOConfig defaults (meaning "derive it from the tiles") or match the tile
    grid; any other value contradicts ``map_tiles_x/y`` and is refused.
    """
    if cfg.map_manifest is not None:
        from sim2d.external_maps import read_map_plan
        records = read_map_plan(cfg.map_manifest)
        shapes = [r['shape_hw'] for side in ('train', 'validation') for r in records[side]]
        return max(s[1] for s in shapes), max(s[0] for s in shapes)  # allocation envelope for run naming
    tiles = (cfg.map_tiles_x, cfg.map_tiles_y)
    for name, value in (("map_tiles_x", tiles[0]), ("map_tiles_y", tiles[1])):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or int(value) < 1:
            raise ValueError(f"{name} must be a positive integer, got {value!r}")
    height, width = tiled_shape((int(tiles[0]), int(tiles[1])))
    if cfg.map_width not in (width, _DEFAULT_MAP_WIDTH) or cfg.map_height not in (height, _DEFAULT_MAP_HEIGHT):
        raise ValueError(
            f"map_width x map_height = {cfg.map_width}x{cfg.map_height} does not match map_tiles "
            f"{tiles[0]}x{tiles[1]} (that is {width}x{height} cells); leave map_width/map_height at their defaults"
        )
    return width, height


def _env_configs(cfg: PPOConfig, warn: bool = True):
    """``(reward_config, fault_config | None, comm_config)`` from the presets with the JSON overrides laid over them."""
    reward = _presets.reward_preset(cfg.reward_preset)
    reward_over = _json_overrides(cfg.reward_json, "reward_json")
    if reward_over is not None:
        try:
            reward = _presets.apply_overrides(reward, reward_over)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"reward_json: {exc}") from None

    fault = _presets.fault_preset(cfg.fault_preset)
    fault_over = _json_overrides(cfg.fault_json, "fault_json")
    if fault_over is not None:
        if fault is None:
            fault = FaultConfig(enabled=True)  # a fault_json on top of "none" is a request for those faults
        try:
            fault = _presets.apply_overrides(fault, fault_over)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"fault_json: {exc}") from None

    comm = _presets.comm_preset(cfg.comm_preset)
    comm_over = _json_overrides(cfg.comm_json, "comm_json")
    if comm_over is not None:
        try:
            comm = _presets.apply_overrides(comm, comm_over)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"comm_json: {exc}") from None
        if warn and not comm.enabled:
            logging.getLogger(__name__).warning(
                "comm_json changes a communication config that is disabled (comm_preset=%r); add \"enabled\": true or "
                "use comm_preset='mesh'", cfg.comm_preset,
            )
    return reward, fault, comm


def _execution_config(cfg: PPOConfig):
    from planners.types import RobotLimits  # only the kinematic backend needs the whole planning stack
    from sim2d.execution import ExecutionConfig

    safety = None if str(cfg.safety_filter).lower() in ("none", "") else cfg.safety_filter
    limits_over = _json_overrides(cfg.robot_limits_json, "robot_limits_json")
    limits = RobotLimits()
    if limits_over is not None:
        try:
            limits = _presets.apply_overrides(limits, limits_over)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"robot_limits_json: {exc}") from None
    return ExecutionConfig(
        global_planner=cfg.global_planner,
        local_planner=cfg.local_planner,
        safety_filter=safety,
        controller=cfg.controller,
        seed=cfg.seed,
        limits=limits,
    )


def resolve_transport_config(cfg: PPOConfig):
    """Validate opt-in transport settings and return effective transport fields, if used."""
    from sim2d.comm import TransportConfig
    if cfg.delivery_mode not in ('instant', 'transport'):
        raise ValueError("delivery_mode must be instant or transport")
    if cfg.transport_json is not None and cfg.delivery_mode != 'transport':
        raise ValueError("transport_json requires delivery_mode=transport")
    if cfg.delivery_mode == 'instant':
        return None
    if cfg.env_variant != 'component':
        raise ValueError("delivery_mode=transport requires env_variant=component")
    _, _, comm = _env_configs(cfg, warn=False)
    if comm.enabled is not True:
        raise ValueError("delivery_mode=transport requires comm.enabled=true")
    try:
        values = {} if cfg.transport_json is None else json.loads(cfg.transport_json)
    except (TypeError, ValueError) as exc:
        raise ValueError("transport_json must be a JSON object") from exc
    if not isinstance(values, dict):
        raise ValueError("transport_json must be a JSON object")
    valid = set(TransportConfig.__dataclass_fields__)
    if set(values) - valid:
        raise ValueError(f"unknown transport_json fields: {sorted(set(values) - valid)}")
    integers = {'queue_capacity_bytes', 'mtu', 'max_retries', 'seed'}
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"transport_json {name} must be numeric")
        if name in integers and not isinstance(value, int):
            raise ValueError(f"transport_json {name} must be an integer")
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError(f"transport_json {name} must be finite")
    if values.get('seed', 0) < 0:
        raise ValueError("transport_json seed must be nonnegative")
    return TransportConfig(**values)


def make_env(cfg: PPOConfig, *, evaluation: bool = False, episode_log=None) -> MultiAgentExplorationEnv:
    from sim2d.research_environments import validate_environment_options
    validate_environment_options(cfg)
    transport = resolve_transport_config(cfg)
    width, height = resolved_map_size(cfg)
    reward, fault, comm = _env_configs(cfg)
    execution_config = _execution_config(cfg) if cfg.execution_mode == "kinematic" else None
    kwargs = dict(
        num_agents=cfg.num_agents,
        map_width=width,
        map_height=height,
        map_tiles=(cfg.map_tiles_x, cfg.map_tiles_y),
        max_episode_steps=cfg.max_episode_steps,
        target_coverage=cfg.target_coverage,
        spawn_mode=cfg.spawn_mode,
        reward_config=reward,
        obs_mode=cfg.obs_mode,
        local_window=cfg.local_window,
        neighbor_obs=cfg.neighbor_obs,
        knn_k=cfg.knn_k,
        aux_obs=cfg.aux_obs,
        fault_config=fault,
        comm_config=comm,
        execution_mode=cfg.execution_mode,
        execution_config=execution_config,
        relay_policy=_relay_policy_instance(cfg.relay_policy),
    )
    if cfg.env_variant == 'component' and cfg.delivery_mode == 'transport':
        kwargs.update(delivery_mode=cfg.delivery_mode, transport_config=transport)
    if cfg.map_manifest is not None:
        from sim2d.external_maps import EpisodeMapEnv
        from sim2d.research_environments import task_settings
        for key in ('map_width', 'map_height', 'map_tiles'):
            kwargs.pop(key)
        return EpisodeMapEnv(cfg.map_manifest, 'validation' if evaluation else 'train', kwargs,
                             variant=cfg.env_variant, task=task_settings(cfg) if cfg.env_variant == 'task_assignment' else None,
                             comm_range_m=cfg.comm_range_m, allow_inferred=cfg.allow_inferred_map_resolution,
                             sensor_range_m=cfg.sensor_range_m,travel_distance_m=cfg.travel_distance_m,episode_log=episode_log)
    if any(v is not None for v in (cfg.comm_range_m,cfg.sensor_range_m,cfg.travel_distance_m)):
        raise ValueError('meter ranges require an external map manifest')
    if cfg.env_variant == 'shared': return MultiAgentExplorationEnv(**kwargs)
    from sim2d.research_environments import make_variant_env, task_settings
    return make_variant_env(cfg.env_variant, kwargs, task_settings(cfg) if cfg.env_variant == 'task_assignment' else None)


def policy_input_size(env: MultiAgentExplorationEnv) -> Tuple[int, int]:
    """``(width, height)`` of the policy input: the whole map in map mode, the local window in local mode."""
    if env.obs_mode == "local":
        return env.local_window, env.local_window
    return env.map_width, env.map_height


def build_model(env: MultiAgentExplorationEnv, cfg: PPOConfig) -> MARLActorCriticMasked:
    width, height = policy_input_size(env)
    return MARLActorCriticMasked(width, height, cfg.hidden_dim, aux_dim=env.aux_dim)


# ==========================================
# Startup validation, memory estimate, summary
# ==========================================

def estimate_rollout_memory(cfg: PPOConfig) -> Dict[str, float]:
    """Bytes (and GiB) the rollout buffer holds: float32 observations, bool masks, float32 aux, per-step scalars.

    ``ppo_update`` stacks the lists into arrays, roughly doubling observation storage.
    This is buffer storage only, NOT total VRAM. Actor, optimizer, autograd and
    optional Q costs are separate; Q has its own conservative startup gate.
    """
    steps, agents = int(cfg.rollout_steps), int(cfg.num_agents)
    if cfg.obs_mode == "local":
        obs_cells = mask_cells = int(cfg.local_window) ** 2
    else:
        width, height = resolved_map_size(cfg)
        obs_cells = mask_cells = width * height
    aux_dim = _knn.aux_dim(cfg.knn_k) if cfg.aux_obs else 0
    obs = steps * agents * _OBS_CHANNELS * obs_cells * 4
    masks = steps * agents * mask_cells
    aux = steps * agents * aux_dim * 4
    scalars = steps * agents * (8 + 4 + 4 + 4 + 1)  # actions, log-probs, values, rewards, active flags
    total = obs + masks + aux + scalars
    return {
        "obs_bytes": float(obs), "mask_bytes": float(masks), "aux_bytes": float(aux), "total_bytes": float(total),
        "obs_gib": obs / _GIB, "mask_gib": masks / _GIB, "aux_gib": aux / _GIB, "total_gib": total / _GIB,
        "cells_per_agent": float(obs_cells), "aux_dim": float(aux_dim),
    }


def validate_config(cfg: PPOConfig) -> Dict[str, float]:
    """Check a configuration before anything is created; returns the rollout memory estimate.

    Raises ``ValueError`` (``KeyError`` for an unknown preset name) with a message that names the offending option.
    Refuses a rollout whose buffer estimate (observations, masks, aux, per-step scalars) exceeds ``ROLLOUT_LIMIT_GIB``,
    in map and local mode alike; a map-mode rollout whose observations alone exceed it is always over.
    """
    if cfg.exploration_mechanism != "none":
        from sim2d.training_exploration import validate_exploration
        validate_exploration(cfg)
    check_run_name(cfg.run_name)
    from sim2d.research_environments import validate_environment_options
    validate_environment_options(cfg)
    resolve_transport_config(cfg)
    if cfg.map_manifest is not None:
        if cfg.obs_mode != 'local' or cfg.execution_mode != 'grid' or (cfg.map_tiles_x, cfg.map_tiles_y) != (1, 1):
            raise ValueError('external maps require local observations, grid execution, and default map_tiles')
    validate_num_agents(cfg.num_agents)
    for name, allowed in (("obs_mode", OBS_MODES), ("neighbor_obs", NEIGHBOR_OBS_MODES), ("execution_mode", EXECUTION_MODES),
                          ("relay_policy", RELAY_POLICIES)):
        if getattr(cfg, name) not in allowed:
            raise ValueError(f"{name} must be one of {allowed}, got {getattr(cfg, name)!r}")
    for name in ("total_updates", "rollout_steps", "ppo_epochs", "minibatch_size", "hidden_dim", "eval_interval",
                 "max_episode_steps", "knn_k"):
        value = getattr(cfg, name)
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or int(value) < 1:
            raise ValueError(f"{name} must be a positive integer, got {value!r}")
    if isinstance(cfg.num_eval_episodes, bool) or int(cfg.num_eval_episodes) < 0:
        raise ValueError(f"num_eval_episodes must be a non-negative integer, got {cfg.num_eval_episodes!r}")
    if cfg.hidden_dim % 8:
        raise ValueError(f"hidden_dim must be a multiple of 8 (the network uses 8 GroupNorm groups), got {cfg.hidden_dim}")
    window = cfg.local_window
    if isinstance(window, bool) or not isinstance(window, (int, np.integer)) or int(window) < 1 or int(window) % 2 == 0:
        raise ValueError(f"local_window must be a positive odd integer, got {window!r}")
    resolved_map_size(cfg)
    _env_configs(cfg, warn=False)  # unknown preset names and bad JSON surface here, before any directory exists
    if cfg.execution_mode == "kinematic":
        _check_stack_names(cfg)
        _execution_config(cfg)  # bad robot_limits_json surfaces here, before any directory exists

    memory = estimate_rollout_memory(cfg)
    if memory["total_gib"] > ROLLOUT_LIMIT_GIB:
        if cfg.obs_mode == "map":
            width, height = resolved_map_size(cfg)
            where = f"map-mode rollout for {cfg.num_agents} agents on a {width}x{height} map"
            hint = "use obs_mode='local' or fewer agents / rollout steps"
        else:
            where = f"local-mode rollout for {cfg.num_agents} agents with a {cfg.local_window}x{cfg.local_window} window"
            hint = "use a smaller local_window or fewer agents / rollout steps"
        raise ValueError(
            f"the {where} would need ~{memory['total_gib']:.1f} GiB of rollout buffer (observations "
            f"{memory['obs_gib']:.1f} GiB; limit {ROLLOUT_LIMIT_GIB:g} GiB) with {cfg.rollout_steps} rollout steps; {hint}"
        )
    if cfg.exploration_mechanism != "none":
        from sim2d.training_exploration import validate_ensemble_cost
        validate_ensemble_cost(cfg, int(memory["aux_dim"]))
    return memory


def _check_stack_names(cfg: PPOConfig) -> None:
    import controllers
    import planners
    import safety

    safety_names = list(safety.available_safety_filters()) + ["none"]
    for kind, name, table in (
        ("global planner", cfg.global_planner, planners.available_global_planners()),
        ("local planner", cfg.local_planner, planners.available_local_planners()),
        ("safety filter", cfg.safety_filter, safety_names),
        ("controller", cfg.controller, controllers.available_controllers()),
    ):
        if name not in table:
            raise ValueError(f"unknown {kind} {name!r}; available: {sorted(table)}")


def _format_bytes(num: float) -> str:
    for unit, size in (("GiB", _GIB), ("MiB", 1024 ** 2), ("KiB", 1024)):
        if num >= size:
            return f"{num / size:.2f} {unit}"
    return f"{int(num)} B"


def format_config_summary(cfg: PPOConfig, env: MultiAgentExplorationEnv, memory: Optional[Mapping[str, float]] = None) -> str:
    """Multi-line description of what is about to run (agent ids, map, observation, presets, execution, memory)."""
    memory = estimate_rollout_memory(cfg) if memory is None else memory
    width, height = policy_input_size(env)
    ids = env.agent_ids
    obs_line = f"observation   : {env.obs_mode}"
    if env.obs_mode == "local":
        obs_line += f" (window {env.local_window})"
    obs_line += f", neighbours={env.neighbor_obs}, knn_k={env.knn_k}, aux_dim={env.aux_dim}"
    presets_line = (f"presets       : reward={cfg.reward_preset}, fault={cfg.fault_preset}, comm={cfg.comm_preset}, "
                     f"relay={cfg.relay_policy}")
    overrides = [f"{key}={value}" for key, value in
                 (("reward_json", cfg.reward_json), ("fault_json", cfg.fault_json), ("comm_json", cfg.comm_json),
                  ("robot_limits_json", cfg.robot_limits_json)) if value]
    if overrides:
        presets_line += " (" + ", ".join(overrides) + ")"
    execution = f"execution     : {env.execution_mode}"
    if env.execution_mode == "kinematic":
        execution += (f" (global={cfg.global_planner}, local={cfg.local_planner}, safety={cfg.safety_filter}, "
                      f"controller={cfg.controller})")
    return "\n".join([
        f"agents        : {env.num_agents} ({ids[0]} .. {ids[-1]})",
        (f"map           : {env.map_width}x{env.map_height} cells, external native raster (varies per episode)"
         if cfg.map_manifest is not None else
         f"map           : {env.map_width}x{env.map_height} cells, tiles {env.map_tiles[0]}x{env.map_tiles[1]}"),
        obs_line,
        f"policy input  : {width}x{height}, action grid {env.action_width}x{env.action_height}, aux_dim={env.aux_dim}",
        presets_line,
        execution,
        f"rollout memory: ~{_format_bytes(memory['total_bytes'])} for {cfg.rollout_steps} steps (obs "
        f"{_format_bytes(memory['obs_bytes'])}, masks {_format_bytes(memory['mask_bytes'])}, aux "
        f"{_format_bytes(memory['aux_bytes'])}); ppo_update peaks at about 2x the observations",
    ])


# ==========================================
# Rollout and PPO
# ==========================================

def flat_to_xy(actions: np.ndarray, width: int) -> List[Tuple[int, int]]:
    return [(int(a) % width, int(a) // width) for a in actions]


def _fault_agent_index(event: Mapping[str, Any]) -> int:
    if "agent_index" in event:
        return int(event["agent_index"])
    return parse_agent_id(str(event["agent_id"]))


# Fault causes raised while or after the decision was carried out: a collision breakdown, and wear escalation from wall
# ("wall") or robot-robot ("agent") contacts. Every other cause (random, scheduled, manual) fires at the start of the step.
POST_MOVE_FAULT_CAUSES = frozenset({"collision", "wall", "agent"})


def acting_mask(active_before: np.ndarray, next_info: Mapping[str, Any]) -> np.ndarray:
    """Which agents' decisions the environment actually executed in a step (``bool[N]``).

    ``active_before`` is ``info["agent_active"]`` of the observation the agent acted on. An agent that a scheduled, random
    or manual fault took down at the start of the step had its action ignored and earned nothing, so it is not a sample of
    its policy. A collision breakdown or a wear escalation happens during or after the move: the decision was executed,
    earned its reward and stays in (the agent is inactive from the next step on, which ``compute_gae`` treats as terminal).
    An unknown cause is treated as start-of-step, the conservative choice.
    """
    acted = np.array(active_before, dtype=bool, copy=True)
    for event in next_info.get("fault_events", ()):
        if event.get("cause") not in POST_MOVE_FAULT_CAUSES:
            acted[_fault_agent_index(event)] = False
    return acted


def select_actions(model, obs: np.ndarray, mask: np.ndarray, device: torch.device, aux: Optional[np.ndarray] = None,
                   exploration=None):
    if exploration is not None:
        return exploration.select_actions(model, obs, mask, device, aux)
    obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
    mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
    aux_t = None if aux is None else torch.as_tensor(aux, dtype=torch.float32, device=device)
    with torch.no_grad():
        logits, values = model(obs_t, mask_t, aux_t) if aux_t is not None else model(obs_t, mask_t)
        dist = torch.distributions.Categorical(logits=logits)
        actions = dist.sample()
        log_probs = dist.log_prob(actions)
    return actions.cpu().numpy(), log_probs.cpu().numpy(), values.squeeze(-1).cpu().numpy()


def compute_gae(buffer: RolloutBuffer, last_values: np.ndarray, cfg: PPOConfig, device: torch.device,
                last_active: Optional[np.ndarray] = None):
    """Generalised advantage estimation over a [T, N] rollout.

    With every agent active this is the plain recursion. A failed agent earns nothing and learns nothing afterwards, so a
    transition into a state where the agent is no longer active (``buffer.active`` of the next step, ``last_active`` for
    the bootstrap state) is treated as terminal for that agent instead of bootstrapping from a value nobody trains.
    """
    rewards = torch.as_tensor(np.stack(buffer.rewards), dtype=torch.float32, device=device)
    values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device)
    dones = torch.as_tensor(np.asarray(buffer.dones), dtype=torch.float32, device=device)
    last_values_t = torch.as_tensor(last_values, dtype=torch.float32, device=device)
    T, N = rewards.shape
    active = torch.as_tensor(buffer.active_array(), dtype=torch.float32, device=device)
    if last_active is None:
        last_active_t = torch.ones(N, dtype=torch.float32, device=device)
    else:
        last_active_t = torch.as_tensor(np.asarray(last_active, dtype=np.float32), device=device)
    advantages = torch.zeros((T, N), dtype=torch.float32, device=device)
    last_gae = torch.zeros(N, dtype=torch.float32, device=device)
    for t in reversed(range(T)):
        next_value = last_values_t if t == T - 1 else values[t + 1]
        next_active = last_active_t if t == T - 1 else active[t + 1]
        nonterminal = (1.0 - dones[t]) * next_active
        delta = rewards[t] + cfg.gamma * next_value * nonterminal - values[t]
        last_gae = delta + cfg.gamma * cfg.gae_lambda * nonterminal * last_gae
        advantages[t] = last_gae
    returns = advantages + values
    return advantages, returns


def ppo_update(model, optimizer, buffer: RolloutBuffer, advantages, returns, cfg: PPOConfig, device: torch.device, update_idx: int,
               exploration=None):
    T = len(buffer.rewards)
    n_agents = buffer.rewards[0].shape[0]
    batch_size = T * n_agents
    b_obs_np = np.stack(buffer.obs)
    b_obs = torch.as_tensor(b_obs_np, dtype=torch.float32, device=device).reshape(batch_size, *b_obs_np.shape[2:])
    b_masks = torch.as_tensor(np.stack(buffer.masks), dtype=torch.bool, device=device).reshape(batch_size, -1)
    b_actions = torch.as_tensor(np.stack(buffer.actions), dtype=torch.long, device=device).reshape(batch_size)
    b_old_log_probs = torch.as_tensor(np.stack(buffer.log_probs), dtype=torch.float32, device=device).reshape(batch_size)
    b_old_values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device).reshape(batch_size)
    b_active = torch.as_tensor(buffer.active_array(), dtype=torch.bool, device=device).reshape(batch_size)
    b_adv = advantages.reshape(batch_size)
    b_returns = returns.reshape(batch_size)

    use_aux = getattr(model, "aux_dim", 0) > 0
    b_aux = None
    if use_aux:
        if not buffer.aux:
            raise ValueError(f"the model expects an aux input (aux_dim={model.aux_dim}) but the rollout buffer holds none")
        b_aux_np = np.stack(buffer.aux)
        b_aux = torch.as_tensor(b_aux_np, dtype=torch.float32, device=device).reshape(batch_size, -1)

    frac = 1.0 - (update_idx - 1.0) / max(1.0, float(cfg.total_updates))
    entropy_coef = cfg.entropy_coef_end + (cfg.entropy_coef_start - cfg.entropy_coef_end) * frac
    lr_now = cfg.lr * max(0.10, frac)
    for group in optimizer.param_groups:
        group["lr"] = lr_now

    # Failed agents are dropped before anything is computed: they take no part in the advantage statistics, the loss or
    # the minibatches. With every agent active this is arange(batch_size), the original behaviour.
    active_idx = torch.nonzero(b_active, as_tuple=False).squeeze(1)
    n_active = int(active_idx.numel())
    active_frac = n_active / float(batch_size)
    if n_active == 0:
        return {
            "policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0, "clip_frac": 0.0,
            "entropy_coef": float(entropy_coef), "lr": float(lr_now), "active_frac": active_frac,
        }
    adv_active = b_adv[active_idx]
    b_adv = (b_adv - adv_active.mean()) / (adv_active.std(unbiased=False) + 1e-8)

    approx_kls, clip_fracs, pi_losses, vf_losses, entropies = [], [], [], [], []
    for _ in range(cfg.ppo_epochs):
        perm = active_idx[torch.randperm(n_active, device=device)]
        early_stop = False
        for start in range(0, n_active, cfg.minibatch_size):
            mb_idx = perm[start:start + cfg.minibatch_size]
            if use_aux:
                logits, new_values = model(b_obs[mb_idx], b_masks[mb_idx], b_aux[mb_idx])
            else:
                logits, new_values = model(b_obs[mb_idx], b_masks[mb_idx])
            if exploration is not None:
                logits = logits + exploration.bias(b_obs[mb_idx], b_masks[mb_idx],
                                                    None if b_aux is None else b_aux[mb_idx])
            new_values = new_values.squeeze(-1)
            dist = torch.distributions.Categorical(logits=logits)
            new_log_probs = dist.log_prob(b_actions[mb_idx])
            entropy = dist.entropy().mean()

            log_ratio = new_log_probs - b_old_log_probs[mb_idx]
            ratio = torch.exp(log_ratio)
            unclipped = -b_adv[mb_idx] * ratio
            clipped = -b_adv[mb_idx] * torch.clamp(ratio, 1.0 - cfg.clip_coef, 1.0 + cfg.clip_coef)
            policy_loss = torch.max(unclipped, clipped).mean()

            value_pred_clipped = b_old_values[mb_idx] + torch.clamp(new_values - b_old_values[mb_idx], -cfg.value_clip_coef, cfg.value_clip_coef)
            value_loss_unclipped = (new_values - b_returns[mb_idx]).pow(2)
            value_loss_clipped = (value_pred_clipped - b_returns[mb_idx]).pow(2)
            value_loss = 0.5 * torch.max(value_loss_unclipped, value_loss_clipped).mean()

            loss = policy_loss + cfg.value_loss_coef * value_loss - entropy_coef * entropy
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
            optimizer.step()

            with torch.no_grad():
                approx_kl = ((ratio - 1.0) - log_ratio).mean().item()
                clip_frac = ((ratio - 1.0).abs() > cfg.clip_coef).float().mean().item()
                approx_kls.append(approx_kl)
                clip_fracs.append(clip_frac)
                pi_losses.append(policy_loss.item())
                vf_losses.append(value_loss.item())
                entropies.append(entropy.item())
                if approx_kl > cfg.target_kl:
                    early_stop = True
        if early_stop:
            break

    return {
        "policy_loss": float(np.mean(pi_losses)) if pi_losses else 0.0,
        "value_loss": float(np.mean(vf_losses)) if vf_losses else 0.0,
        "entropy": float(np.mean(entropies)) if entropies else 0.0,
        "approx_kl": float(np.mean(approx_kls)) if approx_kls else 0.0,
        "clip_frac": float(np.mean(clip_fracs)) if clip_fracs else 0.0,
        "entropy_coef": float(entropy_coef),
        "lr": float(lr_now),
        "active_frac": active_frac,
    }


def evaluate(env: MultiAgentExplorationEnv, model: MARLActorCriticMasked, cfg: PPOConfig, device: torch.device,
             extra: Optional[Dict[str, Any]] = None):
    """Greedy evaluation over ``cfg.num_eval_episodes`` fixed seeds. Returns the mean reward / coverage / steps /
    invalid goals / collisions. When ``extra`` is a dict it is filled with the fault and communication view of the same
    episodes: ``fault_events`` (total per ``cause/kind``), ``outcomes`` (success / fleet_lost / truncated counts),
    ``non_active_end`` (inactive robots at each episode's end) and ``comm_components`` / ``comm_largest_fraction`` (means
    over the evaluated steps, only when ``info["comm"]`` is reported)."""
    model.eval()
    use_aux = getattr(model, "aux_dim", 0) > 0
    rewards_all, coverages, steps_all, invalids, collisions = [], [], [], [], []
    fault_events: Dict[str, int] = {}
    outcomes = {"success": 0, "fleet_lost": 0, "truncated": 0}
    non_active_end: List[int] = []
    comm_components: List[float] = []
    comm_largest: List[float] = []
    with torch.no_grad():
        for ep in range(cfg.num_eval_episodes):
            obs, info = env.reset(seed=cfg.seed + 10_000 + ep)
            mask = info["action_mask"]
            aux = info.get("aux") if use_aux else None
            total_reward, total_invalid, total_collisions = 0.0, 0, 0
            final_coverage = float(info["coverage"])
            terminated = False
            for step in range(cfg.max_episode_steps):
                obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
                mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
                if use_aux:
                    logits, _ = model(obs_t, mask_t, torch.as_tensor(aux, dtype=torch.float32, device=device))
                else:
                    logits, _ = model(obs_t, mask_t)
                actions = torch.argmax(logits, dim=-1).cpu().numpy()
                obs, rewards, terminated, truncated, info = env.step(flat_to_xy(actions, env.action_width))
                mask = info["action_mask"]
                aux = info.get("aux") if use_aux else None
                total_reward += float(np.mean(rewards))
                total_invalid += int(info["invalid_goals"])
                total_collisions += int(info["collisions"])
                final_coverage = float(info["coverage"])
                if extra is not None:
                    count_fault_events(fault_events, info)
                    comm = info.get("comm")
                    if comm:
                        comm_components.append(float(comm["num_components"]))
                        comm_largest.append(float(comm["largest_fraction"]))
                if terminated or truncated:
                    break
            rewards_all.append(total_reward)
            coverages.append(final_coverage)
            steps_all.append(step + 1)
            invalids.append(total_invalid)
            collisions.append(total_collisions)
            if extra is not None:
                outcome = "success" if terminated else ("fleet_lost" if info.get("fleet_lost", False) else "truncated")
                outcomes[outcome] += 1
                counts = info.get("fault_counts", {})
                non_active_end.append(int(env.num_agents - int(counts.get("ACTIVE", env.num_agents))))
    model.train()
    if extra is not None:
        extra.update({"fault_events": fault_events, "outcomes": outcomes, "non_active_end": non_active_end})
        if comm_components:
            extra.update({"comm_components": float(np.mean(comm_components)),
                          "comm_largest_fraction": float(np.mean(comm_largest))})
    if not rewards_all:  # num_eval_episodes = 0
        return {"reward": 0.0, "coverage": 0.0, "steps": 0.0, "invalid_goals": 0.0, "collisions": 0.0}
    return {
        "reward": float(np.mean(rewards_all)),
        "coverage": float(np.mean(coverages)),
        "steps": float(np.mean(steps_all)),
        "invalid_goals": float(np.mean(invalids)),
        "collisions": float(np.mean(collisions)),
    }


def train(cfg: PPOConfig) -> None:
    memory = validate_config(cfg)  # before any directory or log file is created
    from sim2d.research_environments import validate_training_contract
    validate_training_contract(cfg)
    if cfg.map_manifest is not None:
        from sim2d.external_training import assert_isolated_training
        assert_isolated_training(cfg)
    logger, run_dir = setup_logging(cfg.run_name, cfg)
    metrics = MetricWriter(run_dir, cfg)
    _, fault_config, comm_config = _env_configs(cfg, warn=False)
    fault_metrics = (FaultMetricsWriter(run_dir)
                     if (fault_config is not None and fault_config.enabled) or comm_config.enabled else None)
    cap = fault_cap(fault_config, cfg.num_agents)
    try:
        set_seed(cfg.seed)
        device = torch.device("cuda" if cfg.cuda and torch.cuda.is_available() else "cpu")
        logger.info("=== Masked Frontier IPPO for Decentralized Active SLAM ===")
        logger.info(json.dumps(asdict(cfg), indent=2, ensure_ascii=False))
        logger.info("device=%s", device)
        logger.info("run_dir=%s", run_dir)

        env = make_env(cfg)
        eval_env = make_env(cfg, evaluation=True) if cfg.map_manifest is not None else make_env(cfg)
        logger.info("configuration summary\n%s", format_config_summary(cfg, env, memory))
        obs, info = env.reset(seed=cfg.seed)
        mask = info["action_mask"]
        aux = info.get("aux")
        active = np.asarray(info["agent_active"], dtype=bool)
        model = build_model(env, cfg).to(device)
        optimizer = optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)
        exploration = None
        if cfg.exploration_mechanism != "none":
            from sim2d.training_exploration import build_exploration, validate_ensemble_cost
            logger.info("%s Q-only preflight=%s", cfg.exploration_mechanism,
                        json.dumps(validate_ensemble_cost(cfg, env.aux_dim)))
            exploration = build_exploration(cfg, env.aux_dim, device)
            exploration.log_schedule(logger)
        diagnostics = None if exploration is None else exploration.diagnostics
        diagnostic_map = None if diagnostics is None else diagnostics.map_identity(env)

        best_eval_coverage = -1.0
        best_eval_reward = -float("inf")
        running_rewards, running_coverages = [], []
        current_ep_reward = 0.0

        for update in range(1, cfg.total_updates + 1):
            buffer = RolloutBuffer()
            if diagnostics is not None:
                diagnostics.begin_update(update)
            rollout_invalids = rollout_collisions = rollout_new_free = 0
            rollout_faults: Dict[str, int] = {}
            rollout_comm_components: List[float] = []
            rollout_comm_largest: List[float] = []
            for _ in range(cfg.rollout_steps):
                if exploration is None:
                    actions, log_probs, values = select_actions(model, obs, mask, device, aux)
                else:
                    if diagnostics is not None:
                        diagnostics.collection_active = active
                    actions, log_probs, values = select_actions(model, obs, mask, device, aux, exploration=exploration)
                next_obs, rewards, terminated, truncated, next_info = env.step(flat_to_xy(actions, env.action_width))
                done = bool(terminated or truncated)
                buffer.append(obs, mask, actions, log_probs, values, rewards, done, aux=aux, active=acting_mask(active, next_info))
                if diagnostics is not None:
                    diagnostics.record_transition(len(actions), len(running_rewards),
                                                  diagnostic_map)
                    diagnostics.record_position_visits(diagnostic_map, env.agent_positions, next_info["agent_active"])
                current_ep_reward += float(np.mean(rewards))
                rollout_invalids += int(next_info["invalid_goals"])
                rollout_collisions += int(next_info["collisions"])
                rollout_new_free += int(next_info["new_free"])
                if fault_metrics is not None:
                    count_fault_events(rollout_faults, next_info)
                    comm = next_info.get("comm")
                    if comm:
                        rollout_comm_components.append(float(comm["num_components"]))
                        rollout_comm_largest.append(float(comm["largest_fraction"]))
                if done:
                    if diagnostics is not None:
                        diagnostics.record_episode(success=terminated,
                                                   timeout=truncated and not next_info.get("fleet_lost", False),
                                                   original_return=current_ep_reward)
                    running_rewards.append(current_ep_reward)
                    running_coverages.append(float(next_info["coverage"]))
                    current_ep_reward = 0.0
                    obs, info = env.reset()
                    if diagnostics is not None:
                        diagnostic_map = diagnostics.map_identity(env)
                    mask = info["action_mask"]
                    aux = info.get("aux")
                    active = np.asarray(info["agent_active"], dtype=bool)
                else:
                    obs = next_obs
                    mask = next_info["action_mask"]
                    aux = next_info.get("aux")
                    active = np.asarray(next_info["agent_active"], dtype=bool)

            with torch.no_grad():
                obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
                mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
                if aux is not None:
                    _, last_values_t = model(obs_t, mask_t, torch.as_tensor(aux, dtype=torch.float32, device=device))
                else:
                    _, last_values_t = model(obs_t, mask_t)
                last_values = last_values_t.squeeze(-1).cpu().numpy()
            advantages, returns = compute_gae(buffer, last_values, cfg, device, last_active=active)
            if diagnostics is not None:
                diagnostics.record_advantages(advantages, buffer.active_array())
            if exploration is None:
                stats = ppo_update(model, optimizer, buffer, advantages, returns, cfg, device, update)
            else:
                stats = ppo_update(model, optimizer, buffer, advantages, returns, cfg, device, update,
                                   exploration=exploration)
                # Q and strength stay frozen throughout collection and PPO.
                # Guard the next boundary only after PPO, on fixed reference rows.
                exploration.record_completed_update(update, logger)
                q_stats = exploration.fit_guarded(model, buffer, returns, min(update + 1, cfg.total_updates))
                if diagnostics is not None:
                    diagnostics.record_update(q_stats)
                logger.info("%s update=%d strength=%.6f q_stats=%s", cfg.exploration_mechanism, update, exploration.strength,
                            json.dumps(q_stats, sort_keys=True))

            recent_reward = float(np.mean(running_rewards[-10:])) if running_rewards else current_ep_reward
            recent_coverage = float(np.mean(running_coverages[-10:])) if running_coverages else float(info.get("coverage", 0.0))
            metrics.write({
                "mode": "train",
                "update": update,
                "total_updates": cfg.total_updates,
                "episode_count": len(running_rewards),
                "reward": recent_reward,
                "coverage": recent_coverage,
                "new_free": rollout_new_free,
                "invalid_goals": rollout_invalids,
                "collisions": rollout_collisions,
                "policy_loss": stats["policy_loss"],
                "value_loss": stats["value_loss"],
                "entropy": stats["entropy"],
                "approx_kl": stats["approx_kl"],
                "clip_frac": stats["clip_frac"],
                "entropy_coef": stats["entropy_coef"],
                "lr": stats["lr"],
                "best_eval_coverage": best_eval_coverage,
                "best_eval_reward": best_eval_reward,
            })

            comm_row: Dict[str, float] = {}
            if rollout_comm_components:
                comm_row = {"comm_components": float(np.mean(rollout_comm_components)),
                            "comm_largest_fraction": float(np.mean(rollout_comm_largest))}
            if fault_metrics is not None:
                fault_metrics.write({"mode": "train", "update": update, "fault_events": rollout_faults,
                                     "active_frac": stats["active_frac"], **comm_row})

            if update % 5 == 0:
                logger.info(
                    "Train | Upd %4d/%4d | epR %.2f | cov %.3f | newFree %3d | invalid %2d | coll %2d | pi %.4f | vf %.4f | ent %.3f | kl %.4f | clip %.3f | lr %.2e | act %.2f",
                    update, cfg.total_updates, recent_reward, recent_coverage, rollout_new_free, rollout_invalids, rollout_collisions,
                    stats["policy_loss"], stats["value_loss"], stats["entropy"], stats["approx_kl"], stats["clip_frac"], stats["lr"],
                    stats["active_frac"],
                )
                if fault_metrics is not None:
                    logger.info(
                        "Faults | Upd %4d | events %s | act %.3f%s", update, format_fault_counts(rollout_faults),
                        stats["active_frac"],
                        (f" | comm components {comm_row['comm_components']:.1f} largest {comm_row['comm_largest_fraction']:.2f}"
                         if comm_row else ""),
                    )

            if update % cfg.eval_interval == 0:
                eval_extra: Optional[Dict[str, Any]] = {} if fault_metrics is not None else None
                eval_stats = evaluate(eval_env, model, cfg, device, extra=eval_extra)
                if diagnostics is not None and cfg.num_eval_episodes > 0:
                    usefulness = diagnostics.record_actor_only_evaluation(update, eval_stats["reward"])
                    logger.info("exploration_usefulness=%s", json.dumps(usefulness, sort_keys=True))
                logger.info(
                    "Eval  | Upd %4d | reward %.2f | coverage %.3f | steps %.1f | invalid %.1f | coll %.1f",
                    update, eval_stats["reward"], eval_stats["coverage"], eval_stats["steps"], eval_stats["invalid_goals"], eval_stats["collisions"],
                )
                if fault_metrics is not None and eval_extra is not None:
                    n_eval = max(1, cfg.num_eval_episodes)
                    per_episode = {key: value / n_eval for key, value in eval_extra["fault_events"].items()}
                    non_active = eval_extra["non_active_end"]
                    cap_reached = sum(1 for k in non_active if cap is not None and cap > 0 and k >= cap)
                    fault_metrics.write({"mode": "eval", "update": update, "episodes": cfg.num_eval_episodes,
                                         "fault_events_per_episode": per_episode, "outcomes": eval_extra["outcomes"],
                                         "non_active_end": non_active, "fault_cap": cap, "cap_reached_episodes": cap_reached,
                                         **{k: eval_extra[k] for k in ("comm_components", "comm_largest_fraction") if k in eval_extra}})
                    logger.info(
                        "EvalFaults | Upd %4d | faults/ep %.2f (%s) | success %d/%d | fleet_lost %d | non_active_end %.2f | cap_reached %d",
                        update, sum(per_episode.values()), format_fault_counts(per_episode, 2),
                        eval_extra["outcomes"]["success"], cfg.num_eval_episodes, eval_extra["outcomes"]["fleet_lost"],
                        float(np.mean(non_active)) if non_active else 0.0, cap_reached,
                    )
                metrics.write({
                    "mode": "eval",
                    "update": update,
                    "total_updates": cfg.total_updates,
                    "episode_count": len(running_rewards),
                    "reward": eval_stats["reward"],
                    "coverage": eval_stats["coverage"],
                    "steps": eval_stats["steps"],
                    "invalid_goals": eval_stats["invalid_goals"],
                    "collisions": eval_stats["collisions"],
                    "best_eval_coverage": best_eval_coverage,
                    "best_eval_reward": best_eval_reward,
                })
                improved = (eval_stats["coverage"] > best_eval_coverage) or (
                    np.isclose(eval_stats["coverage"], best_eval_coverage) and eval_stats["reward"] > best_eval_reward
                )
                if improved:
                    best_eval_coverage = eval_stats["coverage"]
                    best_eval_reward = eval_stats["reward"]
                    save_path = os.path.join("checkpoints", "best_masked_ippo_frontier.pth")
                    torch.save({"model_state_dict": model.state_dict(), "config": asdict(cfg), "eval_stats": eval_stats,
                                **({"exploration_state_dict": exploration.state_dict()} if exploration is not None else {})}, save_path)
                    logger.info("*** Best model saved: %s | coverage %.3f reward %.2f ***", save_path, best_eval_coverage, best_eval_reward)

        torch.save({"model_state_dict": model.state_dict(), "config": asdict(cfg),
                    **({"exploration_state_dict": exploration.state_dict()} if exploration is not None else {})},
                   os.path.join("checkpoints", "last_masked_ippo_frontier.pth"))
    finally:
        metrics.close()
        if fault_metrics is not None:
            fault_metrics.close()
        close_logger(logger)


# ==========================================
# Command line
# ==========================================

def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer, got {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"expected a positive integer, got {value}")
    return value


def _num_agents(text: str) -> int:
    try:
        return validate_num_agents(int(text))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _run_name(text: str) -> str:
    try:
        return check_run_name(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _map_tiles(text: str) -> Tuple[int, int]:
    try:
        return parse_map_tiles(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def _json_object(option: str):
    def convert(text: str) -> str:
        try:
            _json_overrides(text, option)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None
        return text
    return convert


def build_parser() -> argparse.ArgumentParser:
    d = PPOConfig
    parser = argparse.ArgumentParser(description="Masked frontier IPPO training (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 9).")
    parser.add_argument("--total-updates", type=int, default=d.total_updates)
    parser.add_argument("--exploration-mechanism", choices=["none", "ensemble_ucb", "mean_only", "random_tilt"],
                        default=d.exploration_mechanism)
    parser.add_argument("--ensemble-size", type=_positive_int, default=d.ensemble_size)
    parser.add_argument("--ensemble-beta", type=float, default=d.ensemble_beta)
    parser.add_argument("--exploration-strength-start", type=float, default=d.exploration_strength_start)
    parser.add_argument("--exploration-strength-end", type=float, default=d.exploration_strength_end)
    parser.add_argument("--exploration-actor-only-tail-updates", type=int,
                        default=d.exploration_actor_only_tail_updates,
                        help="Request last N updates at zero bias; KL guard may delay zero; 0 keeps legacy endpoint")
    parser.add_argument("--ensemble-lr", type=float, default=d.ensemble_lr)
    parser.add_argument("--ensemble-bootstrap-prob", type=float, default=d.ensemble_bootstrap_prob)
    parser.add_argument("--exploration-boundary-kl", type=float, default=d.exploration_boundary_kl)
    parser.add_argument("--exploration-reference-size", type=_positive_int, default=d.exploration_reference_size)
    parser.add_argument("--exploration-diagnostics", action="store_true", default=d.exploration_diagnostics,
                        help="Record diagnostics only; no effect on learning, bias or guard")
    parser.add_argument("--exploration-diagnostics-reference", default=d.exploration_diagnostics_reference,
                        help="Never-fit validation reference NPZ with obs/mask and optional aux; no test/OOD")
    parser.add_argument("--ensemble-batch-size", type=_positive_int, default=d.ensemble_batch_size)
    parser.add_argument("--ensemble-memory-budget-gib", type=float, default=d.ensemble_memory_budget_gib)
    parser.add_argument("--ensemble-macs-budget", type=float, default=d.ensemble_macs_budget)
    parser.add_argument("--rollout-steps", type=int, default=d.rollout_steps)
    parser.add_argument("--eval-interval", type=int, default=d.eval_interval)
    parser.add_argument("--seed", type=int, default=d.seed)
    parser.add_argument("--spawn-mode", choices=["random", "clustered"], default=d.spawn_mode)
    parser.add_argument("--no-cuda", action="store_true")
    parser.add_argument("--run-name", type=_run_name, default=d.run_name,
                        help="prefix of the run directory and the log file (no path separators)")

    parser.add_argument("--num-agents", type=_num_agents, default=d.num_agents, help=f"fleet size, 1..{MAX_AGENTS}")
    parser.add_argument("--map-tiles", type=_map_tiles, default=(d.map_tiles_x, d.map_tiles_y), metavar="TXxTY",
                        help="tiles of the 50x30 base map (neighbours share a wall), e.g. 5x5 for 246x146")
    parser.add_argument("--obs-mode", choices=list(OBS_MODES), default=d.obs_mode)
    parser.add_argument("--local-window", type=_positive_int, default=d.local_window, help="odd crop size for --obs-mode local")
    parser.add_argument("--neighbor-obs", choices=list(NEIGHBOR_OBS_MODES), default=d.neighbor_obs)
    parser.add_argument("--knn-k", type=_positive_int, default=d.knn_k)
    parser.add_argument("--aux-obs", action="store_true", help="feed the KNN / self-state vector to the policy")
    parser.add_argument("--reward-preset", choices=list(_presets.REWARD_PRESET_NAMES), default=d.reward_preset)
    parser.add_argument("--fault-preset", choices=list(_presets.FAULT_PRESET_NAMES), default=d.fault_preset)
    parser.add_argument("--comm-preset", choices=list(_presets.COMM_PRESET_NAMES), default=d.comm_preset)
    parser.add_argument("--reward-json", type=_json_object("--reward-json"), default=d.reward_json,
                        help='RewardConfig overrides, e.g. \'{"collision_wall_penalty": -1.5}\'')
    parser.add_argument("--fault-json", type=_json_object("--fault-json"), default=d.fault_json,
                        help='FaultConfig overrides, e.g. \'{"schedule": [[10, 3, "shutdown"]]}\'')
    parser.add_argument("--env-variant", choices=["shared", "component", "task_assignment"], default=d.env_variant)
    parser.add_argument("--delivery-mode", choices=["instant", "transport"], default=d.delivery_mode)
    parser.add_argument("--transport-json", type=_json_object("--transport-json"), default=d.transport_json)
    parser.add_argument("--comm-json", type=_json_object("--comm-json"), default=d.comm_json,
                        help='CommConfig overrides, e.g. \'{"comm_range": 20}\'')
    parser.add_argument("--minibatch-size", type=_positive_int, default=d.minibatch_size)
    parser.add_argument("--ppo-epochs", type=_positive_int, default=d.ppo_epochs)
    parser.add_argument("--hidden-dim", type=_positive_int, default=d.hidden_dim)
    parser.add_argument("--max-episode-steps", type=_positive_int, default=d.max_episode_steps)
    parser.add_argument("--num-eval-episodes", type=int, default=d.num_eval_episodes)

    parser.add_argument("--execution-mode", choices=list(EXECUTION_MODES), default=d.execution_mode)
    parser.add_argument("--global-planner", default=d.global_planner, help="kinematic mode: planners registry name")
    parser.add_argument("--local-planner", default=d.local_planner, help="kinematic mode: planners registry name")
    parser.add_argument("--safety-filter", default=d.safety_filter, help="kinematic mode: safety registry name or 'none'")
    parser.add_argument("--controller", default=d.controller, help="kinematic mode: controllers registry name")
    parser.add_argument("--robot-limits-json", type=_json_object("--robot-limits-json"), default=d.robot_limits_json,
                        help='RobotLimits overrides, e.g. \'{"v_max": 0.46, "radius": 0.164}\' (kinematic mode only)')
    parser.add_argument("--relay-policy", choices=list(RELAY_POLICIES), default=d.relay_policy,
                        help='"none": only hardware-forced (ACTUATOR_FAILED) relays. "greedy_cds": also assigns '
                             "healthy robots to extend the relay set into a connected dominating set")
    return parser


def parse_args(argv: Optional[Sequence[str]] = None) -> PPOConfig:
    args = build_parser().parse_args(argv)
    tiles_x, tiles_y = args.map_tiles
    return PPOConfig(
        exploration_mechanism=args.exploration_mechanism,
        ensemble_size=args.ensemble_size,
        ensemble_beta=args.ensemble_beta,
        exploration_strength_start=args.exploration_strength_start,
        exploration_strength_end=args.exploration_strength_end,
        exploration_actor_only_tail_updates=args.exploration_actor_only_tail_updates,
        ensemble_lr=args.ensemble_lr,
        ensemble_bootstrap_prob=args.ensemble_bootstrap_prob,
        exploration_boundary_kl=args.exploration_boundary_kl,
        exploration_reference_size=args.exploration_reference_size,
        exploration_diagnostics=args.exploration_diagnostics,
        exploration_diagnostics_reference=args.exploration_diagnostics_reference,
        ensemble_batch_size=args.ensemble_batch_size,
        ensemble_memory_budget_gib=args.ensemble_memory_budget_gib,
        ensemble_macs_budget=args.ensemble_macs_budget,
        num_agents=args.num_agents,
        map_width=tiled_shape((tiles_x, tiles_y))[1],
        map_height=tiled_shape((tiles_x, tiles_y))[0],
        max_episode_steps=args.max_episode_steps,
        spawn_mode=args.spawn_mode,
        total_updates=args.total_updates,
        rollout_steps=args.rollout_steps,
        ppo_epochs=args.ppo_epochs,
        minibatch_size=args.minibatch_size,
        hidden_dim=args.hidden_dim,
        eval_interval=args.eval_interval,
        num_eval_episodes=args.num_eval_episodes,
        seed=args.seed,
        cuda=not args.no_cuda,
        run_name=args.run_name,
        map_tiles_x=tiles_x,
        map_tiles_y=tiles_y,
        obs_mode=args.obs_mode,
        local_window=args.local_window,
        neighbor_obs=args.neighbor_obs,
        knn_k=args.knn_k,
        aux_obs=args.aux_obs,
        reward_preset=args.reward_preset,
        fault_preset=args.fault_preset,
        comm_preset=args.comm_preset,
        reward_json=args.reward_json,
        fault_json=args.fault_json,
        comm_json=args.comm_json,
        env_variant=args.env_variant,
        delivery_mode=args.delivery_mode,
        transport_json=args.transport_json,
        execution_mode=args.execution_mode,
        global_planner=args.global_planner,
        local_planner=args.local_planner,
        safety_filter=args.safety_filter,
        controller=args.controller,
        robot_limits_json=args.robot_limits_json,
        relay_policy=args.relay_policy,
    )


def main(argv: Optional[Sequence[str]] = None) -> None:
    train(parse_args(argv))


if __name__ == "__main__":
    main()
