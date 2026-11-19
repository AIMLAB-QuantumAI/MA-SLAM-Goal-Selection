"""sim2d_gen3.nbtools.design: 코스·링크·규약·모듈·공정성·사전등록 도우미(작은 합성 입력과 v2 스위트 지도 1~2장).

에피소드를 돌리는 ``baseline_preview``는 numba 컴파일 때문에 수십 초가 걸려 여기서 시험하지 않는다(보고서 참고).
"""
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import numpy as np
import pytest
from matplotlib.figure import Figure

from sim2d_gen3.experiment import ExperimentSpec, classify_condition, stage1_matrix
from sim2d_gen3.experiment.levels import LinkCondition
from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def suite():
    from sim2d_gen3.experiment import resolve_suite_dir
    from sim2d_gen3.map_suite import load_suite_catalog
    spec = ExperimentSpec.preset("b0_nominal")
    d, _src = resolve_suite_dir(spec)
    if not (d / "catalog_external.json").is_file():
        pytest.skip(f"v2 suite not found at {d}")
    return {"dir": d, "catalog": load_suite_catalog(d), "stats": nbd.load_suite_stats(d)}


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    import matplotlib.pyplot as plt
    plt.close("all")


# ---------------------------------------------------------------------------------------------- 설정 조립
def test_compose_spec_order_and_custom_condition():
    s = nbd.compose_spec("b0_nominal", {"team.n_robots": 32}, {"team.n_robots": 8},
                         method_preset="m2a_guidance_channels",
                         custom_conditions={"x_cond": {"profile": "sub_ghz_lowrate",
                                                       "protocol": "fragment_selective_repeat"}})
    assert s.team.n_robots == 8                   # 뒤 사전이 이긴다
    assert "heuristic_guidance_channels" in s.method.observation
    assert "x_cond" in s.link.custom_conditions
    assert nbd.compose_spec("b0_nominal") == ExperimentSpec.preset("b0_nominal")


def test_build_design_matrix_stage1_and_factors():
    s = ExperimentSpec.preset("b0_nominal")
    m = nbd.build_design_matrix(s, "stage1")
    assert len(m) == len(stage1_matrix(s)) and m.validate().ok
    m2 = nbd.build_design_matrix(s, {"team.n_robots": [8, 32]})
    assert len(m2) == 3
    with pytest.raises(nbc.NotebookToolError, match="stage1"):
        nbd.build_design_matrix(s, "stage2")


# ---------------------------------------------------------------------------------------------- 코스
def test_course_tables(suite):
    rows = nbd.course_stats_rows(suite["stats"], ("train_v2", "val_v2"))
    assert [r["집합"] for r in rows] == ["train_v2", "val_v2"] and rows[0]["수"] == 300
    held = nbd.course_stats_rows(suite["stats"], nbd.HELD_OUT_SETS)
    assert all(r["보류"] == "예" for r in held)
    fam = nbd.family_stats_rows(suite["stats"], ("train_v2",))
    assert {r["집합/가족"] for r in fam} == {"train_v2/office", "train_v2/factory", "train_v2/logistics"}


def test_external_limits_are_shown(suite):
    rows = nbd.external_limits_rows(suite["stats"], suite["catalog"])
    by = {r["항목"]: r for r in rows}
    assert by["자유 비율 평균(160x240칸 전체 기준)"]["test_external"] == "0.045"
    assert by["최소 통로 폭 중앙값(칸)"]["test_external"] == "1"
    assert by["해상도 선언(0.4 m/칸)을 지키지 못한 지도"]["test_external"] == "2개"


def test_density_rows_scale_inverse_with_team(suite):
    rows = nbd.density_rows(suite["stats"], [8, 16, 32])
    per = [r["로봇 1대당 자유 면적(m2)"] for r in rows]
    assert per[0] == pytest.approx(2 * per[1], rel=1e-3) and per[2] == pytest.approx(per[1] / 2, rel=1e-3)
    assert rows[1]["비고"] == "스위트 프로필과 같음"


def test_course_figures(suite):
    assert isinstance(nbd.distribution_figure(suite["stats"]), Figure)
    assert isinstance(nbd.gallery_figure(suite["catalog"], ("val_v2",), per_family=1), Figure)


