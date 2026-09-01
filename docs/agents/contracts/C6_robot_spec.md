# C6 — robot_spec

> **STATUS: DRAFT — spec pending (NOT frozen).** Owned by **TERRA**.
> Artifact: `isaac_marl/configs/active_exploration/robot_spec_3d_v1.json`.

## Status note (read this)

The 4-role roster revision (2026-07-21) assigns **C6 (`robot_spec`) to TERRA** and names its artifact
`robot_spec_3d_v1.json`. **However, no field-level specification for C6 was provided** in the
bootstrap instructions or the revision message. The BOOTSTRAP task therefore records C6's **ownership
and artifact path only** and does **not** fabricate its schema. This file is a placeholder so the
roster reference resolves; it is intentionally **not** marked `FROZEN`.

Do not treat this document as authoritative until the C6 field spec is supplied and it is explicitly
frozen (`STATUS: FROZEN v1`). Until then, TERRA should derive robot specs from the canonical
`Deploy/marl/marl_explore/config.py` (LoCoBot×3 + Stretch×1; LiDAR range/FOV; `V_MAX`/`W_MAX`;
`CELL`) per the repo's Shared-spec rule, and run `/spec-sync` before editing any physical constant.

## Expected scope (informative, not binding)

`robot_spec_3d_v1.json` is expected to capture the per-robot physical spec used by TERRA's Isaac
backend and ENVOY's kinematic follower — e.g. fleet composition, footprint/collision radius, sensor
mounting, LiDAR range/FOV/sector count, and velocity/accel limits — sourced from the canonical Deploy
`config.py`. The exact keys/shape must be defined by the C6 spec before use.

## To freeze this contract

Provide the C6 field-level spec (or point to it), then TERRA (or a maintainer) replaces this
placeholder with the frozen definition and files the version in `CONTRACT_VERSIONS`.
