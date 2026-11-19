"""노트북 13 도구(``sim2d_gen3.nbtools.benchmark``) 시험: **합성 결과 JSONL**(알려진 비·열화 비를 갖도록 만든 가짜 행)로
적재, 무결성 검사, 표, 짝 비교·부트스트랩, 열화 비, 2x2 분류, 목표 판정(미동결 표지), 계획, 시작 거부, 감시 한도, 내보내기를 본다.

평가는 돌리지 않는다(실제 하네스 스모크는 ``test_run_benchmark.py``). 다른 시험이 ``make_row``·``write_units``를 가져다 쓴다.
"""
import json
import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen3.nbtools import common as nbc  # noqa: E402

nbc.setup_paths(ROOT)
H = 100
MAPS = [f"m{i:02d}" for i in range(6)]
BASE_D95 = {m: 40 + 5 * i for i, m in enumerate(MAPS)}          # 40, 45, ..., 65 (모두 4의 배수가 되도록 0.8배 정수)
LEARNED = "gen2:C:/fake/model/run_m1_s{}/best.pt"


# ---------------------------------------------------------------------------------------------- 합성 행
def make_row(policy, cond, map_id, seed, ts, d95, *, rules="off", horizon=H, meta=True, method=None, info="self",
             spec_sha=None, params=0, link=True, trace=True, censored=None, split="val_v2", decoder=None,
             spawn="random", profile_hash=None, conditions=True):
    """``conditions=True``(F3 이후 하네스 형식)면 실현 조건 기록(``conditions``)을 넣고, False면 옛 형식 행이다."""
    from sim2d_gen3.experiment.levels import get_condition
    c = get_condition(cond)
    d95 = int(d95)
    cens = (d95 >= horizon) if censored is None else bool(censored)
    tr = [0.5] * horizon if cens else [0.5] * (d95 - 1) + [0.96]
    row = {"schema": "gen2_eval_v1", "condition": f"{policy}|{rules}|{c.profile}|{c.protocol}", "policy": policy,
           "rules": rules, "link_profile": c.profile, "protocol": c.protocol, "information_structure": c.info_structure,
           "split": split, "role": {"split": split}, "map_id": map_id, "map_family": "fam", "map_sha256": "s",
           "seed": int(seed), "training_seed": ts, "num_agents": 4, "horizon": horizon, "steps": len(tr),
           "d95": horizon if cens else d95, "censored": cens, "t50": 1, "t90": None if cens else d95,
           "coverage": tr[-1], "invalid_goals": 1, "collisions": 0, "collisions_per_decision": 0.01,
           "gen2": {"travel": {"distance_cells_total": 100.0, "distance_m_total": 50.0, "moves_total": 80,
                               "distance_cells": [1.0] * 4},
                    "transport": {"app_bytes_generated": 1000, "app_bytes_delivered": 900, "app_bytes_dropped": 100,
                                  "latency_mean_s": 0.2, "link_retry_count": 3, "drop_reasons": {"link_down": 2},
                                  "encoding": c.encoding},
                    "mean_components": 1.5, "overlap_ratio": 0.1, "protocol_config": {"encoding": c.encoding}},
           "env": {"spawn_mode": spawn, "target_coverage": 0.95, "harness_sha256": "h"},
           "policy_meta": {"kind": "gen2_checkpoint" if policy.startswith("gen2:") else "baseline",
                           "path": policy.split(":", 1)[1] if policy.startswith("gen2:") else None},
           "unlock": None, "wall_seconds": 2.0}
    if trace:
        row["coverage_trace"] = tr
    if conditions:
        row["conditions"] = {"schema": nbb.CONDITIONS_SCHEMA, "map_sha256": "s", "map_content_sha256": f"c-{map_id}",
                             "local_window": 33, "lidar_radius_cells": 6, "lidar_rays": 64, "obs_mode": "local",
                             "max_travel_per_decision": 4, "micro_step_s": 0.5, "horizon": horizon,
                             "target_coverage": 0.95, "num_agents": 4, "spawn_mode": spawn,
                             "reward_config_sha256": "r", "neighbor_obs": "knn", "knn_k": 8, "knn_radius": 12.0,
                             "aux_obs": True,
                             "rules_config": {"goal_yield": rules == "ab", "passage_priority": rules == "ab"},
                             "protocol_config_sha256": f"pc-{c.protocol}-{c.encoding}",
                             "link_profile_hash": profile_hash or f"ph-{c.profile}",
                             "information_structure": c.info_structure, "fault_config_sha256": "f"}
    if link:
        row["link_record"] = {"profile_name": c.profile, "profile_hash": profile_hash or f"ph-{c.profile}",
                              "measured": False, "protocol": c.protocol, "encoding": c.encoding,
                              "information_structure": c.info_structure}
    if meta:
        row.update(method_name=method or policy, spec_sha256=spec_sha, info_class=info,
                   needs_teacher_at_inference=False,
                   decoder=decoder or ("argmax" if policy.startswith("gen2:") else "deterministic"),
                   params=params, per_decision_inference_ms=1.5)
    return row


