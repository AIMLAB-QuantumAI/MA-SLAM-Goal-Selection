"""[Gen.3.8] ``hybrid_rah``의 모듈 갈고리 시험(사전등록 ``docs/research/proposal/20261207_gen38_prereg.md`` 3.6절).

비트 동일 시험의 기준은 커밋 ``d9c37f2``(Gen.3.7)이다. 고정 자료 ``fixtures/gen38_base_d9c37f2.json``은 아래 명령으로 만든다.
``git archive``로 기준 코드를 시스템 임시 폴더에 풀고 그 코드를 적재한 별도 프로세스에서 표본을 기록한다(작업 트리와 색인은
바꾸지 않는다).

    python tests/gen3/test_share_hybrid_gen38.py --make-fixture
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_COMMIT = "d9c37f2"
FIXTURE = ROOT / "tests" / "gen3" / "fixtures" / f"gen38_base_{BASE_COMMIT}.json"
#: 표본: train_v2 정렬 앞 2장 x 시드 0 x R1 x 3조건, H37 설정(S3 선택값 H10, tcp_like), 짧은 지평.
H10 = {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3}
PROFILES = ("loss30", "sub_ghz_lowrate", "wifi5_office")
N_MAPS = 2
DECISIONS = 60
SHADOW = {"mod_loss": "shadow", "mod_reach": "shadow", "mod_budget": "shadow"}


def _regress():
    spec = importlib.util.spec_from_file_location("gen38_regress37", ROOT / "scripts" / "gen3" / "regress_gen37.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.HORIZON = DECISIONS
    return mod


def record_sample(code_root: Path, options: dict) -> dict:
    """``code_root``의 평가 하니스와 ``sys.path``에 먼저 있는 코드로 표본을 돌린다. 비교 항목은 Gen.3.7 회귀(S2 15.3절)의
    ``run_one`` 지문에 ``gen2.share`` 요약 전체를 더한 것이다."""
    R = _regress()
    h = R._harness(code_root)
    plan = h.build_plan(h.make_parser().parse_args(
        ["--split", "train_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", str(N_MAPS)]))
    suite = plan["_suite"]
    from sim2d_gen3.env import Gen3Env
    captured = []
    close = Gen3Env.close

    def capture(env):
        captured.append(env.gen3_summary()["share"])
        return close(env)
    Gen3Env.close = capture
    out = {}
    try:
        for map_id in sorted(suite.ids)[:N_MAPS]:
            for profile in PROFILES:
                arm = (f"h37@{profile}", profile, "tcp_like", "hybrid_rah", dict(options))
                row = R.run_one(h, suite, map_id, arm, "off")
                row["share_summary"] = captured[-1]
                out[f"{profile}|{map_id}"] = json.loads(json.dumps(row, default=float))
    finally:
        Gen3Env.close = close
    return out


def _main(argv) -> int:
    if argv[:1] == ["--record-root"]:                       # 별도 프로세스: 기준 코드만 적재한다
        base, out = Path(argv[1]).resolve(), Path(argv[2])
        sys.path[:] = [p for p in sys.path if not str(Path(p or ".").resolve()).startswith(str(ROOT))]
        sys.path[:0] = [str(base), str(base / "scripts")]
        episodes = record_sample(base, H10)
        for name in ("sim2d_gen3.share", "sim2d_gen3.env", "sim2d_gen3.transport"):
            assert str(Path(sys.modules[name].__file__).resolve()).startswith(str(base)), name
        out.write_text(json.dumps(episodes, sort_keys=True), encoding="utf-8")
        return 0
    if argv == ["--make-fixture"]:
        base, full = _regress().make_base(BASE_COMMIT)
        tmp = base / "_gen38_episodes.json"
        try:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--record-root", str(base), str(tmp)],
                           check=True, cwd=str(base))
            episodes = json.loads(tmp.read_text(encoding="utf-8"))
        finally:
            shutil.rmtree(base, ignore_errors=True)
        FIXTURE.write_text(json.dumps(
            {"base_commit": full, "command": "python tests/gen3/test_share_hybrid_gen38.py --make-fixture",
             "sample": {"split": "train_v2", "maps": N_MAPS, "seed": 0, "rules": "off", "profiles": list(PROFILES),
                        "decisions": DECISIONS, "share_options": H10, "protocol": "tcp_like"},
             "episodes": episodes}, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"wrote {len(episodes)} episodes from {full} to {FIXTURE}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))


import numpy as np
import pytest

from sim2d.comm import MessageKind
from sim2d_gen3.env import Gen3Env, _transport_mark
from sim2d_gen3.share import HYBRID_SHARE, make_policy, validate_options
from sim2d_gen3.share_baselines.common import BaselinePolicy
from sim2d_gen3.transport import ProtocolConfig

from .test_share_hybrid import (SMALL, BoundaryError, HFake, _cells, _comp, _EnvProxy, _guard_policy, _maps, _steps)


def _key(x, y):
    return (x << 16) | y


def _fake(n, **opts):
    opts.setdefault("protocol", "e2e_message_arq")
    return HFake(n, **opts)


def _enqueue(f):
    f._gen3_enqueue(_comp(f.wire_state.adjacency), f.now)


# ------------------------------------------------------------------------------------------------ 비트 동일
def _base():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["base_commit"].startswith(BASE_COMMIT) and len(data["episodes"]) == N_MAPS * len(PROFILES)
    return data["episodes"]


# [느림] 아래 두 비트 동일 시험은 각각 실제 에피소드 6개(60결정)를 돈다. 부하가 큰 장비에서 각각 30~40분이 걸렸다.
# 빠른 확인만 할 때는 ``-k "not bitexact"``로 뺀다.
def test_gen38_off_bitexact():
    base = _base()
    now = record_sample(ROOT, H10)
    assert sorted(now) == sorted(base)
    for key, row in now.items():
        ref = base[key]
        assert sorted(row["share_summary"]) == sorted(ref["share_summary"]), key
        assert sorted(row["share_summary"]["gate_deferrals"]) == ["connection", "queue", "summary"]
        for field in sorted(set(row) | set(ref)):
            assert row.get(field) == ref.get(field), (key, field)


def test_gen38_shadow_bitexact():
    base = _base()
    now = record_sample(ROOT, {**H10, **SHADOW})
    assert sorted(now) == sorted(base)
    for key, row in now.items():
        ref = base[key]
        for field in sorted(set(row) | set(ref)):
            if field not in ("condition", "share_summary"):
                assert row.get(field) == ref.get(field), (key, field)
        assert {k: v for k, v in row["condition"].items() if k != "options"} == \
            {k: v for k, v in ref["condition"].items() if k != "options"}
        share = dict(row["share_summary"])
        mods = share.pop("modules")
        assert {k: v for k, v in share.items() if k != "options"} == \
            {k: v for k, v in ref["share_summary"].items() if k != "options"}, key
        assert "budget" not in share["gate_deferrals"]
        assert sorted(mods) == ["B", "G", "L", "reason_robot_s", "rho_hist", "robot_s_total", "states"]
        assert mods["states"] == {"L": "shadow", "G": "shadow", "B": "shadow"}
        assert mods["robot_s_total"] == share["relay_robot_s"] + share["direct_robot_s"]
        assert sorted(mods["reason_robot_s"]) == ["lock", "loss", "reach", "rho", "start"]
        assert sum(mods["reason_robot_s"].values()) == pytest.approx(mods["robot_s_total"])
        assert len(mods["rho_hist"]) == 501 and sum(mods["rho_hist"]) > 0
        assert sorted(mods["L"]) == ["changed_p_robot_s", "hist_fD", "hist_q1", "latch_count", "reason_switches",
                                     "unlatch_count", "virtual"]
        assert len(mods["L"]["hist_fD"]) == len(mods["L"]["hist_q1"]) == len(mods["G"]["hist_kappa"]) == 100
        assert sorted(mods["G"]) == ["changed_p_robot_s", "hist_kappa", "reason_switches", "virtual"]
        assert sorted(mods["B"]) == ["budget_bytes", "deferred_map", "deferred_summary", "protected_bytes", "sum_A",
                                     "sum_S", "trimmed_sends", "virtual"]
        assert sorted(mods["B"]["virtual"]) == ["1.05", "1.15"]
        assert mods["B"]["sum_S"] == mods["B"]["protected_bytes"] + mods["B"]["budget_bytes"]
        assert mods["B"]["sum_S"] == row["transport"]["app_bytes_generated"]
        assert mods["B"]["sum_A"] > 0


# ------------------------------------------------------------------------------------------------ L
def test_loss_settle_order():
    pol = make_policy(HYBRID_SHARE, 3, mod_loss="on", design_a=False, loss_min_n=1, loss_window=5)
    states = {(0, 1, 1, 7, 1): "done", (0, 1, 1, 5, 1): "exhausted", (0, 2, 1, 3, 1): "exhausted",
              (0, 2, 1, 9, 1): "pending"}

    class Transport:
        message_state = staticmethod(states.__getitem__)

    env = HFake(3)
    pol.out_D = {(0, 2): [((0, 2, 1, 3, 1), [], 0.0), ((0, 2, 1, 9, 1), [], 0.0)],
                 (0, 1): [((0, 1, 1, 7, 1), [], 0.0), ((0, 1, 1, 5, 1), [], 0.0)]}
    pol._settle_all(env, Transport(), 1.0)
    assert list(pol.loss.outcomes[0]) == [True, False, True]          # (1, 5), (1, 7), (2, 3)
    # 걸쇠는 다음 enqueue에서 정산 결과를 쓴다
    f = HFake(3, mod_loss="on", dwell_s=0.0, loss_min_n=1, loss_window=5, loss_rho_max=1.0, sync_period=1e3)
    pol = f.policy
    pol.rho_hat = lambda env, cs, i: (0.0, {})
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(1, 1)])
    f.open()
    assert pol.mode[0] == "D" and pol.out_D
    f.transport.message_state = lambda key: "exhausted"
    f.tick()                                                          # 모드 갱신 뒤 정산: 아직 D
    assert pol.mode[0] == "D" and pol.loss.latch_count == 0 and pol.loss.fail_rate(0) == 1.0
    f.tick()
    assert pol.mode[0] == "R" and pol.loss.latch_count == 1 and pol.reason[0] == "loss"


def test_loss_requires_tcp():
    f = _fake(2, mod_loss="on")
    f.links([(0, 1)])
    f.sense(0, [(1, 1)])
    with pytest.raises(ValueError, match="tcp_like"):
        f.open()
    assert not f.sent
    for protocol, state in (("e2e_message_arq", "shadow"), ("tcp_like", "on")):
        f = HFake(2, protocol=protocol, mod_loss=state)
        f.links([(0, 1)])
        f.sense(0, [(1, 1)])
        f.open()
        f.tick(2)
        assert _maps(f)


# ------------------------------------------------------------------------------------------------ B
def test_budget_allowance_matches_all_pairs():
    f = _fake(3, mod_budget="shadow", mode_lock="direct")
    g = _fake(3)
    g._gen3_share = make_policy("all_pairs", 3)
    script = [([(0, 1)], {0: [(1, 1), (2, 1)]}), ([(0, 1), (1, 2)], {1: [(9, 9)]}), ([(1, 2)], {0: [(3, 1)]}),
              ([(0, 1), (1, 2)], {2: [(30, 30), (31, 30)], 0: [(4, 1)]})]
    for k, (links, sensed) in enumerate(script):
        for h in (f, g):
            h.links(links)
            for i, cells in sensed.items():
                h.sense(i, cells)
            h.open() if k == 0 else h.tick()
        sent = [sum(v for (i, _j), v in g.policy.stats.pair_bytes.items() if i == robot) for robot in range(3)]
        assert f.policy.budget.allowance == sent, k
    assert sum(sent) > 0
    f.sense(0, [(7, 7)])
    before = (int(f._msg_seq), f._sent_upto.copy().tolist(), _transport_mark(f.transport), f.transport.metrics())
    total = sum(f.policy.budget.allowance)
    endpoint, export = BaselinePolicy.endpoint_export(f)
    f.policy._update_allowance(f, f.now, endpoint, export, _comp(f.wire_state.adjacency).component_id)
    assert sum(f.policy.budget.allowance) > total
    assert (int(f._msg_seq), f._sent_upto.tolist(), _transport_mark(f.transport), f.transport.metrics()) == before


def _mark_sent(pol, i, j, cells):
    """칸들을 (i, j)에게 이미 보낸 것으로(F_ij) 적는다."""
    pol.budget.observe_submit(i, j, 0, "protected", [_key(x, y) for x, y in cells])


def _foreign(f, i, cells, src):
    """로봇 i가 ``src``에게서 받은 칸(중계 후보)."""
    for x, y in cells:
        f.policy.know[i].append((x, y, 1, src))
        f.policy.stamp[i].append(f.now)


def test_budget_protects_own_first():
    f = _fake(3, mod_budget="on", mode_lock="relay", cap=1, sync_period=1e3)
    pol = f.policy
    f.links([(0, 1)])
    new, resend, relay = [(1, 1), (2, 1)], [(3, 1)], [(40, 40)]
    f.sense(0, new + resend)
    pol._absorb_own(f)
    _foreign(f, 0, relay, 2)
    _mark_sent(pol, 0, 1, resend)
    pol.budget.used[0] = 10**9
    f.open()
    maps = _maps(f, 0)
    assert len(maps) == 1 and len(_cells(maps[0])) == 1 and set(_cells(maps[0])) <= set(new)
    assert pol.budget.trimmed_sends == 1                              # 축소 송신 뒤 그 쌍의 송신이 끝난다
    pending = {pol.know[0][p][:2] for p in pol.pending[(0, 1)]}
    assert set(resend + relay) <= pending
    # 첫 송신 칸이 남지 않으면 미룬다
    for _ in range(4):
        f.tick()
    assert sorted(c for m in _maps(f, 0) for c in _cells(m)) == sorted(new)
    assert pol.budget.deferred_map >= 1 and pol.gate_deferrals["budget"] >= 1
    # 예산이 생기면 중계, 재송신 칸이 나간다
    pol.budget.used[0] = 0
    pol.budget.allowance[0] = 10**9
    f.tick(2)
    assert set(resend + relay) <= {c for m in _maps(f, 0) for c in _cells(m)}


def test_budget_trim_scans_full_pending():
    f = _fake(2, mod_budget="on", mode_lock="direct", cap_direct=3, window=1, sync_period=1e3)
    pol = f.policy
    f.links([(0, 1)])
    old, new = [(1, 1), (2, 1), (3, 1), (4, 1)], [(20, 1), (21, 1)]
    f.sense(0, old + new)
    _mark_sent(pol, 0, 1, old)
    pol.budget.used[0] = 10**9
    f.open()
    message, = _maps(f, 0)
    assert _cells(message) == new
    assert pol.budget.trimmed_sends == 1 and pol.pending_D[(0, 1)][:4] == [0, 1, 2, 3]


def test_budget_first_send_across_modes():
    f = _fake(2, mod_budget="on", dwell_s=0.0, design_a=False, sync_period=1e3)
    pol = f.policy
    rho = {"v": 0.0}
    pol.rho_hat = lambda env, cs, i: (rho["v"], {})
    f.links([(0, 1)])
    kinds = []
    raw = pol.budget.observe_submit

    def spy(i, j, nbytes, kind, keys):
        if kind != "summary":
            kinds.append((pol.mode[i], i, kind))
        raw(i, j, nbytes, kind, keys)
    pol.budget.observe_submit = spy
    f.transport.message_state = lambda key: "pending"                 # 확인이 오지 않는다
    f.sense(0, [(1, 1)])
    f.open()
    assert kinds == [("D", 0, "protected")] and _key(1, 1) in pol.budget.first_keys(0, 1)
    rho["v"] = 9.0
    f.tick()
    assert kinds == [("D", 0, "protected"), ("R", 0, "resend_only")]


def test_budget_gate_order():
    f = HFake(3, mod_budget="on", mode_lock="relay", sync_period=1e3)
    pol = f.policy
    f.links([(0, 1)])
    new, relay = [(1, 1)], [(40, 40)]
    f.sense(0, new)
    pol._absorb_own(f)
    _foreign(f, 0, relay, 2)
    pol.budget.used[0] = 10**9
    calls, gates = [], {"queue": True, "connection": True}
    allows = pol.budget.allows
    pol._queue_gate = lambda env, tr, i: (calls.append("queue") if i == 0 else None, gates["queue"])[1]
    pol.budget.allows = lambda i, n, beta=None: (calls.append("budget") if i == 0 and beta is None else None,
                                                 allows(i, n, beta))[1]

    def connection(transport, i, j, message):
        if message.kind == MessageKind.MAP_DELTA and i == 0:
            calls.append(("connection", _cells(message)))
        return gates["connection"]
    pol._connection_gate = connection
    pol._send_summaries = lambda *a: None
    gates["queue"] = False
    f.open()
    assert calls == ["queue"] and pol.gate_deferrals["queue"] == 1 and pol.gate_deferrals["budget"] == 0
    calls.clear()
    gates.update(queue=True, connection=False)
    _enqueue(f)
    assert calls == ["queue", "budget", ("connection", new)]           # 연결 관문은 축소한 최종 메시지를 본다
    assert pol.gate_deferrals["connection"] == 1 and pol.budget.trimmed_sends == 0 and not _maps(f, 0)
    calls.clear()
    gates["connection"] = True
    _enqueue(f)
    assert calls == ["queue", "budget", ("connection", new)] and pol.budget.trimmed_sends == 1
    assert [_cells(m) for m in _maps(f, 0)] == [new]


def test_budget_defers_summaries():
    f = _fake(2, mod_budget="on", mode_lock="relay", sync_period=1e3, budget_burst_bytes=0)
    pol = f.policy
    f.links([(0, 1)])
    pol.budget.used[0] = 10**9

    def plans0():
        return [m for m, _kw in f.controls_sent() if m.origin == 0]
    f.open()
    assert not plans0() and (0, 1) in pol.sync_deferred
    assert pol.gate_deferrals["budget"] >= 1 and pol.budget.deferred_summary >= 1
    assert pol.gate_deferrals["summary"] == 0
    pol.budget.used[0] = 0
    pol.budget.allowance[0] = 10**6
    f.tick()
    assert len(plans0()) == 1 and (0, 1) not in pol.sync_deferred


# ------------------------------------------------------------------------------------------------ 결합 순서
def test_module_order():
    opts = dict(mod_loss="on", mod_reach="on", reach_kappa_min=0.5, loss_min_n=1, loss_window=5, loss_rho_max=1.0)
    f = HFake(3, **opts)
    pol = f.policy
    pol.rho_hat = lambda env, cs, i: (0.5, {})                        # 기존 규칙은 R
    f.links([(0, 1), (1, 2)])                                          # 로봇 0의 κ = 0.5

    def update(t):
        pol._update_modes(f, _comp(f.wire_state.adjacency), t)
    update(0.0)
    assert pol.mode[0] == "D" and pol.reason[0] == "reach"            # start보다 reach가 우선
    pol.loss.observe_outcome(0, 1, 1, True)
    pol.loss.flush()
    update(10.0)                                                       # L이 G를 이기지만 체류 시간 안
    assert pol.loss.latch_count == 1 and pol.mode[0] == "D" and pol.reason[0] == "reach"
    update(30.0)
    assert pol.mode[0] == "R" and pol.reason[0] == "loss" and pol.since[0] == 30.0
    update(40.0)
    mods = pol.extra_summary()["modules"]
    assert mods["L"]["reason_switches"] == 1 and mods["G"]["reason_switches"] == 0
    assert mods["L"]["changed_p_robot_s"] == 40.0 and "virtual" not in mods["L"]
    assert mods["reason_robot_s"]["loss"] == 10.0 and mods["reason_robot_s"]["reach"] >= 30.0
    assert "B" not in mods
    # mode_lock은 모든 사유보다 우선하고 모듈은 기록만 한다
    f = HFake(3, mode_lock="direct", **opts)
    pol = f.policy
    pol.rho_hat = lambda env, cs, i: (0.5, {})
    f.links([(0, 1), (1, 2)])
    update(0.0)
    pol.loss.observe_outcome(0, 1, 1, True)
    pol.loss.flush()
    update(40.0)
    assert pol.mode[0] == "D" and pol.reason[0] == "lock" and pol.mode_switches == 0
    mods = pol.extra_summary()["modules"]
    assert mods["L"]["latch_count"] == 1 and mods["L"]["reason_switches"] == 0 and "virtual" in mods["L"]


# ------------------------------------------------------------------------------------------------ 정보 경계, 옵션
@pytest.mark.parametrize("profile,lock", [("loss30", "auto"), ("wifi24_office", "auto"), ("rate1e4", "relay")])
def test_gen38_info_boundary(profile, lock):
    env = Gen3Env(num_agents=4, link_profile=profile, share_policy=HYBRID_SHARE,
                  share_options={"mode_lock": lock, "mod_loss": "on", "mod_reach": "on", "mod_budget": "on"},
                  protocol=ProtocolConfig("tcp_like", encoding="compact", tcp_initial_rto_s=1.0), **SMALL)
    env.reset(seed=3)
    pol = env._gen3_share
    _guard_policy(pol)
    _steps(env, 10)
    assert pol.stats.messages > 0 and sum(pol.budget.allowance) > 0 and sum(pol.budget.used) > 0
    pol._acting = 0
    with pytest.raises(BoundaryError):
        _EnvProxy(env, pol)._own_log[1]
    with pytest.raises(BoundaryError):
        _EnvProxy(env, pol)._ensure_transport().tcp_connection(1, 0)
    pol._acting = None
    env.close()


def test_gen38_options_schema():
    defaults = {"mod_loss": "off", "mod_reach": "off", "mod_budget": "off", "loss_phi_hi": 0.15, "loss_window": 40,
                "loss_min_n": 20, "loss_rho_max": 0.05, "loss_psi_lo": 0.10, "loss_unlatch": True,
                "loss_q_window_s": 60.0, "loss_q_min_n": 8, "reach_kappa_min": 1.0, "budget_beta": 1.15,
                "budget_burst_bytes": 1000}
    pol = make_policy(HYBRID_SHARE, 3)
    assert {k: pol.opt[k] for k in defaults} == defaults
    assert pol.options == {} and "modules" not in pol.extra_summary() and "budget" not in pol.gate_deferrals
    given = {"mod_loss": "on", "loss_window": "30", "loss_unlatch": "false", "loss_phi_hi": 1, "mod_budget": "shadow",
             "budget_beta": 1, "budget_burst_bytes": 500.0, "mod_reach": "on", "reach_kappa_min": "0.75"}
    want = {"budget_beta": 1.0, "budget_burst_bytes": 500, "loss_phi_hi": 1.0, "loss_unlatch": False,
            "loss_window": 30, "mod_budget": "shadow", "mod_loss": "on", "mod_reach": "on", "reach_kappa_min": 0.75}
    assert validate_options(HYBRID_SHARE, given) == want
    pol = make_policy(HYBRID_SHARE, 3, **given)
    assert pol.options == want and "budget" not in pol.gate_deferrals
    assert make_policy(HYBRID_SHARE, 3, mod_budget="on").gate_deferrals["budget"] == 0
    bad = [{"mod_loss": "yes"}, {"mod_reach": 1}]
    params = {"mod_loss": [{"loss_phi_hi": 0.0}, {"loss_phi_hi": 1.1}, {"loss_window": 4}, {"loss_window": 201},
                           {"loss_min_n": 0}, {"loss_min_n": 41}, {"loss_window": 10}, {"loss_rho_max": -0.1},
                           {"loss_psi_lo": 1.1}, {"loss_unlatch": 2}, {"loss_q_window_s": 0.0},
                           {"loss_q_window_s": 601}, {"loss_q_min_n": 0}, {"loss_q_min_n": 1001}],
              "mod_reach": [{"reach_kappa_min": 0.0}, {"reach_kappa_min": 1.01}],
              "mod_budget": [{"budget_beta": 0.99}, {"budget_beta": 3.01}, {"budget_burst_bytes": -1},
                             {"budget_burst_bytes": 100001}]}
    for module, cases in params.items():
        bad += [{module: "shadow", **case} for case in cases]
    for key, value in defaults.items():                              # off 모듈의 매개변수 키는 오류
        if not key.startswith("mod_"):
            bad += [{key: value}, {f"mod_{key.split('_')[0]}": "off", key: value}]
    bad.append({"mod_reach": "on", "design_a": False})
    for opts in bad:
        with pytest.raises(ValueError):
            validate_options(HYBRID_SHARE, opts)
