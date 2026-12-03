"""Box-constrained convex QP solver shared by the model-based controllers (MPC, WBC).

    minimise   0.5 x^T H x + g^T x      subject to   lb <= x <= ub

``H`` is symmetric positive semi-definite. The solver is FISTA (accelerated projected gradient) with a fixed step
``1/L`` and the gradient-based adaptive restart of O'Donoghue and Candes, which removes the ripples of plain momentum on
ill-conditioned problems. It needs no factorisation, so it batches over agents with plain numpy matrix products.

* ``L`` is a certified upper bound of ``lambda_max(H)``: ``tr(H^64)^(1/64)`` (six squarings, at most ``n^(1/64)`` above
  the true value, never above the Gershgorin row-sum bound), or the Gershgorin bound itself with
  ``lipschitz_method="gershgorin"``. Unlike a power iteration it has no start vector that could miss the dominant
  direction, so the step ``1/L`` always stays inside the convergence range of the accelerated method.
* Agents are independent: an agent leaves the working set as soon as its own residual is below ``tol`` (the others go
  on), so the iterates of an agent do not depend on which other problems are in the batch.
* The residual is the *gradient mapping* ``|x - P(x - grad f(x) / L)|_inf``. It is in the units of ``x`` (a stopping
  tolerance that does not change when the objective is rescaled) and vanishes exactly at a KKT point. The plain
  projected-gradient residual ``|x - P(x - grad f(x))|_inf`` is reported as ``info["kkt"]``.
"""
from __future__ import annotations

import numpy as np

_SQUARINGS = 6  # tr(H^(2^6))^(1/64) lies within n^(1/64) (< 1.08 up to n = 200) of lambda_max
_ROUNDING_MARGIN = 1.0 + 1e-8  # covers the floating point error of the repeated squaring


def _clip(a: np.ndarray, lo, hi) -> np.ndarray:
    return np.minimum(np.maximum(a, lo), hi)  # cheaper than np.clip for the small arrays used here


def _matvec(H: np.ndarray, x: np.ndarray) -> np.ndarray:
    """``H x`` for ``x`` of shape ``[B, n]``; ``H`` is ``[n, n]`` (shared) or ``[B, n, n]``."""
    if H.ndim == 2:
        return x @ H  # H is symmetric, so x @ H == (H @ x^T)^T
    return np.matmul(H, x[..., None])[..., 0]


def estimate_lipschitz(H: np.ndarray, method: str = "power") -> np.ndarray:
    """Upper bound of ``lambda_max`` of symmetric PSD ``H`` (``[n, n]`` or ``[B, n, n]``); shape ``[]`` or ``[B]``.

    ``"power"``: ``tr(H^64)^(1/64)``, by six matrix squarings. For PSD ``H``, ``tr(H^k) = sum(lambda_i^k) >= lambda_max^k``,
    so this is valid for every matrix, whatever its eigenvectors, and ``tr(H^k) <= n lambda_max^k`` keeps it within
    ``n^(1/64)`` of the truth. ``H`` is scaled by its Gershgorin bound first (the powers stay finite) and the result is
    capped by that bound.
    ``"gershgorin"``: the largest absolute row sum (valid but up to a factor ``n`` loose).
    """
    H = np.asarray(H, dtype=np.float64)
    gersh = np.abs(H).sum(axis=-1).max(axis=-1)
    if method == "gershgorin":
        return gersh
    if method != "power":
        raise ValueError(f"unknown Lipschitz method {method!r}")
    scale = np.where(gersh > 0.0, gersh, 1.0)
    M = H / scale[..., None, None]  # spectrum inside [-1, 1]
    for _ in range(_SQUARINGS):
        M = np.matmul(M, M)
    trace = np.trace(M, axis1=-2, axis2=-1)
    return np.minimum(scale * np.maximum(trace, 0.0) ** (1.0 / 2 ** _SQUARINGS) * _ROUNDING_MARGIN, gersh)


