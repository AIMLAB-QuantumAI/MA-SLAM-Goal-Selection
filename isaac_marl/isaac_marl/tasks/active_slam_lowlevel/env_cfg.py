"""env_cfg.py — config for the low-level continuous-control active-SLAM MARL task.

Physical reality (robot fleet, lidar, speeds, spawns, coverage threshold) is pulled from the
canonical Deploy spec via ``shared_spec`` (run ``/spec-sync`` to verify). Task-design knobs (map
size, obs layout, reward weights) live here.
"""
from __future__ import annotations

from isaaclab.envs import DirectMARLEnvCfg
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.sim import PhysxCfg, SimulationCfg
from isaaclab.utils import configclass

from ... import shared_spec as S
from ...world_sdf import DEPLOY_WORLD_SDF

# ---- observation layout (per agent) ----
N_SCAN = 36          # downsampled lidar sectors fed to the policy
OBS_DIM = N_SCAN + 3 + 2 + 1 + 2   # scan | base lin/ang vel (3) | sin/cos heading | coverage | type one-hot
ACT_DIM = 2          # [v, w] base twist


@configclass
class ActiveSlamLowLevelEnvCfg(DirectMARLEnvCfg):
    """4-agent low-level continuous-control active SLAM on the Deploy (tesla_world_ketg_4) 3D world.

    Unlike the idealized goal-only Isaac task, the policy here outputs base velocity commands and
    Isaac physics + ray-cast LiDAR drive the SLAM/coverage loop. Deploy-faithful robot/sensor/world
    specs come from shared_spec / world_sdf.
    """

    # env
    decimation = 4
    episode_length_s = 120.0
    possible_agents = list(S.AGENTS)
    action_spaces = {a: ACT_DIM for a in S.AGENTS}
    observation_spaces = {a: OBS_DIM for a in S.AGENTS}
    state_space = len(S.AGENTS) * OBS_DIM + 1   # MAPPO shared state: all obs + global coverage

    # simulation
    sim: SimulationCfg = SimulationCfg(
        dt=1.0 / 60.0,
        render_interval=decimation,
        physx=PhysxCfg(),
    )
    # NOTE: the Deploy world is spawned once globally and shared by all envs (see env._setup_scene).
    # Per-env world replication is a TODO; keep num_envs modest until then.
    scene: InteractiveSceneCfg = InteractiveSceneCfg(num_envs=16, env_spacing=0.0, replicate_physics=False)

    # world (Deploy 3D world reconstruction)
    deploy_world_sdf: str = str(DEPLOY_WORLD_SDF)
    use_deploy_world: bool = True

    # occupancy / SLAM
    map_size: int = 256
    map_cell: float = S.CELL                 # 0.10 m (canonical)
    map_origin_xy: tuple[float, float] = (-13.0, -10.0)   # covers the tesla world bounds
    coverage_threshold: float = S.COVER_THRESH

    # lidar (per-type beam counts come from S.LIDAR; obs downsamples to N_SCAN sectors)
    n_scan: int = N_SCAN

    # rewards (active-SLAM coverage shaping; tune later)
    w_explore: float = 1.0     # reward per newly-revealed free cell (normalized)
    w_collision: float = 0.5
    w_time: float = 0.01
    w_velocity_cost: float = 0.001
    completion_bonus: float = 10.0
