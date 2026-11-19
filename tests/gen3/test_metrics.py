"""sim2d_gen3.metrics on small synthetic data with known answers; bootstrap determinism and hierarchy."""
from collections import Counter

import numpy as np
import pytest

from sim2d_gen3 import metrics as M


def test_time_to_fraction_and_d95():
    trace = [0.1, 0.5, 0.89, 0.9, 0.96]
    assert M.time_to_fraction(trace, 0.9) == 4
    assert M.time_to_fraction(trace, 0.5) == 2
    assert M.time_to_fraction(trace, 0.99) is None
    assert M.d95_with_censoring(trace, 10) == (5, False)
    assert M.d95_with_censoring(trace, 4) == (4, True)          # the hit at decision 5 is beyond the horizon
    assert M.d95_with_censoring([0.2, 0.3], 1200) == (1200, True)
    with pytest.raises(ValueError):
        M.time_to_fraction(trace, 0.0)


def _km_area(times, events, horizon):
    """Kaplan-Meier area under S(t) on [0, horizon) for integer times (decisions)."""
    times, events = np.asarray(times), np.asarray(events, bool)
    s, area = 1.0, 0.0
    for t in range(horizon):
        area += s                                   # S(t) = P(T > t) on the step [t, t+1)
        at_risk = np.count_nonzero(times > t)
        d = np.count_nonzero((times == t + 1) & events)
        if at_risk:
            s *= 1.0 - d / at_risk
    return area


def test_restricted_mean_is_the_capped_mean_and_the_km_area():
    values = [10, 20, 100, 100, 35]
    censored = [False, False, True, True, False]
    assert M.restricted_mean(values, censored, 100) == pytest.approx((10 + 20 + 100 + 100 + 35) / 5)
    events = [not c for c in censored]
    assert M.restricted_mean(values, censored, 100) == pytest.approx(_km_area(values, events, 100))
    with pytest.raises(ValueError):
        M.restricted_mean([10, 50], [False, True], 100)        # early censoring is not administrative


def test_rates_median():
    c = [False, True, False, False]
    assert M.success_rate(c) == pytest.approx(0.75)
    assert M.censoring_rate(c) == pytest.approx(0.25)
    assert M.median_with_censoring([10, 100, 30, 20], c, 100) == pytest.approx(25.0)
    assert M.median_with_censoring([100, 100, 100, 5], [True, True, True, False], 100) is None


def test_overlap_ratio():
    counts = np.array([[0, 1, 2], [3, 1, 0]])
    assert M.overlap_ratio(counts) == pytest.approx(2 / 4)
    assert M.overlap_ratio(np.zeros((2, 2))) == 0.0


def _rows(values, maps, seeds, tseeds):
    return [{"map_id": m, "seed": s, "training_seed": t, "d95": v} for v, m, s, t in zip(values, maps, seeds, tseeds)]


def _design(n_maps=3, n_ts=2, n_seeds=4):
    maps, seeds, ts = [], [], []
    for m in range(n_maps):
        for t in range(n_ts):
            for s in range(n_seeds):
                maps.append(f"m{m}"), seeds.append(100 + s), ts.append(t)
    return maps, seeds, ts


def test_paired_bootstrap_known_ratio():
    maps, seeds, ts = _design()
    rng = np.random.default_rng(1)
    base = rng.integers(100, 1200, len(maps)).astype(float)
    target = _rows(base * 0.5, maps, seeds, ts)
    baseline = _rows(base, maps, seeds, ts)
    out = M.paired_ratio_bootstrap(target, baseline, n_boot=300, seed=0)
    assert out["ratio"]["point"] == pytest.approx(0.5)
    assert out["ratio"]["ci"] == pytest.approx([0.5, 0.5])
    assert out["map_ratio_mean"]["point"] == pytest.approx(0.5)
    assert out["diff"]["point"] == pytest.approx(-0.5 * base.mean())
    assert out["p_improve"]["point"] == 1.0 and out["p_ratio_below_1"] == 1.0
    assert out["n_pairs"] == len(maps) and out["n_maps"] == 3 and out["n_training_seeds"] == 2


def test_paired_bootstrap_deterministic():
    maps, seeds, ts = _design()
    rng = np.random.default_rng(2)
    t = _rows(rng.normal(500, 100, len(maps)), maps, seeds, ts)
    b = _rows(rng.normal(520, 100, len(maps)), maps, seeds, ts)
    a1 = M.paired_ratio_bootstrap(t, b, n_boot=200, seed=7)
    a2 = M.paired_ratio_bootstrap(t, b, n_boot=200, seed=7)
    a3 = M.paired_ratio_bootstrap(t, b, n_boot=200, seed=8)
    assert a1 == a2
    assert a1["ratio"]["ci"] != a3["ratio"]["ci"]


def test_nonlearned_baseline_pairs_with_every_training_seed():
    maps, seeds, ts = _design(n_maps=2, n_ts=3, n_seeds=2)
    target = _rows([1.0] * len(maps), maps, seeds, ts)
    baseline = [{"map_id": f"m{m}", "seed": 100 + s, "training_seed": None, "d95": 2.0} for m in range(2) for s in range(2)]
    out = M.paired_ratio_bootstrap(target, baseline, n_boot=50, seed=0)
    assert out["n_pairs"] == len(maps) and out["ratio"]["point"] == pytest.approx(0.5)
    with pytest.raises(ValueError, match="no baseline row"):
        M.paired_ratio_bootstrap(target, baseline[:1], n_boot=10)


def test_training_seeds_are_crossed_with_maps():
    """One replicate draws the training seeds once and uses the same draw on every map."""
    maps = ["a", "b", "c"]
    tseeds = [1, 2, 3, 4]
    cells, pair_of = {}, []
    for m in maps:
        for t in tseeds:
            cells[(m, t)] = [len(pair_of)]
            pair_of.append((m, t))
    rng = np.random.default_rng(3)
    for _ in range(20):
        idx = M.bootstrap_indices(maps, tseeds, cells, rng, resample_maps=False, resample_within=False)
        per_map = {m: Counter(pair_of[i][1] for i in idx if pair_of[i][0] == m) for m in maps}
        assert per_map["a"] == per_map["b"] == per_map["c"]
        assert sum(per_map["a"].values()) == len(tseeds)


def test_map_level_resampling_widens_the_interval():
    """One map carries the whole effect: resampling maps must widen the ratio interval."""
    maps, seeds, ts = _design(n_maps=4, n_ts=2, n_seeds=3)
    base = np.full(len(maps), 400.0)
    tv = np.where(np.array(maps) == "m0", 100.0, 400.0) + np.tile([0.0, 1.0, -1.0], len(maps) // 3)
    t, b = _rows(tv, maps, seeds, ts), _rows(base, maps, seeds, ts)
    with_maps = M.paired_ratio_bootstrap(t, b, n_boot=400, seed=0)
    without = M.paired_ratio_bootstrap(t, b, n_boot=400, seed=0, resample_maps=False)
    width = lambda o: o["ratio"]["ci"][1] - o["ratio"]["ci"][0]
    assert width(with_maps) > 5 * width(without)
