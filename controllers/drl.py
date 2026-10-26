"""Direct-RL control: a deterministic tanh MLP policy with numpy inference (no training in this module).

    observation  x = [(target - current) / s, current / s, target / s]              s = (v_max, v_max, w_max)      (9,)
    policy       u = a * tanh(MLP(x))                                               a = (a_max, a_max, alpha_max)  (3,)

Shipped: the network structure, deterministic inference, ``.npz`` weight IO with shape validation, an optional bridge
from a torch ``state_dict`` (converted to numpy, torch itself is never imported here) and an *analytic* initialisation
that makes the untrained network approximate a proportional law. No learned performance is claimed.

Reference law
    ``u* = kp * (target - current) + (damping / gain) * target - disturbance / gain`` (nominal plant terms), i.e. P
    control plus the feed-forward that holds the target twist against the *nominal* damping. A pure P law
    (``feedforward=False``) leaves a steady-state error ``damping * |target| / (kp + damping)`` on the nominal plant;
    pushing it below 0.05 takes kp >= 6.4, but at the kinematic backend's dt = 0.25 s the explicit-Euler error factor
    ``1 - dt * (kp + damping)`` is then about -0.7 (the loop is stable only for ``dt * (kp + damping) < 2``, i.e.
    kp < 7.7), so the error rings and decays slowly. Measured worst error over t >= 3 s on the ``(0, -1, 0.5)`` target
    (``test_pure_p_law_needs_high_gain_that_breaks_the_coarse_step``): 0.078 at kp = 4, 0.054 at 6, 0.064 at 6.5, 0.157 at
    7, 0.63 at 7.5, diverging at 8, so no kp of a pure P law meets 0.05 at that dt. With the feed-forward the closed loop
    is ``d(e)/dt = -(kp + damping) e`` and the nominal plant converges to zero error for any dt with
    ``dt * (kp + damping) < 2``.

Analytic initialisation (``init="analytic"``)
    Write ``s = u* / a`` for the normalised reference action (linear in the observation). Hidden layers carry ``s`` in
    the linear regime of tanh (``tanh(eps * s) ~ eps * s`` with a small-signal scale ``eps = 0.05``, undone by the next
    layer), so the stack is affine up to O(eps^2). The output squashing ``a * tanh(z)`` would then turn ``z = s`` into
    a soft saturation that under-shoots the P law by ~8 % at ``|u*| = 4`` ; the last hidden layer therefore holds odd
    tanh features ``tanh(beta * (s -/+ knot))`` and the output layer is the ridge-regularised weighted least-squares fit of
    ``atanh(s)`` on them (a closed-form fit of a fixed 1-D function on a grid: no data, no rewards, no gradient
    descent). Networks with a single hidden layer place the features in that layer directly; with a narrow last layer
    (< 9 units) the pre-distortion is skipped and the plain soft-saturating law remains.

    Measured error of the default (64, 64) network against ``clip_control(u*)`` (``test_analytic_init_error_report``): where
    every axis of the unclipped law is within 90 % of its limit, max 1.2 % of the limit (0.14 acceleration units, rms
    0.19 %); within 50 % max 0.19 % (0.022 units); within 10 % max 0.03 % (0.0035 units). Outside that box the network
    saturates per axis while ``clip_control`` scales the (ax, ay) vector: over the whole +/-v_max box the direction of
    (ax, ay) differs by up to ~31 deg and the components by up to 47 % of the limit (the magnitudes agree within 0.29
    units). This is the regime of a full-speed manoeuvre with the default kp = 4 (raw law about 17 against a_max = 8), so
    "approximates the P law" holds inside the box only; the closed loops still converge.

``init="random"`` gives orthogonal weights (gain sqrt(2) hidden, 0.01 output) drawn from ``np.random.default_rng(seed)``.
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams

_EPS = 0.05           # small-signal scale of the linear-regime carriers
_S_KNOT_MAX = 1.0     # atanh fit range in normalised action units
_S_CAP = 0.97         # |s| above which the fitted inverse-tanh target is held (atanh diverges at 1)


# -- helpers shared with gp.py / diffusion.py --------------------------------------------------------------------------
def _per_axis(value, name: str) -> np.ndarray:
    a = np.asarray(value, dtype=np.float64)
    if a.ndim == 0:
        return np.full(3, float(a))
    if a.shape != (3,):
        raise ValueError(f"{name} must be a scalar or have length 3; got shape {a.shape}")
    return a.copy()


def _check_dt(dt) -> float:
    dt = float(dt)
    if not (dt > 0.0 and np.isfinite(dt)):
        raise ValueError(f"dt must be positive and finite; got {dt}")
    return dt


def _check_seed(seed, name: str = "seed") -> int:
    """Non-negative integer seed; anything else (``None``, NaN, negative, ...) is a ``ValueError``."""
    try:
        value = int(seed)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be an integer >= 0; got {seed!r}") from None
    if value < 0:
        raise ValueError(f"{name} must be an integer >= 0; got {seed!r}")
    return value


def _check_positive(value, name: str) -> float:
    """Finite ``value > 0`` (NaN and inf are rejected, which a plain ``value <= 0`` test would let through)."""
    value = float(value)
    if not (np.isfinite(value) and value > 0.0):
        raise ValueError(f"{name} must be finite and > 0; got {value}")
    return value


def _npz_path(path) -> Path:
    """The file :meth:`save_weights` writes for ``path``: a name without the ``.npz`` suffix gets it appended."""
    path = Path(path)
    return path if path.suffix == ".npz" else Path(str(path) + ".npz")


def _read_npz(path, label: str) -> tuple[Path, dict[str, np.ndarray]]:
    """Arrays of a weight archive written by ``save_weights`` (same name resolution: ``policy`` finds ``policy.npz``).

    A missing file stays a ``FileNotFoundError``; a file that is not a valid archive or has another ``kind`` is a ``ValueError``.
    """
    path = Path(path)
    if not path.is_file():
        path = _npz_path(path)
    try:
        with np.load(path, allow_pickle=False) as data:
            arrays = {k: data[k] for k in data.files}
    except (zipfile.BadZipFile, EOFError, KeyError) as exc:
        raise ValueError(f"{path}: not a readable weight archive ({exc})") from exc
    if "kind" not in arrays or str(arrays["kind"]) != label.lower():
        raise ValueError(f"{path}: not a {label} weight file")
    return path, arrays


def twist_scale(limits: RobotLimits) -> np.ndarray:
    """Per-axis twist normalisation ``(v_max, v_max, w_max)``."""
    return np.array([limits.v_max, limits.v_max, limits.w_max], dtype=np.float64)


def accel_scale(limits: RobotLimits) -> np.ndarray:
    """Per-axis acceleration limit ``(a_max, a_max, alpha_max)``."""
    return np.array([limits.a_max, limits.a_max, limits.alpha_max], dtype=np.float64)


def p_law(target: np.ndarray, current: np.ndarray, kp: np.ndarray, plant: PlantParams, feedforward: bool = True) -> np.ndarray:
    """Unclipped reference acceleration ``kp * (target - current) [+ (damping * target - disturbance) / gain]``."""
    u = kp * (target - current)
    if feedforward:
        u = u + (np.asarray(plant.damping) * target - np.asarray(plant.disturbance)) / np.asarray(plant.gain)
    return u


def to_numpy(value) -> np.ndarray:
    """float64 copy of an array-like or of a torch tensor (duck-typed, torch is not imported)."""
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.array(value, dtype=np.float64, copy=True)


def state_dict_to_arrays(state_dict: Mapping[str, object]) -> list[tuple[np.ndarray, np.ndarray]]:
    """``[(W, b), ...]`` of the ``Linear`` layers of a torch-style ``state_dict`` (``*.weight`` / ``*.bias`` in order).

    Torch stores ``weight`` as ``(out, in)``, the same layout used here. Layers without a bias get a zero bias.
    """
    layers: list[tuple[np.ndarray, np.ndarray]] = []
    pending: Optional[np.ndarray] = None
    for key, value in state_dict.items():
        arr = to_numpy(value)
        if key.endswith("weight") and arr.ndim == 2:
            if pending is not None:
                layers.append((pending, np.zeros(pending.shape[0])))
            pending = arr
        elif key.endswith("bias") and arr.ndim == 1:
            if pending is None or pending.shape[0] != arr.shape[0]:
                raise ValueError(f"bias {key!r} does not follow a matching weight")
            layers.append((pending, arr))
            pending = None
    if pending is not None:
        layers.append((pending, np.zeros(pending.shape[0])))
    if not layers:
        raise ValueError("state_dict contains no Linear layers (*.weight / *.bias)")
    return layers


class _LearnedController(BaseController):
    """Common plumbing of the three learning-style controllers: reference law, batch-size guard, seed, dt check."""

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, seed: int = 0, *,
                 kp=4.0, feedforward: bool = True, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.seed = _check_seed(seed)
        self.kp = _per_axis(kp, "kp")
        if not np.all(np.isfinite(self.kp) & (self.kp > 0.0)):
            raise ValueError(f"kp must be finite and > 0; got {kp}")
        if not np.all(np.asarray(plant.gain, dtype=np.float64) > 0.0):
            raise ValueError("nominal plant gain must be > 0")
        self.feedforward = bool(feedforward)
        self._twist_scale = twist_scale(self.limits)
        self._accel_scale = accel_scale(self.limits)
        self._batch: Optional[int] = None

    # -- batch bookkeeping -----------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear per-agent state. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))
        else:
            self._alloc(None)

    def _alloc(self, n: Optional[int]) -> None:
        self._batch = n

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    # -- reference law ---------------------------------------------------------------------------------------------
    def reference_action(self, target_twist, current_twist) -> np.ndarray:
        """``clip_control(p_law(...))``: the law the analytic initialisation approximates (same shapes as ``step``)."""
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        return self._finish(p_law(t, c, self.kp, self.plant, self.feedforward), squeeze)

    def _reference_map(self) -> tuple[np.ndarray, np.ndarray]:
        """``s = R x + s_bias``: the normalised reference action as an affine function of the observation."""
        idx = np.arange(3)
        gain = np.asarray(self.plant.gain, dtype=np.float64)
        ff = np.asarray(self.plant.damping, dtype=np.float64) / gain if self.feedforward else np.zeros(3)
        r = np.zeros((3, 9))
        r[idx, idx] = self.kp * self._twist_scale / self._accel_scale
        r[idx, 6 + idx] = ff * self._twist_scale / self._accel_scale
        s_bias = -np.asarray(self.plant.disturbance, dtype=np.float64) / gain / self._accel_scale if self.feedforward else np.zeros(3)
        return r, s_bias

    def observation(self, target_twist, current_twist) -> np.ndarray:
        """Normalised policy input ``[(target - current) / s, current / s, target / s]`` of shape ``(B, 9)``."""
        t, c, _ = self._as_batch(target_twist, current_twist)
        return self._observe(t, c)

    def _observe(self, t: np.ndarray, c: np.ndarray) -> np.ndarray:
        s = self._twist_scale
        return np.concatenate([(t - c) / s, c / s, t / s], axis=1)


def _orthogonal(rng: np.random.Generator, rows: int, cols: int, gain: float) -> np.ndarray:
    a = rng.standard_normal((max(rows, cols), min(rows, cols)))
    q, r = np.linalg.qr(a)
    q = q * np.where(np.diag(r) >= 0.0, 1.0, -1.0)
    if rows < cols:
        q = q.T
    return gain * q[:rows, :cols]


class DRLController(_LearnedController):
    """Deterministic tanh-MLP policy ``u = a * tanh(MLP(x))`` (see the module docstring).

    Parameters: ``hidden`` layer widths (default ``(64, 64)``); ``init`` ``"analytic"`` (approximates the reference
    law) or ``"random"`` (orthogonal, seeded); ``kp``/``feedforward`` define the reference law; ``explore`` adds
    Gaussian noise of std ``explore_std`` (normalised action units) from the seeded generator - off by default, so
    inference is deterministic. With ``explore=True`` the noise of an agent depends on the batch layout.
    """

    name = "drl"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, seed: int = 0, *,
                 hidden: Sequence[int] = (64, 64), init: str = "analytic", kp=4.0, feedforward: bool = True,
                 explore: bool = False, explore_std: float = 0.1, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, seed=seed, kp=kp, feedforward=feedforward, **params)
        self.hidden = tuple(int(h) for h in hidden)
        if any(h < 1 for h in self.hidden):
            raise ValueError(f"hidden widths must be >= 1; got {self.hidden}")
        if init not in ("analytic", "random"):
            raise ValueError(f"init must be 'analytic' or 'random'; got {init!r}")
        if not (np.isfinite(explore_std) and explore_std >= 0.0):
            raise ValueError(f"explore_std must be finite and >= 0; got {explore_std}")
        self.init = init
        self.explore = bool(explore)
        self.explore_std = float(explore_std)
        self.sizes = (9, *self.hidden, 3)
        if init == "analytic":
            self.weights, self.biases = self._analytic_init()
        else:
            self.weights, self.biases = self._random_init()
        self._rng = np.random.default_rng(self.seed)
        self.reset()

    # -- initialisation --------------------------------------------------------------------------------------------
    def _random_init(self) -> tuple[list[np.ndarray], list[np.ndarray]]:
        rng = np.random.default_rng(self.seed)
        n_layers = len(self.sizes) - 1
        ws, bs = [], []
        for i in range(n_layers):
            gain = np.sqrt(2.0) if i < n_layers - 1 else 0.01
            ws.append(_orthogonal(rng, self.sizes[i + 1], self.sizes[i], gain))
            bs.append(np.zeros(self.sizes[i + 1]))
        return ws, bs

    def _analytic_init(self) -> tuple[list[np.ndarray], list[np.ndarray]]:
        r, s_bias = self._reference_map()
        hidden = self.hidden
        if not hidden:
            return [r.copy()], [s_bias.copy()]
        if min(hidden) < 3:
            raise ValueError("analytic init needs every hidden width >= 3 (one unit per action axis)")
        idx = np.arange(3)
        units = hidden[-1] // 3
        use_features = units >= 3                      # centre unit + at least one knot pair per axis
        n_carry = len(hidden) - (1 if use_features else 0)
        ws: list[np.ndarray] = []
        bs: list[np.ndarray] = []
        prev = 9
        for j in range(n_carry):
            w = np.zeros((hidden[j], prev))
            b = np.zeros(hidden[j])
            if j == 0:
                w[:3] = _EPS * r
                b[:3] = _EPS * s_bias
            else:
                w[idx, idx] = 1.0
            ws.append(w)
            bs.append(b)
            prev = hidden[j]
        w_out = np.zeros((3, hidden[-1]))
        if not use_features:
            w_out[idx, idx] = 1.0 / _EPS                # z = s (soft saturation only)
            ws.append(w_out)
            bs.append(np.zeros(3))
            return ws, bs
        pairs = (units - 1) // 2
        knots = np.arange(1, pairs + 1) / pairs * _S_KNOT_MAX
        beta = 0.5 * pairs / _S_KNOT_MAX
        offsets = np.concatenate([[0.0], np.stack([knots, -knots], axis=1).ravel()])   # centre, +k1, -k1, ...
        w = np.zeros((hidden[-1], prev))
        b = np.zeros(hidden[-1])
        for i in range(3):
            for m, off in enumerate(offsets):
                row = i * units + m
                if n_carry == 0:
                    w[row] = beta * r[i]
                    b[row] = beta * (s_bias[i] - off)
                else:
                    w[row, i] = beta / _EPS
                    b[row] = -beta * off
        ws.append(w)
        bs.append(b)
        # least-squares fit of atanh(s) on the odd features, using the network's own (slightly non-linear) carriers
        grid = np.linspace(-1.6, 1.6, 1601)
        x = np.zeros((grid.size, 9))
        x[:, :3] = (grid[:, None] - s_bias[None, :]) / (self.kp * self._twist_scale / self._accel_scale)[None, :]
        h = x
        for wi, bi in zip(ws, bs):
            h = np.tanh(h @ wi.T + bi)
        target = np.arctanh(np.clip(grid, -_S_CAP, _S_CAP))
        wt = 1.0 / (0.03 + np.abs(grid))               # relative weighting keeps the fit tight near s = 0
        for i in range(3):
            block = h[:, i * units:(i + 1) * units]
            feats = np.concatenate([block[:, :1], block[:, 1:1 + 2 * pairs:2] + block[:, 2:2 + 2 * pairs:2]], axis=1)
            a = feats * wt[:, None]
            coef = np.linalg.solve(a.T @ a + 1e-8 * np.eye(feats.shape[1]), a.T @ (target * wt))
            w_out[i, i * units] = coef[0]
            w_out[i, i * units + 1:i * units + 1 + 2 * pairs:2] = coef[1:]
            w_out[i, i * units + 2:i * units + 2 + 2 * pairs:2] = coef[1:]
        ws.append(w_out)
        bs.append(np.zeros(3))
        return ws, bs

    # -- inference -------------------------------------------------------------------------------------------------
    def _policy(self, x: np.ndarray) -> np.ndarray:
        """Normalised action ``tanh(MLP(x))`` in ``[-1, 1]^3`` for observations ``x[B, 9]``."""
        h = x
        for w, b in zip(self.weights[:-1], self.biases[:-1]):
            h = np.tanh(h @ w.T + b)
        return np.tanh(h @ self.weights[-1].T + self.biases[-1])

    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        a = self._policy(self._observe(t, c))
        if self.explore:
            a = np.clip(a + self.explore_std * self._rng.standard_normal(a.shape), -1.0, 1.0)
        return self._finish(a * self._accel_scale, squeeze)

    def reset(self, batch_size: Optional[int] = None) -> None:
        super().reset(batch_size)
        self._rng = np.random.default_rng(self.seed)

    # -- weights ---------------------------------------------------------------------------------------------------
    def get_weights(self) -> dict[str, np.ndarray]:
        """Copy of the parameters as ``{"W0": ..., "b0": ..., "W1": ...}``."""
        out: dict[str, np.ndarray] = {}
        for i, (w, b) in enumerate(zip(self.weights, self.biases)):
            out[f"W{i}"] = w.copy()
            out[f"b{i}"] = b.copy()
        return out

    def set_layers(self, layers: Sequence[tuple[np.ndarray, np.ndarray]]) -> None:
        """Replace all parameters by ``[(W, b), ...]``; shapes must match ``self.sizes`` exactly."""
        if len(layers) != len(self.sizes) - 1:
            raise ValueError(f"expected {len(self.sizes) - 1} layers for sizes {self.sizes}; got {len(layers)}")
        ws, bs = [], []
        for i, (w, b) in enumerate(layers):
            w = to_numpy(w)
            b = to_numpy(b)
            want = (self.sizes[i + 1], self.sizes[i])
            if w.shape != want or b.shape != (want[0],):
                raise ValueError(f"layer {i}: expected W{want} and b({want[0]},); got W{w.shape} and b{b.shape}")
            if not (np.all(np.isfinite(w)) and np.all(np.isfinite(b))):
                raise ValueError(f"layer {i}: non-finite weights")
            ws.append(w)
            bs.append(b)
        self.weights, self.biases = ws, bs

    def set_weights(self, weights: Mapping[str, object]) -> None:
        """Load a mapping in the :meth:`get_weights` layout."""
        n = len(self.sizes) - 1
        missing = [k for i in range(n) for k in (f"W{i}", f"b{i}") if k not in weights]
        if missing:
            raise ValueError(f"missing weight arrays: {missing}")
        self.set_layers([(weights[f"W{i}"], weights[f"b{i}"]) for i in range(n)])

    def load_state_dict(self, state_dict: Mapping[str, object]) -> None:
        """Load a torch ``nn.Sequential``-style ``state_dict`` (tensors or arrays); layer shapes are validated."""
        self.set_layers(state_dict_to_arrays(state_dict))

    def save_weights(self, path) -> Path:
        """Write ``.npz`` (``kind``, ``sizes``, ``W<i>``, ``b<i>``); returns the path actually written."""
        path = _npz_path(path)
        np.savez(path, kind=np.array("drl"), sizes=np.array(self.sizes, dtype=np.int64), **self.get_weights())
        return path

    def load_weights(self, path) -> None:
        """Load an ``.npz`` written by :meth:`save_weights` (the same ``path`` string works, ``.npz`` is implied).

        Raises ``ValueError`` if the file is not a DRL weight archive or kind, sizes or shapes do not match, and
        ``FileNotFoundError`` if there is no such file.
        """
        path, data = _read_npz(path, "DRL")
        if "sizes" not in data:
            raise ValueError(f"{path}: missing 'sizes'")
        sizes = tuple(int(s) for s in np.ravel(data["sizes"]))
        if sizes != self.sizes:
            raise ValueError(f"{path}: layer sizes {sizes} do not match this controller {self.sizes}")
        self.set_weights({k: v for k, v in data.items() if k[0] in "Wb" and k[1:].isdigit()})
