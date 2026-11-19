"""F3 수정 시험(감사 X4b): 노트북 13 도구의 조건 보존(X4B-01), 짝 완전성(X4B-02), 무결성 판정 차단(X4B-03),
P-robust 공동 재표집(8번), 평가 시작 재확인(X4B-05), 근거 현황 필터, 용량 키(11번).

감사 재현 입력(``.tmp/x4_audit/x4b_extra.py``, ``x4b_repro.py``)을 그대로 고정한다. 평가·자식 프로세스는 띄우지 않는다
(시작 함수는 ``launch_detached``를 가짜 함수로 바꾼다).
"""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen3.nbtools import claims as nbcl  # noqa: E402
from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import train as nbt  # noqa: E402

from .test_nbtools_benchmark import MAPS, make_row, scenario, write_units  # noqa: E402

nbc.setup_paths(ROOT)
TARGETS = {"p_min_rel_reduction": 0.10, "p_robust_rel_reduction": 0.15, "status": "proposed_not_frozen"}


def _no_children():
    import psutil
    return [p.pid for p in psutil.Process().children(recursive=True)]


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = set(_no_children())
    yield
    assert set(_no_children()) - before == set(), "시험이 자식 프로세스를 남겼다"


# ---------------------------------------------------------------------------------------------- X4B-01 감사 재현
def audit_raw(policy, d, sha, window, horizon=100):
    """``x4b_extra.py``의 ``raw``와 같은 옛 형식 행(조건 기록 ``conditions`` 없음)."""
    return dict(schema="gen2_eval_v1", policy=policy, condition="nominal", rules="off", link_profile="wifi5_office",
                protocol="e2e_message_arq", information_structure="I0", split="val_v2", map_id="same_id",
                map_sha256=sha, seed=0, training_seed=None, num_agents=4, horizon=horizon, steps=d, d95=d,
                censored=False, coverage_trace=[.5] * (d - 1) + [.96],
                env=dict(spawn_mode="random", target_coverage=.95, harness_sha256="same", local_window=window,
                         lidar_radius=window, max_travel_per_decision=window),
                gen3={}, unlock=None, method_name=policy, spec_sha256=None, info_class="self",
                needs_teacher_at_inference=False, decoder="deterministic", params=0, per_decision_inference_ms=1,
                link_record=dict(profile_hash="same", profile_name="wifi5_office", measured=False,
                                 protocol="e2e_message_arq", encoding="json", information_structure="I0"))


def _audit_results(rows):
    rs = [nbb.slim_row(r, n, nbb.condition_key_map()) for r, n in zip(rows, "ab")]
    nbb.assign_arms(rs)
    return nbb.Results(rs, ["a", "b"])


def test_slim_row_keeps_map_hash_and_conditions():
    r = nbb.slim_row(audit_raw("r1_local_window", 20, "map_content_A", 33), "a", nbb.condition_key_map())
    assert r["map_sha256"] == "map_content_A" and r["env"]["local_window"] == 33
    assert r["env"]["lidar_radius"] == 33 and r["env"]["max_travel_per_decision"] == 33
    assert r["cond_status"] == "unverifiable"                               # 옛 형식(conditions 없음)
    new = make_row("r1_local_window", "nominal", "m00", 0, None, 50)
    s = nbb.slim_row(new, "x", nbb.condition_key_map())
    assert s["conditions"]["schema"] == nbb.CONDITIONS_SCHEMA and s["cond_status"] == "verified"
    assert s["pair_cond"]["map_content_sha256"] == "c-m00"