def write_units(d: Path, rows, name="u", cond=None):
    """행을 결과 파일 하나로 쓴다. ``cond``를 주면 실행기 단위 기록(meta)도 쓴다."""
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    if cond is not None:
        (d / f"{name}.meta.json").write_text(json.dumps({"format": nbb.UNIT_FORMAT, "unit": {"condition": cond},
                                                         "maps": MAPS, "seconds": 12.0}), encoding="utf-8")
    return p


def scenario(tmp_path, *, ratio=0.8, deg_base=1.25, deg_model=1.10, seeds=(7, 8, 9), spawn_seeds=(0, 1)):
    """기준 R1과 학습 arm M1+M2a: 명목에서 모델 D95 = ratio x 기준(정확히), loss30에서 기준은 x deg_base, 모델은 x deg_model."""
    rows = []
    for cond, fb, fm in (("nominal", 1.0, 1.0), ("legacy_loss30", deg_base, deg_model)):
        for m in MAPS:
            for s in spawn_seeds:
                b = round(BASE_D95[m] * fb)
                rows.append(make_row("r1_local_window", cond, m, s, None, b, method="r1_local_window"))
                for ts in seeds:
                    rows.append(make_row(LEARNED.format(ts), cond, m, s, ts, round(BASE_D95[m] * ratio * fm),
                                         method="M1+M2a", info="heuristic_guided", spec_sha="a" * 64, params=1234))
    d = tmp_path / "units"
    write_units(d, [r for r in rows if r["link_profile"] == "wifi5_office"], "nominal_all", cond="nominal")
    write_units(d, [r for r in rows if r["link_profile"] == "loss30"], "loss_all", cond="legacy_loss30")
    return d


@pytest.fixture()
def res(tmp_path):
    return nbb.load_results([scenario(tmp_path)])


# ---------------------------------------------------------------------------------------------- 키 대조
def test_meta_keys_match_harness():
    h = nbb_harness()
    assert tuple(h.ROW_META_KEYS) == nbb.META_KEYS
    assert nbb.RECORD_KEY in h.RECORD_KEYS
    for name, (pol, rules) in nbb.BASELINE_MODELS.items():
        assert pol in h.POLICIES and rules in h.RULES, name
    from sim2d_gen3.nbtools import simulate
    for k, v in simulate.BASELINE_MODELS.items():
        assert nbb.BASELINE_MODELS[k] == v


def nbb_harness():
    from sim2d_gen3.nbtools.design import load_eval_suite
    return load_eval_suite(ROOT)


# ---------------------------------------------------------------------------------------------- 적재
def test_load_slims_rows_and_names_conditions(res):
    assert len(res.rows) == 2 * 6 * 2 * 4
    assert res.arms() == ["M1+M2a", "R1"] and res.conditions() == ["legacy_loss30", "nominal"]
    r = res.rows[0]
    assert "coverage_trace" not in r and "distance_cells" not in r["gen2"]["travel"]
    assert all(x["d95_recheck"] is True for x in res.rows)
    assert res.warnings == [] and res.meta_missing == {}


def test_condition_name_without_unit_meta_prefers_first_registered(tmp_path):
    d = tmp_path / "ext"
    write_units(d, [make_row("r0_nearest", "nominal", "m00", 0, None, 50)], "ext")     # meta 없음
    r = nbb.load_results([d])
    assert r.rows[0]["condition"] == "nominal"                       # proto_e2e_message_arq와 같은 튜플