def test_gallery_refuses_held_out(suite):
    with pytest.raises(nbc.NotebookToolError, match="보류 집합"):
        nbd.gallery_figure(suite["catalog"], ("val_v2", "test_id"))


# ---------------------------------------------------------------------------------------------- 링크
def test_profile_rows_mark_basis_and_unmeasured():
    rows = {r["파라미터"]: r for r in nbd.profile_rows()}
    assert rows["exponent"]["근거 구분"].startswith("문헌 값")
    assert rows["wall_loss_db"]["근거 구분"] == "임의 선택"
    assert all(v == "False" for k, v in rows["measured"].items() if k not in ("파라미터", "근거 구분"))


@pytest.mark.parametrize("name", ["wifi5_office", "wifi24_office", "cluttered_degraded"])
def test_link_curves_snr_decreases_with_distance_and_walls(name):
    c = nbd.link_curves(name, max_distance_m=40.0, walls=(0, 1, 2))
    snr0 = c["snr_db"][0]
    assert np.all(np.diff(snr0) <= 1e-9)          # 거리가 멀수록 SNR 감소(그늘 제외 평균 경로)
    both = ~np.isnan(c["snr_db"][1]) & ~np.isnan(c["snr_db"][2])
    assert both.any()
    assert np.all(c["snr_db"][0][both] > c["snr_db"][1][both])     # 벽이 늘수록 감소
    assert np.all(c["snr_db"][1][both] > c["snr_db"][2][both])
    r = np.nan_to_num(c["rate_bps"][0])
    assert np.all(np.diff(r) <= 0)                # 속도는 거리에 대해 단조 비증가
    assert np.all((c["per_ref"][0] >= 0) & (c["per_ref"][0] <= 1))


def test_max_range_rows_and_curve_figure():
    rows = nbd.max_range_rows(("wifi5_office",), walls=(0, 1), max_distance_m=60.0)
    assert rows[0]["벽 0겹"] in ("60 이상",) or float(rows[0]["벽 0겹"]) >= float(rows[0]["벽 1겹"])
    assert isinstance(nbd.link_curves_figure(("wifi5_office", "sub_ghz_lowrate"), max_distance_m=20.0), Figure)


def test_connectivity_snapshot_on_suite_map(suite):
    from sim2d_gen3.map_suite import load_map
    cat = suite["catalog"]
    m = load_map(cat.ids("val_v2")[0], catalog=cat, allowed_sets=("val_v2",))
    pos = nbd.sample_positions(m.spawn_mask, 12, seed=3)
    assert pos.shape == (12, 2) and len({tuple(p) for p in pos}) == 12
    assert np.all(m.spawn_mask[pos[:, 1], pos[:, 0]])
    s = nbd.connectivity_snapshot(m.gt_map, pos, "wifi5_office", seed=0)
    assert np.array_equal(s["adjacency"], s["adjacency"].T)
    assert 1 <= s["n_components"] <= 12
    # 성분 표지가 인접 행렬과 맞는지: 연결된 쌍은 같은 성분
    i, j = np.nonzero(s["adjacency"])
    assert np.all(s["labels"][i] == s["labels"][j])
    assert isinstance(nbd.connectivity_figure(m.gt_map, pos, ("wifi5_office", "sub_ghz_lowrate")), Figure)


def test_components_helper():
    adj = np.zeros((5, 5), bool)
    adj[0, 1] = adj[1, 0] = adj[3, 4] = adj[4, 3] = True
    lab = nbd._components(adj)
    assert lab.max() + 1 == 3 and lab[0] == lab[1] and lab[3] == lab[4] and lab[2] not in (lab[0], lab[3])


