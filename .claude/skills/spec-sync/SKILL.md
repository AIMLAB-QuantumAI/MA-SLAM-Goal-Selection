---
name: spec-sync
description: Check that the canonical multi-robot physical constants (robot fleet, LiDAR range/FOV, V_MAX/W_MAX, spawns, CELL, coverage threshold) agree across the three subsystems of this active-SLAM repo — root 2D sim, Deploy/marl_explore (canonical config.py), and the isaac_marl Isaac Lab package. Use before or after editing any physical constant, when wiring isaac_marl/shared_spec.py, or when scaffolding a new env variant, to catch drift (a bug) vs intentional task-design divergence (expected).
---

# spec-sync — keep the shared physical spec consistent

This repo encodes the same active-SLAM task in several subsystems (see `CLAUDE.md`). The
**physical** constants — robot fleet, LiDAR specs, max speeds, spawn poses, cell size, coverage
threshold — describe one shared reality and must agree. **Task-design** constants (reward weights,
grid size, observation layout) are allowed to differ per subsystem.

Canonical source of truth: `Deploy/marl/marl_explore/config.py`. `isaac_marl` must consume it via
`isaac_marl/isaac_marl/shared_spec.py` rather than re-declaring values.

## How to run

From the repo root, run the bundled checker with any Python (stdlib only — no torch/isaac needed):

```bash
python .claude/skills/spec-sync/check_spec.py
```

It prints, for each subsystem, the canonical physical constants and a verdict:

- **`OK / in sync`** — `shared_spec.py` re-exports match `config.py`.
- **`DRIFT`** — a physical constant diverged (likely a bug); the script lists each mismatch and
  exits non-zero.
- Root-sim design constants are shown for reference only (not enforced).

## What to do with the result

1. If the checker reports **DRIFT**, decide which value is correct. Default to making `config.py`
   canonical and updating the consumer (usually `shared_spec.py`) to match — do **not** silently
   edit `config.py` unless the physical spec genuinely changed.
2. If a value *should* differ (a deliberate design choice), it is a task-design constant, not a
   physical one — move it out of `shared_spec.py` so it stops being compared, and note why.
3. When scaffolding a new env variant, point it at `shared_spec.py` / `config.py` for physical
   constants instead of copying numbers, then re-run this skill to confirm the link holds.

After any change, re-run `check_spec.py` and report the verdict to the user.
