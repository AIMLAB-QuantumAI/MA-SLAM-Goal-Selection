"""Mock-ups of coordination scenes for notebooks/05_simul_mockup.ipynb: build a scene, record every micro-step, render
an animated GIF that a person can look at.

Two kinds of scene:
  - carved scenes: walls everywhere, then rooms / corridors / niches carved by hand, robots placed by hand and sent to
    fixed goals (``carved_scene`` + ``run_goals``). Exact geometry, a few robots, every micro-step is a frame.
  - policy episodes: the real 5x5-tile map with a trained checkpoint (``run_policy``), one frame per decision.

Frames hold positions, statuses, goals, remaining paths, the communication links, the map the surviving robots hold
and the rule events of that frame (``CoordinatedEnv.event_log``). ``render`` draws one run, ``render_side_by_side``
two or more runs in lockstep (shorter runs hold their last frame). Figure labels are in English.

Everything here only observes the env; nothing changes how the robots act.
"""
from __future__ import annotations

import dataclasses
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import sys

import matplotlib

if "ipykernel" not in sys.modules:          # a script: no window; a notebook keeps its own backend
    matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import animation, patches  # noqa: E402

from run_naming import run_name_for  # noqa: E402
from sim2d import comm as _comm  # noqa: E402
from sim2d import fields as _fields  # noqa: E402
from sim2d.comm import CommConfig  # noqa: E402
from sim2d.coordination import CoordinatedEnv, CoordinationConfig  # noqa: E402
from sim2d.faults import AgentStatus  # noqa: E402
from sim2d.presets import reward_preset  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs" / "mockups"
FREE, OCC, UNKNOWN = 1, -1, 0
_ACTIVE, _ACTUATOR_FAILED, _SHUTDOWN = int(AgentStatus.ACTIVE), int(AgentStatus.ACTUATOR_FAILED), int(AgentStatus.SHUTDOWN)
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
RULES = {
    "off": CoordinationConfig(goal_yield=False, passage_priority=False),
    "A": CoordinationConfig(goal_yield=True, passage_priority=False),
    "B": CoordinationConfig(goal_yield=False, passage_priority=True),
    "AB": CoordinationConfig(goal_yield=True, passage_priority=True),
}


@dataclass
class Frame:
    step: int
    micro: int
    positions: np.ndarray
    status: np.ndarray
    goals: List[Optional[Tuple[int, int]]]
    paths: List[np.ndarray]
    links: List[Tuple[int, int]]
    known: np.ndarray
    events: List[Dict[str, Any]] = field(default_factory=list)
    coverage: float = 0.0


@dataclass
class Run:
    label: str
    gt: np.ndarray
    frames: List[Frame]
    stats: Dict[str, float]
    events: List[Dict[str, Any]]
    note: str = ""


# ---------------------------------------------------------------- recording
def _snapshot(env: CoordinatedEnv, micro: int, since: int) -> Frame:
    status = np.array(env._status_array(), copy=True)
    goals, paths = [], []
    for i in range(env.num_agents):
        p = env._plans[i]
        if p is None or status[i] != _ACTIVE:
            goals.append(None)
            paths.append(np.zeros((0, 2), dtype=np.int32))
        else:
            goals.append((int(p[-1, 0]), int(p[-1, 1])))
            paths.append(np.array(p[int(env._ptr[i]):], copy=True))
    cfg = env.comm_config if env.comm_config is not None else CommConfig(enabled=False)
    adj = _comm.comm_graph(env.agent_positions, status, cfg, env.gt_map).adjacency if cfg.enabled else np.zeros((env.num_agents,) * 2, bool)
    links = [(int(a), int(b)) for a, b in zip(*np.nonzero(np.triu(adj)))]
    free_total = max(1, int((env.gt_map != OCC).sum()))
    return Frame(int(env.step_count), int(micro), env.agent_positions.copy(), status, goals, paths, links,
                 env.global_map.copy(), list(env.event_log[since:]), float((env.global_map == FREE).sum()) / free_total)


class Recorder:
    """Attach to a CoordinatedEnv; collects one frame per micro-step (or per decision with ``every_micro=False``)."""

    def __init__(self, env: CoordinatedEnv, every_micro: bool = True):
        self.env, self.every_micro, self.frames = env, every_micro, []
        self._seen = 0
        env.frame_hook = self._hook
        self.frames.append(_snapshot(env, -1, 0))

    def _hook(self, env: CoordinatedEnv, micro: int) -> None:
        if self.every_micro or micro == env.max_travel_per_decision - 1:
            self.frames.append(_snapshot(env, micro, self._seen))
            self._seen = len(env.event_log)

    def flush(self) -> None:
        """A frame after the last decision (a decision that ended early leaves its last micro-step unrecorded)."""
        if len(self.env.event_log) > self._seen or not self.every_micro:
            self.frames.append(_snapshot(self.env, -1, self._seen))
            self._seen = len(self.env.event_log)


