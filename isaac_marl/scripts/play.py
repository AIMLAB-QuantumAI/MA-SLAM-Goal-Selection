"""play.py — roll out a trained low-level active-SLAM checkpoint via Isaac Lab's skrl runner.

    conda activate env_isaaclab
    python isaac_marl\\scripts\\play.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 ^
        --algorithm MAPPO --num_envs 1 --checkpoint <path>
"""
import os
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import isaac_marl  # noqa: F401,E402  (registers the task)

ISAACLAB = Path(os.environ.get("ISAACLAB_PATH", r"C:\IsaacLab"))
skrl_play = ISAACLAB / "scripts" / "reinforcement_learning" / "skrl" / "play.py"
if not skrl_play.exists():
    raise FileNotFoundError(
        f"Isaac Lab skrl play.py not found at {skrl_play}. Set ISAACLAB_PATH to your Isaac Lab root."
    )

if "--task" not in sys.argv:
    sys.argv += ["--task", "Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0"]

runpy.run_path(str(skrl_play), run_name="__main__")
