"""[Gen.3.8] ``sim2d_gen3.rah_modules`` 순수 상태 기계 시험(사전등록 ``docs/research/proposal/20261207_gen38_prereg.md``
3.3~3.5절, 3.6절, 6.2절). 시뮬레이터 없이 합성 입력만 쓴다."""
import numpy as np
import pytest

from sim2d_gen3.rah_modules import KAPPA_GRID, PHI_GRID, ByteBudget, LossSwitch, ReachAdmit
from sim2d_gen3.share import HYBRID_SHARE, validate_options


def _loss(state="on", n=2, **kw):
    args = dict(phi_hi=0.25, window=8, min_n=4, rho_max=0.05, psi_lo=0.10, unlatch=True, q_window_s=60.0, q_min_n=8)
    args.update(kw)
    return LossSwitch(n, state, **args)


def _feed(sw, fails, i=0, start=0):
    for k, failed in enumerate(fails):
        sw.observe_outcome(i, 1, start + k, failed)
    sw.flush()


def _step(sw, p="D", rho=0.01, kappa=0.5, q1=None, i=0, dt=1.0):
    return sw.filter_mode(i, p, rho, kappa, q1, dt)


def test_loss_latch_rules():
    # f̂_D는 결과가 m_L개 이상일 때만 정의된다
    sw = _loss()
    _feed(sw, [True, True, True])
    assert sw.fail_rate(0) is None and _step(sw) == ("D", None)
    _feed(sw, [False], start=3)
    assert sw.fail_rate(0) == 0.75
    # 조건 하나라도 빠지면 걸지 않는다: p = R, rho 미정의·초과, kappa 미정의·1
    for kw in (dict(p="R"), dict(rho=None), dict(rho=0.051), dict(kappa=None), dict(kappa=1.0)):
        sw = _loss()
        _feed(sw, [True] * 4)
        assert _step(sw, **kw) == (kw.get("p", "D"), None), kw
        assert sw.latch_count == 0
    # f̂_D < φ_hi
    sw = _loss()
    _feed(sw, [True] + [False] * 7)
    assert _step(sw) == ("D", None)
    # 걸림(경계값 포함), 유지(p = R, rho 초과에서도), 같은 갱신에서 바로 풀지 않는다
    sw = _loss()
    _feed(sw, [True, True] + [False] * 6)
    assert _step(sw, rho=0.05, q1=0.0) == ("R", "loss") and sw.latch_count == 1
    assert _step(sw, p="R", rho=3.0, kappa=None, q1=0.2) == ("R", "loss")
    # 해제: q̂_1 ≤ ψ_lo, 창을 비우고 m_L개가 다시 쌓여야 한다
    assert _step(sw, q1=None) == ("R", "loss")
    assert _step(sw, q1=0.10) == ("D", None) and sw.unlatch_count == 1
    assert sw.fail_rate(0) is None
    _feed(sw, [True] * 3, start=100)
    assert _step(sw) == ("D", None)
    _feed(sw, [True], start=200)
    assert _step(sw) == ("R", "loss") and sw.latch_count == 2
    # loss_unlatch 거짓이면 해제 없음
    sw = _loss(unlatch=False)
    _feed(sw, [True] * 4)
    assert _step(sw) == ("R", "loss")
    assert _step(sw, q1=0.0) == ("R", "loss") and sw.unlatch_count == 0
    # shadow와 mode_lock은 모드를 바꾸지 않고 기록만 한다
    for sw in (_loss("shadow"), _loss(locked=True)):
        _feed(sw, [True] * 4)
        assert _step(sw, dt=2.0) == ("D", None)
        assert sw.latch_count == 1 and sw.summary()["changed_p_robot_s"] == 2.0
    # 창은 최근 N_L개
    sw = _loss(window=5, min_n=1)
    _feed(sw, [True] * 5 + [False] * 5)
    assert sw.fail_rate(0) == 0.0


def test_loss_q1_snapshots():
    sw = _loss(n=3, q_window_s=10.0, q_min_n=8)
    nbrs = np.array([1])
    zero = np.zeros(3, dtype=np.int64)
    # 연결이 없던 쌍은 (0, 0)에서 시작: 기준 사본이 없으면 (0, 0)
    sw.observe_snapshot(0, 0.0, np.array([0, 2, 50]), np.array([0, 6, 50]))
    assert sw.loss_ratio(0, 0.0, nbrs) == 0.25                       # N1 밖(j = 2)은 세지 않는다
    assert sw.loss_ratio(0, 0.0, np.array([], dtype=int)) is None
    sw.observe_snapshot(0, 5.0, np.array([0, 3, 50]), np.array([0, 9, 50]))
    sw.observe_snapshot(0, 12.0, np.array([0, 8, 60]), np.array([0, 20, 60]))
    # t = 15: t - T_q = 5 이하의 가장 최근 사본은 t = 5의 것
    sw.observe_snapshot(0, 15.0, np.array([0, 9, 70]), np.array([0, 23, 70]))
    assert sw.loss_ratio(0, 15.0, nbrs) == pytest.approx((9 - 3) / ((9 - 3) + (23 - 9)))
    # t = 22: 기준은 t = 12의 사본
    sw.observe_snapshot(0, 22.0, np.array([0, 10, 70]), np.array([0, 30, 70]))
    assert sw.loss_ratio(0, 22.0, nbrs) == pytest.approx(2 / 12)
    # 분모가 m_q 미만이면 정의하지 않는다
    sw.observe_snapshot(1, 0.0, zero, zero)
    sw.observe_snapshot(1, 1.0, np.array([4, 0, 0]), np.array([3, 0, 0]))
    assert sw.loss_ratio(1, 1.0, np.array([0])) is None
    sw.observe_snapshot(1, 2.0, np.array([4, 0, 0]), np.array([4, 0, 0]))
    assert sw.loss_ratio(1, 2.0, np.array([0])) == 0.5


