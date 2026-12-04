"""[Gen.3.7] S3 판정·조정·동결 도구(명세 `docs/research/proposal/20261202_s3_hybrid_spec.md` 13절 27~38번).

* ``scripts/gen3/analysis/g3_decide.py``: G3 판정(사전등록 7절, 10절). 통계 부품은 ``g2_decide``를 그대로 쓴다.
* ``scripts/gen3/benchmark_s3_tune.py``: 조정 선택식(5.5절)과 두 식별 경로(5.6절).
* ``scripts/gen3/benchmark_s3_queue.py``: 2단계 동결과 계획·실행 거부(10절).

합성 표와 합성 행 외에, 실제 하네스가 만든 결과 행(``fixtures/s3_real_rows.jsonl``: train_v2 지도 1장, 시드 0, rate1e4의
현행 CUR, E2E 첫 후보, 하이브리드 기본 옵션과 H00 후보)으로 식별·값 경로를 고정한다(합성 행만으로는 실제 행의 결함을
못 잡는다는 2단계 감사의 교훈).
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).resolve().parent / "fixtures" / "s3_real_rows.jsonl"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _load("t_s3_tune", "scripts/gen3/benchmark_s3_tune.py")
Q = _load("t_s3_queue", "scripts/gen3/benchmark_s3_queue.py")
G3 = _load("t_g3_decide", "scripts/gen3/analysis/g3_decide.py")
G2 = _load("t_g2_decide", "scripts/gen3/analysis/g2_decide.py")
PRE = T.load_prereg()
CONDS = list(PRE["evaluation"]["conditions"])
SEEDS = list(PRE["evaluation"]["seeds"])
MAPS = sorted((m, Q.map_family(m)) for m in PRE["evaluation"]["maps"]["ids"])
POL = G3.POLICIES
SRC = "a" * 64
HARNESS = "h" * 64


def _d95_default(a, c, p, mi, s):
    if a == "H":
        return 100 + mi % 7
    if a == "HB":
        return 120 + mi % 5
    return 140 + (mi * 3) % 11 + s


def _table(d95=_d95_default, cens=None, bapp=None, arms=G3.P1_ARMS):
    rows = []
    for a in arms:
        for c in CONDS:
            for p in POL:
                for mi, (m, f) in enumerate(MAPS):
                    for s in SEEDS:
                        ce = bool(cens(a, c, p, mi, s)) if cens else False
                        b = int(bapp(a, c, p, mi, s)) if bapp else 1000
                        rows.append({"arm": a, "cond": c, "policy": p, "map_id": m, "family": f, "seed": s,
                                     "d95": 1200 if ce else int(d95(a, c, p, mi, s)), "censored": ce, "k25": 0.5,
                                     "bapp": b, "bapp25": b // 2, "batt": 2.0 * b})
    return rows


# ------------------------------------------------------------------------------------------------ 27, 29~32 통계
def test_g3_full_matrix_pass():
    res = G3.decide_table(_table(), MAPS, PRE)
    assert res["state"] == "PASS" and res["codes"] == [] and res["first_line"] == "G3: PASS ()"
    cells = res["cells"]
    assert len(cells["superiority"]) == 12 and len(cells["no_harm"]) == 126 and len(cells["censoring"]) == 84
    assert len(cells["comparator_censoring"]) == 42 and len(cells["bytes"]) == 7
    c = cells["superiority"]["rate1e4|E2E"]
    assert c["p_sup"] == 1 / 10001 and c["ci"][1] < 1.0 and c["label"] == "5% 이상 빠름"
    assert set(c["per_policy"]) == {"R1", "R1+AB"} and c["excl_censored"]["maps"] == 30
    nh = cells["no_harm"]["wifi5_office|RS|pooled"]
    assert nh["pass"] and nh["p_ni"] == 1 / 10001 and nh["p_worse"] == 1.0 and nh["point"] < 1.0
    assert nh["label"] == "5% 이상 빠름" and nh["censor_dependent"] is False and nh["remark"] is None
    assert c["censor_dependent"] is False
    assert cells["bytes"]["loss30"]["bapp"]["point"] == 1.0 and cells["ablation"]["rate1e4"]["label"] == "A helps"
    assert res["b"] == 10000 and res["statement_scope"] == "개발 세트(val_v2) 비교"


def test_g3_censor_dependent_remark():
    """사전등록 7.7절(감사 A-I3 MINOR-2): 검열 지도를 뺀 비의 6단계 표시가 주 분석과 다르면 "검열 의존"을 붙인다."""
    res = G3.decide_table(_table(cens=lambda a, c, p, mi, s: a == "H" and c == "wifi24_office" and mi < 6),
                          MAPS, PRE, b=300)
    cell = res["cells"]["no_harm"]["wifi24_office|CUR|pooled"]
    assert cell["excl_censored"]["maps"] == 24 and cell["label"] == "느림"
    assert cell["excl_censored"]["label"] == "5% 이상 빠름" and cell["censor_dependent"] is True
    assert cell["remark"] == "검열 의존"
    sup = res["cells"]["superiority"]["rate1e4|CUR"]
    assert sup["censor_dependent"] is False and sup["remark"] is None
    many = G3.decide_table(_table(cens=lambda a, c, p, mi, s: a == "H" and c == "wifi24_office" and mi < 7),
                           MAPS, PRE, b=300)
    gone = many["cells"]["no_harm"]["wifi24_office|CUR|pooled"]
    assert gone["excl_censored"] == "계산 불가(남은 지도 부족)" and gone["censor_dependent"] is None


def test_g3_noninferiority_three_conditions():
    assert G3.no_harm_cell(0.025, 0.5, 0.99)                 # p_ni = 0.025 경계: 통과
    assert not G3.no_harm_cell(0.0251, 0.5, 0.99)
    assert not G3.no_harm_cell(0.001, 0.025, 0.99)           # p_worse = 0.025 경계: 실패
    assert G3.no_harm_cell(0.001, 0.0251, 0.99)
    assert not G3.no_harm_cell(0.001, 0.5, 1.0001)           # 점추정 1.0001: 실패
    assert G3.no_harm_cell(0.001, 0.5, 1.0)
    # 표 경로: rate1e5에서 H가 모든 상대보다 1.0001배(지도 30장 합의 비)면 FAIL-NEG만
    def d95(a, c, p, mi, s):
        if c == "rate1e5" and a != "HB":
            return 1000 + (1 if (a == "H" and mi < 3) else 0)
        return _d95_default(a, c, p, mi, s)
    res = G3.decide_table(_table(d95), MAPS, PRE, b=500)
    assert res["codes"] == ["FAIL-NEG"]
    assert abs(res["cells"]["no_harm"]["rate1e5|RP|pooled"]["point"] - 1.0001) < 1e-12


def test_g3_superiority_rule():
    b = 10000

    def draws(k):                                            # #{R* >= 1.00} = k
        return np.array([1.0] * k + [0.9] * (b - k))
    ok, p = G3.superiority_cell(draws(249), {"R1": 0.95, "R1+AB": 0.97})
    assert ok and p == 250 / 10001 and round(p, 5) == 0.025
    ok, p = G3.superiority_cell(draws(250), {"R1": 0.95, "R1+AB": 0.97})
    assert not ok and p == 251 / 10001 and round(p, 5) == 0.0251
    ok, _p = G3.superiority_cell(draws(0), {"R1": 0.9, "R1+AB": 1.0001})   # 풀링 통과여도 한 정책 1.0001이면 실패
    assert not ok
    # 표 경로: R1+AB에서만 H가 E2E보다 느리면(풀링은 빠름) FAIL-SUP
    def d95(a, c, p, mi, s):
        if c == "loss30" and a == "E2E":
            return 99 if p == "R1+AB" else 400
        return _d95_default(a, c, p, mi, s)
    res = G3.decide_table(_table(d95), MAPS, PRE, b=500)
    cell = res["cells"]["superiority"]["loss30|E2E"] if res["cells"] else None
    assert "FAIL-SUP" in res["codes"] and (cell is None or cell["per_policy"]["R1+AB"]["point"] > 1.0)


def test_g3_shares_g2_resampling():
    res = G3.decide_table(_table(), MAPS, PRE, b=300)
    fams = [f for _m, f in MAPS]
    idx = G2.bootstrap_indices(fams, b=300, seed=20261201)
    assert res["resample_sha256"] == hashlib.sha256(idx.tobytes()).hexdigest()
    full = G3.decide_table(_table(), MAPS, PRE)
    assert full["resample_sha256"] == hashlib.sha256(G2.bootstrap_indices(fams).tobytes()).hexdigest()
    assert G3.g2().p_at_least is not None and G3.SEED == G2.SEED and G3.B_DEFAULT == G2.B_DEFAULT


def test_g3_bytes_rule():
    res = G3.decide_table(_table(bapp=lambda a, c, p, mi, s: 1201 if (a == "H" and c == "wifi24_office") else 1000),
                          MAPS, PRE, b=300)
    assert res["codes"] == ["FAIL-BYTES"] and abs(res["cells"]["bytes"]["wifi24_office"]["bapp"]["point"] - 1.201) < 1e-12
    rows = _table()
    for r in rows:                                           # 25결정 바이트만 1.201배
        if r["arm"] == "H" and r["cond"] == "rate1e5":
            r["bapp25"] = 601
            r["bapp"] = 1000
        elif r["arm"] == "CUR" and r["cond"] == "rate1e5":
            r["bapp25"] = 500
    res = G3.decide_table(rows, MAPS, PRE, b=300)
    assert res["codes"] == ["FAIL-BYTES"] and abs(res["cells"]["bytes"]["rate1e5"]["bapp25"]["point"] - 1.202) < 1e-9
    rows = _table(bapp=lambda a, c, p, mi, s: 1200 if a == "H" else 1000)
    assert G3.decide_table(rows, MAPS, PRE, b=300)["state"] == "PASS"   # 정확히 1.20은 통과


# ------------------------------------------------------------------------------------------------ 합성 2단계 사양과 원 행
def _phase2(tcp="TCP03", dds="DDS00"):
    from sim2d_gen3.share_baselines.arm import protocol_for
    from sim2d_gen3.transport import protocol_asdict
    pre = copy.deepcopy(PRE)
    cands = {m: dict(T.candidates(pre, m)) for m in T.METHODS}
    pre["phase2_freeze"]["selected"] = {
        "status": "SELECTED", "arm_source_sha256": SRC, "report_sha256": "r" * 64,
        "H": {"candidate": "H00", "share_options": cands["H"]["H00"]},
        "TCP": {"candidate": tcp, "protocol_params": cands["TCP"][tcp]},
        "DDS": {"candidate": dds, "protocol_params": cands["DDS"][dds]},
        "E2E": {"candidate": "E2E04", "protocol_params": cands["E2E"]["E2E04"]}}
    lay = Q.stage_layout(pre, "eval")
    shards = []
    for sh in lay["shards"]:
        rec = {k: v for k, v in sh.items()}
        rec.update(plan_id="p_" + sh["shard"], plan_sha256="0" * 64,
                   units={f"{m}__{c}__s{s}": {"condition": c, "model": m, "seed": int(s)}
                          for c in sh["conditions"] for m in sh["baselines"] for s in sh["seeds"]})
        shards.append(rec)
    by_condition = {}
    for cname, cd in lay["custom"].items():
        pc = json.loads(json.dumps(protocol_asdict(protocol_for(cd["protocol"], cd["profile"], "compact", "etx",
                                                                cd.get("protocol_params")))))
        by_condition[cname] = {"profile": cd["profile"], "protocol": cd["protocol"], "share": cd.get("share", "all_pairs"),
                               "share_options": cd.get("share_options"), "protocol_params": cd.get("protocol_params"),
                               "protocol_config": pc, "arm_id": T.expected_arm_id(cd, SRC),
                               "conditions": {"protocol_config_sha256": "pc_" + cname}}
    expect = {"harness_sha256": HARNESS, "env": {"lidar_radius": 15, "spawn_mode": "random"},
              "conditions_common": {"schema": "gen2_conditions_v1", "horizon": 1200},
              "by_condition": by_condition,
              "by_model": {"R1": {"policy": "r1_local_window", "rules": "off", "conditions": {"rules_config": {"goal_yield": False}}},
                           "R1+AB": {"policy": "r1_local_window", "rules": "ab", "conditions": {"rules_config": {"goal_yield": True}}}}}
    pre["phase2_freeze"].update(
        plans={"tune": {"shards": []}, "eval": {"split": "val_v2", "maps": [m for m, _ in MAPS],
                                                 "map_families": dict(MAPS), "custom_conditions": lay["custom"],
                                                 "condition_arm": lay["condition_arm"], "shards": shards}},
        s3_expect={"tune": {}, "eval": expect}, harness_sha256=HARNESS, source_sha256="s" * 64, arm_source_sha256=SRC)
    pre["phase"] = 2
    return pre


def _row(pre, cname, model, map_id, seed, d95=150, censored=False, bapp=1000):
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity, protocol_record_of_config
    ex = pre["phase2_freeze"]["s3_expect"]["eval"]
    bc = ex["by_condition"][cname]
    want = G3.expected_unit(ex, cname, model)
    trace = [0.5] * 1200 if censored else [0.5] * (d95 - 1) + [0.96]
    ph = profile_hash(get_profile(bc["profile"]))
    row = {"split": "val_v2", "role": {"split": "val_v2"}, "map_id": map_id,
           "map_sha256": pre["evaluation"]["maps"]["sha256"][map_id], "seed": seed, "policy": want["policy"],
           "rules": want["rules"], "link_profile": bc["profile"], "protocol": bc["protocol"],
           "information_structure": "I0", "horizon": 1200, "num_agents": 16, "d95": 1200 if censored else d95,
           "censored": censored, "coverage_trace": trace, "conditions": dict(want["conditions"], map_sha256="m"),
           "env": dict(want["env"]), "link_record": {"profile_hash": ph},
           "gen2": {"protocol_config": copy.deepcopy(bc["protocol_config"]), "encoding": "compact",
                    "transport": {"app_bytes_generated": bapp, "bytes_attempted": 2 * bapp},
                    "checkpoints": {"25": {"decision": 25, "carried": False, "min_robot_knowledge": 0.5,
                                           "app_bytes_generated": bapp // 2, "control_app_bytes": 0}}}}
    if bc["share"] == "all_pairs":
        row["gen2"]["share"] = {"policy": "all_pairs", "min_robot_knowledge": 0.6}
    else:
        opts = dict(bc["share_options"] or {})
        ident = arm_identity(share=bc["share"], share_options=opts,
                             protocol_record=protocol_record_of_config(bc["protocol_config"]), profile=bc["profile"],
                             profile_hash=ph, info="I0", source=SRC)
        row.update(arm_id=ident["arm_id"], arm_identity=ident["identity"], share_policy=bc["share"], share_options=opts)
        rec = T.recorded_options(bc["share"], opts)
        row["gen2"]["share"] = dict({"policy": bc["share"], "min_robot_knowledge": 0.6}, **({"options": rec} if rec else {}))
    if bc["protocol_params"]:
        row["protocol_params"] = dict(bc["protocol_params"])
    return row


@pytest.fixture(scope="module")
def synth():
    pre = _phase2()
    arm_of = pre["phase2_freeze"]["plans"]["eval"]["condition_arm"]
    records = []
    for sh in pre["phase2_freeze"]["plans"]["eval"]["shards"]:
        for uid, u in sh["units"].items():
            arm, cond = arm_of[u["condition"]]
            rows = [_row(pre, u["condition"], u["model"], m, u["seed"],
                         d95=_d95_default(arm, cond, u["model"], mi, u["seed"]))
                    for mi, (m, _f) in enumerate(MAPS)]
            records.append({"shard": sh["shard"], "unit_id": uid, "unit": dict(u, unit_id=uid), "rows": rows,
                            "plan_id": sh["plan_id"], "plan_ok": True,
                            "meta": {"plan_id": sh["plan_id"], "harness_sha256": HARNESS, "maps": [m for m, _ in MAPS]}})
    return pre, records


def _judge(pre, records, **kw):
    return G3.judge_records(records, pre, b=kw.pop("b", 200), **kw)


def _p1(records, arm, cond=None):
    pre_arm = {"H", "HB", "CUR", "TCP", "DDS", "E2E", "RP", "RS"}
    return [r for r in records if r["shard"].startswith(f"s3e_{arm}_") and arm in pre_arm
            and (cond is None or r["unit"]["condition"].endswith("_" + cond))]


# ------------------------------------------------------------------------------------------------ 28 FAIL 코드 주입
def test_g3_fail_injection(synth):
    pre, records = synth
    base = _judge(pre, records)
    assert base["state"] == "PASS", base["errors"][:5]
    assert base["notes"] == ["TCP TCP03: 규격 권고 밖 조정(RFC 6298 2.5: 최대 RTO를 둔다면 60초 이상)"]   # MINOR-3

    def only(code, pre_=pre, recs=records, **kw):
        res = _judge(pre_, recs, **kw)
        assert res["codes"] == [code], (code, res["codes"], res["errors"][:3])

    # FAIL-FREEZE (1) 단계와 null, (2) 봉인 분할, (3) 계획 ID·하네스, (4) 팔 식별, (5) 사전 지정 ρ
    p = copy.deepcopy(pre)
    p["phase"] = 1
    only("FAIL-FREEZE", pre_=p)
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["source_sha256"] = None
    only("FAIL-FREEZE", pre_=p)
    p = copy.deepcopy(pre)                                                   # MINOR-4: 필수 필드 누락
    del p["phase2_freeze"]["harness_sha256"]
    only("FAIL-FREEZE", pre_=p)
    p = copy.deepcopy(pre)                                                   # MINOR-4: 중첩 null
    p["phase2_freeze"]["selected"]["E2E"]["candidate"] = None
    only("FAIL-FREEZE", pre_=p)
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["plans"]["eval"]["shards"][0]["plan_id"] = None
    assert "FAIL-FREEZE" in _judge(p, records)["codes"]
    assert G3.phase2_problems(pre) == [] and "phase2_freeze.plans.eval.shards[0].plan_id is null" in \
        G3.phase2_problems(p)
    recs = copy.deepcopy(records)
    recs[0]["rows"][0]["split"] = "test_id"
    only("FAIL-FREEZE", recs=recs)
    only("FAIL-FREEZE", out_root="/data/s3_eval_test_family")
    recs = copy.deepcopy(records)
    recs[1]["meta"]["plan_id"] = "other"
    only("FAIL-FREEZE", recs=recs)
    recs = copy.deepcopy(records)
    recs[2]["meta"]["harness_sha256"] = "x" * 64
    only("FAIL-FREEZE", recs=recs)
    recs = copy.deepcopy(records)
    h = _p1(recs, "H")[0]["rows"][0]
    from sim2d_gen3.share_baselines.arm import arm_id_of_identity
    h["arm_identity"]["share_options"] = {"window": 1}
    h["share_options"] = {"window": 1}
    h["arm_id"] = arm_id_of_identity(h["arm_identity"])
    only("FAIL-FREEZE", recs=recs)
    recs = copy.deepcopy(records)
    _p1(recs, "CUR")[0]["rows"][0]["gen2"]["protocol_config"]["ack_timeout_s"] = 11.0
    only("FAIL-FREEZE", recs=recs)
    only("FAIL-FREEZE", source_problems=["source_sha256 now 0 differs"])
    p = copy.deepcopy(pre)
    p["designation"]["rate1e4"]["rho_lo"] = 2.0
    only("FAIL-FREEZE", pre_=p)
    # FAIL-INFEAS
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["selected"]["status"] = "FAIL-INFEAS"
    only("FAIL-INFEAS", pre_=p)
    # FAIL-KEYS(중복, 계획 밖 조건), FAIL-DATA(빠진 단위)
    recs = copy.deepcopy(records)
    recs[3]["rows"].append(copy.deepcopy(recs[3]["rows"][0]))
    only("FAIL-KEYS", recs=recs)
    recs = copy.deepcopy(records) + [dict(copy.deepcopy(records[0]), unit=dict(records[0]["unit"], condition="s3e_X_r4"))]
    only("FAIL-KEYS", recs=recs)
    recs = [r for k, r in enumerate(records) if k != 5]
    only("FAIL-DATA", recs=recs)
    # FAIL-VALUE의 하위 경우(값 규칙은 34번에서 하나씩)
    # MINOR-4: 객체가 아닌 행이 섞여도 나머지 행의 키가 어긋나지 않는다(빠진 키 1개와 값 오류만)
    recs = copy.deepcopy(records)
    rows = recs[7]["rows"]
    rows[0] = [1, 2]
    rows[3]["gen2"]["checkpoints"]["25"]["decision"] = 24
    res = _judge(pre, recs)
    assert res["codes"] == ["FAIL-DATA", "FAIL-VALUE"] and any("missing 1 priority-1 keys" in e for e in res["errors"])
    for mutate in (lambda r: r.__setitem__("censored", "no"),
                   lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("decision", 24),
                   lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("control_app_bytes", 10**9),
                   lambda r: r["gen2"]["share"].__setitem__("min_robot_knowledge", 1.5)):
        recs = copy.deepcopy(records)
        mutate(recs[7]["rows"][3])
        only("FAIL-VALUE", recs=recs)


def test_g3_fail_injection_statistics():
    """통계 사유는 표 경로에서 하나씩(FAIL-BCENS, FAIL-SUP, FAIL-NEG, FAIL-CENS, FAIL-BYTES)."""
    cases = {
        "FAIL-BCENS": dict(cens=lambda a, c, p, mi, s: a == "TCP" and c == "cluttered_degraded" and mi < 9),
        "FAIL-SUP": dict(d95=lambda a, c, p, mi, s: 140 + (mi * 3) % 11 + s if (c == "rate1e4" and a == "H")
                         else _d95_default(a, c, p, mi, s)),
        "FAIL-NEG": dict(d95=lambda a, c, p, mi, s: 400 if (a == "H" and c == "wifi5_office") else _d95_default(a, c, p, mi, s)),
        "FAIL-CENS": dict(cens=lambda a, c, p, mi, s: a == "H" and c == "cluttered_degraded" and p == "R1" and s == 0 and mi < 8,
                          d95=lambda a, c, p, mi, s: 400 if (c == "cluttered_degraded" and a not in ("H", "HB")) else _d95_default(a, c, p, mi, s)),
        "FAIL-BYTES": dict(bapp=lambda a, c, p, mi, s: 1300 if (a == "H" and c == "loss30") else 1000),
    }
    for code, kw in cases.items():
        res = G3.decide_table(_table(**kw), MAPS, PRE, b=500)
        assert res["codes"] == [code], (code, res["codes"])


# ------------------------------------------------------------------------------------------------ 33, 34 식별과 값
def _real_rows():
    return [json.loads(x) for x in FIX.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_g3_all_pairs_identity_recompute(synth):
    pre, records = synth
    ex = pre["phase2_freeze"]["s3_expect"]["eval"]
    row = copy.deepcopy(_p1(records, "CUR", "r4")[0]["rows"][0])
    cname = _p1(records, "CUR", "r4")[0]["unit"]["condition"]
    assert "arm_id" not in row and G3.identity_problem(row, ex["by_condition"][cname], SRC) is None
    bad = copy.deepcopy(row)
    bad["gen2"]["protocol_config"]["max_retries"] = 4                    # 규약 설정 한 필드
    assert G3.identity_problem(bad, ex["by_condition"][cname], SRC)
    bad = copy.deepcopy(row)
    bad["arm_id"] = ex["by_condition"][cname]["arm_id"]                  # all_pairs 행에 팔 키: C9 위반
    assert "contract C9" in G3.identity_problem(bad, ex["by_condition"][cname], SRC)
    assert G3.identity_problem(row, ex["by_condition"][cname], "b" * 64)          # 다른 동결 소스 해시
    # 실제 하네스 행: 재계산 경로가 설정에서 구한 값과 같다
    real = {r["protocol_params"]["max_retries"] if r.get("protocol_params") else "cur": r
            for r in _real_rows() if r["gen2"]["share"]["policy"] == "all_pairs"}
    src = next(r["arm_identity"]["source"] for r in _real_rows() if "arm_identity" in r)
    cur = T.arm_condition(PRE, "CUR", "rate1e4")
    aid, why = T.row_arm_id(real["cur"], src)
    assert why is None and aid == T.expected_arm_id(cur, src)
    e2e = T.arm_condition(PRE, "E2E", "rate1e4", {"ack_timeout_s": 10.0, "max_retries": 3})
    assert T.row_arm_id(real[3], src)[0] == T.expected_arm_id(e2e, src) == aid          # 실효 설정이 같아 arm_id가 같다


def test_g3_value_checks(synth):
    _pre, records = synth
    good = records[0]["rows"][0]
    assert G3.flatten_row(good, "H", "rate1e4", "R1", "factory")[1] is None
    cases = {
        "censored": lambda r: r.__setitem__("censored", 0),
        "trace": lambda r: r.__setitem__("d95", r["d95"] - 1),
        "missing cp": lambda r: r["gen2"]["checkpoints"].pop("25"),
        "decision": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("decision", 26),
        "carried": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("carried", "no"),
        "ctrl>app25": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("control_app_bytes", 600),
        "app25>app": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("app_bytes_generated", 2000),
        "negative": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("control_app_bytes", -1),
        "float bytes": lambda r: r["gen2"]["transport"].__setitem__("app_bytes_generated", 1000.0),
        "k25": lambda r: r["gen2"]["checkpoints"]["25"].__setitem__("min_robot_knowledge", -0.1),
        "kend": lambda r: r["gen2"]["share"].__setitem__("min_robot_knowledge", float("nan")),
        "attempted": lambda r: r["gen2"]["transport"].__setitem__("bytes_attempted", float("inf")),
        "short censored": lambda r: (r.__setitem__("censored", True), r.__setitem__("d95", 1200),
                                     r.__setitem__("coverage_trace", [0.5] * 300)),
    }
    for name, mutate in cases.items():
        r = copy.deepcopy(good)
        mutate(r)
        flat, why = G3.flatten_row(r, "H", "rate1e4", "R1", "factory")
        assert flat is None and why, name
    for r in _real_rows():                                                   # 실제 하네스 행은 값 규칙을 지킨다
        flat, why = G3.flatten_row(r, "CUR", "rate1e4", "R1", "factory")
        assert why is None and flat["d95"] == r["d95"] and flat["bapp25"] == r["gen2"]["checkpoints"]["25"]["app_bytes_generated"]


def _write_unit(out, rec, text=None, unit_id=None):
    uid = unit_id or rec["unit_id"]
    units = out / rec["shard"] / "results" / "units"
    units.mkdir(parents=True, exist_ok=True)
    body = text if text is not None else "\n".join(json.dumps(r) for r in rec["rows"]) + "\n"
    (units / f"{uid}.jsonl").write_text(body, encoding="utf-8")
    (units / f"{uid}.meta.json").write_text(json.dumps(rec["meta"]), encoding="utf-8")
    return units / f"{uid}.jsonl"


def test_g3_priority_split(synth, tmp_path, monkeypatch):
    pre, records = synth
    p1 = [r for r in records if not any(r["shard"].startswith(f"s3e_{a}_") for a in ("TCP_P1", "DDS_P1", "HR", "HD"))]
    res = _judge(pre, p1)
    assert res["state"] == "PASS" and not res["cells"]["auxiliary"] and not res["cells"]["mode_lock"]
    recs = copy.deepcopy(records)
    aux = next(r for r in recs if r["shard"].startswith("s3e_TCP_P1_"))
    aux["rows"][0]["gen2"]["checkpoints"]["25"]["decision"] = 3
    res = _judge(pre, recs)
    assert res["state"] == "PASS" and res["codes"] == []
    assert any("auxiliary arm TCP_P1 omitted" in e for e in res["errors"]) and not any(
        k.endswith("|TCP_P1") for k in res["cells"]["auxiliary"])
    assert res["cells"]["mode_lock"] and len(res["cells"]["mode_lock"]) == 14     # HR, HD는 그대로 보고
    # 보조 팔의 중복 키는 덮어쓰지 않고 그 보조 표만 생략한다(감사 A-I3 MINOR-4)
    recs = copy.deepcopy(records)
    hd = next(r for r in recs if r["shard"].startswith("s3e_HD_"))
    hd["rows"].append(copy.deepcopy(hd["rows"][0]))
    res = _judge(pre, recs)
    assert res["state"] == "PASS" and any("auxiliary arm HD omitted: duplicate key" in e for e in res["errors"])
    assert not any(k.startswith("HD|") for k in res["cells"]["mode_lock"]) and len(res["cells"]["mode_lock"]) == 7
    # 디스크 로더 경로(감사 A-I3 MAJOR 1): 우선순위 2·3 조각의 읽기 오류와 계획 밖 단위는 그 보조 표만 생략한다
    out = tmp_path / "s3_eval_x"
    monkeypatch.setattr(G3.s3queue(), "plan_file_problems", lambda s, path: [])
    p1rec = next(r for r in records if r["shard"].startswith("s3e_H_"))
    hr = next(r for r in records if r["shard"].startswith("s3e_HR_"))
    p2rec = next(r for r in records if r["shard"].startswith("s3e_TCP_P1_"))
    _write_unit(out, p1rec)
    _write_unit(out, hr, text="{not json\n")                                 # 우선순위 3: 읽기 오류
    _write_unit(out, p2rec, unit_id="R1__unplanned__s0")                      # 우선순위 2: 계획 밖 단위
    disk, problems = G3.read_records(out, pre)
    assert [r["unit_id"] for r in disk] == [p1rec["unit_id"]]
    assert sorted((p["arm"], p["priority"], p["code"]) for p in problems) == [("HR", 3, None), ("TCP_P1", 2, None)]
    rest = [r for r in records if not (r["shard"] == p1rec["shard"] and r["unit_id"] == p1rec["unit_id"])]
    res = _judge(pre, rest + disk, load_problems=problems)
    assert res["state"] == "PASS" and res["codes"] == []
    assert {e.split(":")[0] for e in res["errors"] if e.startswith("auxiliary arm")} == {
        "auxiliary arm HR omitted", "auxiliary arm TCP_P1 omitted"}
    assert len(res["cells"]["mode_lock"]) == 7 and not any(k.endswith("|TCP_P1") for k in res["cells"]["auxiliary"])
    # judge(): 대기열 종료 기록, 디스크 로더, 판정의 연결(이전 결함: 보조 팔 읽기 오류를 FAIL-KEYS로 올림)
    (out / "queue_state.json").write_text(json.dumps({"ended": True, "required_complete": True}), encoding="utf-8")
    path = tmp_path / "prereg_phase2.json"
    path.write_text(json.dumps(pre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    real_read = G3.read_records
    monkeypatch.setattr(G3, "read_records", lambda o, p: (lambda d, pr: (rest + d, pr))(*real_read(o, p)))
    monkeypatch.setattr(G3.s3queue(), "source_problems", lambda prereg: [])
    res = G3.judge(out, path, b=200)
    assert res["state"] == "PASS" and res["first_line"] == "G3: PASS ()"
    # 우선순위 1 조각의 계획 밖 단위는 FAIL-KEYS, 우선순위 1 단위의 읽기 오류는 그 키가 결측(FAIL-DATA)
    extra = _write_unit(out, p1rec, unit_id="R1__unplanned_p1__s0")
    assert G3.judge(out, path, b=200)["codes"] == ["FAIL-KEYS"]
    extra.unlink()
    _write_unit(out, p1rec, text="[1, 2\n")
    res = G3.judge(out, path, b=200)
    assert res["codes"] == ["FAIL-DATA"] and any("unreadable" in e for e in res["errors"])


# ------------------------------------------------------------------------------------------------ 36, 37 조정 선택
def _eps(fn, maps, conds=None, seeds=(0, 1)):
    conds = conds or list(PRE["tuning"]["conditions"])
    return {(c, m, s): fn(c, mi, s) for c in conds for mi, m in enumerate(maps) for s in seeds}


def _ep(d95, bapp25=100, bctrl25=0, censored=False):
    return {"d95": d95, "censored": censored, "bapp25": bapp25, "bctrl25": bctrl25}


def test_s3_tuning_selection_rule():
    maps = list(PRE["tuning"]["maps"]["ids"])
    ref = _eps(lambda c, mi, s: _ep(100 if c != "loss30" else 200, bapp25=1000 if c != "loss30" else 0), maps)
    recs = {
        "X00": {"state": "feasible", "episodes": _eps(lambda c, mi, s: _ep(100 + mi, bapp25=900, bctrl25=50), maps)},
        "X01": {"state": "feasible", "episodes": _eps(lambda c, mi, s: _ep(99 + (mi % 2), bapp25=800, bctrl25=10), maps)},
        "X02": {"state": "censored", "episodes": _eps(lambda c, mi, s: _ep(50), maps)},
        "X03": {"state": "feasible", "episodes": _eps(lambda c, mi, s: _ep(99 + (mi % 2), bapp25=800, bctrl25=5), maps)},
    }
    res = T.selection_rule(recs, ["X00", "X01", "X02", "X03"], ref)
    tab = res["table"]
    # 정규화 점수: 조건별 CUR 평균으로 나눈 z의 84개 평균(loss30은 CUR 200)
    z = [((100 + mi) / (200 if c == "loss30" else 100)) for c in PRE["tuning"]["conditions"] for mi in range(6) for _s in (0, 1)]
    assert abs(tab["X00"]["score"] - sum(z) / len(z)) < 1e-12 and len(z) == 84
    assert res["c_star"] == "X01" and tab["X01"]["se"] == 0.0 and tab["X02"]["state"] == "censored"
    # 지도 군집 SE: 지도 6장의 차 평균의 표준편차 / sqrt(6)
    import statistics
    d = [statistics.fmean(((100 + mi) - (99 + mi % 2)) / (200 if c == "loss30" else 100)
                          for c in PRE["tuning"]["conditions"] for _s in (0, 1)) for mi in range(6)]
    assert abs(tab["X00"]["se"] - statistics.stdev(d) / 6 ** 0.5) < 1e-12 and tab["X00"]["map_diffs"] == pytest.approx(d)
    # 바이트 정규화(분모 = CUR 25결정 생성 바이트, loss30은 분모 0이므로 분자 양수면 +inf)
    assert tab["X01"]["bapp25_norm"] == float("inf")
    ref0 = _eps(lambda c, mi, s: _ep(100, bapp25=1000), maps)
    res = T.selection_rule(recs, ["X00", "X01", "X02", "X03"], ref0)
    assert res["band"] == ["X01", "X03"] or set(res["band"]) >= {"X01", "X03"}
    assert res["table"]["X01"]["bapp25_norm"] == 0.8 and res["table"]["X03"]["bctrl25_norm"] == 0.005
    assert res["chosen"] == "X03"                                            # 같은 바이트면 제어 바이트(같은 분모)
    zero = _eps(lambda c, mi, s: _ep(100, bapp25=0), maps)
    rz = {"A": {"state": "feasible", "episodes": _eps(lambda c, mi, s: _ep(100, bapp25=0, bctrl25=0), maps)},
          "B": {"state": "feasible", "episodes": _eps(lambda c, mi, s: _ep(100, bapp25=0, bctrl25=0), maps)}}
    res = T.selection_rule(rz, ["B", "A"], zero)
    assert res["table"]["A"]["bapp25_norm"] == 0.0 and res["chosen"] == "B"          # 0/0 = 0, 동결 순서
    none = T.selection_rule({"A": {"state": "infeasible", "episodes": {}}}, ["A"], ref0)
    assert none["status"] == "INFEASIBLE" and none["chosen"] is None
    # 실행 가능성: 한 조건 검열 3개면 censored, 실패 기록이면 infeasible, 키가 모자라면 incomplete
    keys = T.expected_keys(PRE)
    ok = {k: _ep(100) for k in keys}
    assert T.feasibility(ok, keys, False) == "feasible" and T.feasibility(ok, keys, True) == "infeasible"
    three = dict(ok)
    for k in [k for k in keys if k[0] == "rate1e5"][:3]:
        three[k] = _ep(1200, censored=True)
    assert T.feasibility(three, keys, False) == "censored"
    assert T.feasibility({k: ok[k] for k in keys[:-1]}, keys, False) == "incomplete"
    # 현행 기준 팔이 재실행 뒤에도 실패하면 조정 무효(FAIL-INFEAS)
    out = T.select_all([], PRE, SRC, failed={"CUR"})
    assert out["status"] == "FAIL-INFEAS" and "CUR" in out["reason"]
    # 사전등록 5.3절(감사 A-I3 MINOR-3): TCP 최대 RTO 10초·2초 선택은 "규격 권고 밖 조정"으로 표시한다
    cands = dict(T.candidates(PRE, "TCP"))
    for name, outside in (("TCP00", False), ("TCP01", False), ("TCP02", True), ("TCP05", True), ("TCP10", True)):
        rec = T.selected_record({"status": "SELECTED", "arm_source_sha256": SRC,
                                 "methods": {"TCP": {"chosen": name, "value": cands[name]}}})
        assert rec["TCP"]["rfc6298_outside_advisory"] is outside and ("note" in rec["TCP"]) is outside, name
        assert rec["TCP"]["candidate"] == name and rec["TCP"]["protocol_params"] == cands[name]
    rec = T.selected_record({"status": "SELECTED", "arm_source_sha256": SRC,
                             "methods": {"E2E": {"chosen": "E2E00", "value": {"ack_timeout_s": 10.0, "max_retries": 3}}}})
    assert set(rec["E2E"]) == {"candidate", "protocol_params"}


def test_s3_tuning_identity_paths():
    real = _real_rows()
    src = next(r["arm_identity"]["source"] for r in real if "arm_identity" in r)
    got, errors = T.collect(real, PRE, src)
    # all_pairs 후보(CUR, E2E00)는 재계산 경로로, 실효 설정이 같아 arm_id가 같아도 protocol_params로 갈린다.
    # hybrid_rah 후보 H00은 행의 arm_id로 찾고 protocol_params가 있는 행을 받는다. 기본 옵션 하이브리드 행은 후보가 아니다.
    assert set(got) == {"CUR", "E2E00", "H00"}
    assert all(len(v) == 1 and list(v)[0][0] == "rate1e4" for v in got.values())
    assert len(errors) == 1 and "not a tuning candidate" in errors[0]
    # 합성 TCP, DDS 후보 행(실제 CUR 행을 고쳐 만든다)도 재계산 경로로 찾는다
    from sim2d_gen3.share_baselines.arm import protocol_for
    from sim2d_gen3.transport import protocol_asdict
    cur = next(r for r in real if r["gen2"]["share"]["policy"] == "all_pairs" and not r.get("protocol_params"))
    rows = []
    for method, name in (("TCP", "TCP03"), ("DDS", "DDS01"), ("E2E", "E2E07")):
        params = dict(T.candidates(PRE, method))[name]
        cd = T.arm_condition(PRE, method, "rate1e4", params)
        r = copy.deepcopy(cur)
        r["protocol"] = cd["protocol"]
        r["protocol_params"] = dict(params)
        r["gen2"]["protocol_config"] = json.loads(json.dumps(protocol_asdict(protocol_for(cd["protocol"], "rate1e4", "compact",
                                                                                            "etx", params))))
        rows.append((name, r))
    got, errors = T.collect([r for _n, r in rows], PRE, src)
    assert not errors and set(got) == {n for n, _r in rows}
    bad = copy.deepcopy(rows[0][1])
    bad["arm_id"] = "x"                                                       # all_pairs 행의 팔 키
    bad2 = copy.deepcopy(rows[1][1])
    bad2.pop("protocol_params")                                               # CUR과 같은 키가 아니면 후보가 없다
    _got, errors = T.collect([bad, bad2], PRE, src)
    assert len(errors) == 2 and "contract C9" in errors[0] and "not a tuning candidate" in errors[1]
    table = T.tuning_table(PRE, src)
    assert len(table) == 7 * (1 + 12 + 12 + 6 + 9)


def test_s3_tune_rows_follow_the_tuning_freeze(tmp_path):
    """감사 A-I3 MINOR-1: 조정 선택기는 조정 단계의 동결(계획 파일 내용, 메타의 지도 목록, ``s3_expect["tune"]``의 실효 설정,
    소스 묶음 해시)을 대조한다. 실제 하네스 행 3개가 실행기가 만든 기대값과 같아야 한다."""
    from sim2d_gen3.nbtools import benchmark as nbb
    lay = Q.stage_layout(PRE, "tune")
    shards = [sh for sh in lay["shards"] if sh["shard"] in ("s3t_CUR", "s3t_E2E00", "s3t_H00")]
    plans = [(sh, Q.build_plan(Q.shard_spec(lay, sh, PRE))) for sh in shards]
    now = Q.code_hashes()
    pre = copy.deepcopy(PRE)
    pre["phase"] = 1
    pre["phase2_freeze"].update(now, selected=None, plans={"tune": Q.frozen_stage(lay, plans)},
                                s3_expect={"tune": dict(Q.expectations(PRE, lay, plans, now["arm_source_sha256"]),
                                                        harness_sha256=now["harness_sha256"])})
    assert T.null_paths(pre["phase2_freeze"]) == ["selected"]                # 조정 동결 직후에는 선택만 비어 있다
    real = {r["gen2"]["share"]["policy"] + str((r.get("protocol_params") or {}).get("max_retries", ""))
            + str(r.get("share_options")): r for r in _real_rows()}
    rows = {"s3t_CUR": real["all_pairsNone"], "s3t_E2E00": real["all_pairs3None"],
            "s3t_H00": next(r for r in _real_rows() if r.get("share_options"))}
    out = tmp_path / "s3_tune_x"
    frozen = {q["shard"]: q for q in pre["phase2_freeze"]["plans"]["tune"]["shards"]}
    for sh, plan in plans:
        nbb.write_plan(plan, out / sh["shard"])
        uid = next(u for u, v in frozen[sh["shard"]]["units"].items() if v["condition"].endswith("_r4") and v["seed"] == 0)
        rec = {"shard": sh["shard"], "rows": [rows[sh["shard"]]],
               "meta": {"plan_id": plan["plan_id"], "harness_sha256": now["harness_sha256"],
                        "maps": list(PRE["tuning"]["maps"]["ids"])}}
        _write_unit(out, rec, unit_id=uid)
    (out / "queue_state.json").write_text(json.dumps({"ended": True, "required_complete": True}), encoding="utf-8")
    got, failed, problems = T.read_stage_rows(out, pre)
    assert problems == [] and len(got) == 3 and failed == set()
    # 행의 실효 설정, 메타의 지도 목록, 계획 파일 내용이 바뀌면 문제로 남긴다(선택 거부)
    unit = {"condition": "s3t_CUR_r4", "model": "R1", "seed": 0}
    bad = copy.deepcopy(rows["s3t_CUR"])
    bad["conditions"]["target_coverage"] = 0.9
    assert "effective conditions differ" in T.tune_settings_problem(bad, unit, pre["phase2_freeze"]["s3_expect"]["tune"])
    bad = copy.deepcopy(rows["s3t_CUR"])
    bad["env"]["spawn_mode"] = "clustered"
    assert "env" in T.tune_settings_problem(bad, unit, pre["phase2_freeze"]["s3_expect"]["tune"])
    meta_path = next((out / "s3t_E2E00" / "results" / "units").glob("*.meta.json"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta_path.write_text(json.dumps(dict(meta, maps=meta["maps"][:5])), encoding="utf-8")
    plan_path = next((out / "s3t_H00" / "plans").glob("*.json"))
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_path.write_text(json.dumps(dict(plan, target_coverage=0.5)), encoding="utf-8")
    got, _failed, problems = T.read_stage_rows(out, pre)
    assert len(got) == 1 and len(problems) == 2
    assert any("map list differs" in p for p in problems) and any("s3t_H00" in p for p in problems)
    # 소스 묶음 해시가 동결 값과 다르면 선택을 거부한다(cmd_select)
    path = tmp_path / "prereg.json"
    pre["phase2_freeze"]["source_sha256"] = "0" * 64
    path.write_text(json.dumps(pre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert T.main(["select", "--out-root", str(out), "--prereg", str(path)]) == 3


# ------------------------------------------------------------------------------------------------ 38 동결 대조
def test_s3_plan_freeze_refuses_changed_settings(tmp_path, monkeypatch):
    out = tmp_path / "s3_tune_x"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    pre = copy.deepcopy(PRE)
    pre["phase"] = 1
    layout, plans = Q._plans_for(pre, "tune")
    now = Q.code_hashes()
    pre["phase2_freeze"].update(now, selected=None, plans={"tune": Q.frozen_stage(layout, plans)})
    out.mkdir(parents=True)
    queue = Q.plan_shards(pre, "tune", out)
    assert len(queue) == 40 and queue[0]["shard"] == "s3t_CUR" and Q.verify_queue(pre, "tune", out) == queue
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(pre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # 계획 파일 내용(실효 설정)이 바뀌면 실행 전 대조가 거부한다
    plan_path = Path(queue[3]["plan"])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["target_coverage"] = 0.10
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(Q.QueueError, match=queue[3]["shard"]):
        Q.verify_queue(pre, "tune", out)
    assert Q.main(["run", "--stage", "tune", "--prereg", str(path)]) == 3
    assert not (out / "queue_events.jsonl").is_file() or "launch" not in (out / "queue_events.jsonl").read_text()
    with pytest.raises(Q.QueueError, match=queue[3]["shard"]):                # 같은 이름의 바뀐 파일은 plan도 거부
        Q.plan_shards(pre, "tune", out)
    plan_path.unlink()
    assert Q.plan_shards(pre, "tune", out) == queue
    # 동결 계획 내용 해시, 하네스 해시, 소스 묶음, 팔 소스 해시 중 하나라도 다르면 계획과 실행 거부
    for field, value in (("harness_sha256", "x" * 64), ("source_sha256", "y" * 64), ("arm_source_sha256", "z" * 64)):
        p = copy.deepcopy(pre)
        p["phase2_freeze"][field] = value
        with pytest.raises(Q.QueueError, match=field):
            Q.plan_shards(p, "tune", out)
        with pytest.raises(Q.QueueError, match=field):
            Q.verify_queue(p, "tune", out)
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["plans"]["tune"]["shards"][5]["plan_sha256"] = "0" * 64
    with pytest.raises(Q.QueueError, match="differs from the frozen plan"):
        Q.plan_shards(p, "tune", out)
    p = copy.deepcopy(pre)
    sh = p["phase2_freeze"]["plans"]["tune"]["shards"][2]
    uid = next(iter(sh["units"]))
    sh["units"][uid] = dict(sh["units"][uid], seed=7)
    with pytest.raises(Q.QueueError):
        Q.plan_shards(p, "tune", out)
    # 평가 단계는 2단계 사양(phase 2)만 받는다
    with pytest.raises(Q.QueueError):
        Q.check_stage(pre, "eval")
    # 우선순위 규칙: 2순위는 필수가 끝나야, 3순위는 18시간 뒤 건너뜀
    req, p2_, p3_ = {"priority": 1, "required": True}, {"priority": 2, "required": False}, {"priority": 3, "required": False}
    assert Q.launchable(p2_, [req], {}, 1.0, 18.0) == (False, None)
    assert Q.launchable(p2_, [], {"x": (None, req)}, 1.0, 18.0) == (False, None)
    assert Q.launchable(p2_, [], {}, 1.0, 18.0) == (True, None)
    assert Q.launchable(p3_, [], {}, 18.0, 18.0) == (False, "deadline")
    # 사양 JSON 쓰기는 1단계 값을 바꾸지 않고 형식이 다르면 거부한다
    T.write_phase2(path, {"selected": {"status": "SELECTED"}})
    again = json.loads(path.read_text(encoding="utf-8"))
    assert again["phase2_freeze"]["selected"] == {"status": "SELECTED"}
    assert {k: v for k, v in again.items() if k != "phase2_freeze"} == {k: v for k, v in pre.items() if k != "phase2_freeze"}
    path.write_text(json.dumps(pre), encoding="utf-8")
    with pytest.raises(ValueError, match="canonical layout"):
        T.write_phase2(path, {"selected": None})
