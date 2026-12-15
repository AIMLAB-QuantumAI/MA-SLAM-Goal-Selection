"""S5 F1 정해진 고장 일정(명세 ``20261215_s5_baseline_fidelity_spec.md`` 4절, 시험 계약 4.5절).

``sim2d_gen3.env.Gen3Env``의 ``fault_schedule`` 덮어쓰기(별도 저장 칸과 복원), 루트 ``env.set_fault_config``,
``scripts/gen3/eval_suite.py``의 ``--faults f1`` 경로(일정, 행 키, 해시, manifest 이름, 고장 뒤 시점 기록)를 합성 작은 환경으로
확인한다. 평가 결과 행과 봉인 지도는 열지 않는다. ``test_f1_s_f_rule_quartile_check``는 ``benchmark_s5_tune``의 규칙 함수를,
``test_g5_check_same_schedule_across_arms``는 판정 도구를 쓰므로 ``test_s5_tune.py``, ``test_s5_judge.py``에 있다."""
import hashlib
import importlib.util
import json
import types
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

from sim2d.faults import FaultConfig
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
PREREG_JSON = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"
EVENT_KEYS = {"step", "agent_index", "agent_id", "kind", "cause"}


@lru_cache(maxsize=1)
def harness():
    spec = importlib.util.spec_from_file_location("s5_f1_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tiny_env(n=5, profile="wifi24_office", checkpoints=None, **kw):
    return Gen3Env(num_agents=n, link_profile=profile, checkpoint_decisions=checkpoints, **SMALL, **kw)


def baseline(name="r0_nearest"):
    pol = FrontierBaseline(name)
    return lambda e, obs, info: np.asarray(pol.act(e), dtype=np.int64)


def f1_episode(env, policy, *, map_id="tiny", seed=3, horizon=6, s_f=2):
    h = harness()
    spec = h.f1_spec(s_f)
    sched = h.f1_schedule(map_id, seed, env.num_agents, s_f)
    return h.run_episode(env, policy, seed=seed, horizon=horizon, reset_options={"gen2": {"fault_schedule": sched}},
                         fault_spec=spec)


def rng_state(gen):
    return json.loads(json.dumps(gen.bit_generator.state, default=int))


def trace_episode(env, policy, *, seed, steps, options=None):
    """결정마다 위치, 믿음, 무선 시도 바이트, 전송 난수 상태를 기록한다(``steps``결정)."""
    obs, info = env.reset(seed=seed, options=options)
    tr0 = env.__dict__.get("_transport")
    out = {"initial": (rng_state(env.np_random), rng_state(tr0._rng) if tr0 is not None else None), "per_step": []}
    w = env.action_width
    for _ in range(steps):
        flat = policy(env, obs, info)
        obs, _r, te, tr, info = env.step([(int(v) % w, int(v) // w) for v in flat])
        t = env.__dict__.get("_transport")
        out["per_step"].append((env.agent_positions.tobytes(), np.ascontiguousarray(env.beliefs).tobytes(),
                                int(t._attempted) if t is not None else 0,
                                json.dumps(rng_state(t._rng), sort_keys=True) if t is not None else None,
                                round(float(info["coverage"]), 9)))
        if te or tr:
            break
    t = env.__dict__.get("_transport")
    out["end"] = (rng_state(env.np_random), rng_state(t._rng) if t is not None else None)
    return out


# ------------------------------------------------------------------------------------------------ 일정 생성
def test_f1_schedule_function_of_seed_and_condition_only():
    """같은 (지도, 시드, N, s_f)이면 팔, 정책, 전송에 상관없이 같은 일정이고 시드 20개에서 일정이 모두 같지는 않다."""
    h = harness()
    a = h.f1_schedule("m1", 7, 16, 20)
    assert a == h.f1_schedule("m1", 7, 16, 20)
    assert len({tuple(h.f1_schedule("m1", s, 16, 20)) for s in range(20)}) > 1
    assert any(h.f1_schedule("m1", s, 16, 20) != h.f1_schedule("other_map", s, 16, 20) for s in range(20))   # 지도 id가 일정을 정한다
    assert any(h.f1_schedule("m1", s, 16, 20) != h.f1_schedule("m1", s, 12, 20) for s in range(20))        # 팀 크기 N도 입력이다
    assert [e[0] for e in h.f1_schedule("m1", 7, 16, 33)] == [33, 33, 33]
    assert [e[1:] for e in h.f1_schedule("m1", 7, 16, 33)] == [e[1:] for e in a]      # s_f는 단계만 바꾼다
    # 두 정책 x 두 전송으로 실제로 돌려도 실현된 일정과 사건의 (단계, 로봇, 종류)가 같다
    seen = set()
    for name in ("r0_nearest", "r0_cost_utility"):
        for protocol in ("e2e_message_arq", "tcp_like"):
            env = tiny_env(protocol=protocol)
            try:
                r = f1_episode(env, baseline(name), map_id="m1", seed=4, horizon=5, s_f=1)
            finally:
                env.close()
            seen.add((json.dumps(r["fault_schedule"]),
                      json.dumps([(e["step"], e["agent_index"], e["kind"]) for e in r["fault_events"]])))
    assert len(seen) == 1


def test_f1_three_distinct_robots_and_kinds():
    """서로 다른 세 로봇, 구동부 고장 2와 셧다운 1."""
    h = harness()
    for n in (3, 5, 16, 64):
        for seed in range(30):
            sched = h.f1_schedule("any_map", seed, n, 11)
            assert len(sched) == 3 and len({e[1] for e in sched}) == 3
            assert all(0 <= e[1] < n and e[0] == 11 for e in sched)
            assert [e[2] for e in sched] == ["actuator_failed", "actuator_failed", "shutdown"]
    with pytest.raises(ValueError, match="at least 3"):
        h.f1_schedule("any_map", 0, 2, 5)
    with pytest.raises(ValueError, match="non-negative"):
        h.f1_schedule("any_map", 0, 16, -1)


GOLDEN_SCHEDULES = {                      # numpy 2.4.6에서 생성한 값(일정 생성의 NumPy 의존성 고정, 명세 4.2절 마지막 항목)
    ("factory_000", 10, 16, 20): [(20, 7, "actuator_failed"), (20, 12, "actuator_failed"), (20, 0, "shutdown")],
    ("factory_000", 11, 16, 20): [(20, 12, "actuator_failed"), (20, 1, "actuator_failed"), (20, 14, "shutdown")],
    ("factory_000", 14, 16, 20): [(20, 15, "actuator_failed"), (20, 10, "actuator_failed"), (20, 3, "shutdown")],
    ("logistics_007", 10, 16, 20): [(20, 3, "actuator_failed"), (20, 13, "actuator_failed"), (20, 14, "shutdown")],
    ("logistics_007", 13, 16, 20): [(20, 10, "actuator_failed"), (20, 11, "actuator_failed"), (20, 3, "shutdown")],
    ("tiny", 3, 5, 2): [(2, 2, "actuator_failed"), (2, 1, "actuator_failed"), (2, 3, "shutdown")],
}


def _frozen_prereg_entries():
    """사전등록 JSON의 ``f1.schedule_table.entries``. 동결 전에는 ``fill_before_freeze`` 안내 문자열이라 None.
    채워진 표는 ``{"<지도 id>|<시드>": [[step, agent_index, kind], ...]}`` 형식으로 읽는다(명세가 형식을 정하지 않아 가정)."""
    table = json.loads(PREREG_JSON.read_text(encoding="utf-8"))["f1"]["schedule_table"]
    entries = table.get("entries")
    if isinstance(entries, str) and entries.startswith("fill_before_freeze"):
        return None
    return entries


def test_f1_schedule_frozen_table():
    """생성값이 동결 표와 같다. 사전등록 표가 비어 있는 동안에는 이 시험이 직접 동결한 값과 독립 재계산을 대조한다."""
    h = harness()
    for (map_id, seed, n, s_f), expected in GOLDEN_SCHEDULES.items():
        assert h.f1_schedule(map_id, seed, n, s_f) == expected
        digest = hashlib.sha256(f"s5-f1|v1|{map_id}|{seed}|{n}".encode("utf-8")).digest()   # 규칙 문장 그대로의 독립 계산
        r = np.random.default_rng(int.from_bytes(digest[:8], "big")).choice(n, size=3, replace=False)
        assert expected == [(s_f, int(r[0]), "actuator_failed"), (s_f, int(r[1]), "actuator_failed"),
                            (s_f, int(r[2]), "shutdown")]
    entries = _frozen_prereg_entries()
    if entries is not None:                               # 동결 뒤: 150개 일정(지도 30장 x 시드 5개)이 생성값과 같다
        assert isinstance(entries, dict) and len(entries) == 150, "frozen table must hold 150 schedules"
        for key, frozen in entries.items():
            map_id, seed = key.rsplit("|", 1)
            s_f = int(frozen[0][0])
            assert [list(e) for e in h.f1_schedule(map_id, int(seed), 16, s_f)] == [list(e) for e in frozen], key


# ------------------------------------------------------------------------------------------------ 사건과 궤적
def test_f1_events_logged_once_with_as_dict_keys():
    """``fault_events``가 ``s_f``에 세 건이며 ``env._faults.history``와 같고 키가 ``as_dict``의 다섯 키다."""
    env = tiny_env()
    try:
        r = f1_episode(env, baseline(), horizon=6, s_f=2)
        history = [e.as_dict() for e in env._faults.history]
    finally:
        env.close()
    events = r["fault_events"]
    assert len(events) == 3 and all(set(e) == EVENT_KEYS for e in events)
    assert all(e["step"] == 2 and e["cause"] == "scheduled" for e in events)
    assert events == history
    assert sorted(e["kind"] for e in events) == ["ACTUATOR_FAILED", "ACTUATOR_FAILED", "SHUTDOWN"]
    assert [(e["step"], e["agent_index"]) for e in events] == [(s, a) for s, a, _k in r["fault_schedule"]]
    assert r["faults"] == "f1" and r["fault_spec"]["s_f"] == 2
    assert r["fault_spec_sha256"] == harness()._digest(r["fault_spec"])


def test_f1_no_stream_shift():
    """같은 시드의 F0와 F1이 결정 ``s_f - 1``까지 위치, 믿음, 전송 난수 상태가 같다. ``s_f``가 끝 뒤이면 전 구간이 같다."""
    h = harness()
    s_f, seed = 3, 5
    sched = h.f1_schedule("tiny", seed, 5, s_f)
    opts = {"gen2": {"fault_schedule": sched}}
    runs = {}
    for name, options in (("f0", None), ("f1", opts)):
        env = tiny_env()
        try:
            runs[name] = trace_episode(env, baseline(), seed=seed, steps=s_f, options=options)
        finally:
            env.close()
    assert runs["f0"]["initial"] == runs["f1"]["initial"]
    assert len(runs["f0"]["per_step"]) == len(runs["f1"]["per_step"]) == s_f
    assert runs["f0"]["per_step"][: s_f] == runs["f1"]["per_step"][: s_f]            # 결정 0..s_f-1은 고장 전이다
    far = {"gen2": {"fault_schedule": h.f1_schedule("tiny", seed, 5, 500)}}          # 에피소드가 끝나기 전에 고장이 오지 않는다
    full = {}
    for name, options in (("f0", None), ("far", far)):
        env = tiny_env()
        try:
            full[name] = trace_episode(env, baseline(), seed=seed, steps=7, options=options)
        finally:
            env.close()
    assert full["f0"] == full["far"]                                                  # 끝 난수 상태까지 같다


# ------------------------------------------------------------------------------------------------ 덮어쓰기와 복원
def test_f1_override_restore():
    """F1 에피소드 뒤 덮어쓰기 없는 에피소드가 ``fault_config``와 주입기를 원래대로 돌려 사건이 없다."""
    h = harness()
    sched = h.f1_schedule("tiny", 1, 5, 1)
    for base in (None, FaultConfig(enabled=True, schedule=[(2, 0, "shutdown")])):
        env = tiny_env(fault_config=base)
        try:
            saved_injector = env._faults
            env.reset(seed=1, options={"gen2": {"fault_schedule": sched}})
            assert env.fault_config is not base and env._faults is not saved_injector
            assert env.fault_config.enabled and len(env.fault_config.schedule) == 3
            assert env._gen3_fault_saved is not None
            obs, info = env.reset(seed=2)                                    # 덮어쓰기 없는 reset
            assert env.fault_config is base and env._faults is saved_injector and env._gen3_fault_saved is None
            events = []
            w = env.action_width
            pol = baseline()
            for _ in range(4):
                obs, _r, _t, _u, info = env.step([(int(v) % w, int(v) // w) for v in pol(env, obs, info)])
                events.extend(info["fault_events"])
            if base is None:
                assert events == [] and env._faults is None
            else:                                                            # 생성자의 일정이 그대로 일어난다
                assert [(e["step"], e["agent_index"], e["kind"]) for e in events] == [(2, 0, "SHUTDOWN")]
        finally:
            env.close()


def test_f1_restore_when_override_without_fault_schedule():
    """F1 에피소드 뒤 ``fault_schedule`` 없이 다른 키만 준 덮어쓰기 에피소드에서도 설정과 주입기가 원래대로이고 사건이 없다."""
    h = harness()
    sched = h.f1_schedule("tiny", 1, 5, 1)
    env = tiny_env()
    try:
        env.reset(seed=1, options={"gen2": {"fault_schedule": sched}})
        assert env._faults is not None
        obs, info = env.reset(seed=1, options={"gen2": {"link_profile": "wifi24_office"}})
        assert env.fault_config is None and env._faults is None and env._gen3_fault_saved is None
        assert env._gen3_override_saved is not None                           # 기존 경로는 그대로 저장 칸을 쓴다
        events = []
        w, pol = env.action_width, baseline()
        for _ in range(3):
            obs, _r, _t, _u, info = env.step([(int(v) % w, int(v) // w) for v in pol(env, obs, info)])
            events.extend(info["fault_events"])
        assert events == []
        # 반대 순서: 다른 키만 있는 덮어쓰기 다음에 fault_schedule만 있는 덮어쓰기. 기존 세 키는 생성자 값으로 돌아온다
        env.reset(seed=2, options={"gen2": {"fault_schedule": sched}})
        assert env._gen3_override_saved is None and env.link_profile.name == "wifi24_office"
        assert env._faults is not None
    finally:
        env.close()


def test_f1_override_keeps_link_protocol_drop():
    """``{"fault_schedule": ...}``만 넘겨도 ``link_profile``, ``protocol``, ``map_drop_prob``가 생성자 값 그대로이고 기존 세 키의
    동작은 그대로다."""
    h = harness()
    sched = h.f1_schedule("tiny", 1, 5, 1)
    env = tiny_env(protocol="tcp_like")
    try:
        env._gen3_map_drop_prob = 0.25                                       # 생성자 값을 손으로 바꾼 상태(기존 경로가 0.0으로 지우면 드러난다)
        obs, info = env.reset(seed=1, options={"gen2": {"fault_schedule": sched}})
        assert env._gen3_map_drop_prob == 0.25 and info["gen2"]["map_drop_prob"] == 0.25
        assert env.link_profile.name == "wifi24_office" and env.protocol.name == "tcp_like"
        assert env._gen3_override_saved is None and env._gen3_fault_saved is not None
        # 기존 세 키의 동작: 함께 주면 이 에피소드에만 바뀌고 다음 reset에서 돌아온다. 고장은 따로 켜진다
        obs, info = env.reset(seed=1, options={"gen2": {"fault_schedule": sched, "map_drop_prob": 0.5,
                                                         "protocol": "e2e_message_arq"}})
        assert env._gen3_map_drop_prob == 0.5 and env.protocol.name == "e2e_message_arq" and env._faults is not None
        obs, info = env.reset(seed=1)
        assert env._gen3_map_drop_prob == 0.25 and env.protocol.name == "tcp_like" and env._faults is None
        # 오류: 모르는 키, 잘못된 일정은 상태를 바꾸기 전에 거부한다
        with pytest.raises(ValueError, match="unknown gen3 episode override"):
            env.reset(seed=1, options={"gen2": {"fault_schedule": sched, "bogus": 1}})
        assert env._faults is None and env._gen3_fault_saved is None
        with pytest.raises(ValueError, match="agent index"):
            env.reset(seed=1, options={"gen2": {"fault_schedule": [(1, 99, "shutdown")]}})
        with pytest.raises(ValueError):
            env.reset(seed=1, options={"gen2": {"fault_schedule": [(1, 0, "ACTIVE")]}})
        with pytest.raises(TypeError, match="list"):
            env.reset(seed=1, options={"gen2": {"fault_schedule": "oops"}})
        assert env._faults is None and env._gen3_fault_saved is None
        # 키 집합: fault_schedule은 허용 키에 들고 기존 세 키는 그대로다
        assert Gen3Env.EPISODE_OVERRIDE_KEYS == ("link_profile", "protocol", "map_drop_prob", "fault_schedule")
        with pytest.raises(TypeError):
            env.set_fault_config("not a config")
        env.set_fault_config(FaultConfig(enabled=False))                       # 꺼진 설정은 주입기를 만들지 않는다
        assert env._faults is None and isinstance(env.fault_config, FaultConfig)
        env.set_fault_config(None)
        assert env.fault_config is None and env._faults is None
    finally:
        env.close()


# ------------------------------------------------------------------------------------------------ 해시와 F0 불변
def test_f1_hash_constant_and_distinct():
    """F1의 ``fault_config_sha256``이 시드와 무관하게 같고 F0와 다르다. 평가 조건 해시도 F1 안에서 상수이고 F0와 다르다."""
    h = harness()
    spec = h.f1_spec(2)
    hashes, cond_hashes = set(), set()
    f0 = None
    for seed in (3, 4):
        env = tiny_env()
        try:
            r = f1_episode(env, baseline(), seed=seed, horizon=4, s_f=2)
            hashes.add(r["conditions"]["fault_config_sha256"])
            cond_hashes.add(h.eval_condition_of(split="val_v2", maps={"tiny": {"sha256": "x"}}, profile="wifi24_office",
                                                protocol="e2e_message_arq", encoding="json", info_structure="I0",
                                                conditions=r["conditions"]))
            if f0 is None:
                f0 = h.run_episode(env, baseline(), seed=seed, horizon=4)
        finally:
            env.close()
    assert hashes == {h._digest({"f1": spec})} and len(cond_hashes) == 1 and None not in cond_hashes
    assert f0["conditions"]["fault_config_sha256"] == h._digest(None) != next(iter(hashes))
    assert h.eval_condition_of(split="val_v2", maps={"tiny": {"sha256": "x"}}, profile="wifi24_office",
                               protocol="e2e_message_arq", encoding="json", info_structure="I0",
                               conditions=f0["conditions"]) != next(iter(cond_hashes))
    assert h._digest({"f1": h.f1_spec(3)}) != h._digest({"f1": spec})                      # s_f가 다르면 해시도 다르다
    assert h._digest({"f1": h.f1_spec(2, {"rate1e4": 2, "loss30": 2})}) != h._digest({"f1": spec})   # 조건별 표도 반영


GOLDEN_F0 = {                         # 변경 전 코드(S4 평가 하니스)에서 같은 합성 에피소드로 잰 값(2026-12-15)
    "fault_config_sha256": "74234e98afe7498fb5daf1f36ac2d78acc339464f950703b8c019892f982b90b",
    "conditions_digest": "f6fc2cb9760f48abe70fd9946f179153cef28f54813f519829279c6b0d823670",
    "curated_digest": {(): "d9511a62911dd7b12ed270528412ab932fc6f7aeca874b00f7c144ffe3cfc3fe",
                       (3,): "1a3f72ef06f545abe6e93d0ceb384357cae7e71c287ebf7259b59cb7522df819"},
    "keys": ["censored", "collisions", "collisions_per_decision", "conditions", "coord_stats", "coverage", "coverage_trace",
             "d95", "gen2", "information", "invalid_goals", "link_record", "policy_ms_per_decision", "reward", "steps",
             "t50", "t90", "terminated", "truncated", "wall_seconds"],
}


def _digest(h, obj):
    return hashlib.sha256(json.dumps(h._jsonable(obj), sort_keys=True, ensure_ascii=True, default=str).encode()).hexdigest()


def _curated(h, result):
    out = {k: v for k, v in result.items() if k not in ("wall_seconds", "policy_ms_per_decision", "gen2")}
    g = result["gen2"]
    out["gen2_subset"] = {k: g[k] for k in ("decisions", "micro_steps", "share_calls_total", "transport", "travel",
                                            "checkpoints") if k in g}
    return out


@pytest.mark.parametrize("checkpoints", [(), (3,)])
def test_f0_rows_unchanged(checkpoints, monkeypatch):
    """기본 행의 키 집합과 값이 변경 전과 같다: 결과 키, 조건과 ``fault_config_sha256``(``_digest(None)``), 궤적과 장부의 해시,
    ``--faults none``의 계획, manifest 이름. 비교 값은 이 변경 전 코드에서 같은 합성 에피소드로 잰 것이다."""
    h = harness()
    env = Gen3Env(num_agents=4, link_profile="wifi24_office", checkpoint_decisions=checkpoints, **SMALL)
    try:
        r = h.run_episode(env, baseline(), seed=7, horizon=8)
    finally:
        env.close()
    assert sorted(r) == GOLDEN_F0["keys"] and not set(h.FAULT_ROW_KEYS) & set(r)
    assert r["conditions"]["fault_config_sha256"] == GOLDEN_F0["fault_config_sha256"] == h._digest(None)
    assert _digest(h, r["conditions"]) == GOLDEN_F0["conditions_digest"]
    assert _digest(h, _curated(h, r)) == GOLDEN_F0["curated_digest"][checkpoints]
    # 파서 기본값, 계획에 F1 키 없음, manifest 이름 불변
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                       "--max-maps", "1", "--dry-run", "--checkpoints", "25"])
    assert args.faults == "none" and args.fault_s_f is None
    plan = h.build_plan(args)
    assert plan["_checkpoints"] == (25,) and plan["checkpoints"] == [25]
    assert not {"faults", "fault_s_f", "fault_specs", "post_fault_checkpoints"} & set(plan)
    names = []
    import sim2d_gen3.experiment.manifest as manifest

    def fake_manifest(spec, purpose, sets, conditions, include_held_out):
        names.append(list(conditions))
        return {"manifest_sha256": "x" * 64}

    monkeypatch.setattr(manifest, "run_manifest", fake_manifest)
    stub = types.SimpleNamespace(root="suite")
    h.eval_manifest_sha256(args, stub, "rate1e4", "tcp_like")
    assert names == [["eval_suite:rate1e4|tcp_like|json"]]


def test_f1_plan_row_keys_manifest_name_and_checkpoints(monkeypatch):
    """F1 계획: 검증, 조건별 ``fault_spec``, 시점 기록 결정 25 + (s_f + 10), manifest 이름의 ``|faults=f1|spec=<12자>``, 행 키."""
    h = harness()
    base = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1", "--dry-run",
            "--link-profile", "rate1e4,loss30", "--checkpoints", "25"]
    with pytest.raises(ValueError, match="--fault-s-f"):
        h.build_plan(h.make_parser().parse_args(base + ["--faults", "f1"]))
    with pytest.raises(ValueError, match="only used with --faults f1"):
        h.build_plan(h.make_parser().parse_args(base + ["--fault-s-f", "20"]))
    with pytest.raises(ValueError, match="no s_f for condition"):
        h.build_plan(h.make_parser().parse_args(base + ["--faults", "f1", "--fault-s-f", "rate1e4=20"]))
    for bad in ("-3", "x", "rate1e4=,loss30=2", "rate1e4=1,rate1e4=2"):
        with pytest.raises(ValueError, match="--fault-s-f"):
            h.build_plan(h.make_parser().parse_args(base + ["--faults", "f1", "--fault-s-f", bad]))
    single = h.build_plan(h.make_parser().parse_args(base + ["--faults", "f1", "--fault-s-f", "20"]))
    assert single["faults"] == "f1" and single["_checkpoints"] == (25, 30) and single["post_fault_checkpoints"] == [30]
    assert single["fault_specs"]["rate1e4"] == single["fault_specs"]["loss30"] == h.f1_spec(20)
    table = h.build_plan(h.make_parser().parse_args(base + ["--faults", "f1", "--fault-s-f", "rate1e4=18,loss30=22"]))
    assert table["_checkpoints"] == (25, 28, 32)                              # 표의 모든 값 + 10, 조건 수만큼
    assert table["fault_specs"]["rate1e4"]["s_f"] == 18 and table["fault_specs"]["loss30"]["s_f"] == 22
    assert table["fault_specs"]["rate1e4"]["s_f_scope"] == "per_condition"
    # manifest 이름
    import sim2d_gen3.experiment.manifest as manifest
    names = []
    monkeypatch.setattr(manifest, "run_manifest",
                        lambda spec, purpose, sets, conditions, include_held_out: names.append(list(conditions)) or {"manifest_sha256": "y" * 64})
    args = h.make_parser().parse_args(base + ["--faults", "f1", "--fault-s-f", "20"])
    h.eval_manifest_sha256(args, types.SimpleNamespace(root="suite"), "rate1e4", "tcp_like")
    spec_tag = h._digest(h.f1_spec(20))[:12]
    assert names == [[f"eval_suite:rate1e4|tcp_like|json|faults=f1|spec={spec_tag}"]]
    # 행 키: F1만 다섯 키를 더하고 시험 합성 에피소드에서 값이 맞다
    env = tiny_env(checkpoints=(3, 12))
    try:
        r = f1_episode(env, baseline(), horizon=6, s_f=2)
    finally:
        env.close()
    assert set(h.FAULT_ROW_KEYS) <= set(r) and sorted(set(r) - set(GOLDEN_F0["keys"])) == sorted(h.FAULT_ROW_KEYS)
    assert r["fault_schedule"] == [list(e) for e in h.f1_schedule("tiny", 3, 5, 2)]


# ------------------------------------------------------------------------------------------------ 고장 뒤 시점 기록
def test_f1_post_fault_checkpoint_read_only():
    """같은 F1 에피소드를 시점 기록 {3}과 {3, s_f + 10}으로 돌렸을 때 D95, 결정 수, 최종 믿음, 생성 바이트에 더해 결정마다의
    위치, 무선 시도 바이트, 에피소드 끝의 환경 난수 상태와 전송 난수 상태가 같고, 뒤쪽 실행의 행에만 ``s_f + 10`` 기록이 있으며,
    그 전에 끝난 에피소드는 ``carried``가 참이다."""
    h = harness()
    s_f, post = 1, 1 + h.F1_POST_FAULT_GAP
    for horizon, expect_carried in ((14, False), (6, True)):
        outs = {}
        for name, cps in (("short", (3,)), ("long", (3, post))):
            env = tiny_env(checkpoints=cps)
            log = []
            inner = baseline()

            def policy(e, obs, info, inner=inner, log=log):
                t = e.__dict__.get("_transport")
                log.append((e.agent_positions.tobytes(), int(t._attempted) if t is not None else 0))
                return inner(e, obs, info)

            try:
                r = f1_episode(env, policy, horizon=horizon, s_f=s_f)
                t = env.__dict__.get("_transport")
                outs[name] = {"r": r, "log": log, "beliefs": np.ascontiguousarray(env.beliefs).tobytes(),
                              "env_rng": rng_state(env.np_random), "tr_rng": rng_state(t._rng) if t is not None else None}
            finally:
                env.close()
        a, b = outs["short"], outs["long"]
        for key in ("d95", "steps", "censored", "coverage_trace", "reward", "fault_events", "fault_schedule", "conditions"):
            assert a["r"][key] == b["r"][key], key
        assert a["log"] == b["log"] and a["beliefs"] == b["beliefs"]
        assert a["env_rng"] == b["env_rng"] and a["tr_rng"] == b["tr_rng"]
        assert a["r"]["gen2"]["transport"]["app_bytes_generated"] == b["r"]["gen2"]["transport"]["app_bytes_generated"]
        cps_a, cps_b = a["r"]["gen2"]["checkpoints"], b["r"]["gen2"]["checkpoints"]
        assert set(cps_a) == {"3"} and set(cps_b) == {"3", str(post)}
        assert cps_a["3"] == cps_b["3"]
        k = cps_b[str(post)]
        assert k["decision"] == post and "min_robot_knowledge" in k
        if expect_carried:                           # 에피소드가 s_f + 10 전에 끝났다: 마지막 값을 이어 쓴다
            assert b["r"]["steps"] < post and k["carried"] is True
        else:                                        # 그 시점을 지났다: 그 결정에서 직접 읽은 값이다
            assert b["r"]["steps"] >= post and k["carried"] is False
