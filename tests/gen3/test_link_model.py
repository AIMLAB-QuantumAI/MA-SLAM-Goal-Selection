"""합성 링크의 기하, 확률, 재현성 계약 시험이다."""
from dataclasses import replace
import time
import numpy as np
import pytest
from sim2d_gen3.link_profiles import PROFILES, get_profile, randomize
from sim2d_gen3.link_model import LinkModel


def test_distance_walls_steps_and_disconnect():
    p = replace(get_profile('wifi5_office'), shadow_sigma_db=0)
    model = LinkModel(p, 2)
    grid = np.zeros((20, 240), int)
    near = model.update(np.array([[1,5],[13,5]]), grid, 0)
    far = model.update(np.array([[1,5],[200,5]]), grid, 0)
    assert near.snr_db[0,1] > far.snr_db[0,1]
    assert near.adjacency[0,1]
    grid[:,30:34] = -1
    grid[:,60:65] = -1
    blocked = model.update(np.array([[1,5],[200,5]]), grid, 0)
    assert blocked.n_walls[0,1] == 2
    assert far.snr_db[0,1]-blocked.snr_db[0,1] == pytest.approx(2*p.wall_loss_db)
    assert blocked.rate_bps[0,1] <= far.rate_bps[0,1]
    # Force each threshold and both sides of the lowest threshold analytically.
    for snr, expected in [(3.9,0), (4.,6e6), (10.,12e6), (18.,24e6), (26.,54e6)]:
        noise = -174+10*np.log10(p.bandwidth_mhz*1e6)+p.noise_figure_db
        q = replace(p, rate_table=((4.,6e6),(10.,12e6),(18.,24e6),(26.,54e6)), exponent=0, pl0_db=p.tx_power_dbm-noise-snr)
        s = LinkModel(q,2).update(np.array([[0,0],[1,0]]), np.zeros((2,2)), 0)
        assert s.rate_bps[0,1] == expected
        assert np.array_equal(s.adjacency, s.adjacency.T)


def test_shadow_seed_same_time_reset_and_ar1_statistics():
    p = get_profile('wifi5_office')
    # [F1, X304] 상관은 이동 거리 기준이다. 로봇 0이 (2,1)과 (2,3)을 오가면(갱신마다 2칸) 로봇 1·2까지 거리는
    # 늘 sqrt(2)칸이라 기하는 같고, 쌍 (0,1)·(0,2)의 lag-1 상관은 rho**2다. 쌍 (1,2)는 정지라 변하지 않는다.
    a, b = LinkModel(p, 3, 81), LinkModel(p, 3, 81)
    grid = np.zeros((5,5))
    samples, still = [], []
    for t in range(2500):
        pos = np.array([[2,1 if t % 2 == 0 else 3],[1,2],[3,2]])
        x, y = a.update(pos,grid,t), b.update(pos,grid,t)
        assert np.array_equal(x.snr_db, y.snr_db)
        assert np.array_equal(x.snr_db, a.update(pos,grid,t).snr_db)
        samples.append([x.snr_db[0,1], x.snr_db[0,2]])
        still.append(x.snr_db[1,2])
    z = np.array(samples)
    assert abs(np.corrcoef(z[:-1,0],z[1:,0])[0,1]-p.shadow_rho**2) < .05
    assert abs(np.corrcoef(z[:,0],z[:,1])[0,1]) < .2
    assert len(set(still)) == 1
    pos = np.array([[1,1],[2,2],[3,3]])
    a.reset()
    b.reset(81)
    assert np.array_equal(a.update(pos,grid,0).snr_db,b.update(pos,grid,0).snr_db)


@pytest.mark.parametrize('name', list(PROFILES))
def test_profiles_and_randomization_bounds(name):
    p = get_profile(name)
    assert p.provenance['measured'] is False
    assert p.provenance['value_basis'] in ('arbitrary','literature')
    rng = np.random.default_rng(3)
    for _ in range(30):
        q = randomize(p,rng)
        for key in ('exponent','wall_loss_db','shadow_sigma_db'):
            assert .8*getattr(p,key) <= getattr(q,key) <= 1.2*getattr(p,key)
        for (_,r),(_,s) in zip(p.rate_table,q.rate_table):
            assert .8*r <= s <= 1.2*r
    s = LinkModel(p,2).update(np.array([[0,0],[12,0]]),np.zeros((2,20)),0)
    assert s.adjacency[0,1]


def test_warm_geometry_runtime_16_nodes_160_by_240():
    """JIT 준비 이후 100회 평균의 느슨한 회귀 상한은 5 ms다."""
    model = LinkModel(get_profile('wifi5_office'),16)
    rng = np.random.default_rng(2)
    grid = np.where(rng.random((160,240)) < .1,-1,0)
    pos = rng.integers([0,0],[240,160],(16,2))
    model.update(pos,grid,0)
    start = time.perf_counter()
    for i in range(100):
        model.update(pos,grid,i+1)
    assert (time.perf_counter()-start)/100 < .005


@pytest.mark.parametrize('name,rate,per',[('rate1e4',1e4,0.),('loss30',1e6,.3)])
def test_legacy_ladder_explicit_reference_frame_loss(name,rate,per):
    p=get_profile(name)
    m=LinkModel(p,2)
    s=m.update(np.array([[0,0],[10,0]]),np.zeros((2,100)),0)
    assert s.rate_bps[0,1]==rate
    assert s.per_ref[0,1]==per
    s=m.update(np.array([[0,0],[90,0]]),np.zeros((2,100)),0)
    assert not s.adjacency[0,1]

