"""통신 규약 연구 절의 읽기 도구(``sim2d_gen3.nbtools.studies``) 시험.

합성 입력으로 표 행의 형태, 판정 문구의 무변경, 빈 입력 처리, 파일을 쓰지 않음을 확인하고, 저장된 실제 결과가 있으면
판정기 문구가 원문과 같게 옮겨지는지 대조한다(없으면 그 부분은 건너뛴다).
"""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from sim2d_gen3.nbtools import studies as st

ROOT = Path(__file__).resolve().parents[2]


def _tree(path):
    return sorted((p.relative_to(path).as_posix(), p.stat().st_size) for p in Path(path).rglob("*"))


def _summary():
    stats = {"n_maps": 30, "d95_mean": 63.8, "ratio": 0.814, "ci_lo": 0.768, "ci_hi": 0.864, "faster": 27, "slower": 3,
             "censored": 0, "deliv": 98.9, "mb": 3.06}
    ref = dict(stats, ratio=1.0, ci_lo=1.0, ci_hi=1.0, d95_mean=78.3)
    return {"main": {"bcompact": {"pooled": ref, "r1": ref}, "relaydedup": {"pooled": stats, "r1": stats},
                     "newarm": {"pooled": dict(stats, ratio=1.2, ci_lo=1.1, ci_hi=1.3)}},
            "aux": {"loss30": {"bcompact": {"pooled": ref}, "bestrelay": {"pooled": stats}}},
            "meta": {"ref_arm": "bcompact", "main_conditions": {"bcompact": "legacy_rate100_compact"}}}


def test_p1_rows_keep_order_reference_and_unknown_arms():
    rows = st.p1_main_rows(_summary())
    assert [r["팔"] for r in rows] == ["현행 방식(기준)", "이웃 중계+중복 억제", "newarm"]
    assert rows[0]["기준 대비 비"] == "1.000(기준)" and rows[0]["95% 구간"] == "-"
    assert rows[1]["기준 대비 비"] == "0.814" and rows[1]["95% 구간"] == "[0.768, 0.864]" and rows[1]["빠른 지도 / 느린 지도"] == "27 / 3"
    assert len(st.p1_main_rows(_summary(), ["r1", "pooled"])) == 5           # newarm에는 r1이 없다
    aux = st.p1_aux_rows(_summary())
    assert [(r["프로필"], r["팔"]) for r in aux] == [("loss30", "현행 방식(기준)"), ("loss30", "이웃 중계+근접 우선")]
    assert st.p1_conditions(_summary()) == [{"팔": "현행 방식(기준)", "평가 조건 이름": "`legacy_rate100_compact`"}]


def test_p1_figure_and_empty_inputs():
    fig = st.p1_ratio_figure(_summary(), "시험")
    ax = fig.axes[0]
    assert [t.get_text() for t in ax.get_yticklabels()] == ["이웃 중계+중복 억제", "newarm"]
    empty = st.p1_ratio_figure(None, "빈 입력")
    assert empty.axes[0].texts and "없다" in empty.axes[0].texts[0].get_text()
    assert st.p1_main_rows(None) == [] and st.p1_aux_rows({}) == [] and st.p1_conditions(None) == []


def _report():
    cell = {"ratio": 1.0056, "ci_lo": 0.9225, "ci_hi": 1.1019, "faster_maps": 17, "slower_maps": 13, "cens_excess": 0,
            "label": "미입증", "label_final": "미입증"}
    return {"status": "판정 완료", "summary": "G1-S 미통과 / G1-N 미통과",
            "s1a": {"seeds": [0, 1], "models": ["R1", "R1+AB"], "n_maps": 30, "g1s_status": "G1-S 미통과", "g1n_status": "G1-N 미통과",
                    "g1n_fail_cells": [{"profile": "sub_ghz_lowrate", "model": "R1", "baseline": "tcp", "label_final": "미입증"}],
                    "g1s": {"sub_ghz_lowrate": {"tcp": dict(cell, label="미결", censoring_dependent=None)}},
                    "g1n": {"sub_ghz_lowrate": {"R1": {"tcp": cell}}},
                    "descriptive": {"sub_ghz_lowrate": {"H": {"value": 1.44, "ci": [1.32, 1.57]},
                                                        "bcompact": {"util": 0.997, "lat": 113.1, "deliv": 0.546, "comp": 1.0},
                                                        "pooled_vs_bcompact": {"tcp": {"ratio": 0.875, "ci_lo": 0.827, "ci_hi": 0.928}}}}},
            "e0": {"contrasts": {"a4-a0": {"n_maps": 18, "mean": -6.333, "ci_lo": -14.87, "ci_hi": 2.2, "censored_maps": 0,
                                           "label": "미결", "label_final": "미결"}},
                   "hypotheses": {"H4 포기 시간(중계)": "지지(짧을수록 빠름)"},
                   "s3_actions": {"H4 포기 시간(중계)": "설계 A를 구현한다"}}}


def test_s1_rows_copy_the_judge_labels_verbatim():
    rep = _report()
    status = {r["항목"]: r["값"] for r in st.s1_status_rows(rep)}
    assert status["판정 요약"] == "G1-S 미통과 / G1-N 미통과" and status["G1-N 미통과 칸"] == "sub_ghz_lowrate, R1, TCP형 전송: 미입증"
    g1s = st.s1_g1s_rows(rep)
    assert g1s[0]["판정기 표시"] == "미결" and g1s[0]["비교 기준선"] == "TCP형 전송" and g1s[0]["95% 구간"] == "[0.922, 1.102]"
    assert st.s1_g1n_rows(rep)[0]["칸 판정"] == "미입증"
    desc = st.s1_descriptive_rows(rep)[0]
    assert desc["H(현행 / 이상 링크)"] == "1.440" and desc["TCP형 / 현행"].startswith("0.875 [0.827, 0.928]") and desc["DDS형 / 현행"] == "-"
    e0 = st.e0_contrast_rows(rep)[0]
    assert e0["평균(결정)"] == "-6.33" and e0["95% 구간"] == "[-14.87, +2.20]" and e0["판정기 표시"] == "미결"
    hyp = st.e0_hypothesis_rows(rep)
    assert [(r["구분"], r["판정기 출력"]) for r in hyp] == [("가설 판정", "지지(짧을수록 빠름)"), ("S3 행동", "설계 A를 구현한다")]
    for fn in (st.s1_status_rows, st.s1_g1s_rows, st.s1_g1n_rows, st.s1_descriptive_rows, st.e0_contrast_rows, st.e0_hypothesis_rows):
        assert fn(None) == []