# ---------------------------------------------------------------- carved scenes
def carved_scene(positions: Sequence[Tuple[int, int]], carve: Callable[[np.ndarray], None], comm_range: float,
                 coordination: CoordinationConfig, known: Any = "all", faults: Optional[Dict[int, str]] = None) -> CoordinatedEnv:
    """CoordinatedEnv on a hand-carved map: ``carve(gt)`` opens cells in an all-wall map (set them to 1).
    ``known="all"`` gives every robot the whole map, a callable ``known(x, y) -> bool`` only the cells it accepts.
    ``faults`` maps a robot index to "actuator" or "shutdown", injected before the first decision."""
    env = CoordinatedEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0,
                         comm_config=CommConfig(enabled=True, comm_range=float(comm_range)), coordination=coordination, **KW)
    env.reset(seed=0)
    env.gt_map[:] = OCC
    carve(env.gt_map)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env._belief_ready = False
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    truth = np.where(env.gt_map == OCC, OCC, FREE).astype(np.int8)
    if known == "all":
        env.beliefs[:] = truth
    else:
        ys, xs = np.mgrid[0:truth.shape[0], 0:truth.shape[1]]
        sel = np.vectorize(known)(xs, ys)
        env.beliefs[:, sel] = truth[sel]
    env._rebuild_alive_union(env._status_array())
    for i, kind in (faults or {}).items():
        env.inject_fault(int(i), kind)
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    return env


def _decide(env: CoordinatedEnv, goals: Sequence[Optional[Tuple[int, int]]]) -> None:
    n = env.num_agents
    rows, lens = [], np.zeros(n, dtype=np.int32)
    for i in range(n):
        g = goals[i]
        if g is None or tuple(env.agent_positions[i]) == tuple(g) or env._status_array()[i] != _ACTIVE:
            rows.append(np.zeros((0, 2), dtype=np.int32))
            continue
        found, length = _fields.batch_astar(env.agent_positions[i:i + 1], np.array([g], dtype=np.int32), env._planning_of(i))
        rows.append(found[0, :length[0]])
        lens[i] = length[0]
    arr = np.full((n, max(1, int(lens.max())), 2), -1, dtype=np.int32)
    for i, r in enumerate(rows):
        arr[i, :len(r)] = r
    env.step_count += 1
    env._execute_grid(arr, lens, np.zeros(n, dtype=np.float32))


def run_goals(label: str, env: CoordinatedEnv, goals: Sequence[Optional[Tuple[int, int]]], decisions: int = 12,
              note: str = "") -> Run:
    """Decisions with A* paths to given goals until every robot has reached its goal once (then it has none, as if
    the policy had chosen a new one). Rule A re-selects with the information-gain fallback (no policy here); a robot
    that yielded keeps its new goal in the following decisions (no new goal: it stays)."""
    rec = Recorder(env, every_micro=True)
    goals = list(goals)
    for _ in range(decisions):
        seen = len(env.event_log)
        _decide(env, goals)
        for ev in env.event_log[seen:]:
            if ev["kind"] == "yield":
                i = ev["a"]
                goals[i] = env._goal(i) if env._plans[i] is not None else None
        for i, g in enumerate(goals):
            if g is not None and tuple(env.agent_positions[i]) == tuple(g):
                goals[i] = None
        if all(g is None for g in goals):
            break
    rec.flush()
    return Run(label, env.gt_map.copy(), rec.frames, dict(env.coord_stats), list(env.event_log), note)