def test_missing_metadata_is_unknown_and_warned_not_filled(tmp_path):
    d = tmp_path / "u"
    write_units(d, [make_row(LEARNED.format(7), "nominal", m, 0, 7, 50, meta=False, link=False) for m in MAPS], "x")
    r = nbb.load_results([d])
    assert any("info_class" in w for w in r.warnings) and any("link_record" in w for w in r.warnings)
    assert r.rows[0]["info_class"] is None and r.rows[0]["method_name"] is None
    assert r.arms()[0].startswith(nbb.UNKNOWN)
    info = nbb.arm_info(r)[r.arms()[0]]
    assert info["info_class"] == nbb.UNKNOWN and info["params"] == nbb.UNKNOWN
    row = nbb.benchmark_rows(r, "nominal")[0]
    assert row["정보 등급"] == nbb.UNKNOWN and row["교사 호출(실행 때)"] == nbb.UNKNOWN
    cap = nbb.capacity_rows(r)[0]
    assert cap["학습 가능 파라미터"] == nbb.UNKNOWN and cap["결정당 추론(ms, 평가)"] == nbb.UNKNOWN


# ---------------------------------------------------------------------------------------------- 표
def test_benchmark_table_and_summary(res):
    summ = nbb.summaries(res)
    s = summ[("R1", "nominal")]
    assert s["n"] == 12 and s["n_maps"] == 6 and s["success"] == 1.0 and s["censor"] == 0.0
    assert math.isclose(s["rmst"], sum(BASE_D95.values()) / 6)
    rows = nbb.benchmark_rows(res, "nominal", summ=summ)
    assert [r["arm"] for r in rows] == ["M1+M2a", "R1"]
    assert rows[0]["정보 등급"] == "heuristic_guided" and rows[0]["학습 시드"] == 3
    assert any("↓" in k for k in rows[0]) and any("↑" in k for k in rows[0])
    assert len(nbb.column_guide_rows()) == len(nbb.COLUMN_GUIDE)


# ---------------------------------------------------------------------------------------------- 짝 비교
def test_paired_ratio_known_value_and_verdicts(res):
    comps = nbb.compare_all(res, reference="R1", n_boot=300, seed=1)
    c = next(x for x in comps if x["condition"] == "nominal")
    assert math.isclose(c["ratio"]["point"], 0.8, rel_tol=1e-12)
    assert c["ratio"]["ci"][0] == pytest.approx(0.8) and c["ratio"]["ci"][1] == pytest.approx(0.8)
    assert c["ratio_verdict"] == "기준보다 작음(개선 쪽)" and c["diff_verdict"] == "기준보다 작음(개선 쪽)"
    assert c["n_pairs"] == 6 * 2 * 3 and c["n_maps"] == 6 and c["n_training_seeds"] == 3
    assert c["p_improve"]["point"] == 1.0
    rows = nbb.comparison_rows(comps, condition="nominal", info=nbb.arm_info(res))
    assert rows[0]["비 판정"].startswith("기준보다 작음") and rows[0]["정보 등급"] == "heuristic_guided"


def test_ci_containing_null_is_reported_as_indistinguishable():
    assert nbb.ci_verdict([0.9, 1.1], 1.0) == "구별되지 않음"
    assert nbb.ci_verdict([-2.0, 3.0], 0.0) == "구별되지 않음"
    assert nbb.ci_verdict([1.05, 1.2], 1.0) == "기준보다 큼(악화 쪽)"
    assert nbb.ci_verdict([float("nan"), 1.0], 1.0) == "구간 없음"


def test_mixed_direction_noise_gives_indistinguishable(tmp_path):
    rows = []
    for i, m in enumerate(MAPS):
        rows.append(make_row("r1_local_window", "nominal", m, 0, None, 50))
        rows.append(make_row("r0_nearest", "nominal", m, 0, None, 45 if i % 2 else 55))
    r = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    c = nbb.compare_all(r, reference="R1", n_boot=500)[0]
    assert c["ratio"]["ci"][0] < 1.0 < c["ratio"]["ci"][1] and c["ratio_verdict"] == "구별되지 않음"


