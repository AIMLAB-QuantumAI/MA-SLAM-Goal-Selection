"""[Gen.3.7] 조정 선별과 선택식 시험(명세 11절, 20.2절). 합성 점수만 쓰며 조정을 실행하지 않는다."""
import importlib.util
from pathlib import Path

import pytest

from sim2d_gen3 import share_baselines
from sim2d_gen3.share import validate_options

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("tune_select", ROOT / "scripts" / "gen3" / "tune_select.py")
ts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ts)

MAPS = [f"m{k}" for k in range(6)]


def _eps(d95, censored=(), failed=(), bapp=1000.0, bctrl=100.0):
    """12 에피소드. ``d95``는 정수 하나(모두 같음) 또는 12개 목록."""
    vals = d95 if isinstance(d95, list) else [d95] * 12
    keys = [(m, s) for m in MAPS for s in (0, 1)]
    return [{"map_id": m, "seed": s, "d95": int(v), "censored": k in censored, "failed": k in failed,
             "bapp25": bapp, "bctrl25": bctrl} for k, ((m, s), v) in enumerate(zip(keys, vals))]


def test_fa_loads_table():
    sizes = ts.max_control_sizes()
    assert sizes == {"marble_advert": 839, "marble_request": 799, "mocha_list_request": 75, "mocha_header_request": 89,
                     "mocha_end": 75, "mocha_endack": 78, "mocha_abort": 77, "dcrdt_ack": 80, "shi_request": 904,
                     "mocha_list_full": 209, "mocha_list_tile32": 5201, "mocha_list_tile16": 19281}
    assert {b: ts.syncb_summary_bytes(b) for b in (4, 8, 16)} == ts.SYNCB_SUMMARY_BYTES == {4: 475, 8: 175, 16: 104}

    def load(method, **o):
        return round(ts.fa_load(method, sizes, **o), 2)
    assert [load("marble_diff", advert_s=t) for t in (1, 5, 10, 20)] == [4.03, 0.81, 0.40, 0.20]
    for topic, want in (("full", [0.21, 0.10, 0.05, 0.02]), ("tile32", [2.61, 1.30, 0.65, 0.22]),
                        ("tile16", [9.36, 4.68, 2.34, 0.78])):
        assert [load("mocha_pull", topic=topic, sync_s=t) for t in (10, 20, 40, 120)] == want
    assert [load("shi_ogm_sync", request_s=t) for t in (2, 5, 10, 20)] == [2.17, 0.87, 0.43, 0.22]
    syncb = [round(ts.fa_load("neighbor_relay_syncb", sizes, block=b, sync_period=p), 3)
             for b in (4, 8, 16) for p in (5, 10, 20)]
    assert syncb == [0.091, 0.046, 0.023, 0.034, 0.017, 0.008, 0.020, 0.010, 0.005]
    assert ts.fa_load("delta_crdt", sizes, period_s=1.0) == 0.0
    assert ts.fa_verdict("marble_diff", {"advert_s": 1.0}, sizes) == "excluded"
    assert ts.fa_verdict("shi_ogm_sync", {"request_s": 2.0}, sizes) == "excluded"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile32", "sync_s": 20.0}, sizes) == "boundary"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile16", "sync_s": 40.0}, sizes) == "boundary"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile16", "sync_s": 20.0}, sizes) == "excluded"


def test_tuning_select_rule():
    sizes = ts.max_control_sizes()
    counts = {m: len(ts.candidate_grid(m, sizes)) for m in ts.GRID_KEYS}
    assert counts == {"marble_diff": 18, "mocha_pull": 18, "delta_crdt": 15, "shi_ogm_sync": 18,
                      "neighbor_relay_syncb": 9}
    mocha = ts.candidate_grid("mocha_pull", sizes)
    assert [(o["topic"], o["sync_s"]) for o in mocha[8:]] == [("tile32", 20.0)] * 2 + [("tile32", 40.0)] * 2 + \
        [("tile32", 120.0)] * 2 + [("tile16", 40.0)] * 2 + [("tile16", 120.0)] * 2
    assert ts.candidate_grid("neighbor_relay_syncb")[0] == {"block": 4, "sync_period": 5.0}
    for method in ts.GRID_KEYS:                                   # grid keys match the implemented option schemas
        grid = ts.candidate_grid(method, sizes)
        assert all(tuple(o) == ts.GRID_KEYS[method] for o in grid)
        if method in share_baselines.REGISTRY and share_baselines.policy_class(method).IMPLEMENTED:
            for o in grid:
                validate_options(method, o)

    # c* = lowest score; the band keeps candidates within one paired SE; the band picks the fewest app bytes
    a = _eps(100, bapp=900.0)
    b = _eps([100, 104] * 6, bapp=500.0)          # score 102, paired diffs 0/4 -> SE ~ 0.60: outside the band
    c = _eps([99, 101] * 6, bapp=400.0)           # score 100, SE ~ 0.30: inside the band, fewer bytes
    d = _eps(90, failed={3})                      # execution failure after the rerun: infeasible
    e = _eps(80, censored={0, 1, 2})              # 3 censored episodes: not feasible
    out = ts.select([("a", a), ("b", b), ("c", c), ("d", d), ("e", e)])
    assert out["status"] == "SELECTED" and out["c_star"] == "a" and out["band"] == ["a", "c"] and out["chosen"] == "c"
    assert out["table"]["d"]["state"] == "infeasible" and out["table"]["e"]["state"] == "censored"
    assert out["table"]["c"]["se"] == pytest.approx(0.30151134, rel=1e-6)

    # ties: control bytes, then freeze order; c* ties go to the earlier candidate
    f1, f2, f3 = _eps(100, bapp=500.0, bctrl=90.0), _eps(100, bapp=500.0, bctrl=80.0), _eps(100, bapp=500.0, bctrl=80.0)
    out = ts.select([("f1", f1), ("f2", f2), ("f3", f3)])
    assert out["c_star"] == "f1" and out["band"] == ["f1", "f2", "f3"] and out["chosen"] == "f2"
    assert ts.select([("g", _eps(100, censored={0, 1})), ("h", _eps(100, failed={0}))])["chosen"] == "g"
    none = ts.select([("x", _eps(100, failed={0})), ("y", _eps(100, censored={0, 1, 2})), ("z", _eps(100)[:11])])
    assert none["status"] == "INFEASIBLE" and none["chosen"] is None
    assert none["table"]["z"]["state"] == "incomplete"
    capped = ts.select([("p", _eps(1500)), ("q", _eps(1200, bapp=1.0))])       # D95 is capped at 1200 before scoring
    assert capped["table"]["p"]["score"] == 1200.0 and capped["chosen"] == "q"