# ---------------------------------------------------------------- policy episodes
def run_policy(label: str, checkpoint: Path, coordination: CoordinationConfig, seed: int = 20000, comm_range: Optional[float] = 20.0,
               fault_json: Optional[dict] = None, decisions: int = 150, agents: int = 16) -> Run:
    """One episode of the trained policy on the 5x5-tile map, one frame per decision, at most ``decisions``."""
    import torch

    import episode_runtime as er
    import train
    from sim2d.maps import tiled_shape

    class Env(CoordinatedEnv):
        def __init__(self, *a, **k):
            super().__init__(*a, coordination=coordination, **k)

    saved = train.MultiAgentExplorationEnv
    train.MultiAgentExplorationEnv = Env
    try:
        device = torch.device("cpu")
        raw, meta, cfg = er.load_checkpoint(Path(checkpoint), device)
        h, w = tiled_shape((5, 5))
        over = {"num_agents": agents, "map_tiles_x": 5, "map_tiles_y": 5, "map_width": w, "map_height": h, "fault_preset": "none",
                "fault_json": json.dumps(fault_json) if fault_json else None, "execution_mode": "grid", "seed": seed,
                "max_episode_steps": decisions}
        over.update({"comm_preset": "ideal", "comm_json": None} if comm_range is None else
                    {"comm_preset": "mesh", "comm_json": json.dumps({"comm_range": float(comm_range)})})
        cfg = train.PPOConfig(**{**vars(cfg), **over})
        env = er.make_env_from_cfg(cfg)
        model = er.build_trained_model(env, cfg, raw, device)
        model.eval()
        env.reselect_fn = lambda o, m, a: er.trained_actions(model, o, m, device, stochastic=False, aux=a)
        obs, info = env.reset(seed=seed)
        rec = Recorder(env, every_micro=False)
        rng = np.random.default_rng(seed)
        for _ in range(decisions):
            act = er.select_actions("trained", env, obs, info, rng, model, device, stochastic=False)
            obs, r, term, trunc, info = env.step(act)
            if term or trunc:
                break
        rec.flush()
        return Run(label, env.gt_map.copy(), rec.frames, dict(env.coord_stats), list(env.event_log),
                   f"seed {seed}, range {comm_range or 'team'}, coverage {info['coverage']:.2f} after {env.step_count} decisions")
    finally:
        train.MultiAgentExplorationEnv = saved


# ---------------------------------------------------------------- drawing
_COLORS = plt.get_cmap("tab10").colors + plt.get_cmap("Dark2").colors
_VERB = {"yield": "yields goal to", "wait": "waits for", "push": "pushes", "retreat": "retreats from", "backoff": "backs off for",
         "spacing": "keeps its distance from"}


def _background(gt: np.ndarray, known: np.ndarray) -> np.ndarray:
    img = np.empty(gt.shape + (3,), dtype=float)
    wall, free = gt == OCC, gt != OCC
    k = known != UNKNOWN
    img[wall & k] = (0.20, 0.20, 0.22)
    img[wall & ~k] = (0.55, 0.55, 0.58)
    img[free & k] = (1.0, 1.0, 1.0)
    img[free & ~k] = (0.86, 0.86, 0.88)
    return img


def _draw(ax, run: Run, fr: Frame, crop, show_paths: bool, show_links: bool, max_events: int,
          recent: Sequence[Dict[str, Any]] = ()) -> None:
    ax.clear()
    ax.imshow(_background(run.gt, fr.known), interpolation="nearest", origin="upper")
    (x0, x1), (y0, y1) = crop if crop is not None else ((0, run.gt.shape[1] - 1), (0, run.gt.shape[0] - 1))
    ax.set_xlim(x0 - 0.5, x1 + 0.5)
    ax.set_ylim(y1 + 0.5, y0 - 0.5)
    # robots are drawn at their true size (0.9 cell), so two robots in neighbouring cells never look overlapping;
    # numbers only where a cell is large enough to read them
    fig = ax.figure
    cell_pt = ax.get_position().width * fig.get_figwidth() * 72.0 / (x1 - x0 + 1)
    label = cell_pt >= 9.0
    font = max(5.0, min(8.0, 0.6 * cell_pt))
    pos = fr.positions
    if show_links:
        for a, b in fr.links:
            ax.plot([pos[a, 0], pos[b, 0]], [pos[a, 1], pos[b, 1]], ls=":", lw=0.8, color=(0.3, 0.5, 0.9), alpha=0.7)
    for i in range(len(pos)):
        c = _COLORS[i % len(_COLORS)]
        x, y = float(pos[i, 0]), float(pos[i, 1])
        if show_paths and len(fr.paths[i]) > 1:
            ax.plot(fr.paths[i][:, 0], fr.paths[i][:, 1], color=c, lw=1.5, alpha=0.6)
        if fr.goals[i] is not None:
            gx, gy = fr.goals[i]
            ax.plot([gx - 0.4, gx + 0.4], [gy - 0.4, gy + 0.4], color=c, lw=2, zorder=4)
            ax.plot([gx - 0.4, gx + 0.4], [gy + 0.4, gy - 0.4], color=c, lw=2, zorder=4)
        if fr.status[i] == _ACTUATOR_FAILED:
            ax.add_patch(patches.Rectangle((x - 0.45, y - 0.45), 0.9, 0.9, facecolor="orange", edgecolor="k", lw=0.8, zorder=5))
            if label:
                ax.text(x, y, "R", ha="center", va="center", fontsize=font, zorder=6)
        elif fr.status[i] == _SHUTDOWN:
            ax.plot([x - 0.4, x + 0.4], [y - 0.4, y + 0.4], color="k", lw=2, zorder=5)
            ax.plot([x - 0.4, x + 0.4], [y + 0.4, y - 0.4], color="k", lw=2, zorder=5)
        else:
            ax.add_patch(patches.Circle((x, y), 0.45, facecolor=c, edgecolor="k", lw=0.8, zorder=5))
            if label:
                ax.text(x, y, str(i), ha="center", va="center", fontsize=font, zorder=6)
    lines, seen = [], set()
    shown = []
    def inside(i):
        if crop is None:
            return True
        (x0, x1), (y0, y1) = crop
        return x0 <= pos[i, 0] <= x1 and y0 <= pos[i, 1] <= y1

    for ev in reversed(list(recent) + list(fr.events)):            # newest first, one line per (kind, a, b)
        if not (inside(ev["a"]) or inside(ev["b"])):
            continue                                                # both robots are outside the shown area
        key = (ev["kind"], ev["a"], ev["b"])
        if key not in seen:
            seen.add(key)
            shown.append(ev)
    for ev in reversed(shown[:max_events]):
        a, b = ev["a"], ev["b"]
        col = "purple" if ev["relay"] else "red"
        ax.annotate("", xy=(pos[b, 0], pos[b, 1]), xytext=(pos[a, 0], pos[a, 1]),
                    arrowprops=dict(arrowstyle="->", color=col, lw=1.6), zorder=7)
        lines.append(f"{a} {_VERB.get(ev['kind'], ev['kind'])} {b}" + (" (via relay)" if ev["relay"] else ""))
    ax.set_xticks([])
    ax.set_yticks([])
    when = f"decision {fr.step}" + (f", micro-step {fr.micro + 1}" if fr.micro >= 0 else "")
    ax.set_title(f"{run.label}\n{when}  |  coverage {fr.coverage:.2f}", fontsize=9)
    ax.text(0.01, 0.01, "\n".join(lines) if lines else "", transform=ax.transAxes, fontsize=7, va="bottom", color="k",
            bbox=dict(facecolor="white", alpha=0.85, lw=0) if lines else None)