def solve_box_qp(H, g, lb, ub, x0=None, max_iter: int = 500, tol: float = 1e-8, lipschitz=None,
                 lipschitz_method: str = "power") -> tuple[np.ndarray, dict]:
    """Minimise ``0.5 x^T H x + g^T x`` s.t. ``lb <= x <= ub`` for one problem or a batch.

    Shapes: ``H`` ``[n, n]`` (shared by all agents) or ``[B, n, n]``; ``g`` ``[n]`` or ``[B, n]``; ``lb``/``ub`` scalars,
    ``[n]`` or ``[B, n]`` (``+-inf`` allowed, but a singular ``H`` needs finite bounds); ``x0`` ``[n]`` or ``[B, n]``
    (projected onto the box; default: the projection of 0). ``lipschitz`` overrides the estimate of ``lambda_max(H)``
    (scalar or ``[B]``). The result is ``[n]`` if ``H`` is 2-D and ``g`` 1-D, else ``[B, n]``.

    ``info``: ``iterations`` (int, the maximum over agents), ``iters`` (per agent), ``residual`` (gradient mapping at the
    returned ``x``), ``kkt`` (projected-gradient residual), ``converged`` (``residual <= tol``), ``lipschitz``; the per
    agent entries are scalars for an unbatched problem.
    """
    H = np.asarray(H, dtype=np.float64)
    g = np.asarray(g, dtype=np.float64)
    if H.ndim not in (2, 3) or H.shape[-1] != H.shape[-2]:
        raise ValueError(f"H must be [n, n] or [B, n, n]; got {H.shape}")
    n = H.shape[-1]
    if g.shape[-1] != n or g.ndim not in (1, 2):
        raise ValueError(f"g must be [n] or [B, n] with n={n}; got {g.shape}")
    unbatched = H.ndim == 2 and g.ndim == 1
    B = g.shape[0] if g.ndim == 2 else (H.shape[0] if H.ndim == 3 else 1)
    if H.ndim == 3 and H.shape[0] != B:
        raise ValueError(f"H batch {H.shape[0]} does not match g batch {B}")
    g = np.broadcast_to(g, (B, n))
    lo = np.asarray(lb, dtype=np.float64)
    hi = np.asarray(ub, dtype=np.float64)
    if np.any(lo > hi):
        raise ValueError("lb must not exceed ub")
    per_agent_bounds = lo.ndim == 2 or hi.ndim == 2
    if per_agent_bounds:
        lo, hi = np.broadcast_to(lo, (B, n)), np.broadcast_to(hi, (B, n))
    H = 0.5 * (H + np.swapaxes(H, -1, -2))

    x = np.zeros((B, n)) if x0 is None else np.broadcast_to(np.asarray(x0, dtype=np.float64), (B, n))
    x = _clip(x, lo, hi)
    L = estimate_lipschitz(H, lipschitz_method) if lipschitz is None else np.asarray(lipschitz, dtype=np.float64)
    L = np.broadcast_to(np.maximum(L, 1e-12), (B,)) if (L.ndim == 1 or H.ndim == 3) else np.maximum(L, 1e-12)
    inv_l = 1.0 / L if L.ndim == 0 else (1.0 / L)[:, None]
    L_out = L

    x_out = np.empty((B, n))
    iters = np.full(B, max_iter, dtype=np.int64)
    idx = np.arange(B)  # working set -> original agent
    y = x.copy()
    Hx = _matvec(H, x)
    Hy = Hx.copy()
    t = np.ones(B)
    Hw, gw, low, hiw = H, g, lo, hi
    for k in range(max_iter + 1):
        # gradient mapping at the current iterate (Hx is kept current by the linear recurrence below)
        res = np.abs(x - _clip(x - (Hx + gw) * inv_l, low, hiw)).max(axis=1)
        newly = res <= tol
        if k == max_iter:
            x_out[idx] = x
            break
        if newly.any():
            x_out[idx[newly]] = x[newly]
            iters[idx[newly]] = k
            keep = ~newly
            if not keep.any():
                break
            idx, x, y, Hx, Hy, t, gw = idx[keep], x[keep], y[keep], Hx[keep], Hy[keep], t[keep], gw[keep]
            if Hw.ndim == 3:
                Hw = Hw[keep]
            if per_agent_bounds:
                low, hiw = low[keep], hiw[keep]
            if inv_l.ndim == 2:
                inv_l = inv_l[keep]
        x_new = _clip(y - (Hy + gw) * inv_l, low, hiw)
        d = x_new - x
        restart = ((y - x_new) * d).sum(axis=1) > 0.0
        t_new = np.where(restart, 1.0, 0.5 * (1.0 + np.sqrt(1.0 + 4.0 * t * t)))
        beta = np.where(restart, 0.0, (t - 1.0) / t_new)[:, None]
        Hx_new = _matvec(Hw, x_new)
        Hy = Hx_new + beta * (Hx_new - Hx)
        y = x_new + beta * d
        x, Hx, t = x_new, Hx_new, t_new

    x = x_out
    Hx = _matvec(H, x)  # exact products for the reported residuals (the recurrence drifts at the 1e-16 level)
    grad = Hx + g
    inv_l = 1.0 / L_out if L_out.ndim == 0 else (1.0 / L_out)[:, None]
    residual = np.abs(x - _clip(x - grad * inv_l, lo, hi)).max(axis=1)
    kkt = np.abs(x - _clip(x - grad, lo, hi)).max(axis=1)
    converged = residual <= tol
    info = {"iterations": int(iters.max()), "iters": iters, "residual": residual, "kkt": kkt, "converged": converged,
            "lipschitz": L_out}
    if unbatched:
        info.update(iters=int(iters[0]), residual=float(residual[0]), kkt=float(kkt[0]), converged=bool(converged[0]))
        return x[0], info
    return x, info
