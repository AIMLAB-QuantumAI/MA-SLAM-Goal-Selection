"""Experiment settings for 01_train_2d_ippo.ipynb: validation, memory estimate and the ``train.py`` command line.

Keeping this logic out of the notebook cells makes it testable (tests/test_notebook_train_settings.py) and keeps the
cells short. Nothing here starts a run; :meth:`TrainSettings.to_args` only builds the argument list.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field, replace
from typing import Optional

MAX_AGENTS = 128
BASE_TILE = (50, 30)  # width, height of the built-in map tile
OBS_MODES = ("map", "local")
NEIGHBOR_OBS = ("all", "knn")
EXECUTION_MODES = ("grid", "kinematic")
SPAWN_MODES = ("random", "clustered")
MAP_OBS_LIMIT_GIB = 8.0  # train.py refuses map-mode rollouts above this estimate


# Quick-start scale presets. Large runs use the local (cropped) observation because the map observation of every agent
# would need 92 MB per step for 128 agents on the 246x146 map (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4).
_LEGACY = dict(map_tiles=(1, 1), obs_mode="map", neighbor_obs="all", aux_obs=False, reward_preset="legacy")
_LARGE = dict(map_tiles=(5, 5), obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True, reward_preset="v2")
SCALE_PRESETS = {
    "legacy_4": dict(_LEGACY, num_agents=4),
    "legacy_16": dict(_LEGACY, num_agents=16),
    "legacy_64": dict(_LEGACY, num_agents=64),
    "legacy_128": dict(_LEGACY, num_agents=128),
    "large_4": dict(_LARGE, num_agents=4),
    "large_16": dict(_LARGE, num_agents=16),
    "large_64": dict(_LARGE, num_agents=64),
    "large_128": dict(_LARGE, num_agents=128),
    "resilient_128": dict(_LARGE, num_agents=128, fault_preset="mixed", comm_preset="mesh"),
}

# RobotLimits (planners/types.py) overrides for a LoCoBot-grounded "realistic" kinematic run -- opt-in only, no
# scale preset sets this. planners/RobotLimits has no declared cell-to-meter scale of its own (the default
# v_max=4.0 cells/s / radius=0.35 cells are a generic abstraction, unconnected to any real robot -- confirmed via
# docs/large_scale/SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md sect.2). Using this preset therefore means adopting an
# explicit assumption this project did not have before: 1 cell = 1 meter (chosen for simplicity on 2026-09-29 as a
# starting point, not derived from any spec). Under that scale:
#   v_max  = 0.460 m/s  (Interbotix/iRobot Create3 real top speed, docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md
#            sect.1, 2nd-hand source; safety margin removed (2026-09-29 decision) -- see deploy/marl/marl_explore/config.py)
#   radius = 0.164 m    (Create3 chassis collision radius, same doc sect.2, 1st-party URDF)
#   w_max  = 2 * v_max / track_width = 2*0.460/0.233 (differential-drive geometry, track_width from
#            docs/equipment/LoCoBot/SPEC_MASS_SIMULATION.md sect.8) -- a calculated estimate, not a spec value
#            (iRobot never publishes a Create3 spin-rate spec)
#   a_max / alpha_max: no real acceleration spec exists either (motor torque/current is undocumented). Kept at the
#            same ratio to v_max/w_max as the sim's generic defaults (a_max/v_max=2.0, alpha_max/w_max=4.0) rather
#            than inventing new absolute numbers -- an explicit modeling choice, not a hardware figure.
# CAUTION: switching a run to this preset changes the effective map scale and top speed by ~4-9x relative to the
# generic defaults every existing checkpoint/preset was trained under -- episode length (max_episode_steps) and
# rollout sizing need separate re-tuning before this is usable for actual training. Not wired into any
# SCALE_PRESETS entry on purpose, so no existing preset changes behavior.
REALISTIC_LOCOBOT_LIMITS = {
    "v_max": 0.460,
    "radius": 0.164,
    "w_max": 2 * 0.460 / 0.233,
    "a_max": 0.460 * 2.0,
    "alpha_max": (2 * 0.460 / 0.233) * 4.0,
}


def describe_options() -> str:
    """Names accepted by the settings that come from registries in the repository (needs the repo root on sys.path)."""
    lines = []
    try:
        import controllers
        import planners
        import safety
        lines += [f"global planners : {planners.available_global_planners()}",
                  f"local planners  : {planners.available_local_planners()}",
                  f"safety filters  : {safety.available_safety_filters()}",
                  f"controllers     : {controllers.available_controllers()}"]
    except ImportError as exc:
        lines.append(f"(stack registries not importable: {exc})")
    lines.append(f"scale presets   : {sorted(SCALE_PRESETS)}")
    try:
        from sim2d import presets
        for kind in ("reward", "fault", "comm"):
            names = getattr(presets, f"available_{kind}_presets", lambda: None)()
            if names is not None:
                lines.append(f"{kind} presets".ljust(16) + f": {names}")
    except ImportError:
        lines.append("(sim2d.presets not available yet)")
    return "\n".join(lines)


def _agent_id(index: int) -> str:
    return f"agent_{index + 1:03d}"


@dataclass
class TrainSettings:
    """Every knob of a training run. ``None`` means "use the train.py default" and is not passed on the command line."""

    # scale
    num_agents: int = 4
    map_tiles: tuple = (1, 1)
    obs_mode: str = "map"
    local_window: int = 33
    neighbor_obs: str = "all"
    knn_k: int = 8
    aux_obs: bool = False
    # faults, communication, rewards (preset names from sim2d.presets plus optional field overrides)
    fault_preset: str = "none"
    fault_overrides: Optional[dict] = None
    comm_preset: str = "ideal"
    comm_overrides: Optional[dict] = None
    reward_preset: str = "legacy"
    reward_overrides: Optional[dict] = None
    # execution backend and the hierarchical stack (used when execution_mode == "kinematic")
    execution_mode: str = "grid"
    global_planner: str = "astar"
    local_planner: str = "orca"
    safety_filter: str = "cbf"
    controller: str = "pid"
    robot_limits_overrides: Optional[dict] = None  # RobotLimits field overrides (see REALISTIC_LOCOBOT_LIMITS); kinematic only
    # PPO
    total_updates: Optional[int] = None
    rollout_steps: Optional[int] = None
    minibatch_size: Optional[int] = None
    ppo_epochs: Optional[int] = None
    hidden_dim: Optional[int] = None
    eval_interval: Optional[int] = None
    num_eval_episodes: Optional[int] = None
    max_episode_steps: Optional[int] = None
    seed: Optional[int] = None
    spawn_mode: str = "random"
    run_name: Optional[str] = None
    no_cuda: bool = False
    extra_args: list = field(default_factory=list)

    @classmethod
    def from_preset(cls, name: str, **overrides) -> "TrainSettings":
        """Start from a named scale preset (see ``SCALE_PRESETS``) and override any field."""
        try:
            base = dict(SCALE_PRESETS[name])
        except KeyError:
            raise KeyError(f"unknown scale preset {name!r}; available: {sorted(SCALE_PRESETS)}") from None
        base.update(overrides)
        return cls(**base)

    # ---- derived -------------------------------------------------------------------------------------------------
    @property
    def map_size(self) -> tuple:
        # neighbouring tiles share one border wall (sim2d/maps.py::tiled_shape): n tiles of b cells are n*(b-1)+1 cells
        return (BASE_TILE[0] - 1) * int(self.map_tiles[0]) + 1, (BASE_TILE[1] - 1) * int(self.map_tiles[1]) + 1

    @property
    def action_width(self) -> int:
        return int(self.local_window) if self.obs_mode == "local" else self.map_size[0]

    def agent_ids(self, head: int = 3, tail: int = 2) -> str:
        n = int(self.num_agents)
        if n <= head + tail:
            return ", ".join(_agent_id(i) for i in range(n))
        return ", ".join(_agent_id(i) for i in range(head)) + ", ..., " + ", ".join(_agent_id(i) for i in range(n - tail, n))

    # ---- validation ----------------------------------------------------------------------------------------------
    def validate(self) -> "TrainSettings":
        """Raise ``ValueError`` with a clear message for an invalid combination; returns ``self`` for chaining."""
        n = self.num_agents
        if isinstance(n, bool) or not isinstance(n, int) or not (1 <= n <= MAX_AGENTS):
            raise ValueError(f"num_agents must be an integer in 1..{MAX_AGENTS}, got {n!r}")
        if len(self.map_tiles) != 2 or any(isinstance(t, bool) or not isinstance(t, int) or t < 1 for t in self.map_tiles):
            raise ValueError(f"map_tiles must be two positive integers (tiles_x, tiles_y), got {self.map_tiles!r}")
        for name, value, allowed in (("obs_mode", self.obs_mode, OBS_MODES), ("neighbor_obs", self.neighbor_obs, NEIGHBOR_OBS),
                                     ("execution_mode", self.execution_mode, EXECUTION_MODES), ("spawn_mode", self.spawn_mode, SPAWN_MODES)):
            if value not in allowed:
                raise ValueError(f"{name} must be one of {allowed}, got {value!r}")
        if self.obs_mode == "local" and (self.local_window < 9 or self.local_window % 2 == 0):
            raise ValueError(f"local_window must be odd and >= 9, got {self.local_window}")
        if not (0 <= self.knn_k <= 32):
            raise ValueError(f"knn_k must be in 0..32, got {self.knn_k}")
        if self.aux_obs and self.neighbor_obs == "all" and self.knn_k == 0:
            raise ValueError("aux_obs needs knn_k >= 1 or neighbor_obs='knn'")
        for name in ("total_updates", "rollout_steps", "minibatch_size", "ppo_epochs", "hidden_dim", "eval_interval",
                     "num_eval_episodes", "max_episode_steps"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
                raise ValueError(f"{name} must be a positive integer or None, got {value!r}")
        if self.seed is not None and (isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0):
            raise ValueError(f"seed must be a non-negative integer or None, got {self.seed!r}")
        if self.hidden_dim is not None and self.hidden_dim % 8:
            raise ValueError(f"hidden_dim must be a multiple of 8 (GroupNorm groups), got {self.hidden_dim}")
        self._check_names()
        memory = self.estimate_rollout_memory()
        if self.obs_mode == "map" and memory["obs_gib"] > MAP_OBS_LIMIT_GIB:
            raise ValueError(
                f"map-mode rollout observations need ~{memory['obs_gib']:.1f} GiB (limit {MAP_OBS_LIMIT_GIB:g} GiB) for "
                f"{n} agents on a {self.map_size[0]}x{self.map_size[1]} map; use obs_mode='local' or fewer agents/rollout steps")
        return self

    def _check_names(self) -> None:
        """Check preset / registry names against the repository (skipped with a warning if a module is not importable)."""
        try:
            from sim2d import presets
        except ImportError:
            print("warning: sim2d.presets not importable; preset names were not checked", file=sys.stderr)
            presets = None
        if presets is not None:
            presets.reward_preset(self.reward_preset)
            presets.fault_preset(self.fault_preset)
            presets.comm_preset(self.comm_preset)
        if self.execution_mode == "kinematic":
            import controllers
            import planners
            import safety
            for kind, name, table in (("global planner", self.global_planner, planners.available_global_planners()),
                                      ("local planner", self.local_planner, planners.available_local_planners()),
                                      ("safety filter", self.safety_filter, safety.available_safety_filters()),
                                      ("controller", self.controller, controllers.available_controllers())):
                if name not in table:
                    raise ValueError(f"unknown {kind} {name!r}; available: {table}")

    # ---- memory --------------------------------------------------------------------------------------------------
    def estimate_rollout_memory(self) -> dict:
        """Rollout buffer estimate in GiB: float32 observations and bool masks for ``rollout_steps`` steps of all agents."""
        steps = self.rollout_steps if self.rollout_steps is not None else 128
        if self.obs_mode == "local":
            cells = int(self.local_window) ** 2
        else:
            cells = self.map_size[0] * self.map_size[1]
        obs = steps * int(self.num_agents) * 5 * cells * 4
        mask = steps * int(self.num_agents) * cells
        gib = 1024 ** 3
        return {"obs_gib": obs / gib, "mask_gib": mask / gib, "total_gib": (obs + mask) / gib, "cells_per_agent": cells}

    # ---- command line --------------------------------------------------------------------------------------------
    def to_args(self) -> list:
        """String arguments for ``train.py`` (see docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 9), ready for
        ``subprocess.run(["python", "train.py"] + settings.to_args())`` without a caller-side ``str()`` pass.
        ``None`` fields keep the train.py default."""
        args: list = ["--num-agents", self.num_agents, "--map-tiles", f"{self.map_tiles[0]}x{self.map_tiles[1]}",
                      "--obs-mode", self.obs_mode, "--neighbor-obs", self.neighbor_obs, "--knn-k", self.knn_k,
                      "--reward-preset", self.reward_preset, "--fault-preset", self.fault_preset,
                      "--comm-preset", self.comm_preset, "--execution-mode", self.execution_mode,
                      "--spawn-mode", self.spawn_mode]
        if self.obs_mode == "local":
            args += ["--local-window", self.local_window]
        if self.aux_obs:
            args.append("--aux-obs")
        for flag, overrides in (("--reward-json", self.reward_overrides), ("--fault-json", self.fault_overrides),
                                ("--comm-json", self.comm_overrides)):
            if overrides:
                args += [flag, json.dumps(overrides, separators=(",", ":"))]
        if self.execution_mode == "kinematic":
            args += ["--global-planner", self.global_planner, "--local-planner", self.local_planner,
                     "--safety-filter", self.safety_filter, "--controller", self.controller]
            if self.robot_limits_overrides:
                args += ["--robot-limits-json", json.dumps(self.robot_limits_overrides, separators=(",", ":"))]
        for flag, value in (("--total-updates", self.total_updates), ("--rollout-steps", self.rollout_steps),
                            ("--minibatch-size", self.minibatch_size), ("--ppo-epochs", self.ppo_epochs),
                            ("--hidden-dim", self.hidden_dim), ("--eval-interval", self.eval_interval),
                            ("--num-eval-episodes", self.num_eval_episodes), ("--max-episode-steps", self.max_episode_steps),
                            ("--seed", self.seed), ("--run-name", self.run_name)):
            if value is not None:
                args += [flag, value]
        if self.no_cuda:
            args.append("--no-cuda")
        return [str(a) for a in args + list(self.extra_args)]

    def smoke(self) -> "TrainSettings":
        """A copy that runs 2 updates with a tiny rollout: checks the whole pipeline, not learning."""
        return replace(
            self, total_updates=2, eval_interval=1, num_eval_episodes=1,
            rollout_steps=min(self.rollout_steps or 8, 8),
            minibatch_size=min(self.minibatch_size or 16, 16),
            ppo_epochs=1,
            max_episode_steps=min(self.max_episode_steps or 30, 30),
        )

    # ---- reporting -----------------------------------------------------------------------------------------------
    def summary(self) -> str:
        w, h = self.map_size
        mem = self.estimate_rollout_memory()
        lines = [
            f"agents        : {self.num_agents}  ({self.agent_ids()})",
            f"map           : {self.map_tiles[0]}x{self.map_tiles[1]} tiles -> {w}x{h} cells",
            f"observation   : {self.obs_mode}" + (f" (window {self.local_window})" if self.obs_mode == "local" else "")
            + f", neighbours={self.neighbor_obs}, knn_k={self.knn_k}, aux_obs={self.aux_obs}",
            f"action space  : {self.action_width} x {self.local_window if self.obs_mode == 'local' else h} cells per agent",
            f"presets       : reward={self.reward_preset}, fault={self.fault_preset}, comm={self.comm_preset}",
            f"execution     : {self.execution_mode}"
            + (f" (global={self.global_planner}, local={self.local_planner}, safety={self.safety_filter}, controller={self.controller})"
               + (f", robot_limits={self.robot_limits_overrides}" if self.robot_limits_overrides else "")
               if self.execution_mode == "kinematic" else ""),
            f"rollout memory: ~{mem['total_gib']:.2f} GiB ({mem['cells_per_agent']} cells/agent, "
            f"{self.rollout_steps if self.rollout_steps is not None else 'default'} steps)",
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["map_tiles"] = list(self.map_tiles)
        return d