# ---------------------------------------------------------------------------------------------- 규약 시나리오
def test_protocol_scenario_distinguishes_protocols():
    rows = nbd.protocol_scenario(per_values=(0.0, 0.3), n_messages=6, cells_per_message=200)
    by = {(r["프레임 오류율"], r["규약"]): r for r in rows}
    assert len(rows) == 8
    # 손실이 없으면 모두 전달한다
    assert all(by[(0.0, p)]["전달률"] == 1.0 for p in nbd.PROTOCOLS)
    # 종단 확인 규약은 ACK 때문에 손실 없이도 공중 바이트가 더 많다
    assert by[(0.0, "e2e_message_arq")]["공중 시도 바이트/생성 바이트"] > by[(0.0, "unreliable")]["공중 시도 바이트/생성 바이트"]
    assert by[(0.0, "fragment_selective_repeat")]["공중 시도 바이트/생성 바이트"] > by[(0.0, "unreliable")]["공중 시도 바이트/생성 바이트"]
    # 손실이 있으면 재전송이 없는 unreliable만 전달률이 떨어진다(링크 재전송 7회 기본)
    assert by[(0.3, "unreliable")]["전달률"] < 1.0
    assert by[(0.3, "hop_arq_only")]["링크 재전송"] > 0 and by[(0.3, "unreliable")]["링크 재전송"] == 0
    # 서로 다른 지표 조합이 나온다(같은 손실률에서 네 규약의 지표 튜플이 모두 다름)
    keys = ("전달률", "공중 시도 바이트/생성 바이트", "평균 지연(s)")
    assert len({tuple(by[(0.3, p)][k] for k in keys) for p in nbd.PROTOCOLS}) == 4
    assert isinstance(nbd.protocol_scenario_figure(rows), Figure)


def test_protocol_scenario_without_link_arq_shows_end_to_end_retries():
    rows = {r["규약"]: r for r in nbd.protocol_scenario(per_values=(0.3,), link_retries=0, n_messages=6)}
    assert rows["e2e_message_arq"]["종단 재전송"] > 0
    assert rows["fragment_selective_repeat"]["종단 재전송"] > 0
    # 링크 재전송을 끄면 hop_arq_only는 복구 수단이 없어 unreliable과 같은 결과가 된다(같은 시드)
    for k in ("전달률", "공중 시도 바이트/생성 바이트", "평균 지연(s)"):
        assert rows["hop_arq_only"][k] == rows["unreliable"][k]


def test_protocol_scenario_is_deterministic():
    a = nbd.protocol_scenario(per_values=(0.1,), n_messages=4, seed=5)
    b = nbd.protocol_scenario(per_values=(0.1,), n_messages=4, seed=5)
    assert a == b


def test_encoding_rows_compact_smaller_and_round_trips():
    rows = nbd.encoding_rows((10, 300))
    assert all(r["compact 바이트"] < r["json 바이트"] and r["복원 일치"] == "예" for r in rows)


# ---------------------------------------------------------------------------------------------- 2x2
def test_ladder_rows_match_classify_condition():
    s = ExperimentSpec.preset("b0_nominal")
    rows = nbd.ladder_rows(s.link)
    assert [r["조건"] for r in rows] == list(s.link.eval_conditions)
    for r in rows:
        assert r["2x2 칸"] == nbd.CELL_KO[classify_condition(s.link, r["조건"])]


def test_generalization_matrix_matches_classify_condition():
    s = nbd.compose_spec("b0_nominal", {"link.train_profiles": ["wifi5_office"],
                                        "link.train_protocols": ["unreliable"]})
    g = nbd.generalization_matrix(s.link)
    for (p, q), cell in g["cells"].items():
        assert cell["category"] == classify_condition(s.link, LinkCondition("t", p, q))
        assert cell["trained"] == (p == "wifi5_office" and q == "unreliable")
    named = sorted(n for cell in g["cells"].values() for n in cell["conditions"])
    assert named == sorted(s.link.eval_conditions)
    assert isinstance(nbd.generalization_figure(s.link), Figure)


# ---------------------------------------------------------------------------------------------- 모듈·공정성
def test_module_rows_and_assembly():
    rows = nbd.module_rows()
    assert {"b0_masked_cnn", "frontier_nodes", "residual_logits"} <= {r["이름"] for r in rows}
    a = nbd.assembly_check(ExperimentSpec.preset("m2a_guidance_channels"))
    assert a["info_class_ok"] and a["derived_info_class"] == "heuristic_guided"
    assert any(r["슬롯"] == "teacher" for r in a["rows"])
    bad = ExperimentSpec.preset("m2a_guidance_channels").with_({"method.info_class": "self"})
    b = nbd.assembly_check(bad)
    assert not b["info_class_ok"] and not b["ok"]
    assert any(r["점검"] == "F5" and r["등급"] == "오류" for r in b["findings"])


