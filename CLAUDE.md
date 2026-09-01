# CLAUDE.md

Guidance for Claude Code working in this repo. Keep it accurate — update it when commands,
layout, or conventions change.

## Overview

`active_slam_rl_v3` is a research codebase for **cooperative multi-robot active SLAM via RL**
(a team of robots explores an unknown map; an RL policy picks where to go; coverage is the goal).
The same task is encoded in **five** places — know which one you're touching:

| # | Subsystem | Location | Sim | RL | Action / obs |
|---|-----------|----------|-----|----|--------------|
| 1 | **Root 2D sim** (active dev) | repo root `env.py`/`train.py`/`model.py` | custom Numba gridworld | Masked **IPPO** | MultiDiscrete cell goals · map obs `[A,5,H,W]` |
| 2 | **Deploy runtime** | `Deploy/marl/marl_explore/` | 2D gridworld (vectorized) | **MAPPO/CTDE** (skrl) | K=32 frontier centroid + IDLE · flat **470-d** obs |
| 3 | **Isaac Lab task** (idealized) | `C:\IsaacLab\source\isaaclab_tasks\isaaclab_tasks\direct\active_slam_marl\` | Isaac Lab, **ideal nav oracle** (no physics) | IPPO/MAPPO (skrl) | goal `(x,y,θ)` · **141-d** obs |
| 4 | **`isaac_marl`** (this repo, NEW) | repo `isaac_marl/` | Isaac Lab, **real physics** | MAPPO (skrl) | **low-level** base `[v,ω]` · lidar/occupancy obs |
| 5 | **Vendor 2D + matching / joint-Q** (research-active) | `environment/rrt_marl/` + `isaac_marl/isaac_marl/{goal_assignment,learning,evaluation,training,integrations}/` | 2D vendor env | exact-matching **joint-Q** | integer `(E,R)` action · K=IDLE |

**Migration goal:** [Deploy/README.md](Deploy/README.md) §1.11 says the deploy weights were trained
in the fast 2D gridworld and recommends moving training to **Isaac Sim/Lab** for faithful 3D
physics + realistic sensors. Subsystem #3 is the existing *idealized* port (goal-only, no
dynamics); subsystem #4 (`isaac_marl/`) is the **low-level continuous-control** evolution that adds
the physics #3 deliberately omits. Robot/sensor/world specs for #4 come from the Deploy
`config.py` (see Shared-spec rule).

## Repository layout

```
env.py train.py model.py            # root 2D sim (subsystem #1)
visualize_episode.py analyze_logs.py
requirements.txt  README.md
Deploy/marl/marl_explore/           # subsystem #2; config.py = canonical physical spec
Deploy/README.md                    # 563-line deployment manual (robots, world, ROS topics) — the spec
isaac_marl/                         # subsystem #4 (this repo's Isaac Lab low-level package)
runs/ logs/ checkpoints/            # training outputs (root sim)
visualizations/ analysis_outputs/   # viz + log-analysis outputs
.claude/skills/                     # repo skills (see Skills)
```

## Environment setup

Two separate Python environments — do not mix them:

- **Root sim (#1/#2):** `pip install -r requirements.txt` **plus `pip install numba`**
  (numba is imported in `env.py` but missing from `requirements.txt`). Any Python 3.9+ works.
- **Isaac Lab (#3/#4):** use the installed conda env. The bare `python` on PATH is the Windows
  Store stub and will fail — use one of:
  - `conda activate env_isaaclab` then `python ...`, or
  - `C:\IsaacLab\isaaclab.bat -p <script.py> ...`, or
  - the interpreter directly: `C:\Users\minjs\anaconda3\envs\env_isaaclab\python.exe`.

## Common commands (root sim)

Exact CLIs live in [README.md](README.md). Most-used:

```bash
python train.py --total-updates 2000 --eval-interval 25            # train (subsystem #1)
python train.py --spawn-mode clustered --total-updates 2500        # harder coordination
python visualize_episode.py --checkpoint checkpoints/best_masked_ippo_frontier.pth \
    --policy trained --gif --out-dir visualizations/trained_ep     # rollout + GIF