def test_different_map_and_sensor_conditions_are_blocked():
    """감사 재현(X4B-01): 같은 map_id/seed, 다른 map_sha256 A/B, 창·센서·이동량 33/15, D95 20/10. 예전에는 무결성 '통과'와
    P-min '성립'(단축 50%)이었다."""
    res = _audit_results([audit_raw("r1_local_window", 20, "map_content_A", 33),
                          audit_raw("r0_nearest", 10, "map_content_B", 15)])
    ref = "R1"
    integ, flagged, _pairs = nbb.integrity_check(res, reference=ref)
    assert any(c["점검"] == "조건 불일치(짝)" and c["등급"] == "오류" for c in integ)
    assert not any(c["점검"] == "오류 없음" for c in integ)
    assert nbb.is_flagged(flagged, "R0", "nominal") and "조건 불일치(짝)" in nbb.flag_reason(flagged, "R0", "nominal")
    comps = nbb.compare_all(res, reference=ref, n_boot=20)                    # 무결성 표를 넘기지 않아도
    assert comps[0].get("blocked") == "condition_mismatch" and "map_sha256" in comps[0]["error"]
    rows = nbb.target_rows(comps, [], targets={}, frozen={}, reference=ref)
    assert rows and all(r["판정"] != "성립" for r in rows)
    rows_f = nbb.target_rows(nbb.compare_all(res, reference=ref, n_boot=20, flagged=flagged), [], targets={},
                             frozen={}, reference=ref, flagged=flagged)
    assert rows_f[0]["판정"].startswith(nbb.INTEGRITY_BLOCK)


def test_only_map_content_differs_is_blocked_for_new_rows(tmp_path):
    rows = [make_row("r1_local_window", "nominal", m, 0, None, 50) for m in MAPS]
    other = [make_row("r0_nearest", "nominal", m, 0, None, 40) for m in MAPS]
    other[2]["conditions"]["map_content_sha256"] = "different-grid"
    r = nbb.load_results([write_units(tmp_path / "u", rows + other, "x")])
    c = nbb.compare_all(r, reference="R1", n_boot=30)[0]
    assert c["blocked"] == "condition_mismatch" and "map_content_sha256" in c["error"]


def test_window_and_rules_config_mismatch_blocked_but_rule_contrast_allowed(tmp_path):
    base = [make_row("r1_local_window", "nominal", m, 0, None, 50) for m in MAPS]
    win = [make_row("r0_nearest", "nominal", m, 0, None, 40) for m in MAPS]
    for x in win:
        x["conditions"]["local_window"] = 15
    r = nbb.load_results([write_units(tmp_path / "w", base + win, "x")])
    assert nbb.compare_all(r, reference="R1", n_boot=20)[0]["blocked"] == "condition_mismatch"
    ab = [make_row("r1_local_window", "nominal", m, 0, None, 45, rules="ab") for m in MAPS]   # R1+AB: 설계된 대조
    r2 = nbb.load_results([write_units(tmp_path / "ab", base + ab, "x")])
    c = nbb.compare_all(r2, reference="R1", n_boot=20)[0]
    assert c["arm"] == "R1+AB" and not c.get("error") and c["conditions_verified"] is True
    bad = [make_row("r1_local_window", "nominal", m, 0, None, 45, rules="ab") for m in MAPS]
    bad[0]["conditions"]["rules_config"]["yield_radius"] = 9.0                # 같은 이름(ab)인데 설정이 다름
    r3 = nbb.load_results([write_units(tmp_path / "bad", ab + bad, "x")])
    checks, flagged, _ = nbb.integrity_check(r3, reference="R1+AB")
    assert any(x["점검"] == "조건 불일치(짝)" for x in checks)


def test_old_format_rows_are_exploratory_only(tmp_path):
    rows = [make_row("r1_local_window", "nominal", m, s, None, 50, conditions=False) for m in MAPS for s in (0, 1)]
    rows += [make_row("r0_nearest", "nominal", m, s, None, 40, conditions=False) for m in MAPS for s in (0, 1)]
    r = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, _ = nbb.integrity_check(r, reference="R1")
    assert any(c["점검"] == "조건 검증 불가" and c["등급"] == "경고" for c in checks)
    c = nbb.compare_all(r, reference="R1", n_boot=50)[0]
    assert not c.get("error") and c["complete"] is True and c["conditions_verified"] is False
    row = nbb.target_rows([c], [], targets=TARGETS, frozen={}, reference="R1")[0]
    assert row["판정"] == nbb.UNVERIFIED_BLOCK
    assert nbb.comparison_rows([c])[0]["자료 성격"].startswith(nbb.EXPLORATORY_ONLY)


