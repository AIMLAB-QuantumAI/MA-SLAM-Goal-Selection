"""Headless episode-running logic shared by ``visualize_episode.py`` and ``scripts/compare_episodes.py``.

Split out of ``visualize_episode.py`` (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 2) so that a
headless sweep never has to import matplotlib just to reuse ``select_actions``/``decode_goal_xy``/
``resolve_checkpoint``: ``visualize_episode.py`` imports matplotlib at module scope (``matplotlib.use("Agg")``), and
that import cannot be avoided by only picking a few names out of it. This mirrors ``scripts/nb_utils.py``'s own
``resolve_checkpoint`` (deliberately reimplemented there, not imported from ``visualize_episode``, to stay
torch-free) -- keep heavy modules out of code that does not need them, rather than importing a light function out of
a heavy one.

Nothing here writes a plot, a PNG or a GIF. ``visualize_episode.py`` re-imports these names explicitly (not
``import *``) so it keeps working unchanged.
"""
from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from env import MultiAgentExplorationEnv
from model import MARLActorCriticMasked
from sim2d import kernels as _kernels
from train import PPOConfig, build_model, flat_to_xy, make_env

GridPos = Tuple[int, int]


def cfg_from_dict(raw: Dict[str, object]) -> PPOConfig:
    valid = {f.name for f in fields(PPOConfig)}
    kwargs = {k: v for k, v in raw.items() if k in valid}
    return PPOConfig(**kwargs)


def make_env_from_cfg(cfg: PPOConfig) -> MultiAgentExplorationEnv:
    """The exact environment train.py builds for ``cfg`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md): map tiling,
    obs_mode/local_window, KNN/aux, faults, comm and execution backend all come from the config, so a checkpoint
    trained with any of those enabled evaluates on the environment it was actually trained on, instead of silently
    falling back to the legacy 50x30 single-tile map."""
    return make_env(cfg)


