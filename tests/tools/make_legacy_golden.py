"""Record deterministic trajectories of the legacy env (default arguments) into tests/data/legacy_env_golden.npz.

The recording was taken from the ``env.py`` that existed before the large-scale rework (unchanged since the initial
import). ``tests/test_env_legacy_equivalence.py`` replays the same scripted policy and asserts that the reworked env,
run with its default arguments, reproduces observations, masks, rewards, positions and info counters.

usage: python tests/tools/make_legacy_golden.py [path/to/legacy/env.py]
The default source is the frozen oracle tests/legacy_env_reference.py. Recording the reworked env.py would make the
equivalence test circular, so only regenerate from a legacy copy (``git show 5dacd05:env.py``).
"""
import hashlib
import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tests" / "data" / "legacy_env_golden.npz"

CONFIGS = [  # (tag, kwargs)
    ("n1_random", dict(num_agents=1, spawn_mode="random")),
    ("n2_random", dict(num_agents=2, spawn_mode="random")),
    ("n4_random", dict(num_agents=4, spawn_mode="random")),
    ("n4_clustered", dict(num_agents=4, spawn_mode="clustered")),
    ("n16_random", dict(num_agents=16, spawn_mode="random")),
    ("n16_clustered", dict(num_agents=16, spawn_mode="clustered")),
]
SEEDS = (0, 1, 2)
STEPS = 40


def digest(a: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def load_env_class(path: Path):
    spec = importlib.util.spec_from_file_location("legacy_env_module", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["legacy_env_module"] = module
    spec.loader.exec_module(module)
    return module.MultiAgentExplorationEnv


def scripted_actions(mask: np.ndarray, rng: np.random.Generator, width: int):
    """Deterministic policy: a uniformly random valid cell per agent, drawn from a private generator."""
    out = []
    for i in range(mask.shape[0]):
        flat = int(rng.choice(np.flatnonzero(mask[i])))
        out.append((flat % width, flat // width))
    return out


def record(env_cls) -> dict:
    data = {}
    for tag, kwargs in CONFIGS:
        for seed in SEEDS:
            key = f"{tag}_s{seed}"
            env = env_cls(**kwargs)
            obs, info = env.reset(seed=seed)
            rng = np.random.default_rng(1000 + seed)
            rec = {k: [] for k in ("rewards", "positions", "coverage", "counters", "terminated", "truncated")}
            obs_digests, mask_digests = [digest(obs)], [digest(info["action_mask"])]
            positions0 = env.agent_positions.copy()
            for _ in range(STEPS):
                actions = scripted_actions(info["action_mask"], rng, env.map_width)
                obs, rewards, terminated, truncated, info = env.step(actions)
                rec["rewards"].append(rewards)
                rec["positions"].append(env.agent_positions.copy())
                rec["coverage"].append(info["coverage"])
                rec["counters"].append([info["invalid_goals"], info["collisions"], info["new_free"], info["new_obstacles"],
                                        info["explored_free"]])
                rec["terminated"].append(terminated)
                rec["truncated"].append(truncated)
                obs_digests.append(digest(obs))
                mask_digests.append(digest(info["action_mask"]))
                if terminated or truncated:
                    break
            data[f"{key}/positions0"] = positions0
            data[f"{key}/rewards"] = np.asarray(rec["rewards"], dtype=np.float32)
            data[f"{key}/positions"] = np.asarray(rec["positions"], dtype=np.int32)
            data[f"{key}/coverage"] = np.asarray(rec["coverage"], dtype=np.float64)
            data[f"{key}/counters"] = np.asarray(rec["counters"], dtype=np.int64)
            data[f"{key}/done"] = np.asarray([rec["terminated"], rec["truncated"]], dtype=bool)
            data[f"{key}/obs_digest"] = np.asarray(obs_digests)
            data[f"{key}/mask_digest"] = np.asarray(mask_digests)
    return data


if __name__ == "__main__":
    # Default to the frozen oracle: recording the reworked env.py would make the equivalence test circular.
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tests" / "legacy_env_reference.py"
    data = record(load_env_class(src))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, **data)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.1f} KB, {len(data)} arrays) from {src}")
