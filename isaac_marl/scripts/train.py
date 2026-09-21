"""train.py — train the low-level active-SLAM task via Isaac Lab's skrl runner.

Imports the isaac_marl package (registering the Gym task), then delegates to Isaac Lab's stock
skrl training script so all of its CLI args work unchanged.

    conda activate env_isaaclab
    pip install -e isaac_marl   # (once)
    python isaac_marl\\scripts\\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 ^
        --algorithm MAPPO --headless --num_envs 16

Requires local robot USDs (see ../isaac_marl/tasks/active_slam_lowlevel/robots.py and
../assets/README.md) — the Deploy world itself needs no assets.
"""
import os
import runpy
import sys
from pathlib import Path

import h5py  # noqa: F401  must load before Kit boots: isaaclab_tasks pulls it in transitively via
# isaaclab.utils.datasets, and Kit's own bundled DLLs shadow h5py's if h5py loads after Kit starts
# (DLL load failed while importing _errors), silently disabling the isaaclab_tasks extension.

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import isaac_marl  # noqa: F401,E402  (registers Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0)

ISAACLAB = Path(os.environ.get("ISAACLAB_PATH", r"C:\IsaacLab"))
skrl_train = ISAACLAB / "scripts" / "reinforcement_learning" / "skrl" / "train.py"
if not skrl_train.exists():
    raise FileNotFoundError(
        f"Isaac Lab skrl train.py not found at {skrl_train}. Set ISAACLAB_PATH to your Isaac Lab root."
    )

if "--task" not in sys.argv:
    sys.argv += ["--task", "Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0"]

runpy.run_path(str(skrl_train), run_name="__main__")
