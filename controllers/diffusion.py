"""Diffusion-policy control: a DDPM sampler over accelerations with a numpy noise-prediction network (no training here).

The action variable is the normalised acceleration ``x = u / a`` (``a = (a_max, a_max, alpha_max)``). Given the condition
``c = [(target - current) / s, current / s, target / s]`` (``s = (v_max, v_max, w_max)``) the policy runs ``K`` reverse
DDPM steps from ``x_K ~ N(0, I)`` with a noise predictor ``eps_theta(x_k, k, c)``, draws ``n_candidates`` actions per agent
and returns the one with the lowest one-step cost

    J(u) = || current + dt * (gain_nom * u - damping_nom * current + disturbance_nom) - target ||^2 + lam * ||u||^2

(multimodal candidate selection; all candidates are kept in ``last_candidates``). No learned performance is claimed:
the module ships the structure, deterministic sampling, weight IO and an analytic initialisation.

Noise predictor (one hidden ReLU layer with per-step FiLM gains, one tanh layer, one skip; sizes ``hidden = (H1, H2)``)

    h1 = gamma1[k] * relu(W1 [c; x] + b1)          h2 = gamma2[k] * tanh(W2 h1 + b2)          eps = Wo1 h1 + Wo2 h2 + bo

Analytic initialisation: the noise predictor is the exact ``E[eps | x_k]`` of a Gaussian action distribution centred on
the reference action ``mu(c) = u* / a`` (``u* = kp (target - current) [+ nominal feed-forward]``, see
:mod:`controllers.drl`) with per-axis std ``sigma``. With ``abar_k`` the cumulative product of ``1 - beta`` and
``v_k = abar_k sigma^2 + 1 - abar_k``

    eps(x_k) = sqrt(1 - abar_k) / v_k * (x_k - sqrt(abar_k) mu(c))

which is affine in ``(c, x_k)`` with step-dependent coefficients. ``relu(z) - relu(-z) = z`` makes the ReLU layer carry the
linear terms exactly, and the FiLM gains ``gamma1[k]`` hold the step-dependent coefficients, so the network reproduces
the closed form to rounding error (checked in the tests). The reverse variance per step is the exact Gaussian posterior
variance ``v_{k-1} (1 - alpha_k v_{k-1} / v_k)`` (``v_{-1} = sigma^2``), so the sampled actions have mean ``mu`` and std
``sigma`` (``variance="posterior"`` or ``"beta"`` select the usual DDPM choices instead; they under/over-shoot the std).

``mixture_modes=2`` builds a symmetric two-mode target: two Gaussians at ``mu +/- mode_offset`` along the action axis
``mode_axis`` (default 1, i.e. the y acceleration: pass left or right). The exact score of that mixture is
``eps = sqrt(1 - abar_k) / v_k * (x_k - sqrt(abar_k) (mu + delta e_j T))`` with
``T = tanh(delta sqrt(abar_k) / v_k * (x_k - sqrt(abar_k) mu)_j)``, which the tanh layer realises exactly: the samples
cover both modes instead of collapsing to their mean. A closed loop that keeps choosing a lateral mode does not converge
to the target, so the mixture is a demonstration/planning-time option and the default is one mode.

Schedule check: the reverse chain starts from ``N(0, I)`` although the true marginal of ``x_K`` is centred on
``sqrt(abar_K) mu``. For the analytic init this start noise reaches the sample scaled by ``prior_leak()``; a schedule that
ends too close to the data (``K = 1``, or a small ``beta_end`` with few steps) inflates the sampled std by
``sqrt(1 + (leak / sigma)^2)`` (about 25x for ``K = 1``), so the constructor rejects it (``leak > 0.25 sigma``, i.e. more
than ~3 % std inflation). The default and every ``K >= 2`` with the default betas stay below 0.02 sigma.

Closed-loop accuracy is statistical, not guaranteed: the selected action carries the sampling noise (std ``sigma * a``,
0.08 acceleration units by default), which a step of ``dt`` turns into a twist error of order ``dt`` times that. The
"error < 0.05 within 3 s" acceptance holds for the fixed test seeds; over 20 000 independent agents on the nominal plant
(target (1, 0, 0), seed 77, error norm over t = 3 ... 6 s) the worst agent reaches 0.0581 at dt = 0.25 (1 agent in 20 000
is above 0.05, the 99.99th percentile is 0.048) and 0.022 at dt = 0.1. An episode of 128 agents at dt = 0.25 therefore
exceeds 0.05 with a probability of roughly 0.6 %; for dt <= 0.1 the tail stays well inside the limit.

Randomness: agent ``j`` of a batch owns the stream ``SeedSequence(seed, spawn_key=(agent_index + j,))``, drawn with a fixed
layout every call. Hence a batch equals independent single-agent controllers built with ``agent_index=j`` (row 0 equals
a plain single controller with the same seed), and the result is deterministic given the seed and the call order.
``reset`` re-creates the streams, so a repeated episode replays exactly.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional, Sequence

import numpy as np

from planners.types import RobotLimits

from .drl import _LearnedController, _check_dt, _check_positive, _check_seed, _npz_path, _per_axis, _read_npz, to_numpy
from .plant import NOMINAL_PLANT, PlantParams, clip_control

_PARAM_KEYS = ("W1", "b1", "gamma1", "W2", "b2", "gamma2", "Wo1", "Wo2", "bo")
_MIN_HIDDEN = (16, 1)      # units needed by the analytic construction (see _analytic_params)
_MAX_LEAK = 0.25           # largest tolerated ratio leak / sigma of the analytic init (std inflation <= ~3 %)


class DiffusionPolicyController(_LearnedController):
    """DDPM sampler + numpy noise predictor + lowest-one-step-cost candidate selection (see the module docstring).

    Parameters: ``K`` reverse steps (10); ``n_candidates`` (8); ``sigma`` per-axis std of the analytic action
    distribution in normalised units (0.01); ``hidden=(H1, H2)`` (32, 8); ``schedule`` ``"linear"`` (default) or
    ``"geometric"`` beta schedule from ``beta_start`` to ``beta_end`` (3e-4 -> 0.5, ``abar_K`` ~ 0.04 so the start
    from N(0, I) is consistent; the small first betas resolve the mode split of the mixture); ``variance`` reverse
    variance rule; ``lam`` weight of the ``||u||^2`` term of the selection cost (default 1e-4: small enough that the
    minimiser of J stays close to the reference law for dt >= 0.02, since at the target twist J is
    ``dt^2 |u - damping * target|^2 + lam |u|^2``); ``mixture_modes`` 1 or 2; ``mode_offset`` half distance of the two
    modes (normalised units, 0.4); ``mode_axis`` action axis of the offset; ``agent_index`` stream offset;
    ``init`` ``"analytic"`` or ``"random"`` (small gaussian weights, seeded).
    """

    name = "diffusion"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, seed: int = 0, *,
                 K: int = 10, n_candidates: int = 8, kp=4.0, feedforward: bool = True, sigma=0.01,
                 hidden: Sequence[int] = (32, 8), schedule: str = "linear", beta_start: float = 3e-4,
                 beta_end: float = 0.5, variance: str = "analytic", lam: float = 1e-4, mixture_modes: int = 1,
                 mode_offset: float = 0.4, mode_axis: int = 1, agent_index: int = 0, init: str = "analytic",
                 **params: object) -> None:
        super().__init__(limits=limits, plant=plant, seed=seed, kp=kp, feedforward=feedforward, **params)
        self.K = int(K)
        self.n_candidates = int(n_candidates)
        if self.K < 1 or self.n_candidates < 1:
            raise ValueError("K and n_candidates must be >= 1")
        self.sigma = _per_axis(sigma, "sigma")
        if not np.all(np.isfinite(self.sigma) & (self.sigma > 0.0)):
            raise ValueError(f"sigma must be finite and > 0; got {sigma}")
        self.hidden = tuple(int(h) for h in hidden)
        if len(self.hidden) != 2 or min(self.hidden) < 1:
            raise ValueError(f"hidden must be (H1, H2) with positive widths; got {tuple(hidden)}")
        if schedule not in ("linear", "geometric"):
            raise ValueError(f"schedule must be 'linear' or 'geometric'; got {schedule!r}")
        if variance not in ("analytic", "posterior", "beta"):
            raise ValueError(f"variance must be 'analytic', 'posterior' or 'beta'; got {variance!r}")
        if init not in ("analytic", "random"):
            raise ValueError(f"init must be 'analytic' or 'random'; got {init!r}")
        if int(mixture_modes) not in (1, 2):
            raise ValueError("mixture_modes must be 1 or 2 (the exact analytic score is implemented for these)")
        if int(mode_axis) not in (0, 1, 2) or not (np.isfinite(lam) and lam >= 0.0):
            raise ValueError("mode_axis must be 0, 1 or 2 and lam finite and >= 0")
        self.agent_index = _check_seed(agent_index, "agent_index")
        self.mode_offset = _check_positive(mode_offset, "mode_offset")
        self.schedule = schedule
        self.variance = variance
        self.lam = float(lam)
        self.mixture_modes = int(mixture_modes)
        self.mode_axis = int(mode_axis)
        self.init = init
        if not (0.0 < beta_start < 1.0 and 0.0 < beta_end < 1.0):
            raise ValueError("beta_start and beta_end must lie in (0, 1)")
        betas = (np.linspace(beta_start, beta_end, self.K) if schedule == "linear"
                 else np.geomspace(beta_start, beta_end, self.K))
        self._set_schedule(betas)
        self.rev_var = self._reverse_variance()
        if init == "analytic":
            if self.hidden[0] < _MIN_HIDDEN[0] or self.hidden[1] < _MIN_HIDDEN[1]:
                raise ValueError(f"analytic init needs hidden >= {_MIN_HIDDEN}; got {self.hidden}")
            leak = self.prior_leak()
            if np.any(leak > _MAX_LEAK * self.sigma):
                raise ValueError(
                    f"the schedule ends too close to the data (abar_K = {self.abar[-1]:.4g}): the N(0, I) start would "
                    f"inflate the sampled std by a factor {float(np.max(np.sqrt(1.0 + (leak / self.sigma) ** 2))):.3g}; "
                    "use more steps or a larger beta_end")
            self.params = self._analytic_params()
        else:
            self.params = self._random_params()
        self._gens: list[np.random.Generator] = []
        self.last_candidates: Optional[np.ndarray] = None
        self.last_costs: Optional[np.ndarray] = None
        self.last_index: Optional[np.ndarray] = None
        self.reset()

    # -- schedule --------------------------------------------------------------------------------------------------
    def _set_schedule(self, betas: np.ndarray) -> None:
        betas = np.asarray(betas, dtype=np.float64)
        if betas.shape != (self.K,) or not np.all((betas > 0.0) & (betas < 1.0)):
            raise ValueError(f"betas must have shape ({self.K},) with values in (0, 1)")
        self.betas = betas.copy()
        self.alphas = 1.0 - betas
        self.abar = np.cumprod(self.alphas)

    def _reverse_variance(self) -> np.ndarray:
        """Per-step, per-axis variance ``[K, 3]`` of the noise added by the reverse step ``k -> k - 1`` (``k = 0`` gives x_0)."""
        b, a, ab = self.betas[:, None], self.alphas[:, None], self.abar[:, None]
        ab_prev = np.concatenate([[1.0], self.abar[:-1]])[:, None]
        if self.variance == "beta":
            return np.repeat(b, 3, axis=1)
        if self.variance == "posterior":
            return np.repeat(b * (1.0 - ab_prev) / (1.0 - ab), 3, axis=1)
        s2 = self.sigma[None, :] ** 2
        v, v_prev = ab * s2 + 1.0 - ab, ab_prev * s2 + 1.0 - ab_prev
        return v_prev * (1.0 - a * v_prev / v)

    def prior_leak(self) -> np.ndarray:
        """Per-axis weight with which the ``N(0, I)`` start ``x_K`` survives in the final sample of the analytic init.

        The reverse mean is affine, ``x_{k-1} = d_k x_k + ...`` with ``d_k = (1 - beta_k / v_k) / sqrt(alpha_k)``, so the
        start noise reaches ``x_0`` scaled by ``prod_k d_k`` and inflates the std from ``sigma`` to
        ``sqrt(sigma^2 + leak^2)``. It vanishes when the schedule ends in (almost) pure noise; it is large for a single
        step (``K = 1``) or a schedule that stops early.
        """
        v = self.abar[:, None] * self.sigma[None, :] ** 2 + 1.0 - self.abar[:, None]
        d = (1.0 - self.betas[:, None] / v) / np.sqrt(self.alphas)[:, None]
        return np.abs(np.prod(d, axis=0))

    # -- parameters ------------------------------------------------------------------------------------------------
    def _analytic_params(self) -> dict[str, np.ndarray]:
        r, s_bias = self._reference_map()
        h1, h2 = self.hidden
        k_steps = self.K
        sq = np.sqrt(self.abar)                                     # [K]
        v = self.abar[:, None] * self.sigma[None, :] ** 2 + 1.0 - self.abar[:, None]    # [K, 3]
        c1 = np.sqrt(1.0 - self.abar)[:, None] / v                  # [K, 3]  coefficient of x_k
        w1, b1, g1 = np.zeros((h1, 12)), np.zeros(h1), np.ones((k_steps, h1))
        w2, b2, g2 = np.zeros((h2, h1)), np.zeros(h2), np.ones((k_steps, h2))
        wo1, wo2, bo = np.zeros((3, h1)), np.zeros((3, h2)), np.zeros(3)
        for i in range(3):
            # x_i = relu(x_i) - relu(-x_i), gain c1  (units 0..5);  s*_i likewise, gain c1 sqrt(abar)  (units 6..11)
            w1[2 * i, 9 + i], w1[2 * i + 1, 9 + i] = 1.0, -1.0
            g1[:, 2 * i] = g1[:, 2 * i + 1] = c1[:, i]
            w1[6 + 2 * i, :9], w1[6 + 2 * i + 1, :9] = r[i], -r[i]
            b1[6 + 2 * i], b1[6 + 2 * i + 1] = s_bias[i], -s_bias[i]
            g1[:, 6 + 2 * i] = g1[:, 6 + 2 * i + 1] = c1[:, i] * sq
            wo1[i, 2 * i], wo1[i, 2 * i + 1] = 1.0, -1.0
            wo1[i, 6 + 2 * i], wo1[i, 6 + 2 * i + 1] = -1.0, 1.0
        if self.mixture_modes == 2:
            j, delta = self.mode_axis, self.mode_offset
            kappa = delta * sq / v[:, j]
            # units 12..15 carry kappa*x_j and kappa*sqrt(abar)*s*_j; the tanh unit forms their difference
            w1[12, 9 + j], w1[13, 9 + j] = 1.0, -1.0
            w1[14, :9], w1[15, :9] = r[j], -r[j]
            b1[14], b1[15] = s_bias[j], -s_bias[j]
            g1[:, 12] = g1[:, 13] = kappa
            g1[:, 14] = g1[:, 15] = kappa * sq
            w2[0, 12], w2[0, 13], w2[0, 14], w2[0, 15] = 1.0, -1.0, -1.0, 1.0
            g2[:, 0] = c1[:, j] * sq * delta
            wo2[j, 0] = -1.0
        return {"W1": w1, "b1": b1, "gamma1": g1, "W2": w2, "b2": b2, "gamma2": g2, "Wo1": wo1, "Wo2": wo2, "bo": bo}

    def _random_params(self) -> dict[str, np.ndarray]:
        rng = np.random.default_rng(self.seed)
        h1, h2 = self.hidden
        return {"W1": 0.3 * rng.standard_normal((h1, 12)), "b1": np.zeros(h1), "gamma1": np.ones((self.K, h1)),
                "W2": 0.3 * rng.standard_normal((h2, h1)), "b2": np.zeros(h2), "gamma2": np.ones((self.K, h2)),
                "Wo1": 0.1 * rng.standard_normal((3, h1)), "Wo2": 0.1 * rng.standard_normal((3, h2)), "bo": np.zeros(3)}

    def _param_shapes(self) -> dict[str, tuple]:
        h1, h2 = self.hidden
        return {"W1": (h1, 12), "b1": (h1,), "gamma1": (self.K, h1), "W2": (h2, h1), "b2": (h2,),
                "gamma2": (self.K, h2), "Wo1": (3, h1), "Wo2": (3, h2), "bo": (3,)}

    # -- randomness and state --------------------------------------------------------------------------------------
    def _alloc(self, n: Optional[int]) -> None:
        self._batch = n
        self._gens = [] if n is None else [
            np.random.Generator(np.random.PCG64(np.random.SeedSequence(self.seed, spawn_key=(self.agent_index + j,))))
            for j in range(n)]

    # -- sampling --------------------------------------------------------------------------------------------------
    def noise_prediction(self, target_twist, current_twist, x, k: int) -> np.ndarray:
        """``eps_theta(x, k, condition)`` for noisy actions ``x[B, n, 3]`` (or ``[B, 3]``) at reverse step ``k``."""
        t, c, _ = self._as_batch(target_twist, current_twist)
        x = np.asarray(x, dtype=np.float64)
        squeeze = x.ndim == 2
        if squeeze:
            x = x[:, None, :]
        if x.ndim != 3 or x.shape[0] != t.shape[0] or x.shape[-1] != 3 or not 0 <= int(k) < self.K:
            raise ValueError("x must be [B, n, 3] matching the batch and k must be in [0, K)")
        b, n = x.shape[:2]
        eps = self._eps(self._condition_term(self._observe(t, c), n), x.reshape(b * n, 3), int(k)).reshape(b, n, 3)
        return eps[:, 0] if squeeze else eps

    def _condition_term(self, cond: np.ndarray, n: int) -> np.ndarray:
        """Step-independent part of layer 1, one row per (agent, candidate): ``[B * n, H1]``."""
        return np.repeat(cond @ self.params["W1"][:, :9].T + self.params["b1"], n, axis=0)

    def _eps(self, cond_term: np.ndarray, x: np.ndarray, k: int) -> np.ndarray:
        """Noise prediction for the flat rows ``x[N, 3]`` given ``cond_term[N, H1]``.

        The FiLM gains multiply the ReLU/tanh outputs, so they are folded into the weights of the following matmuls
        (same value, but no element-wise pass over the ``[N, H]`` activations).
        """
        p = self.params
        r1 = np.maximum(x @ p["W1"][:, 9:].T + cond_term, 0.0)
        t2 = np.tanh(r1 @ (p["W2"] * p["gamma1"][k]).T + p["b2"])
        return r1 @ (p["Wo1"] * p["gamma1"][k]).T + t2 @ (p["Wo2"] * p["gamma2"][k]).T + p["bo"]

    def _sample(self, cond: np.ndarray, n: int) -> np.ndarray:
        """Reverse DDPM chain: normalised actions ``[B, n, 3]`` clipped to ``[-1, 1]``."""
        b, k_steps = cond.shape[0], self.K
        noise = np.empty((b, k_steps + 1, n * 3))       # [x_K, z_{K-1}, ..., z_0]; flat (n, 3) keeps the loops long
        for j, gen in enumerate(self._gens):
            noise[j] = gen.standard_normal((k_steps + 1, n * 3))
        x = noise[:, 0].copy()
        cond_term = self._condition_term(cond, n)
        std = np.tile(np.sqrt(self.rev_var), (1, n))    # [K, n * 3]
        inv_sqrt_alpha = 1.0 / np.sqrt(self.alphas)
        eps_coef = self.betas / np.sqrt(1.0 - self.abar) * inv_sqrt_alpha
        for j, k in enumerate(range(k_steps - 1, -1, -1)):
            eps = self._eps(cond_term, x.reshape(b * n, 3), k).reshape(b, n * 3)
            x = x * inv_sqrt_alpha[k] - eps_coef[k] * eps + std[k] * noise[:, 1 + j]
        return np.clip(x, -1.0, 1.0).reshape(b, n, 3)

    def sample_actions(self, target_twist, current_twist, n: Optional[int] = None) -> np.ndarray:
        """``n`` (default ``n_candidates``) sampled accelerations per agent in physical units, ``[B, n, 3]`` (``[n, 3]``
        for unbatched input), limited per axis to the actuation box but *not* to the joint ``(ax, ay)`` norm.
        Consumes the agents' random streams."""
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        n = self.n_candidates if n is None else int(n)
        if n < 1:
            raise ValueError("n must be >= 1")
        out = self._sample(self._observe(t, c), n) * self._accel_scale
        return out[0] if squeeze else out

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        cand = clip_control(self._sample(self._observe(t, c), self.n_candidates) * self._accel_scale, self.limits)
        cur = c[:, None, :]
        nxt = cur + dt * (np.asarray(self.plant.gain) * cand - np.asarray(self.plant.damping) * cur
                          + np.asarray(self.plant.disturbance))
        cost = ((nxt - t[:, None, :]) ** 2).sum(-1) + self.lam * (cand ** 2).sum(-1)
        idx = np.argmin(cost, axis=1)
        u = cand[np.arange(cand.shape[0]), idx]
        self.last_candidates = cand[0] if squeeze else cand
        self.last_costs = cost[0] if squeeze else cost
        self.last_index = idx[0] if squeeze else idx
        return self._finish(u, squeeze)

    @property
    def candidate_diversity(self):
        """Mean pairwise distance between the candidates of the last step, in normalised action units: ``()`` for
        unbatched input, ``[B]`` otherwise (``None`` before the first step). ~1.6 sigma for a single mode; it grows to
        about the mode separation for a two-mode target."""
        if self.last_candidates is None:
            return None
        z = self.last_candidates / self._accel_scale
        z3 = z[None] if z.ndim == 2 else z
        n = z3.shape[1]
        if n < 2:
            out = np.zeros(z3.shape[0])
        else:
            out = np.linalg.norm(z3[:, :, None, :] - z3[:, None, :, :], axis=-1).sum(axis=(1, 2)) / (n * (n - 1))
        return out[0] if z.ndim == 2 else out

    @property
    def info(self) -> dict:
        """``{"candidates", "costs", "index"}`` of the last step (empty before the first step)."""
        return {"candidates": self.last_candidates, "costs": self.last_costs, "index": self.last_index}

    # -- weights ---------------------------------------------------------------------------------------------------
    def get_weights(self) -> dict[str, np.ndarray]:
        """Copy of the network parameters plus the sampler tables ``betas`` and ``rev_var``."""
        out = {k: v.copy() for k, v in self.params.items()}
        out["betas"] = self.betas.copy()
        out["rev_var"] = self.rev_var.copy()
        return out

    def set_weights(self, weights: Mapping[str, object]) -> None:
        """Load a mapping in the :meth:`get_weights` layout; shapes and finiteness are validated, ``betas``/``rev_var``
        (when present) replace the sampler tables."""
        missing = [k for k in _PARAM_KEYS if k not in weights]
        if missing:
            raise ValueError(f"missing weight arrays: {missing}")
        new = {}
        for key, shape in self._param_shapes().items():
            arr = to_numpy(weights[key])
            if arr.shape != shape:
                raise ValueError(f"{key}: expected shape {shape}; got {arr.shape}")
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"{key}: non-finite weights")
            new[key] = arr
        betas = to_numpy(weights["betas"]) if "betas" in weights else self.betas
        rev_var = to_numpy(weights["rev_var"]) if "rev_var" in weights else self.rev_var
        if rev_var.shape != (self.K, 3) or not np.all(np.isfinite(rev_var)) or np.any(rev_var < 0.0):
            raise ValueError(f"rev_var must be a non-negative array of shape ({self.K}, 3)")
        self._set_schedule(betas)                 # validates shape and range before anything is replaced
        self.rev_var = rev_var
        self.params = new

    def save_weights(self, path) -> Path:
        """Write ``.npz`` (``kind``, ``K``, ``hidden``, parameters, ``betas``, ``rev_var``); returns the path written."""
        path = _npz_path(path)
        np.savez(path, kind=np.array("diffusion"), K=np.array(self.K), hidden=np.array(self.hidden, dtype=np.int64),
                 **self.get_weights())
        return path

    def load_weights(self, path) -> None:
        """Load an ``.npz`` written by :meth:`save_weights` (the same ``path`` string works, ``.npz`` is implied).

        Raises ``ValueError`` if the file is not a diffusion weight archive or ``K``, ``hidden`` or a shape does not
        match, and ``FileNotFoundError`` if there is no such file.
        """
        path, data = _read_npz(path, "diffusion")
        missing = [k for k in ("K", "hidden") if k not in data]
        if missing:
            raise ValueError(f"{path}: missing {missing}")
        try:
            k_file, hidden_file = int(data["K"]), tuple(int(h) for h in np.ravel(data["hidden"]))
        except (TypeError, ValueError):
            raise ValueError(f"{path}: malformed 'K' or 'hidden'") from None
        if k_file != self.K or hidden_file != self.hidden:
            raise ValueError(f"{path}: K/hidden {k_file}/{hidden_file} do not match this controller {self.K}/{self.hidden}")
        self.set_weights({k: v for k, v in data.items() if k not in ("kind", "K", "hidden")})
