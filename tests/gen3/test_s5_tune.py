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
    assert plan["methods"]["KT"]["fixed_options"] == {"retry_s": 20}
    ik = [(c["options"]["c"], c["options"]["period_s"], c["options"]["ik_bundle"]) for c in plan["methods"]["IK"]["candidates"]]
    assert ik == list(itertools.product((0.5, 0.25, 1.0), (5, 1), (50, 25, 100)))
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
    t.r_entry_table([rec])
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
    assert t.f1_cur_pilot_report([{"link_profile": "loss30", "censored": True, "gen2": {"checkpoints": {"30": {"carried": True}}}},
                                  {"link_profile": "loss30", "censored": False, "gen2": {"checkpoints": {"30": {"carried": False}}}}],
                                 {"rate1e4": 20, "sub_ghz_lowrate": 20, "loss30": 20})["conditions"]["loss30"] == {
        "episodes": 2, "censored": 1, "carried_true": 1}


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
    assert single["rule"] == "single" and single["s_f"] == round(0.25 * 87.0) == 22 and single["s_f_per_condition"] is None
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
    assert per["s_f_per_condition"] == {"rate1e4": round(0.25 * 87.0), "sub_ghz_lowrate": round(0.25 * 87.0),
                                        "loss30": round(0.25 * 30.0)} == {"rate1e4": 22, "sub_ghz_lowrate": 22, "loss30": 8}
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
    # 반올림이 정확히 .5이면 파이썬 round(짝수 쪽)를 쓰고 tie 표지를 남긴다
    tie = t.s_f_rule({c: [62] * 12 for c in t.TARGET_CONDITIONS})
    assert tie["s_f"] == 16 and tie["tie"] is True and t.s_f_rule({c: [64] * 12 for c in t.TARGET_CONDITIONS})["tie"] is False
    with pytest.raises(ValueError, match="target conditions"):
        t.s_f_rule({"rate1e4": base})
