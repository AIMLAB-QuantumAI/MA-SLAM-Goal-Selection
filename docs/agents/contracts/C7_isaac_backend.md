# C7 — Isaac backend isolation

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).
> Owned by **TERRA**. Implementation location: `isaac_marl/isaac_marl/active3d/isaac/backend.py`.

## Purpose

Isolate **all** Isaac dependency behind a single TERRA-owned module so that ENVOY, PILOT, and SCRIBE
can develop and test **without Isaac installed**. Everyone else programs against the
`IsaacBackend` interface and uses `NullIsaacBackend` (a pure no-op) in CPU unit tests.

## Interface

```python
class IsaacBackend(Protocol):
    def open(self, *, num_envs: int, headless: bool, capture: bool) -> None: ...

    def set_robot_poses(self, pos_xy, yaw) -> None:
        # pos_xy: (B, R) x 2  -> shape (B, R, 2) float32, world frame (metres)
        # yaw:    (B, R)         shape (B, R)    float32, radians
        # B must equal open()'s num_envs.
        ...

    def render_frame(self, env_index: int) -> "np.ndarray | None":
        # Returns an RGB frame for env_index, or None when capture=False or
        # rendering is unavailable. MUST NOT raise on the not-available path.
        ...

    def close(self) -> None: ...

    @property
    def num_envs(self) -> int: ...


class NullIsaacBackend(IsaacBackend):
    # Every method is a no-op. render_frame always returns None.
    # This is the DEFAULT backend and is used in CPU unit tests.
    ...


def make_backend(kind: str = "null", **kwargs) -> IsaacBackend:
    # kind in {"null", "isaac"}.
    # "isaac" raises a clear, explicit error if isaaclab is not importable.
    ...
```

## Rules

- **Import isolation.** Outside `active3d/isaac/**`, nothing may `import isaaclab` / `isaacsim` /
  `omni` / `pxr`. Those imports live only in TERRA's backend module.
- **Injection + default.** ENVOY's env takes an `IsaacBackend` as a constructor argument; the default
  is `NullIsaacBackend()`. A CPU test therefore never touches Isaac.
- **`set_robot_poses` is visualization/render only.** It does **not** advance or mutate physics
  state. (Per the Q1 decision, driving is handled by a kinematic follower, not by physics stepping;
  the backend only reflects poses for rendering/capture.)
- **`render_frame` never raises on the unavailable path.** When `capture=False`, when running
  headless without capture, or when Isaac is absent, it returns `None`.
- **Determinism of contract.** Backends are interchangeable behind this Protocol; swapping
  `NullIsaacBackend` for the real one must not change any non-render behaviour of the env.
