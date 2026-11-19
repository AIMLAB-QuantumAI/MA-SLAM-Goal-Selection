"""F3 수정 시험(감사 X4b): ``sim2d_gen2.metrics``의 중앙값 정의(X4B-07), 짝 완전성(X4B-02), 열화 비 공동 재표집(8번).

감사 재현 입력(``.tmp/x4_audit/x4b_repro.py``)을 그대로 고정한다. 수정 전에는 실패하고 수정 뒤에는 통과한다.
"""
import numpy as np
import pytest

from sim2d_gen2 import metrics as M


def row(mp, s, t, d, censored=False):
    return dict(map_id=mp, seed=s, training_seed=t, d95=d, censored=censored)


# ---------------------------------------------------------------------------------------------- X4B-07
def test_median_success_at_horizon_is_observed():
    """감사 재현: 값 [3,3], 검열 [False,False], 지평 3이면 두 건 모두 지평에서 성공했으므로 중앙값은 3(예전 None)."""
    assert M.median_with_censoring([3, 3], [False, False], 3) == 3.0


def test_median_censored_at_horizon_is_undefined():
    assert M.median_with_censoring([3, 3], [True, True], 3) is None
    assert M.median_with_censoring([3, 3], [False, True], 3) is None       # 가운데 둘 중 하나가 검열
    assert M.median_with_censoring([1, 3, 3], [False, False, True], 3) == 3.0
    assert M.median_with_censoring([10, 100, 30, 20], [False, True, False, False], 100) == pytest.approx(25.0)


# ---------------------------------------------------------------------------------------------- X4B-02
T = [row("a", 0, 1, 5), row("b", 0, 1, 10)]
R = [row("a", 0, None, 10), row("b", 0, None, 20)]


def test_complete_grid_still_works():
    out = M.paired_ratio_bootstrap(T, R, n_boot=50, seed=42)
    assert out["complete"] is True and out["incomplete_reasons"] == []
    assert out["ratio"]["point"] == pytest.approx(0.5)


def test_extra_baseline_row_is_refused():
    """감사 재현: 대상 a/b, 기준 a/b/c면 예전에는 c를 조용히 버리고 n_pairs=2였다."""
    with pytest.raises(ValueError, match="incomplete paired grid"):
        M.paired_ratio_bootstrap(T, R + [row("c", 0, None, 1000)], n_boot=20)
    out = M.paired_ratio_bootstrap(T, R + [row("c", 0, None, 1000)], n_boot=20, allow_incomplete=True)
    assert out["complete"] is False and any("기준에만" in r for r in out["incomplete_reasons"])


def test_training_seed_grid_gap_is_refused():
    """감사 재현: a에는 학습 시드 1, b에는 2만 있으면 지도 x 학습 시드 칸이 빈다."""
    with pytest.raises(ValueError, match="incomplete paired grid"):
        M.paired_ratio_bootstrap([row("a", 0, 1, 5), row("b", 0, 2, 10)], R, n_boot=30)
    comp = M.pairing_completeness([row("a", 0, 1, 5), row("b", 0, 2, 10)], R)
    assert comp["complete"] is False and any("칸" in r for r in comp["reasons"])


def test_unequal_spawn_seeds_per_cell_are_refused():
    t = [row("a", 0, 1, 5), row("a", 1, 1, 5), row("b", 0, 1, 10)]
    r = [row("a", 0, None, 10), row("a", 1, None, 10), row("b", 0, None, 20)]
    assert M.pairing_completeness(t, r)["complete"] is False


def test_wrong_spawn_seed_still_raises_no_baseline_row():
    with pytest.raises(ValueError, match="no baseline row"):
        M.paired_ratio_bootstrap([row("a", 9, 1, 5)], R, n_boot=20)


# ---------------------------------------------------------------------------------------------- P-robust
def _grid(maps=("m0", "m1", "m2", "m3"), ts=(1, 2, 3), spawns=(0, 1)):
    rng = np.random.default_rng(5)
    base = {m: float(rng.integers(50, 200)) for m in maps}
    return maps, ts, spawns, base