def test_fairness_summary_single_and_matrix():
    s = ExperimentSpec.preset("b0_nominal")
    rows = {r["ID"]: r for r in nbd.fairness_summary(s.validate(), single=True, spec=s)}
    assert set(rows) == {f"F{i}" for i in range(1, 13)}
    assert rows["F3"]["결과"] == "행렬에서 점검" and rows["F1"]["결과"] == "통과"
    held = s.with_({"course.eval_sets": ["test_id"]})
    rows = {r["ID"]: r for r in nbd.fairness_summary(held.validate(), single=True, spec=held)}
    assert rows["F10"]["결과"] == "오류" and rows["F10"]["고치는 방법"] != "-"
    html = nbd.html_table(list(rows.values()), "결과")
    assert "#fde2e1" in html and "<table>" in html


def test_matrix_diff_rows_only_differing_fields():
    m = nbd.build_design_matrix(ExperimentSpec.preset("b0_nominal"), {"team.n_robots": [8, 32]})
    rows = nbd.matrix_diff_rows(m)
    assert [r["team.n_robots"] for r in rows] == [16, 8, 32]
    assert "eval.horizon" not in rows[0]


# ---------------------------------------------------------------------------------------------- 예산·사전등록
def test_budget_rows_never_invent_budget(suite):
    m = stage1_matrix()
    counts = nbd.eval_set_counts(suite["catalog"], ["val_v2"])
    rows = nbd.budget_rows(m, counts)
    learned = [r for r in rows if r["종류"] == "학습"]
    assert learned and all(r["학습 결정 수(시드당)"].startswith("미정") for r in learned)
    assert rows[0]["평가 에피소드(시드당)"] == 30 * 11
    m2 = nbd.build_design_matrix(ExperimentSpec.preset("b0_nominal").with_({"train.total_decisions": 1000}), "stage1")
    rows2 = {r["arm"]: r for r in nbd.budget_rows(m2, counts)}
    assert rows2["b0_nominal"]["학습 결정 수(시드당)"] == "1,000"
    assert rows2["b0_budget_x5"]["학습 결정 수(시드당)"] == "5,000"


def test_learner_status_reads_files_only(tmp_path):
    rows = nbd.learner_status(tmp_path)
    assert all("준비 중" in r["상태"] for r in rows[:3])
    assert "learn.bench" in nbd.bench_command("x.json")


def test_prereg_draft_and_export(tmp_path):
    s = ExperimentSpec.preset("b0_nominal")
    m = stage1_matrix(s)
    rep = m.validate()
    text = nbd.prereg_draft(m, rep, s, created="2026-11-18T00:00:00")
    assert text.startswith("# 사전등록 초안") and "미동결" in text and "동결은 사용자만" in text
    assert all(sp.spec_sha256() in text for _l, sp in m)
    for header in ("## 1. 가설", "## 2. arm", "## 3. 공정성", "## 4. 통신 일반화", "## 5. 성능 목표",
                   "## 6. 선택 규칙", "## 7. 통계 방법", "## 8. 보류 집합"):
        assert header in text
    written = nbd.export_design(m, tmp_path / "d", text, report=rep)
    names = {p.name for p in written}
    assert {"matrix.json", "PREREG_DRAFT.md", "fairness_report.json"} <= names
    assert len(list((tmp_path / "d" / "arms").glob("*.json"))) == len(m)
    assert not any("FROZEN" in p.name.upper() for p in (tmp_path / "d").rglob("*"))
    with pytest.raises(nbc.NotebookToolError, match="이미 있다"):
        nbd.export_design(m, tmp_path / "d", text)
    assert nbd.export_design(m, tmp_path / "d", text, overwrite=True)
    from sim2d_gen3.experiment import ArmMatrix
    assert ArmMatrix.load(tmp_path / "d").sha_list() == m.sha_list()


def test_design_does_not_import_learner():
    import subprocess
    import sys
    code = ("import sys; from pathlib import Path; import sim2d_gen3.nbtools.design as d; "
            "d.learner_status(Path('.')); d.module_rows(); "
            "assert not any(k.startswith('sim2d_gen3.learn') for k in sys.modules), sorted(sys.modules)")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