# ---------------------------------------------------------------------------------------------- X4B-02 감사 재현
def _thin(mp, s, t, d):
    return dict(map_id=mp, seed=s, training_seed=t, d95=d)


def test_dropped_failing_target_map_blocks_target_verdict():
    """감사 재현: 대상 a/b + c(seed 99, D95 1000), 기준 a/b. 예전에는 c를 dropped=1로 빼고 P-min '성립'이었다."""
    t = [_thin("a", 0, 1, 5), _thin("b", 0, 1, 10), _thin("c", 99, 1, 1000)]
    r = [_thin("a", 0, None, 10), _thin("b", 0, None, 20)]
    c = nbb.compare(t, r, n_boot=40)
    c.update(arm="model", condition="nominal", reference="R1")
    assert c["complete"] is False and c["dropped"] == 1
    assert c["ratio"]["ci"][0] != c["ratio"]["ci"][0]                        # 구간 없음(nan)
    row = nbb.target_rows([c], [], targets={}, frozen={}, reference="R1")[0]
    assert row["판정"].startswith(nbb.INCOMPLETE_BLOCK) and row["판정"] != "성립"
    assert "단축" in row["측정"]                                              # 점추정은 보인다


def test_extra_baseline_and_seed_grid_gap_block_target_verdict():
    t = [_thin("a", 0, 1, 5), _thin("b", 0, 1, 10)]
    r = [_thin("a", 0, None, 10), _thin("b", 0, None, 20), _thin("c", 0, None, 1000)]
    c = nbb.compare(t, r, n_boot=40)
    assert c["complete"] is False and any("기준에만" in x for x in c["incomplete_reasons"])
    gap = nbb.compare([_thin("a", 0, 1, 5), _thin("b", 0, 2, 10)], r[:2], n_boot=40)
    gap.update(arm="model", condition="nominal")
    assert gap["complete"] is False
    assert nbb.target_rows([gap], [], targets={}, frozen={}, reference="R1")[0]["판정"].startswith(nbb.INCOMPLETE_BLOCK)


def test_incomplete_pairs_are_flagged_in_integrity_and_claims(tmp_path):
    rows = [make_row("r1_local_window", "nominal", m, 0, None, 50) for m in MAPS]
    rows += [make_row("r0_nearest", "nominal", m, 0, None, 30) for m in MAPS[:4]]        # 기준의 지도 2장 빠짐
    r = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, _ = nbb.integrity_check(r, reference="R1")
    assert any(c["점검"] == "짝 불완전" for c in checks)
    comps = nbb.compare_all(r, reference="R1", n_boot=30, flagged=flagged)
    assert comps[0]["complete"] is False
    ev = nbcl.evidence_rows(nbcl.Evidence(rows=r.rows, comparisons=comps, flagged=flagged, reference="R1"))
    ce2 = next(x for x in ev if x["증거 ID"] == "CE-2")
    assert "전체 0개" in ce2["계산 근거"]                                       # 불완전 비교는 증거로 세지 않는다


# ---------------------------------------------------------------------------------------------- X4B-03 감사 재현
def test_mixed_horizon_never_gives_p_min_met():
    """감사 재현: 두 모델 지평 100/200이면 무결성 표에 오류가 뜨는데도 예전 target_rows는 P-min '성립'이었다."""
    a = audit_raw("r1_local_window", 20, "same_map", 33)
    b = audit_raw("r0_nearest", 10, "same_map", 33, horizon=200)
    res = _audit_results([a, b])
    integ, flagged, _ = nbb.integrity_check(res, reference="R1")
    assert any(c["등급"] == "오류" and "지평" in c["점검"] for c in integ)
    for comps in (nbb.compare_all(res, reference="R1", n_boot=20),
                  nbb.compare_all(res, reference="R1", n_boot=20, flagged=flagged)):
        rows = nbb.target_rows(comps, [], targets={}, frozen={}, reference="R1", flagged=flagged)
        assert rows and all(r["판정"] != "성립" for r in rows)
        assert rows[0]["판정"].startswith(nbb.INTEGRITY_BLOCK)