def test_degradation_ratio_bootstrap_known_answer():
    """모델 명목 = 0.9 x 기준, 기준 열화 = 1.25 x 명목, 모델 열화 = 1.10 x 명목(정확한 배수)이면 모든 재표집에서 값이 같다."""
    maps, ts, spawns, base = _grid()
    mn, md, bn, bd = [], [], [], []
    for m in maps:
        for s in spawns:
            bn.append(row(m, s, None, base[m]))
            bd.append(row(m, s, None, base[m] * 1.25))
            for t in ts:
                mn.append(row(m, s, t, base[m] * 0.9))
                md.append(row(m, s, t, base[m] * 0.9 * 1.10))
    out = M.degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=200, seed=3)
    assert out["model_degradation"]["point"] == pytest.approx(0.10)
    assert out["baseline_degradation"]["point"] == pytest.approx(0.25)
    assert out["degradation_diff"]["point"] == pytest.approx(0.15)
    assert out["rel_reduction"]["point"] == pytest.approx(0.6)
    assert out["nominal_ratio"]["point"] == pytest.approx(0.9)
    assert out["nominal_success_diff"]["point"] == pytest.approx(0.0)
    assert out["rel_reduction"]["ci"] == pytest.approx([0.6, 0.6])
    assert out["degradation_diff"]["ci"] == pytest.approx([0.15, 0.15])
    assert out["n_pairs"] == len(maps) * len(spawns) * len(ts) and out["resampling"]["joint"] is True


def test_degradation_ratio_bootstrap_is_deterministic_and_joint():
    maps, ts, spawns, base = _grid()
    rng = np.random.default_rng(11)
    mn, md, bn, bd = [], [], [], []
    for m in maps:
        for s in spawns:
            bn.append(row(m, s, None, base[m] * rng.uniform(0.9, 1.1)))
            bd.append(row(m, s, None, base[m] * rng.uniform(1.2, 1.4)))
            for t in ts:
                mn.append(row(m, s, t, base[m] * rng.uniform(0.8, 1.0)))
                md.append(row(m, s, t, base[m] * rng.uniform(0.9, 1.1)))
    a = M.degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=150, seed=7)
    b = M.degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=150, seed=7)
    c = M.degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=150, seed=8)
    assert a == b and a["rel_reduction"]["ci"] != c["rel_reduction"]["ci"]
    lo, hi = a["degradation_diff"]["ci"]
    assert lo <= a["degradation_diff"]["point"] <= hi


def test_degradation_ratio_bootstrap_refuses_incomplete_grid():
    maps, ts, spawns, base = _grid()
    mn = [row(m, s, t, base[m]) for m in maps for s in spawns for t in ts]
    md = [dict(r) for r in mn][:-1]                                          # 열화 행 하나 누락
    bn = [row(m, s, None, base[m]) for m in maps for s in spawns]
    with pytest.raises(ValueError, match="incomplete paired grid"):
        M.degradation_ratio_bootstrap(mn, md, bn, bn, n_boot=10)
    with pytest.raises(ValueError, match="incomplete paired grid"):            # 기준에만 있는 지도
        M.degradation_ratio_bootstrap(mn, mn, bn + [row("zz", 0, None, 5.0)], bn + [row("zz", 0, None, 5.0)], n_boot=10)


def test_success_rate_difference_uses_censoring():
    maps, ts, spawns, base = ("m0", "m1"), (1,), (0, 1), {"m0": 100.0, "m1": 100.0}
    mn = [row(m, s, 1, 100.0, censored=(m == "m0" and s == 0)) for m in maps for s in spawns]
    md = [row(m, s, 1, 100.0) for m in maps for s in spawns]
    bn = [row(m, s, None, 50.0) for m in maps for s in spawns]
    bd = [row(m, s, None, 80.0) for m in maps for s in spawns]
    out = M.degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=20, seed=0)
    assert out["success_known"] is True and out["nominal_success_diff"]["point"] == pytest.approx(-0.25)