def test_learned_reference_pairs_with_baseline_target(res):
    comps = nbb.compare_all(res, reference="M1+M2a", conditions=["nominal"], n_boot=200)
    c = comps[0]
    assert c["arm"] == "R1" and math.isclose(c["ratio"]["point"], 1.25, rel_tol=1e-12)
    assert c["n_training_seeds"] == 3 and c["dropped"] == 0


def test_compare_cache_is_read_back(res, tmp_path):
    cache = tmp_path / "cache"
    a = nbb.compare_all(res, reference="R1", n_boot=100, cache_dir=cache)
    files = list(cache.glob("compare_*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    data["items"][0]["marker"] = "from-cache"
    files[0].write_text(json.dumps(data), encoding="utf-8")
    b = nbb.compare_all(res, reference="R1", n_boot=100, cache_dir=cache)
    assert b[0].get("marker") == "from-cache"
    c = nbb.compare_all(res, reference="R1", n_boot=100, cache_dir=cache, rerun=True)
    assert "marker" not in c[0] and c[0]["ratio"]["point"] == a[0]["ratio"]["point"]


# ---------------------------------------------------------------------------------------------- 열화 사다리
def test_degradation_ratio_known_values(res):
    degs = nbb.degradation_all(res, n_boot=200)
    by = {d["arm"]: d for d in degs}
    assert by["R1"]["degradation"] == pytest.approx(0.25, abs=0.01)
    assert by["M1+M2a"]["degradation"] == pytest.approx(0.10, abs=0.01)
    assert by["R1"]["verdict"] == "기준보다 큼(악화 쪽)"
    rows = nbb.degradation_rows(res, degs, nbb.compare_all(res, reference="R1", n_boot=100), reference="R1")
    m = next(r for r in rows if r["arm"] == "M1+M2a")
    assert m["판정"] == "명목보다 큼(악화 쪽)" and m["주의"] == ""


def test_nominal_worse_but_smaller_degradation_is_flagged(tmp_path):
    d = scenario(tmp_path, ratio=1.4, deg_base=1.3, deg_model=1.05)
    r = nbb.load_results([d])
    comps = nbb.compare_all(r, reference="R1", n_boot=100)
    degs = nbb.degradation_all(r, n_boot=100)
    m = next(x for x in nbb.degradation_rows(r, degs, comps, reference="R1") if x["arm"] == "M1+M2a")
    assert "좋은 결과로 읽지 않는다" in m["주의"]


def test_protocol_rows_and_ladder_figure(res):
    import matplotlib.pyplot as plt
    rows = nbb.protocol_rows(res)
    assert rows and rows[0]["e2e_message_arq RMST↓"] != "-" and rows[0]["unreliable RMST↓"] == "-"
    for f in (nbb.ladder_figure(res, nbb.DEFAULT_LADDER, info=nbb.arm_info(res)),
              nbb.forest_figure(nbb.compare_all(res, reference="R1", n_boot=50), "nominal"),
              nbb.map_scatter_figure(res, "nominal", "R1"), nbb.forest_figure([], "nominal")):
        assert f.axes
        plt.close(f)


# ---------------------------------------------------------------------------------------------- 2x2
def test_generalization_classification_with_default_assignment(tmp_path):
    from sim2d_gen3.experiment import ExperimentSpec
    link = ExperimentSpec.preset("b0_nominal").link
    comps = [{"condition": c, "arm": "X", "reference": "R1", "ratio": {"point": 0.9, "ci": [0.8, 0.95]}}
             for c in ("nominal", "proto_hop_arq_only", "cluttered", "cluttered_hop_arq_only")]
    rows = nbb.generalization_rows(comps, link)
    cells = {r["칸"]: r for r in rows}
    assert set(cells) == {"seen_seen", "seen_unseen_protocol", "unseen_profile_seen_protocol", "unseen_both"}
    assert cells["seen_seen"]["조건"] == "nominal" and cells["unseen_both"]["조건"] == "cluttered_hop_arq_only"
    assert all(r["구간이 1 아래(개선)"] == 1 for r in rows)
    import matplotlib.pyplot as plt
    f = nbb.generalization_figure(comps, link)
    assert len(f.axes) == 4
    plt.close(f)


# ---------------------------------------------------------------------------------------------- 무결성
def test_integrity_flags_duplicates_horizon_censoring_and_recheck(tmp_path):
    rows = [make_row("r1_local_window", "nominal", m, 0, None, 50) for m in MAPS]
    rows.append(make_row("r1_local_window", "nominal", "m00", 0, None, 50))                     # 중복
    rows += [make_row("r0_nearest", "nominal", m, 0, None, 40, horizon=120) for m in MAPS]     # 지평 다름
    bad = make_row("r2_distance_advantage", "nominal", "m00", 0, None, 50)
    bad["censored"] = True                                                                     # 검열인데 d95 < 지평
    rows.append(bad)
    wrong = make_row("r3_voronoi", "nominal", "m01", 0, None, 50)
    wrong["d95"] = 49                                                                          # 궤적과 다름
    rows.append(wrong)
    r = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, pairs = nbb.integrity_check(r, reference="R1")
    kinds = {c["점검"] for c in checks if c["등급"] == "오류"}
    assert {"중복", "조건 불일치(지평)", "검열 처리", "D95 재계산"} <= kinds
    assert nbb.is_flagged(flagged, "R0", "nominal") and ("R1", "nominal") in flagged
    assert any(p["arm"] == "R0" for p in pairs)
    rows_t = nbb.benchmark_rows(r, "nominal", flagged=flagged)
    assert all("무결성 오류" in x["경고"] for x in rows_t)


def test_integrity_condition_link_mismatch_and_pairing(tmp_path):
    rows = [make_row("r1_local_window", "nominal", m, 0, None, 50) for m in MAPS]
    rows += [make_row("r0_nearest", "nominal", m, 0, None, 50, profile_hash="other") for m in MAPS[:3]]
    r = nbb.load_results([write_units(tmp_path / "u", rows, "x")])
    checks, flagged, pairs = nbb.integrity_check(r, reference="R1")
    assert any(c["점검"] == "조건 불일치(링크)" for c in checks)
    assert any(c["점검"] == "짝 불완전" for c in checks)
    p = next(x for x in pairs if x["arm"] == "R0")
    assert p["기준과 짝 비율"] == "0.50"


def test_integrity_clean_case(res):
    checks, flagged, _ = nbb.integrity_check(res, reference="R1")
    assert checks[0]["등급"] == "통과" and not flagged


# ---------------------------------------------------------------------------------------------- 목표 판정
def test_targets_unfrozen_tag_on_every_row(res):
    comps = nbb.compare_all(res, reference="R1", n_boot=100)
    degs = nbb.degradation_all(res, n_boot=100)
    targets = {"p_min_rel_reduction": 0.10, "p_robust_rel_reduction": 0.15, "status": "proposed_not_frozen"}
    rows = nbb.target_rows(comps, degs, targets=targets, frozen={"frozen": False}, reference="R1",
                           info=nbb.arm_info(res))
    assert rows and all(r["표지"] == nbb.UNFROZEN for r in rows)
    assert all(r["구간 성격"] == nbb.EXPLORATORY_NOTE for r in rows)
    pmin = next(r for r in rows if r["목표"] == "P-min")
    assert pmin["판정"] == "성립" and "단축 20.0%" in pmin["측정"]
    prob = next(r for r in rows if r["목표"] == "P-robust")
    assert prob["판정"].startswith("판정 불가(구간 없음") and "상대 감소 5" in prob["측정"]
    frozen = nbb.target_rows(comps, degs, targets=dict(targets, status="frozen"), frozen={"frozen": True},
                             reference="R1")
    assert all(r["표지"] == "동결 규칙 적용" for r in frozen)
    half = nbb.target_rows(comps, degs, targets=targets, frozen={"frozen": True}, reference="R1")
    assert all(r["표지"].startswith(nbb.UNFROZEN) for r in half)


def test_targets_small_effect_is_not_met(tmp_path):
    r = nbb.load_results([scenario(tmp_path, ratio=0.95)])
    comps = nbb.compare_all(r, reference="R1", n_boot=100)
    row = nbb.target_rows(comps, [], targets={"p_min_rel_reduction": 0.10}, frozen={}, reference="R1")[0]
    assert row["판정"].startswith("미성립(구간은 0 밖이나 단축")


# ---------------------------------------------------------------------------------------------- 계획
def test_plan_units_are_content_addressed_and_validated(tmp_path):
    models = nbb.baseline_models(["R0", "R1"])
    conds = nbb.resolve_conditions(["nominal", "legacy_loss30"])
    kw = dict(models=models, conditions=conds, split="val_v2", maps=MAPS[:2], seeds=[0, 1], n_robots=4, horizon=20)
    p1, p2 = nbb.make_plan(**kw), nbb.make_plan(**kw)
    assert p1["plan_id"] == p2["plan_id"] and len(p1["units"]) == 2 * 2 * 2
    assert len({u["unit_id"] for u in p1["units"]}) == 8
    p3 = nbb.make_plan(**dict(kw, horizon=30))
    assert not ({u["unit_id"] for u in p1["units"]} & {u["unit_id"] for u in p3["units"]})
    with pytest.raises(nbc.NotebookToolError, match="같은"):
        nbb.make_plan(**dict(kw, conditions=nbb.resolve_conditions(["nominal", "proto_e2e_message_arq"])))
    with pytest.raises(nbc.NotebookToolError):
        nbb.resolve_conditions(["nominall"])
    with pytest.raises(nbc.NotebookToolError):
        nbb.baseline_models(["R9"])
    units = tmp_path / "units"
    totals = nbb.plan_totals(p1, units, {})
    assert totals["남은 예상 시간"].startswith("미정") and totals["이미 있는 에피소드"] == 0
    u = p1["units"][0]
    write_units(units, [], u["unit_id"])
    (units / f"{u['unit_id']}.meta.json").write_text(json.dumps({"seconds": 10.0, "maps": MAPS[:2]}), encoding="utf-8")
    sec = nbb.episode_seconds_from_meta(p1, units)
    assert sec == {u["model"]: 5.0}
    rows = nbb.plan_status_rows(p1, units, sec)
    g = next(r for r in rows if r["모델"] == u["model"] and r["조건"] == u["condition"])
    assert g["완료 단위"] == 1 and g["남은 예상 시간"] != "미정"
    other = next(r for r in rows if r["모델"] != u["model"])
    assert other["남은 예상 시간"] == "미정"


def test_plan_fairness_rows_flags_heldout_and_f8():
    models = nbb.baseline_models(["R1"]) + [nbb.ModelSpec(label="m7a", kind="gen2", policy="gen2:x", info_class="self",
                                                           spec={"link": {"train_randomize_spread": 0.2},
                                                                 "team": {"n_robots": 8}, "eval": {"decoder": "argmax"}})]
    plan = nbb.make_plan(models=models, conditions=nbb.resolve_conditions(["nominal"]), split="test_id",
                         maps=MAPS[:1], seeds=[0], n_robots=4, horizon=20)
    rows = nbb.plan_fairness_rows(plan, models, lock={"open": False, "message": "잠김"},
                                  grid_link={"train_profiles": ["wifi5_office"], "train_protocols": ["e2e_message_arq"]})
    by = {(r["ID"], r["등급"]) for r in rows}
    assert ("F8", "오류") in by and ("F10", "오류") in by and ("F3", "경고") in by and ("2x2", "경고") in by


def test_heldout_lock_requires_frozen_record(tmp_path):
    st = nbb.lock_check(ROOT, "test_id", None)
    assert not st["open"] and "동결" in st["message"] and "만들지 않는다" in st["message"]
    assert nbb.lock_check(ROOT, "val_v2", None)["open"]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"status": "DRAFT"}), encoding="utf-8")
    assert not nbb.lock_check(ROOT, "test_id", str(bad))["open"]
    good = tmp_path / "frozen.json"
    good.write_text(json.dumps({"status": "FROZEN", "protocol_sha256": "0" * 64}), encoding="utf-8")
    assert nbb.lock_check(ROOT, "test_id", str(good))["open"]
    assert nbb.frozen_status(ROOT, str(good))["frozen"] and not nbb.frozen_status(ROOT, None)["frozen"]
    with pytest.raises(nbc.NotebookToolError):
        nbb.lock_check(ROOT, "test", None)