def resolve_checkpoint(spec: str, checkpoints_dir: Path = Path("checkpoints")) -> Path:
    """A checkpoint path from ``spec``: an explicit path, or the shorthand ``"best"``/``"last"``, which picks the
    most recently modified ``checkpoints/{best,last}_*.pth``. train.py always writes under those two fixed names
    (backing up whatever was there before, see nb_utils.backup_checkpoints), so normally there is exactly one match
    for each; the glob only matters if checkpoints from more than one run_name coexist."""
    if spec in ("best", "last"):
        matches = sorted(Path(checkpoints_dir).glob(f"{spec}_*.pth"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not matches:
            raise FileNotFoundError(f"no {spec}_*.pth checkpoint under {checkpoints_dir}")
        return matches[0]
    return Path(spec)


def load_checkpoint(checkpoint_path: Path, device: torch.device) -> Tuple[Any, Dict[str, object], PPOConfig]:
    """The raw checkpoint object, its dict metadata (``{}`` for a bare state_dict checkpoint) and the ``PPOConfig``
    it was trained with (defaults if the checkpoint predates config snapshots)."""
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location=device)
    meta = checkpoint if isinstance(checkpoint, dict) else {}
    cfg = cfg_from_dict(meta["config"]) if "config" in meta else PPOConfig()
    return checkpoint, meta, cfg


def build_trained_model(env: MultiAgentExplorationEnv, cfg: PPOConfig, checkpoint: Any,
                         device: torch.device) -> MARLActorCriticMasked:
    """The policy network sized for ``env`` (map or local-window input, ``env.aux_dim`` auxiliary input -- the same
    shapes ``train.build_model`` used while training), with the checkpoint's weights loaded."""
    model = build_model(env, cfg).to(device)
    state = checkpoint.get("model_state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
    model.load_state_dict(state)
    model.eval()
    return model


def valid_random_actions(mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    actions = []
    for row in mask:
        candidates = np.flatnonzero(row)
        if len(candidates) == 0:
            actions.append(0)
        else:
            actions.append(int(rng.choice(candidates)))
    return np.asarray(actions, dtype=np.int64)


def flat_to_goal_xy(env: MultiAgentExplorationEnv, agent_id: int, flat: int) -> GridPos:
    """Global ``(x, y)`` goal cell for one agent's flat mask index: the map cell in map mode, or the crop cell
    shifted by that agent's position in local mode (mirrors ``env._decode_actions`` / ``sim2d.kernels.crop_to_global``
    -- the mask row is ``local_window**2`` cells centred on the agent there, not the whole map)."""
    if env.obs_mode == "local":
        x, y = _kernels.crop_to_global(env.agent_positions[agent_id], int(flat), env.local_window)
        return int(x), int(y)
    return int(flat) % env.map_width, int(flat) // env.map_width


def decode_goal_xy(env: MultiAgentExplorationEnv, action_flat: np.ndarray) -> List[GridPos]:
    """Global ``(x, y)`` goal cell for every agent's flat action index (batched ``flat_to_goal_xy``, for plotting /
    logging only -- ``env.step`` takes the raw flat indices directly and does this conversion itself internally)."""
    if env.obs_mode == "local":
        gx, gy = _kernels.crop_to_global(env.agent_positions, np.asarray(action_flat), env.local_window)
        return [(int(x), int(y)) for x, y in zip(gx, gy)]
    return flat_to_xy(action_flat, env.map_width)


def frontier_greedy_actions(env: MultiAgentExplorationEnv, mask: np.ndarray) -> np.ndarray:
    """Independent greedy frontier/viewpoint baseline.

    This deliberately does not mask teammate-selected goals. Each agent only uses
    the shared map, its current position, and current teammate positions through
    the same feasible mask definition exposed by the environment.
    """
    actions: List[int] = []
    for agent_id, row in enumerate(mask):
        candidates = np.flatnonzero(row)
        if len(candidates) == 0:
            actions.append(0)
            continue
        start = tuple(map(int, env.agent_positions[agent_id]))
        best_flat = int(candidates[0])
        best_score = -float("inf")
        # A full scan is fine for 50x30 maps and visualization use.
        for flat in candidates:
            goal = flat_to_goal_xy(env, agent_id, int(flat))
            gain = float(env._estimate_information_gain(goal))
            path = env._a_star(start, goal)
            distance = float(len(path) - 1) if len(path) > 1 else 0.0
            score = gain - 0.05 * distance
            if score > best_score:
                best_score = score
                best_flat = int(flat)
        actions.append(best_flat)
    return np.asarray(actions, dtype=np.int64)


def trained_actions(model: MARLActorCriticMasked, obs: np.ndarray, mask: np.ndarray, device: torch.device,
                     stochastic: bool, aux: Optional[np.ndarray] = None) -> np.ndarray:
    obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
    mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
    aux_t = torch.as_tensor(aux, dtype=torch.float32, device=device) if aux is not None else None
    with torch.no_grad():
        logits, _ = model(obs_t, mask_t, aux_t)
        if stochastic:
            dist = torch.distributions.Categorical(logits=logits)
            actions = dist.sample()
        else:
            actions = torch.argmax(logits, dim=-1)
    return actions.cpu().numpy().astype(np.int64)


def select_actions(
    policy: str,
    env: MultiAgentExplorationEnv,
    obs: np.ndarray,
    info: Dict[str, object],
    rng: np.random.Generator,
    model: Optional[MARLActorCriticMasked],
    device: torch.device,
    stochastic: bool,
) -> np.ndarray:
    mask = np.asarray(info["action_mask"], dtype=bool)
    if policy == "random":
        return valid_random_actions(mask, rng)
    if policy == "frontier":
        return frontier_greedy_actions(env, mask)
    if policy == "trained":
        if model is None:
            raise ValueError("policy='trained' requires a checkpoint/model")
        aux = info.get("aux") if getattr(model, "aux_dim", 0) > 0 else None
        return trained_actions(model, obs, mask, device, stochastic=stochastic, aux=aux)
    raise ValueError(f"Unknown policy: {policy}")


def path_after(env: MultiAgentExplorationEnv, start: GridPos, end: GridPos) -> List[GridPos]:
    """Cells crossed between ``start`` and ``end`` (excluding ``start``), for trajectory plotting.

    One decision can move an agent several cells (up to ``max_travel_per_decision``) along a winding A*-planned
    corridor; a plotted straight line between just the two endpoints can visually cut across a wall corner the
    agent actually walked around, even though ``env.step`` never lets a move land on an occupied cell (a wall move
    is rejected before it happens, see ``resolve_moves`` reason 1 in env.py). Re-planning after the step reproduces
    that corridor: newly revealed cells only ever add information (a cell known free stays free), so the path found
    during the decision is still valid on the post-step map, though a re-plan may pick an equally short alternate
    route where more than one exists -- immaterial for plotting, since either way it never crosses a wall.

    A start/end that ``_a_star`` cannot connect (map drift since the decision was made, or an unreachable pair)
    falls back to ``[end]`` (length 1) -- this is a *reconstruction failure*, not a genuinely 1-cell move; callers
    that need to tell the two apart (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 3.3) must detect
    it themselves (e.g. by checking whether ``start``/``end`` are adjacent when the returned path has length 1).
    """
    if start == end:
        return []
    path = env._a_star(start, end)
    return [(int(x), int(y)) for x, y in path[1:]] if len(path) > 1 else [end]