def _out_path(name: str, agents: int, shape: Tuple[int, int]) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return OUT_DIR / (run_name_for(stamp, {"map_width": shape[1], "map_height": shape[0], "num_agents": agents},
                                   run_name=f"mockup_{name}") + ".gif")


def render_side_by_side(runs: Sequence[Run], name: str, crop=None, fps: int = 4, show_paths: bool = True,
                        show_links: bool = True, max_events: int = 4, panel_width: float = 5.5, keep_events: int = 4) -> Path:
    """One GIF with one panel per run, frames in lockstep; returns its path under outputs/mockups/. A rule event stays
    on screen for ``keep_events`` frames (purple arrow: it needed the relay of a failed robot, red: direct)."""
    n = max(len(r.frames) for r in runs)
    (x0, x1), (y0, y1) = crop if crop is not None else ((0, runs[0].gt.shape[1] - 1), (0, runs[0].gt.shape[0] - 1))
    aspect = (y1 - y0 + 1) / (x1 - x0 + 1)
    fig, axes = plt.subplots(1, len(runs), figsize=(panel_width * len(runs), panel_width * aspect + 1.1), squeeze=False)
    axes = axes[0]

    def update(k):
        for ax, run in zip(axes, runs):
            j = min(k, len(run.frames) - 1)
            recent = [ev for f in run.frames[max(0, j - keep_events + 1):j] for ev in f.events]
            _draw(ax, run, run.frames[j], crop, show_paths, show_links, max_events, recent)
        fig.tight_layout()
        return list(axes)

    path = _out_path(name, len(runs[0].frames[0].positions), runs[0].gt.shape)
    anim = animation.FuncAnimation(fig, update, frames=n + 3, blit=False)    # hold the last frame a little
    anim.save(path, writer=animation.PillowWriter(fps=fps))
    plt.close(fig)
    return path


def render(run: Run, name: str, **kw) -> Path:
    return render_side_by_side([run], name, **kw)


def summary(runs: Sequence[Run]) -> str:
    """Plain-text table: decisions, rule counts and relay-dependent counts per run."""
    keys = ("yields", "reselects", "waits", "pushes", "backoffs", "retreats", "unknown_contacts")
    head = f"{'run':38s} {'decisions':>9s} " + " ".join(f"{k:>9s}" for k in keys) + "  relay-dependent (yield/wait/push/retreat)"
    out = [head]
    for r in runs:
        s = r.stats
        rel = "/".join(str(int(s.get(f"relay_{k}", 0))) for k in ("yields", "waits", "pushes", "retreats"))
        out.append(f"{r.label[:38]:38s} {r.frames[-1].step:9d} " + " ".join(f"{int(s.get(k, 0)):9d}" for k in keys) + f"  {rel}")
    return "\n".join(out)
