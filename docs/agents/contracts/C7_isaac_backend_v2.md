# C7 v2 — physical Isaac backend

**Status:** FROZEN / APPROVED (`2026-07-23`, direct user-authorized CCR)  
**Historical predecessor:** `C7_isaac_backend.md` v1 remains byte-identical render-only evidence.

C7 v2 is the physical-execution contract for new 3D learning and performance claims. The
project-owned backend must:

- open and close a real Isaac Lab / Isaac Sim physical scene;
- create four independent articulations (three LoCoBots and one Stretch) and reset their root and
  joint state before execution;
- resolve both wheel joint IDs explicitly for every articulation;
- issue type-correct wheel velocity and, where configured, effort/force commands;
- advance navigation only through positive PhysX steps and wheel-ground dynamics;
- read finite root pose/twist, wheel position/velocity/effort, contact state/forces, and live
  RayCaster state;
- capture RGB frames without changing simulation state; and
- forbid root-pose writes after reset as a means of simulating navigation.

The external high-level action contract remains integer `(E,R)` with candidate `0..K-1` and IDLE
`K`. Exact matching, the high-level Q objective, ideal-SLAM premise, and held-out discipline are
unchanged. A deterministic physical follower converts selected goals to wheel commands.

`NullIsaacBackend` is allowed only for CPU unit tests. Render-only or kinematic pose reflection may
not support a real-execution, training, validation, or performance claim under C7 v2.

Any physical backend must preserve external assets as read-only input, direct mutable outputs away
from `environment/**`, and verify vendor integrity around bounded execution.