def test_saved_s1_report_labels_match_the_document_when_present():
    rep = st.load_s1_report(ROOT)
    if rep is None:
        pytest.skip("outputs/gen3/s1_20261201/analysis/report.json이 없다")
    rows = st.s1_g1s_rows(rep)
    raw = rep["s1a"]["g1s"]
    assert {r["판정기 표시"] for r in rows} == {c["label"] for p in raw.values() for c in p.values()}
    assert len(st.s1_g1n_rows(rep)) == sum(len(b) for m in rep["s1a"]["g1n"].values() for b in m.values())
    assert {r["항목"]: r["값"] for r in st.s1_status_rows(rep)}["판정 요약"] == rep["summary"]


def test_saved_p1_summaries_read_when_present():
    sums = st.load_p1_summaries(ROOT)
    if not any(sums.values()):
        pytest.skip("P1 분석 요약이 없다")
    rows = st.p1_main_rows(sums["시드 0"])
    assert rows and rows[0]["팔"].startswith("현행 방식")
    assert all(r["코드 이름"].startswith("`") for r in rows)


def test_baseline_registry_schema_and_arm_rows():
    reg = st.baseline_registry_rows()
    assert [r["정책 이름"] for r in reg] == ["`delta_crdt`", "`no_map`", "`marble_diff`", "`mocha_pull`", "`shi_ogm_sync`"]
    opts = st.baseline_option_rows(["marble_diff", "no_map"])
    names = [r["옵션"] for r in opts if r["정책 이름"] == "`marble_diff`"]
    assert {"`advert_s`", "`diff_s`", "`scope`"} <= set(names)
    assert [r["옵션"] for r in opts if r["정책 이름"] == "`no_map`"] == ["(옵션 없음)"]
    arms = st.baseline_arm_rows(names=["all_pairs", "no_map", "not_a_policy"])
    assert arms[0]["direct"] is False and arms[1]["지도 표현"] == "none" and arms[0]["팔 식별자"] != arms[1]["팔 식별자"]
    assert arms[2]["팔 식별자"].startswith("계산 불가")


def test_tuning_and_g2_rows_and_s2_folder_discovery(tmp_path, monkeypatch):
    plan = {"split": "train_v2", "seeds": [0, 1], "horizon": 1200, "agents": 16, "checkpoint_decision": 25, "max_censored": 2,
            "maps": [{"map_id": "m1"}], "condition": {"profile": "rate1e4"},
            "methods": {"mocha_pull": {"setting": {"protocol": "e2e_message_arq", "encoding": "compact", "direct": True},
                                       "candidates": [{"fa": "pass"}, {"fa": "boundary"}, {"fa": "excluded"}]}}}
    row = st.tuning_plan_rows(plan)[0]
    assert row["후보 수"] == 3 and row["실행 후보 수"] == 2 and row["방법"] == "MOCHA형"
    assert st.tuning_condition_rows(plan)[0]["값"].startswith("train_v2, 1장")
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(tmp_path / "out"))
    assert st.find_s2_outputs(tmp_path, None)["folder"] is None
    folder = tmp_path / "out" / "s2_20261203"
    folder.mkdir(parents=True)
    (folder / "selection_marble_diff.json").write_text(json.dumps({"method": "marble_diff", "status": "SELECTED", "chosen": "marble_diff_c03",
                                                                   "options": {"advert_s": 10.0}}), encoding="utf-8")
    (folder / "g2_judge.json").write_text(json.dumps({"state": "FAIL", "codes": ["FAIL-DATA"]}), encoding="utf-8")
    before = _tree(tmp_path)
    found = st.find_s2_outputs(tmp_path, None)
    assert found["folder"] == folder and _tree(tmp_path) == before
    sel = st.selection_rows(found["selections"])[0]
    assert sel == {"방법": "MARBLE형", "상태": "SELECTED", "선택 후보": "marble_diff_c03", "옵션": "advert_s=10.0"}
    assert st.g2_result_rows(found["judge"]) == [{"항목": "state", "판정기 출력": "FAIL"}, {"항목": "codes", "판정기 출력": '["FAIL-DATA"]'}]
    assert st.g2_result_rows(None) == []


def test_frozen_tuning_plan_is_read_through_the_public_loader():
    mod = st.load_tuning_plan_module(ROOT)
    plan = mod.load_tuning_plan()
    counts = {r["정책 이름"]: r["후보 수"] for r in st.tuning_plan_rows(plan)}
    assert counts == {"`delta_crdt`": 15, "`marble_diff`": 18, "`mocha_pull`": 18, "`neighbor_relay_syncb`": 9, "`shi_ogm_sync`": 18}


def test_hybrid_status_follows_the_share_policy_list(monkeypatch):
    from sim2d_gen3 import share
    out = st.hybrid_status()
    assert out["policy"] == "hybrid_rah" and out["registered"] == ("hybrid_rah" in share.SHARE_POLICIES)
    monkeypatch.setattr(share, "SHARE_POLICIES", tuple(p for p in share.SHARE_POLICIES if p != "hybrid_rah"))
    assert st.hybrid_status()["registered"] is False


def test_real_report_rows_order_and_missing(tmp_path):
    entry = {"n_runs": 15, "delivery_ratio": {"mean": 1.0, "sd": 0.0}, "latency_mean_s": None,
             "latency_p95_s": {"mean": 0.08, "sd": 0.01}, "throughput_bps": {"mean": 67618.0, "sd": 5388.0},
             "wire_to_app_ratio": {"mean": 1.6, "sd": 0.05}}
    rep = {"all": {"nominal|dds_reliable": entry, "nominal|quic": entry, "nominal|sim:e2e_message_arq": entry, "loss30|quic": entry}}
    rows = st.real_report_rows(rep)
    assert [(r["조건"], r["스택"].split(" `")[0]) for r in rows] == [
        ("nominal", "시뮬레이터 전송 계층"), ("nominal", "QUIC(aioquic)"), ("nominal", "DDS(cyclonedds)"), ("loss30", "QUIC(aioquic)")]
    assert rows[0]["평균 지연 s"] == "-" and rows[0]["전달 비율"] == "1.000 ± 0.000"
    assert st.real_report_rows(rep, "busiest_sender") == [] and st.real_report_rows(None) == []
    assert all(r["있음"] == "있음" for r in st.real_harness_rows(ROOT))
    assert st.real_harness_rows(tmp_path)[0]["있음"] == "없음"


