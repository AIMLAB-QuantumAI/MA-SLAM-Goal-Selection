"""S5 조정 도구(``scripts/gen3/benchmark_s5_tune.py``, 명세 5절): 격자와 동결 계획, S2 파일 불변, 5.5절 파일럿 판정 함수,
자료 취급(허용 열, SHA-256 재사용 대조), 4.2절 ``s_f`` 규칙. 합성 자료만 쓴다(조정 행, 평가 행, 봉인 지도를 열지 않는다)."""
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "scripts" / "gen3" / "benchmark_s5_tune.py"


def _load():
    spec = importlib.util.spec_from_file_location("s5_tune_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def t():
    return _load()


@pytest.fixture(scope="module")
def plan(t):
    return t.load_plan()


# ------------------------------------------------------------------------------------------------ 격자
def test_s5_grid_frozen_order_first_is_original(t, plan, tmp_path):
    """격자는 동결 순서(축 순서 곱)이고 KF, KT의 첫 설정은 원문 값, IK의 첫 설정은 기준 설정이다. 계획 파일은 해시로 잠긴다."""
    sizes = {m: len(plan["methods"][m]["candidates"]) for m in plan["methods"]}
    assert sizes == {"KF": 18, "KT": 18, "IK": 18, "P5": 3, "IKB": 1, "CUR": 1, "H37": 1}
    names = {m: [c["name"] for c in plan["methods"][m]["candidates"]] for m in ("KF", "KT", "IK")}
    assert names["KF"] == [f"KF{k:02d}" for k in range(18)] and names["IK"][-1] == "IK17"
    assert [c["name"] for c in plan["methods"]["P5"]["candidates"]] == ["P500", "P501", "P502"]
    first = {m: plan["methods"][m]["candidates"][0]["options"] for m in ("KF", "KT", "IK", "P5")}
    assert first["KF"] == {"retry_s": 20, "phase_s": 60, "fail_limit": 3, "scope": "pair"}      # 원문 값
    assert first["KT"] == {"phase_s": 60, "fail_limit": 3, "scope": "pair"}                      # 원문 값
    assert first["IK"] == {"c": 0.5, "period_s": 5, "ik_bundle": 50}                             # 기준 설정(원문에 값 없음)
    assert first["P5"]["budget_beta"] == 1.15 and first["P5"]["mod_budget"] == "on"
    # 순서 = 축 순서(바깥 -> 안쪽)의 곱 순서
    kf = [(c["options"]["retry_s"], c["options"]["phase_s"], c["options"]["fail_limit"], c["options"]["scope"])
          for c in plan["methods"]["KF"]["candidates"]]
    assert kf == [(r, p, f, s) for (r, p) in ((20, 60), (10, 30), (40, 120)) for f in (3, 2, 5) for s in ("pair", "robot")]
    assert all(p == 3 * r for r, p, _f, _s in kf)                                                # 원문 비율 phase = 3 x retry
    kt = [(c["options"]["phase_s"], c["options"]["fail_limit"], c["options"]["scope"]) for c in plan["methods"]["KT"]["candidates"]]
    assert kt == list(itertools.product((60, 30, 120), (3, 2, 5), ("pair", "robot")))
    c3 = {"window": 3, "stall_floor_s": 10.0, "stall_kappa": 2.0}
    assert plan["methods"]["KT"]["fixed_options"] == {"retry_s": 20, **c3}                      # C3 stall 값(M1)
    assert plan["methods"]["KF"]["fixed_options"] == c3 and plan["methods"]["IK"]["fixed_options"] == c3
    assert plan["methods"]["IKB"]["fixed_options"] == c3 and plan["ik_dp_max_units"] == 4096
    ik = [(c["options"]["c"], c["options"]["period_s"], c["options"]["ik_bundle"]) for c in plan["methods"]["IK"]["candidates"]]
    # 파일럿 (b) 결정 keep_period_2(5.5절 (b) 2단계 대체): 주기 격자 {5, 2}, 단위 상한 4096 그대로
    assert ik == list(itertools.product((0.5, 0.25, 1.0), (5, 2), (50, 25, 100)))
    assert plan["ik_periods"] == [5, 2]
    assert dict((k, v) for k, v in plan["methods"]["IK"]["axes"])["period_s"] == [5, 2]       # 축 설명도 후보와 같은 격자
    assert [c["options"]["budget_beta"] for c in plan["methods"]["P5"]["candidates"]] == [1.15, 1.05, 1.0]
    # 실행 수와 에피소드(5.2절)
    assert t.run_counts() == {"KF": 19, "KT": 19, "IK": 19, "P5": 3, "CUR": 1, "H37": 1, "IKB": 1, "total": 63}
    assert t.episode_counts()["total"] == 5292 and plan["runs"]["total"] == 63 and plan["episodes"]["total"] == 5292
    # 조정 지도는 S4와 같다
    s4 = json.loads((ROOT / "docs/research/proposal/20261207_gen38_prereg.json").read_text(encoding="utf-8"))["tuning"]["maps"]
    assert plan["maps"]["ids"] == s4["ids"] and plan["maps"]["sha256"] == s4["sha256"]
    assert plan["faults"] == "F0" and plan["seeds"] == [0, 1] and len(plan["conditions"]) == 7
    # 해시 잠금: 줄바꿈 정규화 해시가 상수와 같고 CRLF 사본도 같은 값, 바뀐 계획은 거부
    data = t.PLAN_PATH.read_bytes()
    assert t.normalized_sha256(data) == t.PLAN_SHA256
    crlf = tmp_path / "plan_crlf.json"
    crlf.write_bytes(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert t.load_plan(crlf)["format"] == "s5_tuning_plan_v1"
    tampered = json.loads(data.decode("utf-8"))
    tampered["methods"]["KF"]["candidates"][0], tampered["methods"]["KF"]["candidates"][1] = (
        tampered["methods"]["KF"]["candidates"][1], tampered["methods"]["KF"]["candidates"][0])
    path = tmp_path / "tampered.json"
    path.write_text(json.dumps(tampered, indent=1) + "\n", encoding="utf-8")
    with pytest.raises(t.PlanError, match="differs from the frozen"):
        t.load_plan(path)                                                       # 해시가 다르다
    with pytest.raises(t.PlanError, match="plan differs from the frozen grid|candidate names"):
        t.load_plan(path, sha256=t.normalized_sha256(path.read_bytes()))        # 해시를 맞춰도 격자와 다르면 거부
    # 5.5절 (b) 2단계 대체 격자는 허용된 변형이다
    fallback = t.build_plan(t.IK_PERIODS_FALLBACK)
    t.check_plan(fallback)
    assert [c["options"]["period_s"] for c in fallback["methods"]["IK"]["candidates"]][:6:3] == [5, 2]


def test_s5_does_not_touch_s2_tuning_files(t):
    """S2 도구(``tune_select.py``)와 S2 동결 계획은 그대로고 새 격자는 따로 있다(``GRID_KEYS``에 키를 더하지 않는다)."""
    ts = t.tune_select()
    s2_plan = ts.TUNING_PLAN_PATH
    assert s2_plan.name == "20261201_s2_plan_tuning.json" and t.PLAN_PATH != s2_plan
    before = (hashlib.sha256((ROOT / "scripts/gen3/tune_select.py").read_bytes()).hexdigest(),
              hashlib.sha256(s2_plan.read_bytes()).hexdigest())
    assert set(ts.GRID_KEYS) == {"marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync", "neighbor_relay_syncb"}
    assert not set(ts.GRID_KEYS) & set(t.SHARE_OF.values())
    t.load_plan()
    t.build_plan()
    assert t.main(["plan"]) == 0
    after = (hashlib.sha256((ROOT / "scripts/gen3/tune_select.py").read_bytes()).hexdigest(),
             hashlib.sha256(s2_plan.read_bytes()).hexdigest())
    assert before == after                                                       # 파일 내용이 바뀌지 않았다
    assert ts.normalized_sha256(s2_plan.read_bytes()) == ts.TUNING_PLAN_SHA256   # S2 해시 상수와 계획이 여전히 맞는다
    assert len(ts.frozen_candidates("marble_diff")) == 18                         # 로더가 여전히 S2 계획만 읽는다
    source = TOOL.read_text(encoding="utf-8")
    assert source.count(".write_text(") == 1 and "path.write_text(text" in source   # 쓰기는 --write 한 곳뿐이다
    assert "TUNING_PLAN_PATH" not in source.replace("ts.TUNING_PLAN_PATH", "")       # S2 계획 경로에 쓰는 코드가 없다


# ------------------------------------------------------------------------------------------------ 합성 행
def share_row(setting, cond, *, entries=0, relay=0.0, direct=10.0, extra=None, **top):
    kind = "kf" if setting.startswith("KF") else "kt"
    share = {f"{kind}_r_entries": entries, "relay_robot_s": relay, "direct_robot_s": direct,
             f"{kind}_chain_expiries": 0, f"{kind}_nonzero_clears": 0}
    if kind == "kt":
        share.update(kt_alt_phases=0, kt_entry_skipped=0)
    share.update(extra or {})
    return {"link_profile": cond, "gen2": {"share": share}, **top}


def r_records(setting, transport, cond, entries_by_episode):
    return [{"setting": setting, "transport": transport, "condition": cond,
             "row": share_row(setting, cond, entries=e, relay=float(e), direct=100.0)} for e in entries_by_episode]


def test_s5_r_entry_pilot_rule_flags_zero_entries(t):
    """첫 설정이 어느 전송에서든 목표 조건 하나의 12 에피소드 모두에서 R 진입이 0이면 사실을 플래그하고 격자는 바꾸지 않는다."""
    recs = []
    recs += r_records("KF00", "T1", "rate1e4", [0] * 12)                         # 진입 0 -> 플래그
    recs += r_records("KF00", "TCP08", "rate1e4", [0] * 11 + [1])                # 한 번 진입 -> 해당 없음
    recs += r_records("KT00", "T1", "sub_ghz_lowrate", [1, 2] + [0] * 10)        # 진입이 한두 번, 비율 아주 작음 -> 해당 없음
    recs += r_records("KT00", "TCP08", "loss30", [0] * 12)                       # 플래그
    recs += r_records("KF01", "T1", "loss30", [0] * 12)                          # 첫 설정이 아님 -> 해당 없음
    recs += r_records("KF00", "T1", "rate1e5", [0] * 12)                         # 목표 조건이 아님 -> 해당 없음
    recs += r_records("KT01", "T1", "rate1e4", [3] * 12)                         # 다른 설정에 진입이 있어도 첫 설정 판정과 무관
    table = t.r_entry_table(recs, raw_sha256="ab" * 32)
    rule = t.r_entry_rule(table)
    flagged = sorted((f["setting"], f["transport"], f["condition"]) for f in rule["flags"])
    assert flagged == [("KF00", "T1", "rate1e4"), ("KT00", "TCP08", "loss30")]
    assert rule["grid_changed"] is False and all(f["episodes"] == 12 for f in rule["flags"])
    cells = table["cells"]
    low = cells["KT00|T1|sub_ghz_lowrate"]
    assert (low["episodes"], low["episodes_with_entry"], low["entries"]) == (12, 2, 3)
    assert low["r_time_ratio"] == pytest.approx((1 / 101 + 2 / 102) / 12)       # 에피소드별 비율의 평균
    assert cells["KF00|T1|rate1e4"]["r_time_ratio"] == 0.0 and table["rows_sha256"] == "ab" * 32
    assert "T1" in table["note"]
    assert t.GRID_SIZE["KF"] == 18 and len(t.grid("KF")) == 18                   # 규칙을 적용해도 격자 그대로


def ik_meas(setting, cond, t_ep, t_solve, solves, w=()):
    return {"setting": setting, "condition": cond, "T_ep": t_ep, "T_solve": t_solve, "ik_solves": solves,
            "ik_all_fit_solves": 0, "ik_zero_capacity_solves": 0, "W": list(w)}


def test_s5_ik_period_fallback_rule(t):
    """5.5절 (b): 조건별 비 r_c의 최댓값(두 period 1 설정 중 큰 쪽)이 2.0 이하이면 격자 유지, 넘으면 W > 1024일 때만 상한 하향, 아니면
    period {5, 1} -> {5, 2}, 그것도 넘으면 격자를 더 바꾸지 않고 평가 시간을 다시 계산한다."""
    conds = ("rate1e4", "loss30")
    meas = []
    for c in conds:                                                              # 기준 KF00: 에피소드 두 개, 평균 100초
        meas += [ik_meas("KF00", c, 90.0, 0, 0), ik_meas("KF00", c, 110.0, 0, 0)]
    for s, scale in (("c0.5_p5", 1.1), ("c1.0_p5", 1.2), ("c0.5_p1", 1.5), ("c1.0_p1", 1.9)):
        for c in conds:
            meas += [ik_meas(s, c, 100.0 * scale, 2.0, 10, [900]), ik_meas(s, c, 100.0 * scale, 4.0, 10, [1500])]
    tab = t.ik_time_tables(meas)
    assert tab["r"]["c1.0_p1"]["rate1e4"] == pytest.approx(1.9) and tab["max_w"] == 1500
    assert tab["s_bar"]["c0.5_p1"]["loss30"] == pytest.approx(6.0 / 20)         # 풀이당 평균 = T_solve 합 / 풀이 수
    keep = t.ik_period_rule(tab["r"], tab["max_w"])
    assert keep["action"] == "keep" and keep["r_max"] == pytest.approx(1.9) and not keep["grid_changed"]
    exactly = {"c0.5_p1": {"a": 2.0}, "c1.0_p1": {"a": 2.0}}
    assert t.ik_period_rule(exactly, 5000)["action"] == "keep"                    # 2.0 이하는 유지
    over = {"c0.5_p1": {"a": 1.5, "b": 1.2}, "c1.0_p1": {"a": 2.4, "b": 1.1}, "c0.5_p5": {"a": 9.0}}
    r = t.ik_period_rule(over, 2048)                                              # 두 설정 중 큰 쪽, period 5는 판정에 들지 않는다
    assert r["action"] == "lower_cap_and_remeasure" and r["cap"] == 1024 and r["remeasure_episodes"] == 28
    assert not r["grid_changed"] and r["r_max"] == pytest.approx(2.4)
    skip = t.ik_period_rule(over, 1024)                                           # W가 1,024를 넘은 풀이가 없으면 1단계를 건너뛴다
    assert skip["action"] == "period_fallback" and skip["periods"] == [5, 2] and skip["skipped_cap_step"] is True
    assert skip["grid_changed"] and skip["notify"] and skip["remeasure_episodes"] == 28
    # 상한을 낮춘 뒤
    assert t.ik_period_rule({"c0.5_p1": {"a": 1.8}, "c1.0_p1": {"a": 2.0}}, 4096, "after_cap")["action"] == "keep_lowered_cap"
    after = t.ik_period_rule({"c0.5_p1": {"a": 1.8}, "c1.0_p1": {"a": 2.1}}, 4096, "after_cap")
    assert after["action"] == "period_fallback" and after["periods"] == [5, 2]
    # period 2 재측정 뒤: 더 바꾸지 않는다
    ok2 = t.ik_period_rule({"c0.5_p2": {"a": 1.0}, "c1.0_p2": {"a": 1.9}, "c1.0_p1": {"a": 9.0}}, 0, "after_period2")
    assert ok2["action"] == "keep_period_2" and ok2["settings"] == ["c0.5_p2", "c1.0_p2"]
    bad2 = t.ik_period_rule({"c0.5_p2": {"a": 1.0}, "c1.0_p2": {"a": 2.6}}, 0, "after_period2")
    assert bad2["action"] == "recompute_evaluation_time" and bad2["notify"] and not bad2["grid_changed"]
    with pytest.raises(ValueError):
        t.ik_period_rule(over, 0, "nonsense")
    with pytest.raises(ValueError):
        t.ik_period_rule({"c0.5_p5": {"a": 1.0}}, 0)                              # period 1 설정이 없다
    with pytest.raises(ValueError, match="no KF00"):
        t.ik_time_tables([ik_meas("c0.5_p1", "rate1e4", 1.0, 1.0, 1)])


class Spy(dict):
    """읽은 키를 기록하는 사전(중첩 사전도 같다)."""

    def __init__(self, data, log):
        super().__init__({k: (Spy(v, log) if isinstance(v, dict) else v) for k, v in data.items()})
        self._log = log

    def get(self, key, default=None):
        self._log.append(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self._log.append(key)
        return super().__getitem__(key)


def test_s5_pilot_report_allowed_columns_only(t):
    """파일럿 도구는 허용 열만 읽고 그 밖의 열(D95, 점수, 바이트, 궤적)을 읽으려 하면 거부한다. (c) 보고에는 원값이 없다."""
    row = share_row("KF00", "rate1e4", entries=1, relay=2.0, direct=8.0, d95=77, coverage_trace=[0.1], reward=1.0,
                    extra={"bytes_attempted": 5})
    for pilot, bad in (("a", "d95"), ("a", "reward"), ("a", "coverage_trace"), ("b", "d95"), ("c", "censored"),
                       ("d", "d95"), ("d", "kf_r_entries")):
        with pytest.raises(t.PilotColumnError, match="may not read"):
            t.read_columns(row, pilot, (bad,))
    with pytest.raises(t.PilotColumnError):
        t.read_columns(row, "a", ("kf_r_entries", "app_bytes_generated"))        # 하나라도 밖이면 아무것도 읽지 않는다
    assert t.read_columns(row, "a", ("kf_r_entries", "relay_robot_s", "link_profile")) == {
        "kf_r_entries": 1, "relay_robot_s": 2.0, "link_profile": "rate1e4"}
    assert t.read_columns(row, "c", ("d95",)) == {"d95": 77}
    # 보고 함수가 실제로 읽는 키는 허용 열과 식별 열, 그리고 그것을 담은 사전뿐이다
    log = []
    rec = {"setting": "KF00", "transport": "T1", "condition": "rate1e4", "row": Spy(row, log)}
    t.r_entry_table([rec], "ab" * 32)
    allowed = set(t.ALLOWED_COLUMNS["a"]) | set(t.IDENTITY_COLUMNS) | {"gen2", "share", "checkpoints"}
    assert set(log) <= allowed, sorted(set(log) - allowed)
    # (c) 보고: 목표 세 조건 D95 원값 36개는 보고에 없고 Q1_c, 규칙 판정, s_f만 있다
    rows, raw = [], []
    for ci, cond in enumerate(t.TARGET_CONDITIONS):
        for k in range(12):
            d = 301 + 17 * k + 5 * ci                                            # 서로 다른 눈에 띄는 값
            raw.append(d)
            rows.append({"link_profile": cond, "d95": d, "reward": 1.0, "gen2": {}})
    rows.append({"link_profile": "rate1e5", "d95": 4})                           # 목표 조건이 아니면 읽지 않는다
    rep = t.cur_pilot_report(rows, raw_sha256="cd" * 32)
    text = json.dumps(rep)
    assert set(rep) <= set(t.REPORT_FIELDS_C) | {"pilot"} and "d95" not in rep
    assert rep["rule"] == "single" and rep["rows_sha256"] == "cd" * 32 and set(rep["q1"]) == set(t.TARGET_CONDITIONS)
    appearing = {int(x) for x in __import__("re").findall(r"\d+", text)}
    leaked = [d for d in raw if d in appearing and d not in rep["q1"].values() and d != rep["s_f"]]
    assert leaked == [], f"raw D95 values reached the report: {leaked}"
    d_rep = t.f1_cur_pilot_report(
        [{"link_profile": "loss30", "censored": True, "gen2": {"checkpoints": {"30": {"carried": True}}}},
         {"link_profile": "loss30", "censored": False, "gen2": {"checkpoints": {"30": {"carried": False}}}}],
        {"rate1e4": 20, "sub_ghz_lowrate": 20, "loss30": 20}, raw_sha256="ef" * 32)
    assert d_rep["conditions"]["loss30"] == {"episodes": 2, "censored": 1, "carried_true": 1}
    assert d_rep["rows_sha256"] == "ef" * 32


def cur_row(plan, cond, map_id, seed, d95=120):
    return {"split": "train_v2", "role": {"split": "train_v2", "purpose": "training maps (development use only)"},
            "map_id": map_id, "map_sha256": plan["maps"]["sha256"][map_id], "seed": seed, "policy": "r1_local_window",
            "rules": "off", "horizon": 1200, "num_agents": 16, "link_profile": cond, "protocol": "e2e_message_arq",
            "d95": d95, "censored": False, "gen2": {"encoding": "compact", "share": {"policy": "all_pairs"}}}


def test_s5_cur_pilot_rows_reused_as_main_cur_rows(t, plan):
    """CUR 파일럿(c)의 84 에피소드를 조정 본 실행의 CUR 행으로 쓰려면 행 파일의 SHA-256이 보고표와 같고 행이 조정 행 검사와 키
    집합(84개)을 통과해야 한다. 하나라도 어긋나면 재사용하지 않고 본 실행에서 다시 돌아 84 에피소드가 늘어난다."""
    rows = [cur_row(plan, c, m, s, 100 + 7 * i) for i, (c, m, s) in enumerate(t.expected_keys(plan))]
    assert len(rows) == 84
    data = ("\n".join(json.dumps(r) for r in rows) + "\n").encode("utf-8")
    report = t.cur_pilot_report(rows, raw_sha256=t.rows_sha256(data))
    ok = t.reuse_cur_pilot_rows(report, data, plan)
    assert ok["reusable"] and len(ok["rows"]) == 84 and ok["extra_episodes"] == 0 and ok["problems"] == []
    # 동결 전에 행이 바뀌었다: 한 값만 달라도 SHA-256이 어긋난다
    changed = data.replace(b'"d95": 100,', b'"d95": 101,', 1)
    assert changed != data
    bad = t.reuse_cur_pilot_rows(report, changed, plan)
    assert not bad["reusable"] and bad["rows"] is None and bad["extra_episodes"] == 84
    assert any("sha256" in p for p in bad["problems"])
    # 보고표의 값이 없으면 재사용하지 않는다
    assert not t.reuse_cur_pilot_rows(dict(report, rows_sha256=None), data, plan)["reusable"]

    def variant(mutate):
        rs = [dict(r) for r in rows]
        mutate(rs)
        raw = ("\n".join(json.dumps(r) for r in rs) + "\n").encode("utf-8")
        return t.reuse_cur_pilot_rows(dict(report, rows_sha256=t.rows_sha256(raw)), raw, plan)

    missing = variant(lambda rs: rs.pop())                                       # 83개
    assert not missing["reusable"] and any("key set" in p for p in missing["problems"])
    dup = variant(lambda rs: rs.append(dict(rs[0])))                             # 중복
    assert not dup["reusable"] and any("duplicate" in p for p in dup["problems"])
    sealed = variant(lambda rs: rs[3].update(split="test_id"))                   # 봉인 분할 행
    assert not sealed["reusable"] and any("row 3" in p for p in sealed["problems"])
    foreign = variant(lambda rs: rs[5].update(share_policy="kang_fallback"))     # CUR 팔이 아닌 행
    assert not foreign["reusable"] and any("not a CUR" in p for p in foreign["problems"])
    wrong_map = variant(lambda rs: rs[7].update(map_sha256="0" * 64))
    assert not wrong_map["reusable"]
    # 재사용이 안 되면 5.2절 합계가 84 늘어난다
    assert t.episode_counts()["total"] + bad["extra_episodes"] == 5292 + 84


# ------------------------------------------------------------------------------------------------ s_f 규칙
def test_f1_s_f_rule_quartile_check(t):
    """4.2절 규칙(m9): 세 조건 모두 s_f < Q1_c이면 단일 s_f, 하나라도 어긋나면 조건별 표. Q1_c는 최근순위법(12개면 작은 쪽 세 번째)."""
    assert t.q1_nearest_rank(list(range(12))) == 2 and t.q1_nearest_rank([9, 1, 5, 7]) == 1
    base = [60, 64, 70, 75, 80, 84, 90, 95, 100, 110, 120, 130]
    single = t.s_f_rule({c: base for c in t.TARGET_CONDITIONS})
    assert single["rule"] == "single" and single["s_f"] == 22 and single["s_f_per_condition"] is None      # 0.25 x 87 = 21.75
    assert single["q1"] == {c: 70 for c in t.TARGET_CONDITIONS} and single["pooled_s_f"] == 22
    # 한 조건의 하위 사분위가 단일 s_f 이하이면 조건별 표(s_f = Q1_c도 어긋남: 부등호는 엄격하다)
    low = [14, 17, 22] + [60] * 9                                                # Q1 = 22, 중앙값 60
    below = t.s_f_rule({"rate1e4": base, "sub_ghz_lowrate": base, "loss30": low})
    assert below["q1"]["loss30"] == 22 and below["pooled_s_f"] == 18 < 22 and below["rule"] == "single"
    above = t.s_f_rule({"rate1e4": base, "sub_ghz_lowrate": base, "loss30": [10, 15, 22] + [200] * 9})
    assert above["q1"]["loss30"] == 22 and above["pooled_s_f"] == 24 >= 22 and above["rule"] == "per_condition"
    assert above["s_f_per_condition"]["loss30"] == 50 and above["s_f"] is None
    per = t.s_f_rule({"rate1e4": base, "sub_ghz_lowrate": base, "loss30": [10, 11, 12] + [30] * 9})
    assert per["rule"] == "per_condition" and per["s_f"] is None
    assert per["s_f_per_condition"] == {"rate1e4": 22, "sub_ghz_lowrate": 22, "loss30": 8}     # 21.75 -> 22, 7.5 -> 8(half-up)
    assert per["q1"]["loss30"] == 12 and 22 >= 12                                # 단일 값 22는 loss30의 Q1 12보다 크다
    # 정확히 같으면 어긋난다(s_f < Q1_c가 엄격): 단일 값이 Q1과 같게 만든 입력
    eq_vals = [88] * 12                                                          # 0.25 x 88 = 22, Q1 = 88: 단일
    assert t.s_f_rule({c: eq_vals for c in t.TARGET_CONDITIONS})["rule"] == "single"
    tight = {c: [22] * 12 for c in t.TARGET_CONDITIONS}                          # 0.25 x 22 = 5.5 -> 6, Q1 = 22: 단일
    assert t.s_f_rule(tight)["s_f"] == 6
    boundary = {c: [4 * 22] * 12 for c in ("rate1e4", "sub_ghz_lowrate")}
    boundary["loss30"] = [22, 22, 22] + [4 * 22] * 9                             # 단일 s_f = round(0.25 x 88) = 22, Q1_loss30 = 22
    res = t.s_f_rule(boundary)
    assert res["pooled_s_f"] == 22 and res["q1"]["loss30"] == 22 and res["rule"] == "per_condition"
    assert res["s_f_per_condition"] == {"rate1e4": 22, "sub_ghz_lowrate": 22, "loss30": 22}
    # 검열된 에피소드의 D95는 1200으로 센다(더 큰 값은 1200으로 자른다)
    cens = t.s_f_rule({c: [1200] * 12 for c in t.TARGET_CONDITIONS})
    assert cens["s_f"] == 300 and cens["q1"]["rate1e4"] == 1200
    assert t.s_f_rule({c: [5000] * 12 for c in t.TARGET_CONDITIONS})["s_f"] == 300
    # 반올림이 정확히 .5이면 올린다(half-up, floor(x + 0.5))고 tie 표지를 남긴다
    tie = t.s_f_rule({c: [62] * 12 for c in t.TARGET_CONDITIONS})
    assert tie["s_f"] == 16 and tie["tie"] is True and t.s_f_rule({c: [64] * 12 for c in t.TARGET_CONDITIONS})["tie"] is False
    with pytest.raises(ValueError, match="target conditions"):
        t.s_f_rule({"rate1e4": base})
    # 재감사 N7: 조건마다 정확히 12개가 아니면 규칙을 계산하지 않는다(중앙값과 Q1은 12개를 전제로 한다)
    for n in (0, 11, 13):
        with pytest.raises(ValueError, match="exactly 12 D95 values"):
            t.s_f_rule({"rate1e4": base, "sub_ghz_lowrate": base, "loss30": (base * 2)[:n]})
    assert t.CUR_PILOT_PER_CONDITION == 12 and t.s_f_rule({c: base for c in t.TARGET_CONDITIONS})["n_per_condition"] == {
        c: 12 for c in t.TARGET_CONDITIONS}


def test_s5_r_entry_table_requires_the_raw_row_hash(t):
    """재감사 N9: 파일럿 (a) 보고표도 원 행 파일 해시가 없거나 모양이 틀리면 만들지 않는다(파일럿 (c), (d)와 같은 규칙)."""
    rec = r_records("KF00", "T1", "rate1e4", [1, 0])
    with pytest.raises(TypeError):
        t.r_entry_table(rec)                                                     # 기본값 None이 없다
    for bad in (None, "", "ab" * 31, "AB" * 32, 7):
        with pytest.raises(t.PilotReportError, match="rows_sha256"):
            t.r_entry_table(rec, bad)
    assert t.r_entry_table(rec, "0f" * 32)["rows_sha256"] == "0f" * 32


def test_s5_s_f_rounding_is_half_up_not_python_round(t):
    """사전등록 반올림은 floor(0.25 x 중앙값 + 0.5)다(구현 감사 m7). 정확히 .5인 값에서 파이썬 ``round``(짝수 쪽)와 다르다:
    0.25 x 90 = 22.5는 23(파이썬은 22), 0.25 x 10 = 2.5는 3(파이썬은 2), 0.25 x 66 = 16.5는 17(파이썬은 16)."""
    assert round(22.5) == 22 and round(2.5) == 2 and round(16.5) == 16              # 파이썬 내장은 짝수 쪽(이 시험의 전제)
    for d95, want in ((90, 23), (10, 3), (66, 17), (62, 16), (86, 22)):              # 마지막 둘은 짝수 쪽이 올림이라 두 방식이 같다
        res = t.s_f_rule({c: [d95] * 12 for c in t.TARGET_CONDITIONS})
        assert res["s_f"] == want and res["pooled_s_f"] == want and res["tie"] is True, (d95, res)
    # 조건별 표(per_condition)의 반올림도 같다: loss30의 Q1이 낮아 단일 값이 어긋나는 입력, 중앙값 90 -> 22.5 -> 23
    base = [90] * 12
    per = t.s_f_rule({"rate1e4": base, "sub_ghz_lowrate": base, "loss30": [20, 21, 22] + [90] * 9})
    assert per["rule"] == "per_condition" and per["s_f_per_condition"]["rate1e4"] == 23 and per["tie"] is True
    assert t._round_s_f(22.5) == (23, True) and t._round_s_f(22.4999) == (22, False) and t._round_s_f(0.5) == (1, True)
    assert t._round_s_f(21.75) == (22, False) and t._round_s_f(300.0) == (300, False)
    # 분수로 정확히 계산한다: 부동소수 오차가 있는 .5 근방도 정확히 .5일 때만 동점으로 센다
    assert t._round_s_f(0.1 + 0.4) == (1, True) and t._round_s_f(22.5 - 1e-12) == (22, False)


# ------------------------------------------------------------------------------------------------ M1: C3 stall 값
C3 = {"window": 3, "stall_floor_s": 10.0, "stall_kappa": 2.0}


@pytest.fixture(scope="module")
def s4_prereg(t):
    return t._load_json(t.S4_PREREG_PATH)


def _opt_of(t, plan, s4_prereg, method, name, derived=None):
    """계획의 후보를 평가 조건으로 만들고 ``share.make_policy``로 정책을 세워 ``.opt``를 돌려준다(하니스가 하는 경로)."""
    from sim2d_gen3.share import make_policy
    cond = t.candidate_condition(plan, s4_prereg, method, name, "rate1e4", "T1", derived=derived)
    policy = make_policy(cond["share"], 16, **cond["share_options"])
    return policy, cond


def test_s5_every_tuning_candidate_carries_c3_stall_values(t, plan, s4_prereg):
    """구현 감사 M1: 스키마 기본값은 ``stall_floor_s`` 5.0, ``stall_kappa`` 4.0이라 계획이 넘기지 않으면 C3(10.0, 2.0)이 아니라 기본값으로
    돈다. KF, KT, IK의 54개 후보와 IK-B(파생), P5 3개, H37의 정책 ``.opt``가 window 3, stall_floor_s 10.0, stall_kappa 2.0이다."""
    from sim2d_gen3.share import option_schema
    schema = option_schema("kang_fallback")
    assert schema["stall_floor_s"].default == 5.0 and schema["stall_kappa"].default == 4.0     # 기본값이 다르다는 전제
    seen = 0
    for m in ("KF", "KT", "IK"):
        for cand in plan["methods"][m]["candidates"]:
            policy, cond = _opt_of(t, plan, s4_prereg, m, cand["name"])
            assert {k: policy.opt[k] for k in C3} == C3, (cand["name"], {k: policy.opt[k] for k in C3})
            assert all(cond["share_options"][k] == v for k, v in C3.items())                   # 조건 사전(식별자의 입력)에도 있다
            seen += 1
    assert seen == 54
    for cand in plan["methods"]["P5"]["candidates"]:
        policy, _cond = _opt_of(t, plan, s4_prereg, "P5", cand["name"])
        assert {k: policy.opt[k] for k in C3} == C3 and policy.opt["mod_budget"] == "on"
    policy, _cond = _opt_of(t, plan, s4_prereg, "H37", "H37")
    assert {k: policy.opt[k] for k in C3} == C3
    # IK-B: 파생 옵션(IK 선택과 P5 선택)으로 만든다. 파생 옵션에 C3가 없어도 계획의 고정 옵션이 채운다
    ik = {"period_s": 5, "ik_bundle": 50}
    derived = t.ikb_options(ik, 1.05)
    assert all(derived[k] == v for k, v in C3.items()) and derived["ik_cap"] == "budget" and derived["budget_beta"] == 1.05
    policy, cond = _opt_of(t, plan, s4_prereg, "IKB", "IKB00", derived=derived)
    assert {k: policy.opt[k] for k in C3} == C3 and cond["share"] == "iknap_dist"
    bare = {k: v for k, v in derived.items() if k not in C3}
    policy, _cond = _opt_of(t, plan, s4_prereg, "IKB", "IKB00", derived=bare)
    assert {k: policy.opt[k] for k in C3} == C3
    # 고정 옵션이 파생 옵션을 이긴다
    policy, _cond = _opt_of(t, plan, s4_prereg, "IKB", "IKB00", derived=dict(derived, stall_floor_s=5.0))
    assert policy.opt["stall_floor_s"] == 10.0


def test_s5_check_plan_refuses_missing_c3_values_and_bad_dp_cap(t, plan):
    """``check_plan``가 C3 값이 빠진 계획을 따로 거부한다(생성기와 같은 방식으로 만든 계획이어도 값이 빠지면 안 된다). 용량 단위 상한은
    4096 또는 1024만 허용하고, 1024일 때 IK와 IK-B의 고정 옵션에 ``ik_dp_max_units``가 든다."""
    for m in ("KF", "KT", "IK", "IKB"):
        for key in C3:
            broken = json.loads(json.dumps(plan))
            broken["methods"][m]["fixed_options"].pop(key)
            with pytest.raises(t.PlanError, match=rf"{m}: fixed_options must carry the C3"):
                t.check_plan(broken)
        wrong = json.loads(json.dumps(plan))
        wrong["methods"][m]["fixed_options"]["stall_kappa"] = 4.0                                # 스키마 기본값
        with pytest.raises(t.PlanError, match="C3"):
            t.check_plan(wrong)
    no_top = json.loads(json.dumps(plan))
    no_top["c3_stall"] = {"window": 3, "stall_floor_s": 5.0, "stall_kappa": 4.0}
    with pytest.raises(t.PlanError, match="c3_stall"):
        t.check_plan(no_top)
    bad_cap = json.loads(json.dumps(plan))
    bad_cap["ik_dp_max_units"] = 2048
    with pytest.raises(t.PlanError, match="ik_dp_max_units"):
        t.check_plan(bad_cap)
    low = t.build_plan(ik_dp_max_units=1024)
    t.check_plan(low)
    assert low["methods"]["IK"]["fixed_options"]["ik_dp_max_units"] == 1024
    assert low["methods"]["IKB"]["fixed_options"]["ik_dp_max_units"] == 1024
    assert "ik_dp_max_units" not in low["methods"]["KF"]["fixed_options"]                         # KF, KT에는 없다
    assert "ik_dp_max_units" not in plan["methods"]["IK"]["fixed_options"]                        # 기본 4096이면 옵션을 넘기지 않는다
    inconsistent = json.loads(json.dumps(low))
    inconsistent["methods"]["IK"]["fixed_options"].pop("ik_dp_max_units")
    with pytest.raises(t.PlanError):
        t.check_plan(inconsistent)                                                               # 최상위 값과 고정 옵션이 어긋난다
    assert t.ikb_options({"period_s": 1, "ik_bundle": 25}, 1.0, 1024)["ik_dp_max_units"] == 1024


def test_s5_plan_sha256_matches_regenerated_plan(t):
    """계획 파일은 사양 JSON의 파일럿 (b) 결정으로 ``build_plan``이 만든 것과 줄바꿈 정규화 뒤 같고, 해시 상수와 맞는다
    (사전등록 v0.2.3 (6): 파일럿 (b)가 주기 대안을 고르면 계획과 ``PLAN_SHA256``을 다시 만든다)."""
    periods, dp = t.pilot_b_choice()
    assert (periods, dp) == ((5, 2), 4096)
    text = t.plan_text(t.build_plan(periods, dp))
    assert t.normalized_sha256(text.encode("utf-8")) == t.PLAN_SHA256
    assert t.normalized_sha256(t.PLAN_PATH.read_bytes()) == t.PLAN_SHA256
    assert t.normalized_sha256(t.plan_text(t.build_plan()).encode("utf-8")) != t.PLAN_SHA256   # 기본 격자 {5, 1}과는 다르다


def test_s5_pilot_b_choice_refuses_missing_or_unlisted_values(t, tmp_path):
    """``plan --write --from-pilot-b``가 읽는 파일럿 (b) 결정은 있어야 하고 허용 값이어야 한다(합성 사양 JSON)."""
    def prereg(eff):
        p = tmp_path / "prereg.json"
        b = {} if eff is None else {"effective": eff}
        p.write_text(json.dumps({"phase2_freeze": {"pilot_reports": {"b": b}}}), encoding="utf-8")
        return p
    assert t.pilot_b_choice(prereg({"ik_periods": [5, 1], "ik_dp_max_units": 1024})) == ((5, 1), 1024)
    for eff in (None, {"ik_periods": [5, 3], "ik_dp_max_units": 4096}, {"ik_periods": [5, 2], "ik_dp_max_units": 2048},
                {"ik_periods": [5, 2], "ik_dp_max_units": True}, {"ik_periods": [5, 2.0], "ik_dp_max_units": 4096}):
        with pytest.raises(t.PlanError):
            t.pilot_b_choice(prereg(eff))


def test_s5_plan_cli_write_follows_the_pilot_b_decision(t, tmp_path, capsys):
    """CLI(조정 감사 N6): ``--from-pilot-b``는 ``--write``와만 쓰고, 결정이 기본 격자와 다를 때 플래그 없는 ``--write``는 거부하며,
    ``--write --from-pilot-b``가 쓴 파일은 결정으로 만든 계획과 같다(임시 경로에만 쓴다)."""
    pre = tmp_path / "prereg.json"
    pre.write_text(json.dumps({"phase2_freeze": {"pilot_reports": {"b": {"effective": {"ik_periods": [5, 2], "ik_dp_max_units": 4096}}}}}),
                   encoding="utf-8")
    out = tmp_path / "plan.json"
    assert t.main(["plan", "--from-pilot-b", "--path", str(out), "--prereg", str(pre)]) == 2 and not out.exists()
    assert t.main(["plan", "--write", "--path", str(out), "--prereg", str(pre)]) == 1 and not out.exists()
    assert t.main(["plan", "--write", "--from-pilot-b", "--path", str(out), "--prereg", str(pre)]) == 0
    assert out.read_text(encoding="utf-8") == t.plan_text(t.build_plan((5, 2), 4096))
    assert t.normalized_sha256(out.read_bytes()) == t.PLAN_SHA256
    capsys.readouterr()


# ------------------------------------------------------------------------------------------------ m8: rows_sha256 필수
def _target_rows(n=12, base=300):
    rows = []
    for ci, cond in enumerate(("rate1e4", "sub_ghz_lowrate", "loss30")):
        for k in range(n):
            rows.append({"link_profile": cond, "d95": base + 11 * k + 3 * ci, "censored": False,
                         "gen2": {"checkpoints": {"30": {"carried": bool(k % 2)}}}})
    return rows


def test_s5_pilot_reports_refuse_without_rows_sha256(t):
    """구현 감사 m8: 파일럿 (c)와 (d)의 보고 함수는 원 행 파일의 SHA-256이 없으면 보고를 만들지 않고, 모양이 틀려도 거부한다."""
    rows = _target_rows()
    good = hashlib.sha256(b"raw rows").hexdigest()
    rep_c = t.cur_pilot_report(rows, raw_sha256=good)
    assert rep_c["rows_sha256"] == good
    for bad in (None, "", "ab" * 31, "AB" * 32, "zz" * 32, 123):
        with pytest.raises(t.PilotReportError, match="rows_sha256"):
            t.cur_pilot_report(rows, raw_sha256=bad)
        with pytest.raises(t.PilotReportError, match="rows_sha256"):
            t.f1_cur_pilot_report(rows, {"rate1e4": 30, "sub_ghz_lowrate": 30, "loss30": 30}, raw_sha256=bad)
    with pytest.raises(t.PilotReportError):
        t.cur_pilot_report(rows)                                                                  # 인자를 아예 주지 않아도 거부
    with pytest.raises(t.PilotReportError):
        t.f1_cur_pilot_report(rows, {"rate1e4": 30, "sub_ghz_lowrate": 30, "loss30": 30})
    assert issubclass(t.PilotReportError, ValueError)
    rep_d = t.f1_cur_pilot_report(rows, t.s_f_table(rep_c), raw_sha256=good)
    assert rep_d["rows_sha256"] == good and rep_d["s_f_by_condition"] == t.s_f_table(rep_c)
    assert set(rep_d["conditions"]) == set(t.TARGET_CONDITIONS)
    # (c) 보고의 s_f를 조건별 표로 푼다: single은 세 조건이 같은 값, per_condition은 표
    assert len(set(t.s_f_table(rep_c).values())) == 1 and rep_c["rule"] == "single"
    per = t.cur_pilot_report(rows[:12] + rows[12:24] + [dict(r, d95=r["d95"] // 10) for r in rows[24:]], raw_sha256=good)
    assert per["rule"] == "per_condition" and t.s_f_table(per) == per["s_f_per_condition"]
    with pytest.raises(t.PilotReportError):
        t.s_f_table({"rule": None})