def test_integrity_errors_block_compare_degradation_robust_and_claims(tmp_path):
    d = scenario(tmp_path)
    r = nbb.load_results([d])
    bad = next(x for x in r.rows if x["arm"] == "M1+M2a" and x["condition"] == "nominal")
    bad["d95_recheck"] = False                                                 # D95 재계산 불일치
    checks, flagged, _ = nbb.integrity_check(r, reference="R1")
    assert ("M1+M2a", "nominal") in flagged and "D95 재계산" in nbb.flag_reason(flagged, "M1+M2a", "nominal")
    comps = nbb.compare_all(r, reference="R1", n_boot=50, flagged=flagged)
    nom = next(c for c in comps if c["condition"] == "nominal")
    assert nom["integrity_blocked"] and nom["error"].startswith(nbb.INTEGRITY_BLOCK)
    degs = nbb.degradation_all(r, n_boot=50, flagged=flagged)
    assert next(x for x in degs if x["arm"] == "M1+M2a")["error"].startswith(nbb.INTEGRITY_BLOCK)
    rob = nbb.robust_all(r, reference="R1", n_boot=50, flagged=flagged)
    assert rob and rob[0]["error"].startswith(nbb.INTEGRITY_BLOCK)
    rows = nbb.target_rows(comps, degs, targets=TARGETS, frozen={}, reference="R1", flagged=flagged, robust=rob)
    assert all(x["판정"].startswith(nbb.INTEGRITY_BLOCK) for x in rows)
    ev = nbcl.evidence_rows(nbcl.Evidence(rows=r.rows, comparisons=comps, degradations=degs, integrity=checks,
                                          flagged=flagged, robust=rob, reference="R1"))
    ca1 = next(x for x in ev if x["증거 ID"] == "CA-1")
    assert ca1["확보 상태"] != nbcl.STATUS_PRESENT                              # 오류 arm의 명목 행은 빠진다
    assert next(x for x in ev if x["증거 ID"] == "CB-4")["확보 상태"] == nbcl.STATUS_NONE


# ---------------------------------------------------------------------------------------------- P-robust (8번)
def test_robust_all_known_answer_and_verdict(tmp_path):
    r = nbb.load_results([scenario(tmp_path)])                                # ratio 0.8, 기준 x1.25, 모델 x1.10
    rob = nbb.robust_all(r, reference="R1", conditions=("legacy_loss30",), n_boot=200, seed=1)
    (item,) = rob
    assert item["baseline_degradation"]["point"] == pytest.approx(0.25, abs=0.02)
    assert item["model_degradation"]["point"] == pytest.approx(0.10, abs=0.02)
    assert item["rel_reduction"]["point"] == pytest.approx(0.6, abs=0.08)
    assert item["conditions_verified"] is True
    assert item == nbb.robust_all(r, reference="R1", conditions=("legacy_loss30",), n_boot=200, seed=1)[0]
    rows = nbb.target_rows(nbb.compare_all(r, reference="R1", n_boot=50), [], targets=TARGETS, frozen={},
                           reference="R1", robust=rob)
    prob = next(x for x in rows if x["목표"] == "P-robust")
    assert prob["판정"] == "성립" and "공동 재표집" in prob["측정"]


def test_robust_nominal_worse_model_is_not_met(tmp_path):
    r = nbb.load_results([scenario(tmp_path, ratio=1.4, deg_base=1.3, deg_model=1.05)])
    rob = nbb.robust_all(r, reference="R1", conditions=("legacy_loss30",), n_boot=100)
    prob = next(x for x in nbb.target_rows([], [], targets=TARGETS, frozen={}, reference="R1", robust=rob)
                if x["목표"] == "P-robust")
    assert prob["판정"].startswith("미성립(명목에서 기준보다 나쁨")