def test_bundle_manifest_check_and_clone_rows(tmp_path):
    base = tmp_path / st.MAP_BUNDLE_REL
    base.mkdir(parents=True)
    (base / "a.json").write_bytes(b"x\r\n")
    (base / "b.json").write_bytes(b"y\n")
    manifest = {"files": {"a.json": hashlib.sha256(b"x\r\n").hexdigest(), "b.json": hashlib.sha256(b"y\r\n").hexdigest(),
                          "c.json": "0" * 64}}
    (base / "bundle_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    out = st.bundle_manifest_mismatches(tmp_path)
    assert out["files"] == 3 and out["mismatched"] == ["b.json"] and out["missing"] == ["c.json"]
    rows = {r["항목"]: r["값"] for r in st.clone_check_rows(tmp_path)}
    assert rows["지도 번들 원시 바이트 해시"].startswith("불일치 1개") and rows["프로젝트 루트 판정 파일"].startswith("없음")
    assert st.bundle_manifest_mismatches(tmp_path / "none")["manifest"] is False


def test_s3_tuning_eval_and_demo_helpers(tmp_path, monkeypatch):
    import numpy as np
    from sim2d_gen3.nbtools import simulate as nbs
    prereg = {
        "phase": 2,
        "evaluation": {"maps": {"ids": ["m1", "m2"]}, "seeds": [0, 1, 2]},
        "phase2_freeze": {
            "arm_source_sha256": "a" * 64,
            "harness_sha256": "b" * 64,
            "source_sha256": "c" * 64,
            "selected": {
                "status": "SELECTED",
                "H": {"candidate": "H10", "share_options": {"window": 3, "stall_floor_s": 10.0}},
                "TCP": {"candidate": "TCP08", "protocol_params": {"tcp_max_rto_s": 10.0},
                        "note": "규격 권고 밖 조정"},
                "DDS": {"candidate": "DDS00", "protocol_params": {"heartbeat_s": 3.0}},
                "E2E": {"candidate": "E2E01", "protocol_params": {"ack_timeout_s": 10.0, "max_retries": 9}},
            },
            "plans": {"eval": {"split": "val_v2", "maps": ["m1", "m2"], "shards": [{"priority": 1}, {"priority": 2}]}},
        },
    }
    tune_rep = {
        "methods": {
            m: {
                "chosen": f"{m}00",
                "c_star": f"{m}01",
                "band": [f"{m}00", f"{m}01"],
                "value": {"k": 1},
                "table": {
                    f"{m}00": {"state": "feasible", "score": 0.92, "se": 0.01, "bapp25_norm": 0.99, "bctrl25_norm": 0.0, "censored": 0},
                    f"{m}01": {"state": "feasible", "score": 0.91, "se": 0.0, "bapp25_norm": 1.02, "bctrl25_norm": 0.0, "censored": 0},
                },
            }
            for m in ("H", "TCP", "DDS", "E2E")
        }
    }
    tune_rep["methods"]["H"]["chosen"] = "H10"
    tune_rep["methods"]["H"]["table"]["H10"] = {"state": "feasible", "score": 0.915, "se": 0.01, "bapp25_norm": 0.99, "bctrl25_norm": 0.06, "censored": 0}
    tune_rep["methods"]["TCP"]["chosen"] = "TCP08"
    tune_rep["methods"]["TCP"]["table"]["TCP08"] = {"state": "feasible", "score": 0.94, "se": 0.01, "bapp25_norm": 0.99, "bctrl25_norm": 0.0, "censored": 0}
    tune_rep["methods"]["E2E"]["chosen"] = "E2E01"
    tune_rep["methods"]["E2E"]["table"]["E2E01"] = {"state": "feasible", "score": 0.97, "se": 0.01, "bapp25_norm": 0.99, "bctrl25_norm": 0.0, "censored": 0}

    sel_rows = st.s3_selected_rows(prereg, tune_rep)
    assert [r["선택 후보"] for r in sel_rows] == ["H10", "TCP08", "DDS00", "E2E01"]
    assert sel_rows[1]["비고"] == "규격 권고 밖 조정"
    assert st.s3_selected_rows(None, None) == []
    crows = st.s3_candidate_rows(tune_rep, "H")
    assert any(r["후보"] == "H10" and "선택" in r["선택"] for r in crows)
    frows = {r["항목"]: r["값"] for r in st.s3_eval_freeze_rows(prereg)}
    assert frows["사전등록 단계(phase)"] == 2 and "P1:1, P2:1" in frows["동결 평가 조각 수"]
    fig = st.s3_tune_score_figure(tune_rep)
    assert len(fig.axes) == 4
    empty_fig = st.s3_tune_score_figure(None)
    assert empty_fig.axes and empty_fig.axes[0].texts

    out_root = tmp_path / "gen3_out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out_root))
    assert st.find_s3_eval_decision(tmp_path)["decision"] is None
    assert st.load_s3_demo(tmp_path) is None
    demo_dir = out_root / st.S3_DEMO_REL
    pb_dir = demo_dir / "playback"
    pb_dir.mkdir(parents=True)
    rec = {
        "meta": {
            "model": {"label": "H(H10) [rate1e4]"},
            "episode": {"max_decisions": 1200},
            "result": {
                "d95": 60, "censored": False, "coverage": 0.96,
                "gen2": {
                    "transport": {"app_bytes_generated": 500000, "app_bytes_delivered": 450000, "latency_mean_s": 1.25},
                    "share": {"relay_fraction": 0.75, "mode_switches": 2, "stall_abandons": 1, "rho_hat_max": 2.16},
                },
            },
        },
        "arrays": {"hybrid_mode": np.array([[1, 0, 1], [1, 1, 0], [0, 0, 1]], dtype=np.int8)},
    }
    nbs.save_record(pb_dir / "rate1e4__H", rec)
    (demo_dir / "manifest.json").write_text(json.dumps({
        "entries": [{"profile": "rate1e4", "arm": "H", "arm_label": "H(H10)", "file_stem": "rate1e4__H"}]
    }), encoding="utf-8")
    before = _tree(tmp_path)
    demo = st.load_s3_demo(tmp_path)
    assert _tree(tmp_path) == before and demo is not None
    srows = st.s3_demo_summary_rows(demo)
    assert len(srows) == 1 and srows[0]["D95"] == 60 and srows[0]["중계 모드 비율"] == "0.750"
    mfig = st.s3_hybrid_mode_figure(rec)
    assert len(mfig.axes) == 2
    no_hm_fig = st.s3_hybrid_mode_figure({"meta": {}, "arrays": {}})
    assert no_hm_fig.axes and no_hm_fig.axes[0].texts


def _md_section_table(md_text, start, end):
    body = md_text.split(start, 1)[1].split(end, 1)[0]
    rows = [ln for ln in body.splitlines() if ln.startswith("|")]
    return [tuple(c.strip() for c in ln.strip().strip("|").split("|")) for ln in rows[2:]]


def test_s4_prereg_readers_follow_the_spec_json(tmp_path, monkeypatch):
    prereg = st.load_s4_prereg(ROOT)
    if prereg is None:
        pytest.skip("S4 사전등록 사양 JSON이 없다")
    status = {r["항목"]: r["값"] for r in st.s4_status_rows(prereg)}
    assert status["단계(phase)"] == prereg["phase"]
    # 2단계 동결(2026-12-12 기록): 값이 있는 키를 JSON 순서대로 적는다. 비우면 "동결 전"이다
    filled = [k for k, v in (prereg.get("phase2_freeze") or {}).items() if v not in (None, {}, [])]
    assert "plans" in filled and status["2단계 동결"] == "기록됨: " + ", ".join(filled)
    unfrozen = copy.deepcopy(prereg)
    unfrozen["phase2_freeze"] = {k: None for k in unfrozen.get("phase2_freeze") or {}}
    assert {r["항목"]: r["값"] for r in st.s4_status_rows(unfrozen)}["2단계 동결"] == "동결 전"
    assert [r["모듈"][0] for r in st.s4_module_rows(prereg)] == ["L", "B"]          # v1.1: G는 평가 설계에서 뺐다
    assert st.S4_EVAL_MODULE_ORDER == ("L", "B") and st.S4_MODULE_ORDER == ("L", "G", "B")   # 후자는 목업 기록 읽기용
    fac = st.s4_factorial_rows(prereg)
    assert [r["팔"] for r in fac] == list(st.S4_FACTORIAL_ORDER) == ["H38", "H37", "H-L", "H-B"]
    assert all("G" not in r for r in fac) and all(r["L"] in ("on", "off") for r in fac)
    assert [(r["L"], r["B"]) for r in fac] == [("on", "on"), ("off", "off"), ("on", "off"), ("off", "on")]
    assert fac[1]["H10 옵션에 더하는 키"] == "없음(S3 H와 같음)"            # H37은 S3 H와 같은 옵션이다
    assert all(not r["역할"].startswith(("proposal", "add-one")) for r in fac)   # 역할 문구는 한국어 라벨로 옮긴다
    g4 = st.s4_g4_rows(prereg)
    assert [r["칸 수"] for r in g4] == [1, 4, 2, 14, 21, 14, 13] and sum(r["칸 수"] for r in g4) == prereg["g4"]["cell_count"]["total"] == 69
    assert [k for k, _, _ in st.S4_G4_PARTS] == ["a_gain", "b_L", "b_B", "c_bytes", "d_no_regression", "d_censoring", "e_misfire"]
    assert "FAIL-MOD-G" not in {c for _, _, c in st.S4_G4_PARTS}
    assert all(r["통과 조건"].strip("`") == prereg["g4"][k]["rule"] for r, (k, _, _) in zip(g4, st.S4_G4_PARTS))
    assert [r["실패 코드"] for r in g4] == [c for _, _, c in st.S4_G4_PARTS]
    assert all("H-LG" not in r["칸"] for r in g4) and "H-L)" in g4[2]["칸"]
    assert len(st.s4_comparator_rows(prereg)) == 13
    assert [r["판정"] for r in st.s4_verdict_rows(prereg)] == ["G4", "G3r", "G2r"]
    assert st.s4_scale_rows(prereg)[-1]["벽시계(시간)"] == f"약 {prereg['scale']['total_h']}"
    assert st.s4_status_rows(None) == [] and st.s4_module_rows(None) == [] and st.s4_g4_rows(None) == []
    # 선행 연구 경계 행: 사양 JSON novelty_boundary의 확인 날짜와 원문 없는 미확인 문헌(괄호 앞 이름)을 그대로 읽는다
    nb = prereg["novelty_boundary"]
    unverified = [str(x).split(" (")[0] for k in ("novelty_1", "novelty_2")
                  for x in (nb.get(k) or {}).get("unverified_no_local_text") or []]
    assert unverified == []        # 2026-12-15: STAR 정식 학회본 확인으로 원문 없는 문헌이 남지 않았다(v1.3 감사 후속)
    assert status["선행 연구 경계"] == f"로컬 원문 확인({nb['checked_on']}), 사전등록 2절. 미확인 항목 없음"
    one_left = copy.deepcopy(prereg)
    one_left["novelty_boundary"].setdefault("novelty_1", {})["unverified_no_local_text"] = ["STAR (가상의 미확인 예)"]
    assert {r["항목"]: r["값"] for r in st.s4_status_rows(one_left)}["선행 연구 경계"].endswith("원문 없어 미확인: STAR")
    no_nb = {k: v for k, v in prereg.items() if k != "novelty_boundary"}
    assert {r["항목"]: r["값"] for r in st.s4_status_rows(no_nb)}["선행 연구 경계"].startswith("미확인(")
    all_checked = copy.deepcopy(prereg)
    for k in ("novelty_1", "novelty_2"):
        (all_checked["novelty_boundary"].get(k) or {}).pop("unverified_no_local_text", None)
    assert {r["항목"]: r["값"] for r in st.s4_status_rows(all_checked)}["선행 연구 경계"].endswith("미확인 항목 없음")

    md = (ROOT / st.S4_PREREG_MD_REL).read_text(encoding="utf-8")
    assert _md_section_table(md, "## 11.", "## 12.") == [tuple(x) for x in st.S4_PRE_EXPECTATIONS]
    pi_items = [ln for ln in md.split("## 15.", 1)[1].split("## 16.", 1)[0].splitlines() if ln[:2].rstrip(".").isdigit()]
    assert len(pi_items) == len(st.S4_PI_DECISIONS) == len(st.s4_pi_decision_rows()) == len(prereg["decisions"]["items"]) == 8
    assert "G" in st.S4_PI_DECISIONS[6][0] and "제외" in st.S4_PI_DECISIONS[6][0]      # 결정 7(2026-12-12)
    assert "9.7" in st.S4_PI_DECISIONS[7][0] and "H37" in st.S4_PI_DECISIONS[7][1]     # 결정 8(2026-12-15, v1.3)
    assert [r["모듈"][0] for r in st.s4_module_contribution_rows(prereg)] == ["L", "B"]

    out_root = tmp_path / "gen3_out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out_root))
    before = _tree(tmp_path)
    found = st.find_s4_eval_report(tmp_path)
    assert found["report"] is None and _tree(tmp_path) == before
    assert [r["첫 줄"] for r in st.s4_first_line_rows(None)] == ["평가 전"] * 3
    assert {r["D95r 기여"] for r in st.s4_module_contribution_rows(prereg)} == {"평가 전"}

    rep_dir = out_root / "s4_eval_20270101" / "analysis"
    rep_dir.mkdir(parents=True)
    (rep_dir / st.S4_REPORT_NAME).write_text(json.dumps({
        "first_lines": ["G4: PASS ()", "G3r: FAIL (FAIL-NEG)"],
        "module_summary": {"L": {"d95r": "ME_L 0.95 [0.91, 0.99]"}}}), encoding="utf-8")
    found = st.find_s4_eval_report(tmp_path)
    assert found["file"] == rep_dir / st.S4_REPORT_NAME
    lines = {r["판정"]: r["첫 줄"] for r in st.s4_first_line_rows(found["report"])}
    assert lines == {"G4": "`G4: PASS ()`", "G3r": "`G3r: FAIL (FAIL-NEG)`", "G2r": "보고에 없음"}
    contrib = st.s4_module_contribution_rows(prereg, found["report"])
    assert contrib[0]["D95r 기여"] == "ME_L 0.95 [0.91, 0.99]" and contrib[0]["바이트 기여"] == "보고에 없음"


def test_s4_impl_status_reads_files_and_options(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "hybrid_status", lambda: {"policy": "hybrid_rah", "registered": True,
                                                       "options": ["mod_loss", "window"]})
    stt = st.s4_impl_status(tmp_path)
    assert set(stt["files"]) == set(st.S4_IMPL_FILES) and not any(stt["files"].values())
    assert stt["options"] == {"mod_loss": True, "mod_reach": False, "mod_budget": False} and not stt["implemented"]
    rows = st.s4_impl_rows(stt)
    assert len(rows) == len(st.S4_IMPL_FILES) + 3 and rows[-3]["상태"] == "등록됨"
    assert len(st.s4_mockup_plan_rows()) == len(st.S4_MOCKUP_PLAN)


def test_s4_mockup_readers_tables_and_timeline(tmp_path, monkeypatch):
    out_root = tmp_path / "gen3_out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out_root))
    assert st.load_s4_mockup(tmp_path) is None and st.s4_mockup_metric_rows(None) == []
    base = out_root / st.S4_MOCKUP_REL
    (base / "episodes").mkdir(parents=True)
    conds, arms = ["loss30", "rate1e4"], ["H37", "H-L"]
    episodes = []
    for c in conds:
        for k, a in enumerate(arms):
            rec = {"d95r": 60 - 3 * k, "censored": False, "app_bytes_generated": 2e6 * (1 + k),
                   "delivery_fraction": 0.9, "relay_fraction": 0.5 * k, "mode_switches": k,
                   "reason_fraction": {"start": 1.0 - 0.7 * k, "loss": 0.7 * k},
                   "timeline": {"segments": [[[0.0, "D", "start"], [30.0, "R", "loss"]], [[0.0, "D", "start"]]],
                                "end_t": 100.0}}
            (base / "episodes" / f"{c}__{a}.json").write_text(json.dumps({"record": rec}), encoding="utf-8")
            episodes.append({**{x: rec[x] for x in ("d95r", "censored", "app_bytes_generated", "delivery_fraction",
                                                    "relay_fraction", "mode_switches", "reason_fraction")},
                             "condition": c, "arm": a, "episode_file": f"episodes/{c}__{a}.json",
                             "module_counts": {"L": {"latch_count": 3 * k, "unlatch_count": k}}})
    ratios = {"add_one": {"L": {"loss30": 0.95, "rate1e4": 1.0, "pooled": 0.97, "arms": "H-L : H37"}}}
    synthetic = {"loss": {"rows": [{"t": 0.0, "f_D": None, "q_1": 0.3, "mode": "D", "latched": False, "event": None},
                                   {"t": 5.0, "f_D": 0.3, "q_1": 0.3, "mode": "R", "latched": True, "event": "latch"},
                                   {"t": 10.0, "f_D": 0.3, "q_1": 0.3, "mode": "R", "latched": True, "event": None},
                                   {"t": 15.0, "f_D": 0.0, "q_1": 0.0, "mode": "R", "latched": True, "event": None}]},
                 "reach": {"rows": [{"scenario": "line", "robot": 0, "kappa": 0.25, "mode": "R"}]},
                 "budget": {"rows": [{"t": float(t), "A": 1000 * (t + 1), "S": 900 * (t + 1), "limit": 1.0,
                                     "sent": [["protected", 800]], "deferred": [["summary", 104]] if t == 4 else []}
                                    for t in range(6)]}}
    (base / "mockup_summary.json").write_text(json.dumps({
        "notice": "시연용, 판정 아님", "conditions": conds, "arms": arms, "horizon": 1200, "map_id": "m0", "seed": 0,
        "split": "train_v2", "module_values": {"loss_phi_hi": 0.15}, "commits": ["abcdef0123"], "episodes": episodes,
        "ratios": {"d95r": ratios}, "synthetic": synthetic}), encoding="utf-8")
    before = _tree(tmp_path)
    mock = st.load_s4_mockup(tmp_path)
    assert _tree(tmp_path) == before and len(mock["episodes"]) == 4
    info = {r["항목"]: r["값"] for r in st.s4_mockup_info_rows(mock)}
    assert info["에피소드"] == "2팔 x 2조건 = 4" and info["코드 커밋"] == "`abcdef0`"
    d95 = st.s4_mockup_metric_rows(mock, "d95r")
    assert [r["팔"] for r in d95] == arms and d95[1]["켠 모듈"] == "L" and d95[1]["30% 손실"] == "57"
    assert st.s4_mockup_metric_rows(mock, "bytes")[1]["10 kbit/s"] == "4.00"
    with pytest.raises(ValueError):
        st.s4_mockup_metric_rows(mock, "nope")
    rat = st.s4_mockup_ratio_rows(mock, "d95r")
    assert rat[0]["30% 손실"] == "0.950" and rat[0]["풀링"] == "0.970" and rat[1]["풀링"] == "-"
    mod = st.s4_mockup_module_rows(mock, "H-L")
    assert mod[0]["L 걸쇠/해제"] == "3/1" and mod[0]["모드 사유(로봇-초 비율)"].startswith("L 손실 걸쇠 70%")
    fig = st.s4_mockup_mode_figure(mock["episodes"][("loss30", "H-L")])
    assert len(fig.axes) == 2 and len(st.s4_mockup_mode_figure(None).axes) == 1
    assert [r["사건"] for r in st.s4_synthetic_loss_rows(mock)] == ["-", "latch", "-"]
    assert st.s4_synthetic_reach_rows(mock)[0]["로봇 0"] == "κ 0.25 → R"
    assert [r["시각(s)"] for r in st.s4_synthetic_budget_rows(mock)] == ["0", "1", "4"]


def _g2r_report():
    def cell(point, ok, **kw):
        return {"point": point, "ci": [point - 0.05, point + 0.05], "p_sup": 1e-5, "p_ni": 1e-5, "p_worse": 1.0,
                "label": "5% 이상 빠름", "censor_dependent": False, "remark": None, "pass": ok, **kw}
    sup = {b: dict(cell(0.8 + 0.02 * i, True), per_policy={"R1": {"point": 0.81}, "R1+AB": {"point": 0.79}})
           for i, b in enumerate(st.S4_G2R_BASELINES)}
    no_harm, know, cens, bcens = {}, {}, {}, {}
    for cond in ("rate1e4", "sub_ghz_lowrate"):
        for b in st.S4_G2R_BASELINES:
            for p in st.S4_POLICY_ORDER:
                bad_nh = cond == "sub_ghz_lowrate" and b == "MO" and p in ("R1", "pooled")
                no_harm[f"{cond}|{b}|{p}"] = cell(1.03 if bad_nh else 0.9, not bad_nh,
                                                  remark="검열 의존" if bad_nh else None)
                bad_k = cond == "sub_ghz_lowrate"
                know[f"{cond}|{b}|{p}"] = {"point": 0.3 if bad_k else 1.4, "ci": [0.25, 0.35] if bad_k else [1.3, 1.5],
                                           "p_kni": 1.0 if bad_k else 1e-4, "pass": not bad_k}
            for p in ("R1", "R1+AB"):
                cens[f"{cond}|{b}|{p}"] = {"c_H37": 0.0, "c_B": 0.0, "pass": True}
                bcens[f"{cond}|{b}|{p}"] = {"c_B": 0.0, "pass": True}
    xchg = {b: {"num": 60, "den": 100, "rate": 0.6, "pass": True} for b in st.S4_G2R_BASELINES}
    sec = {f"sub_ghz_lowrate|{b}": cell(0.8, True) for b in st.S4_G2R_BASELINES}
    arms = {a: {c: {"pooled": {"d95": 60.0 + i, "k25": 0.2, "bapp": 2e6, "bapp25": 1e6, "censored": 0.0}}
                for c in ("sub_ghz_lowrate", "rate1e4")} for i, a in enumerate(st.S4_G2R_ARMS)}
    return {"first_lines": ["G2r: FAIL (FAIL-NEG, FAIL-KNOW) [시험]"], "route": "g2r_h37", "b": 10000,
            "resample_sha256": "ab" * 32, "errors": [], "statement_scope": "시험 범위", "arms": arms,
            "gates": {"G2r": {"state": "FAIL", "codes": ["FAIL-NEG", "FAIL-KNOW"], "first_line": "G2r: FAIL (시험)",
                              "proposed_arm": "H37", "individual_statements": ["MB", "MO"],
                              "cells": {"superiority": sup, "no_harm": no_harm, "censoring": cens, "knowledge": know,
                                        "baseline_censoring": bcens, "exchange": xchg},
                              "secondary": {"cells": sec, "rejected": ["sub_ghz_lowrate|MB"], "gating": False}}}}


def test_s4_g2r_result_tables_and_figure():
    rep = _g2r_report()
    summary = st.s4_g2r_summary_rows(rep)
    assert [r["판정 부분"] for r in summary] == [label for _, label, _ in st.S4_G2R_KINDS]
    by = {r["판정 부분"]: r for r in summary}
    assert by["무해 (D95)"]["칸 수"] == 24 and by["무해 (D95)"]["실패"] == 2 and by["무해 (D95)"]["결과"] == "FAIL-NEG"
    assert by["최저 로봇 지식 K25"]["실패"] == 12 and by["최저 로봇 지식 K25"]["결과"] == "FAIL-KNOW"
    assert {r["결과"] for r in summary if r["결과"] != "통과"} == set(rep["gates"]["G2r"]["codes"])
    # 사양 JSON이 있으면 그 규칙 문자열을 그대로 쓴다
    spec = {"g2r": {"knowledge": {"rule": "p_kni(0.95) <= 0.025"}, "exchange": {"threshold": 0.5}}}
    by_spec = {r["판정 부분"]: r for r in st.s4_g2r_summary_rows(rep, spec)}
    assert by_spec["최저 로봇 지식 K25"]["통과 조건"] == "`p_kni(0.95) <= 0.025`"
    assert by_spec["교환 완료율 (10 kbit/s)"]["통과 조건"] == "`완료율 ≥ 0.5 (기준선마다)`"
    sup = st.s4_g2r_superiority_rows(rep)
    assert [r["기준선"] for r in sup] == [st.s4_arm_label(b) for b in st.S4_G2R_BASELINES]
    assert sup[0]["비 (풀링)"] == "0.800" and sup[0]["p_sup"] == "<0.0001" and sup[0]["R1 비"] == "0.810"
    assert sup[0]["평균 D95 (H37 / 기준선)"] == "60.0 / 61.0"
    assert [r["개별 우위 문장"] for r in sup] == ["있음(Holm)", "있음(Holm)", "없음", "없음"]
    nh = st.s4_g2r_failed_rows(rep, "no_harm")
    assert [(r["조건"], r["기준선"], r["정책"]) for r in nh] == [("sub-GHz", "MO (MOCHA형)", "R1"),
                                                                ("sub-GHz", "MO (MOCHA형)", "풀링")]
    assert nh[0]["비고"] == "검열 의존" and nh[0]["비"] == "1.030"
    assert len(st.s4_g2r_failed_rows(rep, "knowledge")) == 12
    with pytest.raises(ValueError):
        st.s4_g2r_failed_rows(rep, "censoring")
    mat = st.s4_g2r_matrix_rows(rep, "knowledge")
    assert [r["조건"] for r in mat] == ["10 kbit/s", "sub-GHz"]                  # S3_COND_ORDER 순서
    assert mat[0]["MB (MARBLE형)"] == "1.400" and mat[1]["SH (Shi형)"] == "0.300 (실패)"
    assert st.s4_g2r_matrix_rows(rep, "no_harm")[1]["MO (MOCHA형)"] == "1.030 (실패)"
    secr = st.s4_g2r_secondary_rows(rep)
    assert [r["Holm"] for r in secr] == ["기각(H37이 빠름)", "미결", "미결", "미결"]
    assert st.s4_g2r_exchange_rows(rep)[0] == {"기준선": "MB (MARBLE형)", "분자": "60", "분모": "100", "완료율": "0.600",
                                                "통과 (≥ 0.50)": "통과"}
    d95 = st.s4_arm_metric_rows(rep, "d95")
    assert [r["조건"] for r in d95] == ["10 kbit/s", "sub-GHz"] and list(d95[0])[1:] == [st.s4_arm_label(a) for a in st.S4_G2R_ARMS]
    assert st.s4_arm_metric_rows(rep, "bapp")[0]["H37 (S3 RAH)"] == "2.00"
    with pytest.raises(ValueError):
        st.s4_arm_metric_rows(rep, "nope")
    status = {r["항목"]: r["값"] for r in st.s4_g2r_status_rows(rep)}
    assert status["실패 코드"] == "FAIL-NEG, FAIL-KNOW" and status["제안 팔"] == "H37 (S3 RAH)"
    fig = st.s4_g2r_ratio_figure(rep)
    assert len(fig.axes) == 2
    assert [t.get_text() for t in fig.axes[1].get_yticklabels()] == ["10 kbit/s", "sub-GHz"]
    # 빈 입력
    assert st.s4_g2r_summary_rows(None) == [] and st.s4_g2r_superiority_rows({}) == [] and st.s4_g2r_status_rows(None) == []
    assert st.s4_g2r_matrix_rows(None) == [] and st.s4_g2r_secondary_rows(None) == [] and st.s4_arm_metric_rows(None) == []
    empty = st.s4_g2r_ratio_figure(None)
    assert len(empty.axes) == 1 and "없다" in empty.axes[0].texts[0].get_text()


def test_s4_g2r_tables_match_the_saved_report():
    found = st.find_s4_eval_report(ROOT, st.S4_EVAL_REL)
    rep = found["report"]
    if rep is None:
        pytest.skip("저장된 S4 판정 보고가 없다")
    g = rep["gates"]["G2r"]
    summary = st.s4_g2r_summary_rows(rep, st.load_s4_prereg(ROOT))
    assert sum(r["칸 수"] for r in summary if r["판정 부분"] != "교환 완료율 (10 kbit/s)") == rep["cell_counts"]["G2r"]
    assert [r["결과"] for r in summary if r["결과"] != "통과"] == [c for _, _, c in st.S4_G2R_KINDS if c in g["codes"]]
    assert len(st.s4_g2r_failed_rows(rep, "no_harm")) + len(st.s4_g2r_failed_rows(rep, "knowledge")) == sum(
        1 for k in ("no_harm", "knowledge") for v in g["cells"][k].values() if not v["pass"])
    rejected = [r for r in st.s4_g2r_secondary_rows(rep) if r["Holm"].startswith("기각")]
    assert len(rejected) == len(g["secondary"]["rejected"])


def _scene_prereg(split="val_v2"):
    custom = {f"s4e_{a}_{s}": {"profile": c, "share": "x", "protocol": "tcp_like"}
              for a in ("H37", "MB") for c, s in (("rate1e4", "r4"), ("sub_ghz_lowrate", "sg"))}
    return {"evaluation": {"seeds": [5, 6]},
            "phase2_freeze": {"plans": {"eval": {"split": split, "maps": ["m0", "m1"], "custom_conditions": custom}}}}


def test_s4_scene_plan_and_scene_tables():
    import numpy as np

    plan = st.s4_scene_plan(_scene_prereg(), ("rate1e4", "sub_ghz_lowrate"), ("H37", "MB", "DC"))
    assert (plan["split"], plan["map_id"], plan["seed"], plan["policy"]) == ("val_v2", "m0", 5, "R1")
    assert [e["file_stem"] for e in plan["entries"]] == ["rate1e4__H37", "rate1e4__MB", "sub_ghz_lowrate__H37",
                                                         "sub_ghz_lowrate__MB"]
    assert plan["missing"] == ["s4e_DC_r4", "s4e_DC_sg"] and plan["entries"][0]["condition_name"] == "s4e_H37_r4"
    with pytest.raises(ValueError):
        st.s4_scene_plan(_scene_prereg("test_id"))
    bad = _scene_prereg()
    bad["phase2_freeze"]["plans"]["eval"]["custom_conditions"]["s4e_H37_r4"]["profile"] = "loss30"
    with pytest.raises(ValueError):
        st.s4_scene_plan(bad, ("rate1e4",), ("H37",))
    assert st.s4_scene_plan(None)["entries"] == []

    n_dec = 40
    bc = np.tile(np.linspace(0.0, 0.8, n_dec + 1)[:, None], (1, 3)).astype(np.float32)
    bc[:, 1] *= 0.5                      # 로봇 1이 가장 적게 안다
    bc[:, 2] = 0.0                       # 로봇 2는 꺼져 있어 최솟값에서 빠진다
    active = np.ones_like(bc, dtype=bool)
    active[:, 2] = False
    rec = {"meta": {"episode": {"max_decisions": 1200},
                    "result": {"d95": n_dec, "censored": False,
                               "gen2": {"transport": {"app_bytes_generated": 2e6, "app_bytes_delivered": 1.5e6}}}},
           "arrays": {"belief_cov": bc, "active": active, "coverage": np.linspace(0.1, 0.95, n_dec)}}
    assert st.s4_scene_k25(rec) == pytest.approx(float(bc[25, 1]))
    assert st.s4_scene_k25(rec, 999) == pytest.approx(float(bc[-1, 1])) and st.s4_scene_k25({}) is None
    rows = st.s4_scene_summary_rows(plan, {"rate1e4__H37": rec})
    assert rows[0]["D95"] == n_dec and rows[0]["전달 %"] == "75.0" and rows[0]["생성 응용 MB"] == "2.00"
    assert rows[0]["25결정 팀 탐색률"] == f"{float(np.linspace(0.1, 0.95, n_dec)[24]):.3f}"
    assert rows[1]["D95"] == "기록 없음"
    fig = st.s4_scene_knowledge_figure(plan, {"rate1e4__H37": rec, "rate1e4__MB": rec}, "rate1e4")
    assert len(fig.axes) == 2 and len(fig.axes[1].lines) == 3          # 두 팔의 곡선 + 25결정 세로선
    assert len(st.s4_scene_knowledge_figure(plan, {}, "rate1e4").axes) == 1


def test_s3_section12_comparison_tables_and_figures(tmp_path, monkeypatch):
    import numpy as np

    out_root = tmp_path / "gen3_out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out_root))
    docs_dir = tmp_path / "docs" / "research" / "proposal"
    docs_dir.mkdir(parents=True)
    prereg = {
        "phase": 2,
        "evaluation": {"horizon": 1200, "maps": {"ids": ["m1"]}, "seeds": [0]},
        "phase2_freeze": {
            "plans": {
                "eval": {
                    "split": "val_v2",
                    "shards": [
                        {"shard": "s3e_H_r4_s0", "arm": "H", "conditions": ["s3e_H_r4"]},
                        {"shard": "s3e_CUR_r4_s0", "arm": "CUR", "conditions": ["s3e_CUR_r4"]},
                    ],
                }
            }
        },
    }
    (docs_dir / "20261202_s3_prereg.json").write_text(json.dumps(prereg), encoding="utf-8")

    # Empty state: returns empty records without writing anything
    before_empty = _tree(tmp_path)
    empty_bundle = st.load_s3_comparison_bundle(tmp_path)
    assert empty_bundle["records"] == [] and _tree(tmp_path) == before_empty
    assert len(st.s3_cmp_single_figures(empty_bundle)) == 8
    assert st.s3_cmp_dashboard_figure(empty_bundle).axes

    def _row(lp, d95, app_b, b25, k25, trav):
        return {
            "link_profile": lp, "map_id": "m1", "seed": 0, "d95": d95, "censored": False, "coverage": 0.96,
            "collisions": 120,
            "gen2": {
                "overlap_ratio": 0.14,
                "travel": {"distance_cells": trav, "distance_cells_total": sum(trav)},
                "checkpoints": {"25": {"min_robot_knowledge": k25, "app_bytes_generated": b25, "control_app_bytes": 40_000}},
                "transport": {"app_bytes_generated": app_b, "app_bytes_delivered": app_b,
                              "bytes_attempted": int(app_b * 2.1), "latency_mean_s": 0.4},
                "share": {"relay_fraction": 0.5, "mode_switches": 3},
            },
        }

    # Populate synthetic tune shards -> loads tune split before g3_report.json exists
    for sh, d_r4, d_w5, b in (("s3t_H10", 52, 34, 2_100_000), ("s3t_CUR", 65, 35, 2_300_000)):
        udir = out_root / "s3_tune_20261204" / sh / "results" / "units"
        udir.mkdir(parents=True)
        rows = [
            _row("rate1e4", d_r4, b, 1_100_000, 0.36, [300, 320, 310, 290]),
            _row("wifi5_office", d_w5, b, 1_100_000, 0.42, [280, 290, 275, 285]),
        ]
        (udir / "u0.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    before_tune = _tree(tmp_path)
    tb = st.load_s3_comparison_bundle(tmp_path)
    assert _tree(tmp_path) == before_tune
    assert tb["stage"] == "tune" and tb["split"] == "train_v2"
    assert [r["arm"] for r in tb["records"]] == ["H", "CUR"]
    assert tb["records"][0]["d95_norm_cur"] < 1.0
    assert len(st.s3_method_rows()) == 4 and st.s3_control_taxonomy_rows(tb)
    assert len(st.s3_cmp_basic_table_rows(tb)) == 2
    assert len(st.s3_cmp_condition_table_rows(tb)) == 2
    assert len(st.s3_cmp_provenance_table_rows(tb)) == 2
    assert len(st.s3_cmp_dashboard_figure(tb).axes) == 4
    figs = st.s3_cmp_single_figures(tb)
    assert len(figs) == 8 and all(len(fg.axes) == 1 for fg in figs.values())

    # Add synthetic eval units + g3_report.json -> upgrades to eval / val_v2 automatically
    ev_dir = out_root / "s3_eval_20261205"
    (ev_dir / "analysis").mkdir(parents=True)
    (ev_dir / "analysis" / "g3_report.json").write_text(json.dumps({"state": "PASS", "first_line": "G3 PASS"}), encoding="utf-8")
    for sh, d in (("s3e_H_r4_s0", 48), ("s3e_CUR_r4_s0", 70)):
        u = ev_dir / sh / "results" / "units"
        u.mkdir(parents=True)
        (u / "u0.jsonl").write_text(json.dumps(_row("rate1e4", d, 2_000_000, 1_000_000, 0.4, [250, 260, 255, 245])) + "\n",
                                    encoding="utf-8")
    evb = st.load_s3_comparison_bundle(tmp_path)
    assert evb["stage"] == "eval" and evb["split"] == "val_v2" and [r["arm"] for r in evb["records"]] == ["H", "CUR"]

    # Arm episode 2x2 figure
    ep_rec = {
        "meta": {"model": {"label": "H(H10)"}, "episode": {"max_decisions": 1200},
                 "result": {"d95": 50, "censored": False, "coverage": 0.96, "gen2": {"overlap_ratio": 0.12}}},
        "arrays": {
            "coverage": np.linspace(0.1, 0.96, 10),
            "belief_cov": np.full((11, 4), 0.5),
            "n_components": np.ones(10),
            "mean_rate_bps": np.full(10, 5000.0),
            "distance_cells": np.full((10, 4), 25.0),
            "collisions": np.zeros(10),
            "link_down_drops": np.zeros(10),
        },
    }
    assert len(st.s3_arm_episode_figure(ep_rec).axes) == 5