def test_reach_ratio_and_gate():
    comp = np.array([0, 0, 0, 0, 1, -1])
    endpoint = np.array([True, True, True, False, True, True])
    row = np.array([False, True, False, True, True, False])
    assert ReachAdmit.ratio(row, comp, endpoint, 0) == 0.5             # M = {1, 2}, N = {1}
    assert ReachAdmit.ratio(row, comp, endpoint, 4) is None            # 구성원 0
    assert ReachAdmit.ratio(row, comp, endpoint, 5) is None            # comp < 0
    g = ReachAdmit("on", kappa_min=0.75, design_a=True)
    assert g.filter_mode("R", 0.75, 1.0) == ("D", "reach")
    assert g.filter_mode("R", 0.74, 1.0) == ("R", None)
    assert g.filter_mode("R", None, 1.0) == ("R", None)
    assert g.filter_mode("D", 1.0, 1.0) == ("D", None)                # p = R일 때만 바꾼다
    assert g.summary()["changed_p_robot_s"] == 1.0
    for g in (ReachAdmit("shadow", kappa_min=0.75, design_a=True),
              ReachAdmit("on", kappa_min=0.75, design_a=True, locked=True)):
        assert g.filter_mode("R", 1.0, 2.0) == ("R", None)
        assert g.summary()["changed_p_robot_s"] == 2.0
    off_a = ReachAdmit("shadow", kappa_min=0.75, design_a=False)
    assert off_a.filter_mode("R", 1.0, 2.0) == ("R", None) and off_a.summary()["changed_p_robot_s"] == 0.0
    with pytest.raises(ValueError, match="design_a"):
        validate_options(HYBRID_SHARE, {"mod_reach": "on", "design_a": False})
    validate_options(HYBRID_SHARE, {"mod_reach": "shadow", "design_a": False})


def test_shadow_virtual_latches():
    rng = np.random.default_rng(11)
    steps = []
    for _t in range(400):
        fails = [bool(v) for v in rng.random(int(rng.integers(0, 4))) < rng.choice([0.05, 0.3, 0.6])]
        steps.append((fails, str(rng.choice(["D", "D", "D", "R"])),
                      [None, 0.01, 0.2][int(rng.integers(0, 3))], [None, 0.5, 0.8, 1.0][int(rng.integers(0, 4))],
                      [None, 0.05, 0.3, 0.3, 0.3][int(rng.integers(0, 5))], float(rng.integers(1, 3))))

    def run(sw):
        fired, seq = 0.0, 0
        for fails, p, rho, kappa, q1, dt in steps:
            _feed(sw, fails, start=seq)
            seq += len(fails)
            out = sw.filter_mode(0, p, rho, kappa, q1, dt)
            if out[1] == "loss" and p == "D":
                fired += dt
        return fired

    shadow = _loss("shadow", window=40, min_n=20, phi_hi=0.15)
    run(shadow)
    virtual = shadow.summary()["virtual"]
    keys = [f"{v:.3f}" for v in PHI_GRID]
    assert len(keys) == 19 and keys[0] == "0.050" and keys[-1] == "0.500"
    assert list(virtual["unlatch"]) == keys == list(virtual["nounlatch"])
    for name, unlatch in (("unlatch", True), ("nounlatch", False)):
        for v, key in zip(PHI_GRID, keys):
            want = run(_loss("on", window=40, min_n=20, phi_hi=v, unlatch=unlatch))
            assert virtual[name][key] == want, (name, key)
    assert virtual["unlatch"]["0.150"] > 0 and virtual["unlatch"] != virtual["nounlatch"]
    # G 가상 발동: 문턱마다 같은 입력의 on 상태 기계와 같다
    g = ReachAdmit("shadow", kappa_min=1.0, design_a=True)
    for _f, p, _r, kappa, _q, dt in steps:
        g.filter_mode(p, kappa, dt)
    gv = g.summary()["virtual"]
    assert list(gv) == [f"{v:.2f}" for v in KAPPA_GRID] and len(gv) == 11
    for v, key in zip(KAPPA_GRID, gv):
        on = ReachAdmit("on", kappa_min=v, design_a=True)
        for _f, p, _r, kappa, _q, dt in steps:
            on.filter_mode(p, kappa, dt)
        assert gv[key] == on.summary()["changed_p_robot_s"], key
    # B 가상 초과: 첫 송신만 실은 지도는 세지 않고, 구성별로 센다
    b = ByteBudget(1, "shadow", beta=1.15, burst_bytes=100)
    b.observe_allowance(0, 1, 1000, 5)                                 # A = 1000
    b.observe_submit(0, 1, 1200, "protected", ())                     # S = 1200 (> 1250 아님)
    b.observe_submit(0, 1, 40, "summary", ())                         # 1240: 1.15는 통과, 1.05(1150)는 초과
    b.observe_submit(0, 1, 20, "with_relay", ())                      # 1260: 둘 다 초과
    b.observe_submit(0, 1, 10, "resend_only", ())
    b.observe_submit(0, 1, 10, "protected", ())
    out = b.summary()
    assert out["virtual"]["1.15"] == {"summary": {"n": 0, "bytes": 0}, "with_relay": {"n": 1, "bytes": 20},
                                      "resend_only": {"n": 1, "bytes": 10}}
    assert out["virtual"]["1.05"]["summary"] == {"n": 1, "bytes": 40}
    assert (out["protected_bytes"], out["budget_bytes"], out["sum_A"], out["sum_S"]) == (1210, 70, 1000, 1280)