def test_start_eval_refusals(tmp_path):
    models = nbb.baseline_models(["R0"])
    conds = nbb.resolve_conditions(["nominal"])
    plan = nbb.make_plan(models=models, conditions=conds, split="val_v2", maps=MAPS[:1], seeds=[0], n_robots=4,
                         horizon=10)
    assert nbb.start_eval(plan, enabled=False, root=ROOT, out_dir=tmp_path)["결과"].startswith("시작 안 함")

    class PF:
        ok, reasons = False, ["다른 프로젝트 GPU 학습"]
    with pytest.raises(nbc.NotebookToolError, match="다른 프로젝트"):
        nbb.start_eval(plan, enabled=True, root=ROOT, out_dir=tmp_path, preflight_report=PF())
    held = dict(plan, split="test_family", unlock_record=None)
    with pytest.raises(nbc.NotebookToolError, match="보류 집합"):
        nbb.start_eval(held, enabled=True, root=ROOT, out_dir=tmp_path, preflight_report=PF())
    assert not (tmp_path / "plans").exists()


def test_watch_loop_is_bounded():
    calls = []
    n = nbb.watch_loop(lambda: len(calls), lambda s: calls.append(s), refresh_s=0, max_refresh=3, max_seconds=60,
                       done=lambda s: False, sleep=lambda s: None)
    assert n == 3 and calls == [0, 1, 2]
    n2 = nbb.watch_loop(lambda: 1, lambda s: None, max_refresh=10, done=lambda s: True, sleep=lambda s: None)
    assert n2 == 1