python analyze_logs.py --out-dir analysis_outputs                  # parse runs/, plot curves
```

Prefer the skills below — they wrap these with sane presets.

## Common commands (Isaac Lab `isaac_marl`, #4)

```bat
conda activate env_isaaclab
pip install -e isaac_marl

:: Render a robot in the reconstructed Deploy 3D world (tesla_world_ketg_4) -> outputs PNG.
:: Works fully offline (procedural prims). GUI mode (no --headless) is required for capture here.
python isaac_marl\scripts\screenshot_world.py --robot proxy

:: Train (needs local robot USDs; see isaac_marl/assets/README.md)
python isaac_marl\scripts\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 ^
    --algorithm MAPPO --headless --num_envs 16
```

The 3D world comes from `Deploy/tesla_assets/worlds/tesla_world_ketg_4`, reconstructed at runtime by
`isaac_marl/isaac_marl/world_sdf.py` (221 SDF box colliders → 3D Isaac cuboids; no external assets).
The existing idealized task (#3) trains via Isaac Lab's own script with task id
`Isaac-ActiveSLAM-Frontier-4A-Direct-v0` (see its README in the path above).

## Architecture pointers

- **Root (#1):** `PPOConfig` ([train.py](train.py)), `MultiAgentExplorationEnv` ([env.py](env.py)),
  `MARLActorCriticMasked` ([model.py](model.py)). Numba-JIT hot paths (A*, LiDAR, reachability).
- **Deploy (#2):** [config.py](Deploy/marl/marl_explore/config.py) is the **single source of truth**
  for physical constants. 470-d per-agent obs is packed in
  [env_skrl.py](Deploy/marl/marl_explore/env_skrl.py) as
  `cand 32×13 | scalars 3 | scan 16 | type 2 | mask 33`; policy net is `CandidatePolicyNet`
  ([models.py](Deploy/marl/marl_explore/models.py)). Robots: LoCoBot×3 + Stretch×1.
- **Isaac low-level (#4):** `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/` — `env.py`
  (`DirectMARLEnv`), `env_cfg.py`, `robots.py`, `occupancy.py`; constants flow from Deploy
  `config.py` via `isaac_marl/isaac_marl/shared_spec.py`.

## Conventions

- Configs are `@dataclass` (root) / `@configclass` (Isaac). `snake_case` funcs/vars, `UPPERCASE`
  constants. Type hints throughout. Hot numeric loops use `@nb.njit(cache=True)`.
- Grid/coord convention (from the `config.py` docstring): tensor `(E,H,W)`; `H=row=y` (up),
  `W=col=x` (right); `world→grid` by floor; belief states `UNK/FREE/OCC`.

## Shared-spec rule

Physical reality (robot fleet, LiDAR ranges/FOV, `V_MAX`/`W_MAX`, spawns, `CELL`) must agree
wherever it appears. `Deploy/marl/marl_explore/config.py` is **canonical**; `isaac_marl` imports
from it via `shared_spec.py` rather than re-declaring. Task-design constants (reward weights, grid
size, obs layout) intentionally differ per subsystem. **Before editing any physical constant, run
`/spec-sync`** — it reports drift (a bug) vs intentional design divergence (expected).

## Multi-agent workspace

Several Claude Code instances work this repo in parallel. Coordination lives in
[docs/agents/](docs/agents/) — read `README.md`, `AGENT_PREAMBLE.md`, `AGENT_ROSTER.md`, and
`STATUS_BOARD.md` **before starting**.

- **4 roles** with exclusive write-ownership (see [AGENT_ROSTER.md](docs/agents/AGENT_ROSTER.md)):
  **TERRA** (terrain / assets / Isaac backend), **ENVOY** (env: sensing / frontier / planner /
  reward / loop), **PILOT** (policies: baseline / central / ctde), **SCRIBE** (telemetry / figures /
  evaluation).
- Write only what your role owns; shared files (STATUS_BOARD, BLOCKERS, CCR) are **append-only**.
- Contracts in [docs/agents/contracts/](docs/agents/contracts/) are authoritative — change only via a
  CCR ([CONTRACT_CHANGE_REQUESTS.md](docs/agents/CONTRACT_CHANGE_REQUESTS.md)).

## 3D stack (active3d)

- Location: [isaac_marl/isaac_marl/active3d/](isaac_marl/isaac_marl/active3d/).
- Goal: build **both** a centralized exact-matching joint-Q and a decentralized CTDE path on the
  **same** `Decision3DSnapshot` (contract C1) — so the two are compared on identical information.
- Frontier candidate generation is a **centralized, env-owned** module (not a policy).
- Training uses one fixed map; only spawns vary (split v2: 240 train / 60 val; held-out suite: 16 —
  contract C5).
- Isaac dependency is isolated behind `active3d/isaac/` (contract C7; `NullIsaacBackend` default), so
  most roles develop and test with **no Isaac install**.
- Upstream not ready? Develop against `active3d/synthetic.py` (contract-valid fake tensors).

## Skills (`.claude/skills/`)

- **`spec-sync`** — compares the canonical physical constants across root / Deploy / `isaac_marl`;
  flags drift. Run before/after touching constants or scaffolding a new env variant.
- **`train-run`** — wraps `train.py` with seed/spawn-mode/preset handling; standardizes run naming.
- **`viz-compare`** — runs `visualize_episode.py` for trained + frontier + random and tabulates them.
- **`analyze-run`** — runs `analyze_logs.py` over given/most-recent `runs/` and surfaces the summary.

## Verification

- Root sim (#1): no pytest suite — verify via train/visualize/analyze (see Gotchas).
- `isaac_marl` (#4/#5) **has** a pytest suite; run it with the `env_isaaclab` interpreter:

```bash
python -m pytest isaac_marl/tests/a3d -q        # active3d contract/synthetic tests (C1-C3)
python -m pytest isaac_marl/tests -q            # full isaac_marl suite
python -m compileall -q isaac_marl/isaac_marl/active3d
```

## Gotchas

- **Shell is PowerShell**; a Bash tool is also available. Bare `python` = Store stub (use the env
  Pythons above).
- **No test suite / no linter.** Verify changes by running train/visualize/analyze (or the Isaac
  smoke/inspect script), not `pytest`.
- Importing `Deploy/.../config.py` runs an **assert** on reward balance — keep `W_AREA`/`W_DIST`
  within the documented inequality or it raises at import.
- Numba's first call JIT-compiles (slow once, then cached).
- Isaac Lab here is **2.x** (`isaaclab` namespace, not legacy `omni.isaac.lab`). Don't edit the
  shared `C:\IsaacLab` install for this repo's work — `isaac_marl/` is self-contained.
- **Isaac asset server is offline** here: `GroundPlaneCfg` and Nucleus robot USDs (Jetbot/Carter)
  fail to download — use procedural prims (e.g. a cuboid ground). **Fleet robot USDs already exist
  locally** at `environment/rrt_marl/usd/` (`locobot_wx250s.usd`, `stretch.usd`, plus a
  `configuration/` sublayer), usable as **read-only vendor input** — the old "robot USDs missing"
  note is outdated. Their joint/link names are **unverified**: do not assume them before SCOUT
  verification **V-03**. The Deploy world needs no assets (rebuilt from SDF).
- **Image capture works in GUI mode, not headless** (Isaac Sim 5.1 replicator/synthetic-data bug:
  `Unable to write from unknown dtype`). `screenshot_world.py` uses the viewport capture and
  hard-exits (`os._exit`) after saving because GUI `simulation_app.close()` can hang for minutes.
- **Console is cp949** (Korean Windows): keep script stdout ASCII-only or it raises
  `UnicodeEncodeError` (the skill scripts avoid non-ASCII for this reason).
- **Editable-package cwd shadowing:** running `python -c "import isaac_marl"` from the repo root
  resolves to the local `isaac_marl/` *outer* dir (a namespace dir, no `__init__`) and the task
  won't register. Run import/registration checks from a neutral cwd (e.g. `%TEMP%`).
```