def test_robust_cache_round_trip(tmp_path):
    r = nbb.load_results([scenario(tmp_path)])
    cache = tmp_path / "cache"
    a = nbb.robust_all(r, reference="R1", n_boot=30, cache_dir=cache)
    assert len(list(cache.glob("robust_*.json"))) == 1
    assert nbb.robust_all(r, reference="R1", n_boot=30, cache_dir=cache) == json.loads(json.dumps(a))


# ---------------------------------------------------------------------------------------------- X4B-05 평가 시작
def test_start_eval_rechecks_running_launch_under_lock(tmp_path):
    models = nbb.baseline_models(["R0"])
    plan = nbb.make_plan(models=models, conditions=nbb.resolve_conditions(["nominal"]), split="val_v2",
                         maps=MAPS[:1], seeds=[0], n_robots=4, horizon=10)
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        return {"pid": os.getpid(), "create_time": nbt.process_identity(os.getpid())}

    ok = nbt.Preflight(ok=True, rows=[], reasons=[])
    with patch.object(nbt, "launch_detached", fake):
        first = nbb.start_eval(plan, enabled=True, root=ROOT, out_dir=tmp_path, preflight_report=ok,
                               command_builder=lambda *a, **k: ["never_executed"])
        second = nbb.start_eval(plan, enabled=True, root=ROOT, out_dir=tmp_path, preflight_report=ok,
                                command_builder=lambda *a, **k: ["never_executed"])
    assert first["결과"] == "시작함" and second["결과"].startswith("건너뜀: 이미 실행 중")
    assert len(calls) == 1 and not (tmp_path / "results" / "start.lock").exists()


# ---------------------------------------------------------------------------------------------- 11번 용량 키
def test_capacity_keys_match_and_baseline_rows_fill_zero():
    from sim2d_gen3.nbtools.design import load_eval_suite
    h = load_eval_suite(ROOT)
    assert tuple(h.CAPACITY_META_KEYS) == nbb.CAPACITY_KEYS
    assert h.CONDITIONS_SCHEMA == nbb.CONDITIONS_SCHEMA
    base = h.row_meta(h.policy_setup("r0_nearest"), {"policy_ms_per_decision": 1.0})
    assert (base["trainable_params"], base["actor_params"], base["params_scope"]) == (0, 0, "none")
    learned_like = h.row_meta({"row_meta": {"method_name": "B0", "params": 10}, "training_seed": 3}, {})
    assert set(base) == set(learned_like)                                      # 두 경로의 키 집합이 같다
    raw = make_row("r0_nearest", "nominal", "m00", 0, None, 50)
    raw.update(trainable_params=0, actor_params=0, params_scope="none")
    s = nbb.slim_row(raw, "x", nbb.condition_key_map())
    assert (s["trainable_params"], s["actor_params"], s["params_scope"]) == (0, 0, "none")


def test_harness_rows_record_realized_conditions(tmp_path):
    """실제 하네스 한 에피소드(지도 1장, 지평 2, 로봇 4, 같은 프로세스): 행에 conditions가 있고 지도 내용 해시가 있다."""
    from sim2d_gen3.nbtools.design import load_eval_suite
    h = load_eval_suite(ROOT)
    out = tmp_path / "rows.jsonl"
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r0_nearest", "--seeds", "20000", "--max-maps",
                                       "1", "--agents", "4", "--horizon", "2", "--out", str(out)])
    (row,) = h.run(args)
    c = row["conditions"]
    assert c["schema"] == h.CONDITIONS_SCHEMA and len(c["map_content_sha256"]) == 64
    assert c["local_window"] == row["env"]["local_window"] and c["lidar_radius_cells"] == row["env"]["lidar_radius"]
    assert c["horizon"] == 2 and c["num_agents"] == 4 and c["rules_config"]["goal_yield"] is False
    assert c["link_profile_hash"] == row["link_record"]["profile_hash"]
    assert row["trainable_params"] == 0 and row["params_scope"] == "none"
    s = nbb.slim_row(row, "x", nbb.condition_key_map())
    assert s["cond_status"] == "verified", s["cond_missing"]
