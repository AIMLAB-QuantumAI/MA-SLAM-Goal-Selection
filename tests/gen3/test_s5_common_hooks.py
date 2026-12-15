"""[S5] 공통 훅과 등록 시험(명세 `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` 2.2절 C6, C7, C8, 6.2절, 6.4절 표).

* 기본 동작 불변: 훅과 상수가 기본값일 때 기존 하이브리드(``hybrid_rah``)의 메시지 열, 응용 장부, 모드, 기록이 훅을 넣기 전과 같다.
  아래 ``GOLDEN``은 훅을 넣기 전의 같은 환경에서 기록한 지문(해시)이다. 이 값이 바뀌면 기본 동작이 바뀐 것이다.
* 새 이름 ``kang_fallback``, ``kang_timer``, ``iknap_dist``의 등록, 팔 식별자, 팔 특성, 응답 없는 규약 거부.
"""
import hashlib
import json
import pickle

import numpy as np
import pytest

from sim2d_gen3 import share as share_mod
from sim2d_gen3.share import (HYBRID_SHARE, PROPOSAL_SHARE_POLICIES, S5_SHARE_POLICIES, SHARE_POLICIES, HybridRahPolicy,
                              check_share, make_policy, option_schema, validate_options)
from sim2d_gen3.share_baselines import arm as arm_mod
from sim2d_gen3.share_baselines.arm import arm_identity_from_setting, arm_traits

from .test_share_hybrid import HFake

TOPOLOGIES = (
    [(0, 1), (1, 2), (2, 3), (3, 4)],
    [(0, 1), (0, 2), (1, 2), (3, 4)],
    [(0, 1), (1, 2)],
    [(0, 1), (1, 2), (2, 3), (3, 4), (0, 4)],
)

#: 이름 -> (하이브리드 옵션, 환경 인자). 두 모드, 창, 예산(B 켠 경로), 손실 래치(L)와 도달(G)과 shadow 예산, ``tcp_like``를 덮는다.
CASES = {
    "auto_fast": ({}, dict(rate=1e5)),
    "auto_slow_dwell": ({"dwell_s": 5.0}, dict(rate=3e3)),
    "direct_window": ({"mode_lock": "direct", "cap_direct": 6, "window": 2}, dict(rate=1e5, max_retries=1)),
    "direct_budget": ({"mode_lock": "direct", "mod_budget": "on", "budget_beta": 1.0, "budget_burst_bytes": 0,
                       "cap_direct": 8}, dict(rate=5e4)),
    "relay_budget": ({"mode_lock": "relay", "mod_budget": "on", "budget_beta": 1.05, "cap": 5}, dict(rate=5e4)),
    "auto_modules_tcp": ({"mod_loss": "on", "mod_reach": "on", "mod_budget": "shadow", "dwell_s": 4.0},
                         dict(protocol="tcp_like", rate=2e4)),
}
#: 훅을 넣기 전(2026-12-15, S5 구현 시작 전 작업 트리)에 기록한 (지문, 보낸 메시지 수).
GOLDEN = {
    "auto_fast": ("357688831d949489", 636),
    "auto_slow_dwell": ("7b6d7457811ed7b2", 453),
    "direct_window": ("75c878069f223466", 735),
    "direct_budget": ("b44f3af441d9274b", 651),
    "relay_budget": ("3ca93af739e9ddf0", 702),
    "auto_modules_tcp": ("19625fcc40838f99", 460),
}