def test_status_without_launch(tmp_path):
    plan = nbb.make_plan(models=nbb.baseline_models(["R0"]), conditions=nbb.resolve_conditions(["nominal"]),
                         split="val_v2", maps=MAPS[:1], seeds=[0], n_robots=4, horizon=10)
    st = nbb.eval_status(plan, tmp_path)
    assert st["state"] == "시작 기록 없음" and not st["alive"] and st["total"] == 1
    assert nbb.status_rows(st)[0]["값"] == "시작 기록 없음"
    nbb.request_stop(tmp_path)
    assert nbb.bench_dirs(tmp_path)["stop"].is_file()


# ---------------------------------------------------------------------------------------------- 용량·내보내기
def test_capacity_reads_training_record(tmp_path):
    d = scenario(tmp_path)
    learn = tmp_path / "learn"
    for ts in (7, 8, 9):
        p = learn / "logs" / f"run_m1_s{ts}"
        p.mkdir(parents=True)
        (p / "capacity.json").write_text(json.dumps({"param_ratio_vs_b0": 2.5, "f6_warning": True,
                                                     "planner_calls_per_decision": {"r1_local_window": 1.0},
                                                     "planner_seconds_per_decision": {"r1_local_window": 0.01},
                                                     "throughput_decisions_per_s": 3.0}), encoding="utf-8")
    r = nbb.load_results([d])
    rows = {x["arm"]: x for x in nbb.capacity_rows(r, learn_root=learn)}
    m = rows["M1+M2a"]
    assert m["B0 대비 비"] == "2.5" and m["F6 경고"].startswith("예") and "r1_local_window" in m["계획기 호출/결정(학습)"]
    assert rows["R1"]["학습 가능 파라미터"] == "0" and rows["R1"]["종류"] == "비학습"


def test_export_tables_and_vector_figures(res, tmp_path):
    out = tmp_path / "exports"
    comps = nbb.compare_all(res, reference="R1", n_boot=50)
    w = nbb.export_tables({"t07_paired": nbb.comparison_rows(comps)}, out)
    assert sorted(p.suffix for p in w) == [".csv", ".md"]
    assert nbb.LINK_NOTICE in (out / "t07_paired.md").read_text(encoding="utf-8")
    assert nbb.export_tables({"t07_paired": nbb.comparison_rows(comps)}, out) == []        # 덮어쓰기 꺼짐
    figs = nbb.export_figures({"fig07": lambda: nbb.forest_figure(comps, "nominal", english=True)}, out)
    assert figs and figs[0].read_bytes()[:4] == b"%PDF"
    w2 = nbb.export_tables({"../x": [{"a": 1}]}, out)                                  # 이름은 폴더 밖으로 못 나간다
    assert w2 and all(p.parent == out for p in w2) and "/" not in nbb.slug("../x")
