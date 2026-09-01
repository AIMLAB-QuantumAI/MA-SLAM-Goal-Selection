"""Low-level continuous-control active-SLAM MARL task on the Deploy 3D world.

Registers ``Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0``. Entry points are strings, so this import is
cheap and Isaac-free; ``isaaclab`` is only imported when the env class is constructed.
"""
import gymnasium as gym

from . import agents

gym.register(
    id="Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0",
    entry_point=f"{__name__}.env:ActiveSlamLowLevelEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{__name__}.env_cfg:ActiveSlamLowLevelEnvCfg",
        "skrl_mappo_cfg_entry_point": f"{agents.__name__}:skrl_mappo_cfg.yaml",
        "skrl_ippo_cfg_entry_point": f"{agents.__name__}:skrl_ippo_cfg.yaml",
    },
)