def _fingerprint(options, protocol="e2e_message_arq", rate=1e5, n=5, ticks=70, seed=11, **env_kw):
    f = HFake(n, protocol=protocol, rate=rate, **env_kw)
    f._gen3_share = make_policy(HYBRID_SHARE, n, **options)
    rng = np.random.default_rng(seed)
    f.links(TOPOLOGIES[0])
    f.open()
    for step in range(ticks):
        if step % 9 == 0:
            f.links(TOPOLOGIES[(step // 9) % len(TOPOLOGIES)])
        for i in range(n):
            if rng.random() < 0.6:
                cells = [(int(rng.integers(0, 60)), int(rng.integers(0, 60))) for _ in range(int(rng.integers(1, 6)))]
                f.sense(i, cells)
        f.tick()
    pol = f.policy
    rows = [[int(m.kind), m.origin, m.sender, m.receiver, m.seq, float(m.created_tick), m.payload] for m, _kw in f.sent]
    record = {"messages": rows, "extra": pol.extra_summary(), "stats": pol.stats.summary("x"),
              "bytes": sorted(pol.stats.pair_bytes.items()), "modes": list(pol.mode), "since": list(pol.since)}
    blob = json.dumps(record, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16], len(rows)


def test_default_hooks_noop_regression():
    # 상수와 훅의 기본값(명세 6.2절 3항)
    assert HybridRahPolicy.RULE_MODE is False and HybridRahPolicy.BUDGET_STRICT is False
    pol = make_policy(HYBRID_SHARE, 4, mode_lock="direct", mod_budget="on")
    f = HFake(4, protocol="e2e_message_arq")
    f._gen3_share = pol
    f.links([(0, 1), (1, 2)])
    f.sense(0, [(1, 1), (2, 1), (3, 1)])
    f.open()
    f.tick(3)
    before = pickle.dumps(pol.__dict__)
    assert pol._rule_mode(f, None, 0, 0.5, 9.0, False) == pol.mode[0]
    assert pol._on_direct_outcome(f, (0, 1), "done", [0], 9.0) is None
    assert pol._on_direct_outcome(f, (0, 1), "exhausted", [0], 9.0) is None
    assert pol._direct_plan(f, f.transport, 0, 9.0, np.zeros(4, dtype=int)) is None
    assert pol._direct_admit(0, 1, 9.0, [[1, 1, 1]]) is True
    assert pol._direct_submitted((0, 1), [0], 80, 9.0) is None
    own = f._own_log[0]
    cand, drop = pol._direct_candidates((0, 1), own, [0, 1, 2], {1}, {(own[2][0] << 16) | own[2][1]})
    assert (cand, drop) == ([0], [2])                       # 미결(1)은 건너뛰고 수신자가 가진 칸(2)은 지울 칸, 나머지는 후보
    assert pickle.dumps(pol.__dict__) == before
    # 보호 송신 예외는 기본에서 그대로(BUDGET_STRICT 거짓)
    pol.budget.allowance[0], pol.budget.used[0], pol.budget.burst_bytes = 0, 0, 0
    assert pol._over_budget(0, 1, 9.0, "protected", [[1, 1, 1]]) is False
    assert pol._over_budget(0, 1, 9.0, "with_relay", [[1, 1, 1]]) is True
    # 훅을 넣기 전과 같은 지문(여섯 설정: 두 모드, 창, B 켠 경로 둘, 모듈 L, G, shadow B와 tcp_like)
    got = {}
    for name, (options, kw) in CASES.items():
        got[name] = _fingerprint(options, **dict(kw))
    assert got == GOLDEN


def test_new_names_registered_distinct_arm_ids():
    assert S5_SHARE_POLICIES == ("kang_fallback", "kang_timer", "iknap_dist")
    for name in S5_SHARE_POLICIES:
        assert name in SHARE_POLICIES and name in PROPOSAL_SHARE_POLICIES and check_share(name) == name
        pol = make_policy(name, 4)
        assert isinstance(pol, HybridRahPolicy) and pol.name == name and type(pol).__name__ != "HybridRahPolicy"
        schema = option_schema(name)
        # 명세 C2: 모듈, 문턱, 체류, 모드 고정 키는 받지 않는다(IK-B의 예산 키만 예외)
        banned = [k for k in schema if k.startswith(("mod_", "loss_", "reach_", "budget_", "theta_"))
                  or k in ("dwell_s", "mode_lock")]
        assert sorted(banned) == ([] if name != "iknap_dist" else ["budget_beta", "budget_burst_bytes", "mod_budget"])
        assert validate_options(name, {}) == {}
    assert "kang.py" in "".join(arm_mod.ARM_SOURCE_FILES) and "iknap.py" in "".join(arm_mod.ARM_SOURCE_FILES)
    digests = arm_mod.arm_source_files_sha256()
    assert all(digests[rel] != "<missing>" for rel in arm_mod.ARM_SOURCE_FILES)
    ids = {}
    for name in (HYBRID_SHARE,) + S5_SHARE_POLICIES:
        setting = {"share": name, "options": {}, "protocol": "tcp_like", "encoding": "compact"}
        ident = arm_identity_from_setting(setting, "rate1e4")
        assert ident["identity"]["share"] == name
        ids[name] = ident["arm_id"]
    assert len(set(ids.values())) == 4
    # 같은 이름에 다른 옵션이면 다른 팔
    a = arm_identity_from_setting({"share": "kang_fallback", "options": {"fail_limit": 2}, "protocol": "tcp_like",
                                   "encoding": "compact"}, "rate1e4")["arm_id"]
    assert a != ids["kang_fallback"]


def test_new_policies_reject_unacked_protocol():
    for name in S5_SHARE_POLICIES:
        for protocol in ("unreliable", "hop_arq_only", "dds_reliable_like"):
            f = HFake(3, protocol=protocol)
            f._gen3_share = make_policy(name, 3)
            f.links([(0, 1)])
            f.sense(0, [(1, 1)])
            with pytest.raises(ValueError, match="acknowledged protocol"):
                f.open()
        f = HFake(3, protocol="e2e_message_arq", encoding="json")        # 응답은 있으나 compact 인코딩이 아니다
        f._gen3_share = make_policy(name, 3)
        f.links([(0, 1)])
        with pytest.raises(ValueError, match="compact"):
            f.open()
        for protocol in ("e2e_message_arq", "fragment_selective_repeat", "tcp_like"):      # 받는 규약은 그대로 돈다
            f = HFake(3, protocol=protocol)
            f._gen3_share = make_policy(name, 3)
            f.links([(0, 1)])
            f.sense(0, [(1, 1)])
            f.open()
            f.tick(2)
            assert f.policy.stats.messages > 0


def test_new_policy_arm_traits_direct_false():
    # 하이브리드 계열은 기준선 등록부가 아니므로 팔 특성이 {"representation": 인코딩, "direct": False}다(명세 C6)
    for name in S5_SHARE_POLICIES:
        assert arm_traits(name, {}, "compact") == {"representation": "compact", "direct": False}
        assert arm_traits(name, None, "compact") == {"representation": "compact", "direct": False}
        assert name not in share_mod.BASELINE_SHARE_POLICIES
    assert arm_traits("kang_timer", {"phase_s": 30.0, "scope": "robot"}, "compact")["direct"] is False
    assert arm_traits("iknap_dist", {"ik_cap": "budget", "mod_budget": "on"}, "compact") == {
        "representation": "compact", "direct": False}
