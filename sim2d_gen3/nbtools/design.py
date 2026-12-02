"""노트북 10(실험 설계)의 표·그림 도우미.

계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 1~5절, 7절.

* 모든 함수는 값(사전 목록, 문자열)을 돌려주고 그리는 함수는 ``Figure``를 돌려준다. 화면 출력·파일 저장은 호출자 몫이다.
* 파일을 쓰는 함수는 ``export_design`` 하나뿐이며 호출자가 넘긴 폴더에만 쓴다. 동결 기록(FROZEN)은 만들지 않는다.
* 링크·전송은 **측정으로 보정되지 않은 표준 모형 기반 합성 모형**이다. 이 파일의 곡선·시나리오는 모형의 성질을
  보여 줄 뿐 실측값이 아니다.
* 보류 집합(``test_*``)의 지도 그림은 그리지 않는다. 통계(지도 스위트 생성 때 계산된 ``suite_stats.json``)만 보여 준다.
* ``sim2d_gen3.learn``은 임포트하지 않는다(학습기 상태는 파일 존재로만 확인한다).
"""
from __future__ import annotations

import html
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .common import NotebookToolError, safe_join, training_distribution  # noqa: F401  (training_distribution: 노트북 9절·4절 표시용)

HELD_OUT_SETS = ("test_id", "test_family", "test_external", "test_arena")    # [F5] test_arena: Arena 산업 OOD 보조 집합
OPEN_SETS = ("train_v2", "val_v2")
RF_PROFILES = ("wifi5_office", "wifi24_office", "sub_ghz_lowrate", "cluttered_degraded")
PROTOCOLS = ("e2e_message_arq", "fragment_selective_repeat", "hop_arq_only", "unreliable")
LINK_NOTICE = ("이 링크는 문헌의 표준 모형(로그 거리 경로 손실, 다중 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택)을 "
               "쓴 실제와 비슷하게 설계한 합성 링크이며 측정으로 보정되지 않았다. 실측 일반화를 주장하지 않는다.")
SEVERITY_KO = {"error": "오류", "warning": "경고", "info": "참고"}
CELL_COLORS = {"seen_seen": "#4c9a6a", "seen_unseen_protocol": "#e3b448",
               "unseen_profile_seen_protocol": "#5b8fc9", "unseen_both": "#c0504d"}
CELL_KO = {"seen_seen": "분포 내", "seen_unseen_protocol": "규약 일반화",
           "unseen_profile_seen_protocol": "링크 일반화", "unseen_both": "둘 다 미본"}


# ==================================================================================================== 0. 설정 조립
def compose_spec(base_preset: str = "b0_nominal", *overrides: Optional[Mapping[str, Any]],
                 method_preset: Optional[str] = None, custom_conditions: Optional[Mapping[str, Mapping]] = None):
    """프리셋에서 시작해 (선택) 방법 프리셋을 덮고, 점 표기 사전들을 순서대로 덮어 새 ``ExperimentSpec``을 만든다."""
    from sim2d_gen3.experiment import ExperimentSpec, apply_preset
    spec = ExperimentSpec.preset(base_preset)
    if method_preset:
        spec = apply_preset(spec, method_preset)
    merged: Dict[str, Any] = {}
    for d in overrides:
        merged.update(dict(d or {}))
    for name, cond in (custom_conditions or {}).items():
        merged[f"link.custom_conditions.{name}"] = dict(cond)
    return spec.with_(merged) if merged else spec


def build_design_matrix(spec, factors, mode: str = "one_at_a_time"):
    """``factors``가 ``"stage1"``이면 계약 3절의 1단계 기본 행렬, 그 밖에는 ``build_matrix``."""
    from sim2d_gen3.experiment import build_matrix, stage1_matrix
    if isinstance(factors, str):
        if factors != "stage1":
            raise NotebookToolError(f"MATRIX_FACTORS={factors!r}: 문자열은 'stage1'만 허용한다. 요인 사전"
                                    f"({{'method.preset': [...]}}) 또는 'stage1'을 넣는다.")
        return stage1_matrix(spec)
    return build_matrix(spec, factors, mode=mode)


def dotted_get(data: Mapping[str, Any], path: str) -> Any:
    node: Any = data
    for key in path.split("."):
        if not isinstance(node, Mapping) or key not in node:
            return None
        node = node[key]
    return node


# ==================================================================================================== 3. 시험 코스
def load_suite_stats(suite_dir) -> Dict[str, Any]:
    p = Path(suite_dir) / "suite_stats.json"
    if not p.is_file():
        raise NotebookToolError(f"{p}가 없다. 지도 스위트 위치가 맞는지(resolve_suite_dir 출처) 확인한다. 옛 노트북이 "
                                f"MA_SLAM_LARGE_MAP_ROOT를 v1 스위트로 지정했다면 그 환경변수를 지운다.")
    return json.loads(p.read_text(encoding="utf-8"))


def _rng(d: Optional[Mapping[str, Any]], keys: Sequence[str], fmt: str = "{:.3f}") -> str:
    if not d:
        return "-"
    return ", ".join(fmt.format(d[k]) for k in keys if d.get(k) is not None)


def course_stats_rows(stats: Mapping[str, Any], sets: Sequence[str] = OPEN_SETS) -> List[Dict[str, Any]]:
    """집합별 통계표: 개수, 가족, 자유 비율, 평균 경로 길이, 최소 통로 폭(``suite_stats.json``의 ``per_set``)."""
    rows = []
    for name in sets:
        s = stats["per_set"].get(name)
        if s is None:
            continue
        fam = s.get("families") or {}
        rows.append({"집합": name, "보류": "예" if name in HELD_OUT_SETS else "아니오", "수": s.get("n"),
                     "가족": ", ".join(f"{k} {v}" for k, v in fam.items()),
                     "자유 비율 평균 [최소, 최대]": f"{s['free_ratio']['mean']:.3f} [{_rng(s['free_ratio'], ('min', 'max'))}]",
                     "평균 경로 길이(칸) 평균 (p10, 중앙, p90)":
                         f"{s['mean_path_cells']['mean']:.1f} ({_rng(s['mean_path_cells'], ('p10', 'median', 'p90'), '{:.1f}')})",
                     "최소 통로 폭(칸) [최소, 중앙, 최대]": f"[{_rng(s['min_passage_width'], ('min', 'median', 'max'), '{:.0f}')}]"})
    return rows


def family_stats_rows(stats: Mapping[str, Any], sets: Sequence[str] = OPEN_SETS) -> List[Dict[str, Any]]:
    rows = []
    for key, s in stats["per_set_family"].items():
        set_name, family = key.split("/", 1)
        if set_name not in sets:
            continue
        rows.append({"집합/가족": key, "수": s["n"], "자유 비율 평균": round(s["free_ratio"]["mean"], 3),
                     "최소 통로 폭 중앙값(칸)": s["min_passage_width"]["median"],
                     "평균 경로 길이 평균(칸)": round(s["mean_path_cells"]["mean"], 1)})
    return rows


def external_limits_rows(stats: Mapping[str, Any], catalog=None) -> List[Dict[str, Any]]:
    """외부 집합(보조 시험)의 한계를 학습 집합과 나란히 보인다. 생성 때 계산된 통계이며 평가 결과가 아니다."""
    ext, tr = stats["per_set"]["test_external"], stats["per_set"]["train_v2"]
    rows = [
        {"항목": "자유 비율 평균(160x240칸 전체 기준)", "test_external": f"{ext['free_ratio']['mean']:.3f}",
         "train_v2": f"{tr['free_ratio']['mean']:.3f}",
         "뜻": "외곽을 벽으로 채운 작은 평면이라 칸 전체 기준 자유 비율이 낮다(평가 마스크는 패딩을 뺀다)."},
        {"항목": "최소 통로 폭 중앙값(칸)", "test_external": f"{ext['min_passage_width']['median']:.0f}",
         "train_v2": f"{tr['min_passage_width']['median']:.0f}",
         "뜻": "0.4 m/칸으로 묶으면 주거 평면의 문이 1칸 폭이 되는 지도가 많다."},
        {"항목": "평균 경로 길이 평균(칸)", "test_external": f"{ext['mean_path_cells']['mean']:.1f}",
         "train_v2": f"{tr['mean_path_cells']['mean']:.1f}", "뜻": "학습 지도보다 훨씬 작다."},
        {"항목": "출처별 수", "test_external": ", ".join(f"{k} {v}" for k, v in (ext.get("families") or {}).items()),
         "train_v2": "절차적 BSP 300", "뜻": "외부 출처 보조 시험. 라이선스 조건 일부 미확정(README)."},
    ]
    if catalog is not None:
        ids = catalog.ids("test_external")
        bad = [i for i in ids if (catalog.records[i].get("conversion") or {}).get("resolution_declaration_holds") is False]
        rows.append({"항목": "해상도 선언(0.4 m/칸)을 지키지 못한 지도", "test_external": f"{len(bad)}개",
                     "train_v2": "0개", "뜻": "선언 해상도가 없는 원본(MovingAI)은 1:1로 두었다."})
    return rows


#: [F5] Arena 산업 OOD 보조 집합의 고정 한계 문구(노트북 10 코스 통계표 아래).
ARENA_NOTICE = ("test_arena는 Arena NUS 시뮬레이터 건물 3장(v1 스위트 test_industrial_sim과 같은 파일)의 보조 산업 OOD 보류 집합이다. "
                "원본 해상도 x 정수 4 보수적 묶음(coarse4, 0.4 m/칸)이며, 지도 크기가 학습 지도(160x240칸)와 달라 학습 지도 "
                "분포와 직접 비교되지 않는다. 지평 1200 안에 95% 도달이 어려울 수 있어 검열 비율을 반드시 함께 보고한다. "
                "실측 현장이나 실제 RF 증거가 아니다. 출처 라이선스가 미해결이라 내부 연구 평가용으로만 쓰고 재배포하지 않는다. "
                "보류 집합이므로 지도 그림은 보지 않고 카탈로그 통계만 본다.")


def arena_limits_rows(root: Optional[Path] = None, *, team_size: int = 16) -> List[Dict[str, Any]]:
    """[F5] ``test_arena`` 지도별 통계(카탈로그 값만, 지도 픽셀은 열지 않는다)와 학습 집합(train_v2) 중앙값 한 줄.
    지도 크기, 자유 비율(래스터 전체 기준), 해상도 근거, 로봇 1대당 자유 면적을 보인다."""
    from sim2d_gen3.map_suite import arena_summary
    s = arena_summary(None if root is None else Path(root), team_size=int(team_size))
    rows = []
    for m in s["maps"]:
        h, w = m["shape_hw"]
        rows.append({"지도": m["id"].replace("arena_coarse4__", ""), "크기(칸, 세로x가로)": f"{h}x{w}",
                     "크기(m)": f"{h * m['resolution_m_per_cell']:.0f}x{w * m['resolution_m_per_cell']:.0f}",
                     "자유 칸": m["free_cells"], "자유 비율": f"{m['free_ratio']:.3f}",
                     "자유 면적(m²)": f"{m['free_area_m2']:.0f}",
                     f"로봇 1대당 자유 면적(m², {s['team_size']}대)": f"{m['free_m2_per_robot']:.0f}",
                     "해상도 근거": (f"원본 {m['source_resolution_m_per_cell']:g} m/칸 x {m['coarsening_factor']} "
                                 f"보수적 묶음 = {m['resolution_m_per_cell']:g} m/칸")})
    ref = s["reference"]
    shapes = ", ".join(f"{a}x{b}" for a, b in ref["shapes_hw"])
    rows.append({"지도": f"(참고) {ref['set']} {ref['n']}장 중앙값", "크기(칸, 세로x가로)": shapes,
                 "크기(m)": "64x96", "자유 칸": "-", "자유 비율": f"{ref['free_ratio_median']:.3f}",
                 "자유 면적(m²)": f"{ref['free_area_m2_median']:.0f}",
                 f"로봇 1대당 자유 면적(m², {s['team_size']}대)":
                     f"{ref['free_m2_per_robot_median']:.0f} [{ref['free_m2_per_robot_min']:.0f}, "
                     f"{ref['free_m2_per_robot_max']:.0f}]",
                 "해상도 근거": "절차적 생성 0.4 m/칸"})
    return rows


def density_rows(stats: Mapping[str, Any], team_sizes: Sequence[int], set_name: str = "train_v2",
                 cell_size_m: float = 0.4, suite_team: int = 16, shape_hw: Tuple[int, int] = (160, 240)
                 ) -> List[Dict[str, Any]]:
    """팀 크기를 바꾸면 지도 크기는 그대로이고 로봇 밀도가 바뀐다는 것을 1대당 자유 면적으로 보인다."""
    free = [m["free_cells"] for m in stats["per_map"] if m.get("suite_set") == set_name and m.get("free_cells")]
    if not free:
        raise NotebookToolError(f"{set_name}의 지도별 free_cells가 suite_stats.json에 없다. 집합 이름을 확인한다.")
    mean_area = float(np.mean(free)) * cell_size_m ** 2
    h, w = shape_hw
    rows = []
    for n in team_sizes:
        rows.append({"팀 크기": n, "지도 크기": f"{w}x{h}칸 ({w * cell_size_m:.0f} m x {h * cell_size_m:.0f} m)",
                     f"{set_name} 평균 자유 면적(m2)": round(mean_area, 1),
                     "로봇 1대당 자유 면적(m2)": round(mean_area / n, 1),
                     f"{suite_team}대 대비 밀도": f"{n / suite_team:.2f}배",
                     "비고": "스위트 프로필과 같음" if n == suite_team else "지도는 16대 프로필 그대로, 밀도만 바뀜"})
    return rows


def distribution_figure(stats: Mapping[str, Any], sets: Sequence[str] = OPEN_SETS,
                        metrics: Sequence[Tuple[str, str]] = (("free_ratio", "자유 비율"),
                                                              ("mean_path_cells", "평균 경로 길이(칸)"),
                                                              ("min_passage_width", "최소 통로 폭(칸)"))):
    """집합별 지도 통계 분포(정규화 히스토그램). 보류 집합은 호출자가 명시해야만 들어간다."""
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(metrics), figsize=(4.2 * len(metrics), 3.2), layout="constrained")
    axes = np.atleast_1d(axes)
    for ax, (key, label) in zip(axes, metrics):
        vals = {s: np.array([m[key] for m in stats["per_map"] if m.get("suite_set") == s and m.get(key) is not None],
                            dtype=float) for s in sets}
        allv = np.concatenate([v for v in vals.values() if v.size]) if any(v.size for v in vals.values()) else np.zeros(1)
        bins = np.linspace(allv.min(), allv.max() + 1e-9, 25)
        for s, v in vals.items():
            if v.size:
                ax.hist(v, bins=bins, density=True, histtype="step", linewidth=1.6, label=f"{s} (n={v.size})")
        ax.set_xlabel(label)
        ax.set_ylabel("밀도")
    axes[0].legend(loc="best")
    fig.suptitle("집합별 지도 통계 분포(지도 스위트 생성 때 계산한 값)")
    return fig


def gallery_figure(catalog, sets: Sequence[str] = OPEN_SETS, per_family: int = 1):
    """학습·선택 집합의 가족별 지도 그림. 보류 집합을 넣으면 거부한다(그림 없음 규칙)."""
    import matplotlib.pyplot as plt
    from sim2d_gen3.map_suite import load_map
    bad = [s for s in sets if s in HELD_OUT_SETS]
    if bad:
        raise NotebookToolError(f"보류 집합 {bad}의 지도 그림은 그리지 않는다(사전등록 동결 전 열람 금지). "
                                f"보류 집합은 통계만 본다(SHOW_HELDOUT_PREVIEW).")
    panels = []
    for s in sets:
        fams = sorted({catalog.records[i].get("family") for i in catalog.ids(s)})
        for fam in fams:
            for map_id in catalog.ids(s, fam)[:per_family]:
                panels.append((s, fam, map_id))
    cols = min(3, len(panels)) or 1
    rows = int(np.ceil(len(panels) / cols)) or 1
    fig, axes = plt.subplots(rows, cols, figsize=(4.4 * cols, 3.2 * rows), squeeze=False, layout="constrained")
    for ax in axes.ravel():
        ax.set_axis_off()
    for ax, (s, fam, map_id) in zip(axes.ravel(), panels):
        m = load_map(map_id, catalog=catalog, allowed_sets=(s,))
        free = (m.gt_map != -1)
        ax.imshow(free, cmap="gray", interpolation="nearest")
        ax.set_title(f"{s} / {fam}\n{map_id[-14:]}  자유 {free.mean():.2f}", fontsize=9)
    fig.suptitle("학습·선택 집합 지도 갤러리(흰색 자유, 검은색 벽)")
    return fig


# ==================================================================================================== 4. 통신 설계
_PROFILE_FIELDS = ("carrier_ghz", "bandwidth_mhz", "tx_power_dbm", "noise_figure_db", "pl0_db", "ref_dist_m",
                   "exponent", "wall_loss_db", "shadow_sigma_db", "shadow_rho", "rate_table", "per_slope_db",
                   "per_ref_bytes", "cs_range_m", "mac_efficiency", "max_link_retries", "backoff_slot_s",
                   "micro_step_s", "cell_size_m")


def _fmt_field(name: str, value: Any) -> str:
    if name == "rate_table":
        rates = [r for _t, r in value]
        th = [t for t, _r in value]
        return f"{len(value)}단계 {min(rates) / 1e6:.3g}~{max(rates) / 1e6:.3g} Mbps (문턱 {min(th):g}~{max(th):g} dB)"
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


def profile_rows(names: Sequence[str] = RF_PROFILES + ("legacy_equivalent",)) -> List[Dict[str, Any]]:
    """프로필 파라미터 표. 근거 구분은 프로필 ``provenance``의 분류(시트 기준 문헌 값 / 임의 선택)를 그대로 옮기며,
    분류가 없는 값은 '분류 표기 없음'으로 둔다. 모든 프로필은 측정값이 아니다."""
    from sim2d_gen3.link_profiles import get_profile
    profiles = [get_profile(n) for n in names]
    prov = profiles[0].provenance
    lit, arb = set(prov.get("literature_fields_per_sheet", ())), set(prov.get("arbitrary_fields", ()))
    rows = []
    for f in _PROFILE_FIELDS:
        basis = "문헌 값(파라미터 시트)" if f in lit else ("임의 선택" if f in arb else "분류 표기 없음(시트 3절 참고)")
        row = {"파라미터": f, "근거 구분": basis}
        for p in profiles:
            row[p.name] = _fmt_field(f, getattr(p, f))
        rows.append(row)
    rows.append({"파라미터": "measured", "근거 구분": "측정 여부",
                 **{p.name: str(p.provenance.get("measured")) for p in profiles}})
    rows.append({"파라미터": "value_basis", "근거 구분": "프로필 전체 근거",
                 **{p.name: str(p.provenance.get("value_basis")) for p in profiles}})
    return rows


def _link_point(model, profile, d_cells: int, walls: int):
    """두 노드를 ``d_cells`` 떨어뜨리고 사이에 1칸 벽 ``walls``개를 고르게 놓은 격자에서 링크 상태 한 번."""
    if walls and d_cells < 2 * (walls + 1):
        return None
    grid = np.zeros((3, d_cells + 3), dtype=np.int8)
    for j in range(walls):
        grid[1, 1 + int(round(d_cells * (j + 1) / (walls + 1)))] = -1
    pos = np.array([[1, 1], [1 + d_cells, 1]], dtype=np.int64)
    return model.update(pos, grid, 0.0)


def link_curves(profile_name: str, max_distance_m: float = 80.0, walls: Sequence[int] = (0, 1, 2, 3),
                step_cells: int = 1) -> Dict[str, Any]:
    """거리·벽 수에 따른 평균 SNR, 속도, 기준 프레임 오류율. 그늘 페이딩을 0으로 둔 **평균 경로** 값이다
    (실제 에피소드에서는 그늘 표준편차만큼 흩어진다). ``link_model.LinkModel``을 그대로 부른다."""
    from sim2d_gen3.link_model import LinkModel
    from sim2d_gen3.link_profiles import get_profile
    base = get_profile(profile_name)
    prof = replace(base, shadow_sigma_db=0.0)
    model = LinkModel(prof, 2, seed=0)
    cells = np.arange(1, int(max_distance_m / prof.cell_size_m) + 1, step_cells)
    out = {"profile": profile_name, "distance_m": cells * prof.cell_size_m, "walls": list(walls),
           "shadow_sigma_db_ignored": base.shadow_sigma_db, "snr_db": {}, "rate_bps": {}, "per_ref": {}}
    for k in walls:
        snr, rate, per = (np.full(len(cells), np.nan) for _ in range(3))
        for i, d in enumerate(cells):
            st = _link_point(model, prof, int(d), int(k))
            if st is None:
                continue
            snr[i], rate[i], per[i] = st.snr_db[0, 1], st.rate_bps[0, 1], st.per_ref[0, 1]
        out["snr_db"][k], out["rate_bps"][k], out["per_ref"][k] = snr, rate, per
    return out


def max_range_rows(profiles: Sequence[str] = RF_PROFILES, walls: Sequence[int] = (0, 1, 2, 3),
                   max_distance_m: float = 200.0) -> List[Dict[str, Any]]:
    """평균 경로(그늘 0)에서 속도가 0이 되기 전 마지막 거리(m). 그늘 페이딩이 있으면 실제 연결 거리는 흩어진다."""
    rows = []
    for name in profiles:
        c = link_curves(name, max_distance_m=max_distance_m, walls=walls)
        row = {"프로필": name}
        for k in walls:
            ok = np.where(np.nan_to_num(c["rate_bps"][k]) > 0)[0]
            if not ok.size:
                row[f"벽 {k}겹"] = f"연결 없음(배치 가능한 {2 * (k + 1)}칸 이상에서)" if k else "연결 없음"
            elif ok.max() == len(c["distance_m"]) - 1:
                row[f"벽 {k}겹"] = f"{max_distance_m:.0f} 이상"
            else:
                row[f"벽 {k}겹"] = f"{c['distance_m'][ok.max()]:.1f}"
        row["그늘 표준편차(dB, 곡선에서 제외)"] = c["shadow_sigma_db_ignored"]
        rows.append(row)
    return rows


def link_curves_figure(profiles: Sequence[str] = RF_PROFILES, max_distance_m: float = 80.0,
                       walls: Sequence[int] = (0, 1, 2, 3)):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(3, len(profiles), figsize=(3.6 * len(profiles), 7.6), squeeze=False,
                             layout="constrained", sharex=True)
    for col, name in enumerate(profiles):
        c = link_curves(name, max_distance_m=max_distance_m, walls=walls)
        for k in walls:
            axes[0, col].plot(c["distance_m"], c["snr_db"][k], label=f"벽 {k}겹")
            axes[1, col].plot(c["distance_m"], c["rate_bps"][k] / 1e6, label=f"벽 {k}겹")
            axes[2, col].plot(c["distance_m"], c["per_ref"][k], label=f"벽 {k}겹")
        axes[0, col].set_title(name)
        axes[2, col].set_xlabel("거리(m)")
        axes[1, col].set_yscale("symlog", linthresh=0.1)
    axes[0, 0].set_ylabel("평균 SNR(dB)")
    axes[1, 0].set_ylabel("선택 속도(Mbps)")
    axes[2, 0].set_ylabel("기준 프레임 오류율")
    axes[0, 0].legend(loc="upper right")
    fig.suptitle("거리·벽 수에 따른 링크(그늘 페이딩 제외 평균 경로, 측정 아님)")
    return fig


def _components(adj: np.ndarray) -> np.ndarray:
    n = len(adj)
    label = -np.ones(n, dtype=int)
    c = 0
    for s in range(n):
        if label[s] >= 0:
            continue
        stack = [s]
        label[s] = c
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adj[u]):
                if label[v] < 0:
                    label[v] = c
                    stack.append(int(v))
        c += 1
    return label


def sample_positions(spawn_mask: np.ndarray, n_robots: int, seed: int = 0) -> np.ndarray:
    """자유(배치 가능) 칸에서 겹치지 않게 ``n_robots``개를 고른 ``int[N,2]``(x, y). 환경의 ``spawn_mode=random``을
    흉내 낸 근사이며 환경이 실제로 고르는 배치와 같다고 보장하지 않는다."""
    ys, xs = np.nonzero(spawn_mask)
    if len(xs) < n_robots:
        raise NotebookToolError(f"배치 가능 칸 {len(xs)}개가 로봇 {n_robots}대보다 적다. 팀 크기나 지도를 바꾼다.")
    idx = np.random.default_rng(seed).choice(len(xs), size=n_robots, replace=False)
    return np.stack([xs[idx], ys[idx]], axis=1).astype(np.int64)


def connectivity_snapshot(gt_map: np.ndarray, positions: np.ndarray, profile_name: str, seed: int = 0) -> Dict[str, Any]:
    """t=0 정적 스냅샷: 링크 모형으로 구한 연결 그래프와 성분 수(그늘 페이딩 첫 표본 포함). 에피소드 결과가 아니다."""
    from sim2d_gen3.link_model import LinkModel
    from sim2d_gen3.link_profiles import get_profile
    st = LinkModel(get_profile(profile_name), len(positions), seed=seed).update(positions, gt_map, 0.0)
    labels = _components(st.adjacency)
    deg = st.adjacency.sum(axis=1)
    return {"profile": profile_name, "adjacency": st.adjacency, "rate_bps": st.rate_bps, "labels": labels,
            "n_components": int(labels.max() + 1), "isolated": int((deg == 0).sum()), "mean_degree": float(deg.mean()),
            "connected_pairs": int(np.triu(st.adjacency, 1).sum())}


def connectivity_figure(gt_map: np.ndarray, positions: np.ndarray, profiles: Sequence[str] = RF_PROFILES, seed: int = 0):
    import matplotlib.pyplot as plt
    from matplotlib import colormaps
    snaps = [connectivity_snapshot(gt_map, positions, p, seed) for p in profiles]
    cols = min(2, len(profiles))
    rows = int(np.ceil(len(profiles) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(5.2 * cols, 3.8 * rows), squeeze=False, layout="constrained")
    for ax in axes.ravel():
        ax.set_axis_off()
    cmap = colormaps["tab20"]
    for ax, snap in zip(axes.ravel(), snaps):
        ax.imshow(gt_map != -1, cmap="gray", interpolation="nearest", alpha=0.6)
        adj, rate = snap["adjacency"], snap["rate_bps"]
        top = rate[adj].max() if adj.any() else 1.0
        for i, j in zip(*np.nonzero(np.triu(adj, 1))):
            w = 0.4 + 2.0 * np.log1p(rate[i, j]) / np.log1p(top)
            ax.plot(positions[[i, j], 0], positions[[i, j], 1], color="#1f6fb4", linewidth=w, alpha=0.7)
        ax.scatter(positions[:, 0], positions[:, 1], c=[cmap(l % 20) for l in snap["labels"]], s=28,
                   edgecolors="black", linewidths=0.5, zorder=3)
        ax.set_title(f"{snap['profile']}: 성분 {snap['n_components']}개, 고립 {snap['isolated']}대, "
                     f"평균 이웃 {snap['mean_degree']:.1f}", fontsize=9)
    fig.suptitle(f"t=0 정적 연결 스냅샷(로봇 {len(positions)}대, 선 굵기 = 속도, 색 = 통신 성분). 에피소드 결과가 아님")
    return fig


def _map_messages(n_messages: int, cells_per_message: int, seed: int, shape_hw=(160, 240)):
    from sim2d.comm import Message, MessageKind
    rng = np.random.default_rng(seed)
    msgs = []
    for i in range(n_messages):
        xs, ys = rng.integers(0, shape_hw[1], cells_per_message), rng.integers(0, shape_hw[0], cells_per_message)
        vals = rng.choice([-1, 0], cells_per_message)
        cells = [[int(x), int(y), int(v)] for x, y, v in zip(xs, ys, vals)]
        msgs.append(Message(MessageKind.MAP_DELTA, 0, 0, 1, i, 0.0, cells))
    return msgs


def protocol_scenario(per_values: Sequence[float] = (0.0, 0.1, 0.3), rate_bps: float = 2e6,
                      n_messages: int = 10, cells_per_message: int = 300, encoding: str = "json",
                      link_retries: Optional[int] = None, ack_timeout_s: float = 0.5, horizon_s: float = 30.0,
                      profile: str = "wifi5_office", protocols: Sequence[str] = PROTOCOLS, seed: int = 0
                      ) -> List[Dict[str, Any]]:
    """손실이 있는 한 링크(노드 0 -> 1) 위에서 같은 지도 변화분 묶음을 보내고 규약별 지표를 비교한다.

    ``RealisticTransport``를 직접 부르는 짧은 스크립트 시나리오다(에피소드 아님). 링크 상태는 고정이며
    ``per_values``는 ``per_ref_bytes``(프로필 기본 1500바이트) 기준 프레임 오류율이다. ``link_retries``를 주면 프로필의
    링크 계층 재전송 한도를 바꾼다(종단 재전송의 효과를 보려면 0).
    """
    from sim2d_gen3.link_model import LinkState
    from sim2d_gen3.link_profiles import get_profile
    from sim2d_gen3.transport import ProtocolConfig, RealisticTransport
    prof = get_profile(profile)
    if link_retries is not None:
        prof = replace(prof, max_link_retries=int(link_retries))
    msgs = _map_messages(n_messages, cells_per_message, seed)
    rows = []
    for per in per_values:
        for name in protocols:
            t = RealisticTransport(2, ProtocolConfig(name, ack_timeout_s=ack_timeout_s, encoding=encoding), prof,
                                   seed=seed + 1)
            rate = np.array([[0.0, rate_bps], [rate_bps, 0.0]])
            perm = np.array([[0.0, per], [per, 0.0]])
            t.set_link_state(LinkState(0.0, np.full((2, 2), 10.0), np.zeros((2, 2), int), np.zeros((2, 2)),
                                       rate, perm, rate > 0))
            for m in msgs:
                t.enqueue(m)
            t.advance(float(horizon_s))
            delivered = t.apply_delivered()
            m = t.metrics()
            gen = max(1, m["app_bytes_generated"])
            rows.append({"프레임 오류율": per, "규약": name, "전달 메시지": f"{len(delivered)}/{n_messages}",
                         "전달률": len(delivered) / n_messages,
                         "응용 바이트 전달률": m["app_bytes_delivered"] / gen,
                         "공중 시도 바이트/생성 바이트": m["bytes_attempted"] / gen,
                         "평균 지연(s)": m["latency_mean_s"], "최대 지연(s)": m["latency_max_s"],
                         "종단 재전송": m["retry_count"], "링크 재전송": m["link_retry_count"],
                         "폐기 사유": ", ".join(f"{k} {v}" for k, v in sorted(m["drop_reasons"].items())) or "-"})
    return rows


def protocol_scenario_figure(rows: Sequence[Mapping[str, Any]]):
    import matplotlib.pyplot as plt
    pers = sorted({r["프레임 오류율"] for r in rows})
    protos = list(dict.fromkeys(r["규약"] for r in rows))
    metrics = (("전달률", "전달된 메시지 비율"), ("공중 시도 바이트/생성 바이트", "공중 시도 바이트 / 생성 바이트"),
               ("평균 지연(s)", "평균 종단 지연(s)"))
    fig, axes = plt.subplots(1, len(metrics), figsize=(4.4 * len(metrics), 3.4), layout="constrained")
    width = 0.8 / max(1, len(protos))
    for ax, (key, label) in zip(axes, metrics):
        for i, p in enumerate(protos):
            vals = [next(r[key] for r in rows if r["규약"] == p and r["프레임 오류율"] == e) for e in pers]
            ax.bar(np.arange(len(pers)) + i * width, vals, width=width, label=p)
        ax.set_xticks(np.arange(len(pers)) + width * (len(protos) - 1) / 2)
        ax.set_xticklabels([f"{e:g}" for e in pers])
        ax.set_xlabel("기준 프레임 오류율")
        ax.set_title(label)
    axes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("규약 비교 시나리오: 한 링크, 같은 지도 변화분 묶음(에피소드 아님, 합성 링크)")
    return fig


def encoding_rows(cells_list: Sequence[int] = (10, 100, 300, 1000), seed: int = 0) -> List[Dict[str, Any]]:
    """같은 지도 변화분 메시지의 json 대 compact 부호화 바이트(봉투 포함)."""
    from sim2d.comm import encode_message
    from sim2d_gen3.transport import decode_compact, encode_compact
    rows = []
    for n in cells_list:
        m = _map_messages(1, n, seed)[0]
        js, cp = len(encode_message(m)), len(encode_compact(m))
        ok = decode_compact(encode_compact(m)).payload == m.payload
        rows.append({"칸 수": n, "json 바이트": js, "compact 바이트": cp, "compact/json": round(cp / js, 3),
                     "칸당 json": round(js / n, 2), "칸당 compact": round(cp / n, 2), "복원 일치": "예" if ok else "아니오"})
    return rows


def _link_and_dist(spec_or_link):
    """(링크 구획, 실제 학습 프로필 목록, 실제 학습 규약 목록). [F3, F2 연계] spec 전체(``method``와 ``link``)를 받으면
    ``levels.training_distribution_of``(모듈 옵션 반영)로 학습 분포를 정하고, 링크 구획만 받으면 예전처럼 ``train_*``를 쓴다."""
    whole = getattr(spec_or_link, "method", None) is not None and getattr(spec_or_link, "link", None) is not None
    if whole:
        from sim2d_gen3.experiment.levels import training_distribution_of
        d = training_distribution_of(spec_or_link)
        return spec_or_link.link, list(d.get("profiles") or ()), list(d.get("protocols") or ())
    return spec_or_link, list(spec_or_link.train_profiles), list(spec_or_link.train_protocols)


def ladder_rows(link_spec) -> List[Dict[str, Any]]:
    """평가 조건(열화 사다리)과 2x2 일반화 칸. ``link_spec``은 spec 전체(권장, 모듈 옵션까지 반영한 실제 학습 분포) 또는
    링크 구획(예전 동작)."""
    from sim2d_gen3.experiment import classify_condition, get_condition
    link, tp, tq = _link_and_dist(link_spec)
    rows = []
    for name in link.eval_conditions:
        c = get_condition(name, link.custom_conditions)
        cell = classify_condition(link_spec, c)
        rows.append({"조건": name, "프로필": c.profile, "규약": c.protocol, "인코딩": c.encoding,
                     "정보 구조": c.info_structure, "2x2 칸": CELL_KO[cell],
                     "학습 프로필?": "예" if c.profile in tp else "아니오",
                     "학습 규약?": "예" if c.protocol in tq else "아니오", "비고": c.notes or "-"})
    return rows


def generalization_matrix(link_spec) -> Dict[str, Any]:
    """프로필 x 규약 표: 칸마다 2x2 분류와 그 칸에 놓인 평가 조건 이름(``classify_condition``과 같은 규칙).
    ``link_spec``은 spec 전체(권장) 또는 링크 구획."""
    from sim2d_gen3.experiment import classify_condition, get_condition
    from sim2d_gen3.experiment.levels import LinkCondition
    link, tp, tq = _link_and_dist(link_spec)
    conds = [get_condition(n, link.custom_conditions) for n in link.eval_conditions]
    profiles = list(dict.fromkeys(list(tp) + [c.profile for c in conds]))
    protocols = list(dict.fromkeys(list(tq) + list(PROTOCOLS)))
    cells = {}
    for p in profiles:
        for q in protocols:
            probe = LinkCondition("_probe", p, q)
            names = [c.name for c in conds if c.profile == p and c.protocol == q]
            cells[(p, q)] = {"category": classify_condition(link_spec, probe), "conditions": names,
                             "trained": p in tp and q in tq}
    return {"profiles": profiles, "protocols": protocols, "cells": cells}


def generalization_figure(link_spec):
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_rgb
    from matplotlib.patches import Patch
    g = generalization_matrix(link_spec)
    P, Q = g["profiles"], g["protocols"]
    img = np.ones((len(P), len(Q), 3))
    fig, ax = plt.subplots(figsize=(2.1 * len(Q) + 2.5, 0.75 * len(P) + 1.8), layout="constrained")
    for i, p in enumerate(P):
        for j, q in enumerate(Q):
            cell = g["cells"][(p, q)]
            rgb = np.array(to_rgb(CELL_COLORS[cell["category"]]))
            img[i, j] = rgb if cell["conditions"] or cell["trained"] else 1 - 0.25 * (1 - rgb)
            text = ("[학습]\n" if cell["trained"] else "") + ("\n".join(cell["conditions"]) or "(평가 없음)")
            ax.text(j, i, text, ha="center", va="center", fontsize=7.5)
    ax.imshow(img, aspect="auto")
    ax.set_xticks(range(len(Q)), Q, rotation=20, ha="right")
    ax.set_yticks(range(len(P)), P)
    ax.set_xlabel("규약")
    ax.set_ylabel("링크 프로필")
    ax.legend(handles=[Patch(color=CELL_COLORS[k], label=v) for k, v in CELL_KO.items()],
              loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8)
    ax.set_title("통신 일반화 2x2 배정(진한 칸 = 평가 조건 있음, [학습] = 학습 분포의 조합)")
    return fig


# ==================================================================================================== 5. 방법 모듈
def module_rows(slot: Optional[str] = None) -> List[Dict[str, Any]]:
    from sim2d_gen3.experiment import registry
    rows = []
    for e in registry.modules(slot):
        rows.append({"ID": e.plan_id or "-", "이름": e.name, "슬롯": e.slot, "정보 등급": e.info_class,
                     "구현 상태": e.status, "물결": e.wave if e.wave is not None else "-",
                     "핵심 아이디어": e.description, "근거 카드": ", ".join(e.paper_refs) or "-",
                     "요구": ", ".join(e.requires) or "-", "충돌": ", ".join(e.conflicts) or "-"})
    return rows


def assembly_check(spec) -> Dict[str, Any]:
    """선택한 방법 조립의 모듈별 등록 상태, 정보 등급(선언 대 도출), 요구·충돌 점검(레지스트리 R*, F5)."""
    from sim2d_gen3.experiment import registry
    rows = []
    for slot, name in spec.method.module_names():
        try:
            e = registry.get_module(name)
            rows.append({"슬롯": slot, "모듈": name, "등록": "예", "기대 슬롯": e.slot, "정보 등급": e.info_class,
                         "구현 상태": e.status, "ID": e.plan_id or "-"})
        except KeyError:
            rows.append({"슬롯": slot, "모듈": name, "등록": "아니오", "기대 슬롯": "-", "정보 등급": "-",
                         "구현 상태": "-", "ID": "-"})
    if spec.method.teacher:
        rows.append({"슬롯": "teacher", "모듈": spec.method.teacher, "등록": "-", "기대 슬롯": "-",
                     "정보 등급": "heuristic_guided", "구현 상태": "-", "ID": "교사"})
    derived = registry.derive_info_class(spec.method)
    report = spec.validate()
    findings = [f for f in report.all() if f.check_id.startswith("R") or f.check_id == "F5"]
    return {"rows": rows, "declared_info_class": spec.method.info_class, "derived_info_class": derived,
            "info_class_ok": derived == spec.method.info_class,
            "findings": finding_rows(findings), "ok": not any(f.severity == "error" for f in findings)}


# ==================================================================================================== 6. 공정성
def finding_rows(findings) -> List[Dict[str, Any]]:
    return [{"등급": SEVERITY_KO.get(f.severity, f.severity), "점검": f.check_id, "내용": f.message,
             "고치는 방법": f.fix or "-", "arm": ", ".join(f.arms) or "-", "근거 필드": ", ".join(f.fields) or "-"}
            for f in findings]


def fairness_summary(report, single: bool, spec=None) -> List[Dict[str, Any]]:
    """F1~F12 항목별 통과·경고·오류. 단일 spec에서는 행렬 범위 점검을 '행렬에서 점검'으로 표시한다."""
    from sim2d_gen3.experiment import CHECKS
    enabled = set(spec.fairness.enabled) if spec is not None else set(CHECKS)
    rows = []
    for cid, chk in CHECKS.items():
        errs = [f for f in report.errors if f.check_id == cid]
        warns = [f for f in report.warnings if f.check_id == cid]
        if errs:
            status = "오류"
        elif warns:
            status = "경고"
        elif cid not in enabled:
            status = "꺼짐"
        elif single and chk.scope == "matrix":
            status = "행렬에서 점검"
        elif chk.scope == "external":
            status = "학습 뒤 점검(용량 기록)"
        else:
            status = "통과"
        first = (errs or warns)
        rows.append({"ID": cid, "조건": chk.title, "기본 등급": SEVERITY_KO[chk.default_severity], "결과": status,
                     "내용": first[0].message if first else "-", "고치는 방법": chk.fix if first else "-"})
    return rows


_STATUS_STYLE = {"오류": "background:#fde2e1;color:#a40000;font-weight:bold",
                 "경고": "background:#fff4d6;color:#7a5200", "참고": "color:#555",
                 "통과": "color:#1d6b35"}


def html_table(rows: Sequence[Mapping[str, Any]], status_key: str, *, nowrap_first: bool = False) -> str:
    """상태 열 값에 따라 행 색을 칠한 HTML 표(오류 빨강, 경고 노랑)."""
    if not rows:
        return "<p>(행 없음)</p>"
    cols = list(rows[0])
    head = "".join(
        f"<th style='text-align:left{';white-space:nowrap' if (nowrap_first and i == 0) else ''}'>{html.escape(str(c))}</th>"
        for i, c in enumerate(cols))
    body = []
    for r in rows:
        style = _STATUS_STYLE.get(str(r.get(status_key)), "")
        body.append(
            f"<tr style='{style}'>"
            + "".join(
                f"<td style='text-align:left{';white-space:nowrap' if (nowrap_first and i == 0) else ''}'>{html.escape(str(r.get(c, '')))}</td>"
                for i, c in enumerate(cols))
            + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def matrix_diff_rows(matrix, skip: Sequence[str] = ("method.name", "method.plan_id", "preset_name")) -> List[Dict[str, Any]]:
    """arm마다 다른 필드만 보인다(이름표 필드 제외)."""
    fields = [f for f in matrix.differing() if f not in skip]
    rows = []
    for label, spec in matrix:
        d = spec.to_dict()
        row = {"arm": label, "ID": spec.method.plan_id, "정보 등급": spec.method.info_class,
               "해시": spec.spec_sha256()[:12]}
        for f in fields:
            v = dotted_get(d, f)
            row[f] = "-" if v in (None, [], ()) else (", ".join(map(str, v)) if isinstance(v, (list, tuple)) else v)
        rows.append(row)
    return rows


# ==================================================================================================== 7. 기준선 미리보기
PREVIEW_POLICIES = ("r0_nearest", "r0_cost_utility", "r1_local_window", "r2_distance_advantage", "r3_voronoi")


def load_eval_suite(root: Path):
    """``scripts/gen3/eval_suite.py``를 모듈로 불러온다(읽기·호출만, 수정하지 않는다)."""
    path = Path(root) / "scripts" / "gen3" / "eval_suite.py"
    name = "_nbtools_gen3_eval_suite"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def baseline_preview(root: Path, map_id: str, n_robots: int = 8, policies: Sequence[str] = PREVIEW_POLICIES,
                     max_decisions: int = 40, seed: int = 0, split: str = "val_v2", condition: str = "nominal",
                     custom_conditions: Optional[Mapping[str, Mapping]] = None) -> Dict[str, Any]:
    """지도 한 장, 작은 팀, 짧은 지평에서 비학습 기준선을 ``Gen3Env``로 돌려 탐색률 곡선과 행동 마스크 위반 수를 낸다.

    **성능 비교가 아니라 환경·기준선 동작 확인이다.** 하네스(``eval_suite``)의 환경 생성·정책 함수를 그대로 쓰고,
    마스크 위반은 오류로 멈추지 않고 센다. 보류 집합은 거부한다.
    """
    if split in HELD_OUT_SETS:
        raise NotebookToolError(f"{split}은 보류 집합이다. 미리보기는 train_v2 또는 val_v2에서만 한다.")
    if not 1 <= int(n_robots) <= 64:
        raise NotebookToolError("미리보기 로봇 수는 1~64대여야 한다(권장 4~16대).")
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.experiment import get_condition
    from sim2d_gen3.map_suite import load_map, load_suite_catalog
    es = load_eval_suite(root)
    cond = get_condition(condition, custom_conditions)
    catalog = load_suite_catalog(es._default_suite())
    loaded = load_map(map_id, catalog=catalog, allowed_sets=(split,))
    results = []
    for name in policies:
        args = es.make_parser().parse_args(["--split", split, "--policy", name, "--seeds", str(seed),
                                            "--agents", str(int(n_robots)), "--horizon", str(int(max_decisions)),
                                            "--link-profile", cond.profile, "--protocol", cond.protocol,
                                            "--encoding", cond.encoding])
        setup = es.policy_setup(name)
        kw = es.env_kwargs(args, setup, loaded.metadata)
        env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**es.RULES["off"]),
                      link_profile=cond.profile, protocol=es.make_protocol(args, cond.protocol),
                      link_seed_salt=es.map_salt(map_id), **kw)
        try:
            policy = es.policy_runtime(setup, env)
            obs, info = env.reset(seed=int(seed))
            trace, violations, steps = [], 0, 0
            for steps in range(1, int(max_decisions) + 1):
                mask = np.asarray(info["action_mask"], dtype=bool)
                flat = np.asarray(policy(env, obs, info), dtype=np.int64)
                rows_any = mask.any(axis=1)
                violations += int((~mask[np.arange(env.num_agents), flat] & rows_any).sum())
                w = env.action_width
                obs, _r, term, trunc, info = env.step([(int(v) % w, int(v) // w) for v in flat])
                trace.append(float(info["coverage"]))
                if term or trunc:
                    break
            summary = env.gen3_summary()
            results.append({"policy": name, "coverage_trace": trace, "decisions": steps,
                            "final_coverage": trace[-1] if trace else 0.0, "mask_violations": violations,
                            "mean_components": summary["mean_components"],
                            "clock_s": summary["clock_s"],
                            "app_bytes_delivered": summary["transport"].get("app_bytes_delivered")})
        finally:
            env.close()
    return {"map_id": map_id, "split": split, "n_robots": int(n_robots), "max_decisions": int(max_decisions),
            "seed": int(seed), "condition": cond.as_dict(), "results": results,
            "note": "환경·기준선 동작 확인용. 성능 비교가 아니다(지도 1장, 시드 1개, 짧은 지평)."}


def baseline_preview_rows(preview: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [{"기준선": r["policy"], "결정 수": r["decisions"], "마지막 탐색률": round(r["final_coverage"], 4),
             "마스크 위반": r["mask_violations"], "평균 통신 성분 수": round(r["mean_components"], 2),
             "전송 시계(s)": r["clock_s"], "전달 응용 바이트": r["app_bytes_delivered"]} for r in preview["results"]]


def baseline_preview_figure(preview: Mapping[str, Any]):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 3.6), layout="constrained")
    for r in preview["results"]:
        ax.plot(np.arange(1, len(r["coverage_trace"]) + 1), r["coverage_trace"], label=r["policy"])
    ax.set_xlabel("결정")
    ax.set_ylabel("탐색률")
    ax.legend(fontsize=8)
    ax.set_title(f"기준선 동작 확인({preview['map_id'][-14:]}, {preview['n_robots']}대). 성능 비교가 아님")
    return fig


# ==================================================================================================== 8. 예산
def learner_status(root: Path) -> List[Dict[str, Any]]:
    """학습기 파일이 있는지(임포트하지 않고 파일 존재만)와 레지스트리 구현 상태 수."""
    from sim2d_gen3.experiment import registry
    learn = Path(root) / "sim2d_gen3" / "learn"
    rows = []
    for rel, role in (("protocols.py", "모듈 프로토콜(계약 6.1절)"), ("run.py", "독립 프로세스 실행기(python -m ...learn.run)"),
                      ("bench.py", "처리량 측정 도구(python -m ...learn.bench)")):
        rows.append({"파일": f"sim2d_gen3/learn/{rel}", "역할": role,
                     "상태": "있음" if (learn / rel).is_file() else "도구 준비 중(작업 T)"})
    entries = registry.modules()
    impl = sum(e.status == "implemented" for e in entries)
    rows.append({"파일": "experiment/registry.py", "역할": "방법 모듈 등록",
                 "상태": f"구현 {impl}/{len(entries)}개(나머지 planned)"})
    return rows


def eval_set_counts(catalog, sets: Iterable[str], families=None, max_maps: Optional[int] = None) -> Dict[str, int]:
    out = {}
    for s in sets:
        ids = catalog.ids(s) if s in catalog.sets else ()
        if families:
            ids = tuple(i for i in ids if catalog.records[i].get("family") in families)
        out[s] = len(ids) if max_maps is None else min(len(ids), int(max_maps))
    return out


def _effective_cells(s) -> Dict[str, Any]:
    """[F3, F2 연계] ``experiment.effective_decisions(spec)``의 예산 종류·계산 방식·실제 총 환경 결정(BC 포함, 올림 이후).
    노트북 쪽에서 따로 계산하지 않는다."""
    if s.method.kind != "learned":
        return {"예산 종류": "-", "예산 계산": "-", "실제 총 환경 결정(BC 포함)": "-"}
    try:
        from sim2d_gen3.experiment import effective_decisions
        e = effective_decisions(s)
    except Exception as exc:  # noqa: BLE001
        return {"예산 종류": f"오류: {type(exc).__name__}: {str(exc)[:80]}", "예산 계산": "-",
                "실제 총 환경 결정(BC 포함)": "-"}
    tot = e.get("total_env_decisions")
    return {"예산 종류": e.get("budget_kind"), "예산 계산": e.get("budget_accounting"),
            "실제 총 환경 결정(BC 포함)": f"{int(tot):,}" if tot is not None else "미정"}


def budget_rows(matrix, set_counts: Mapping[str, int]) -> List[Dict[str, Any]]:
    """arm별 학습 예산과 평가 규모. 학습 예산이 None이면 임의 값을 만들지 않고 '미정'으로 둔다.
    [F3, F2 연계] 예산 종류(``budget_kind``: ppo, bc_plus_ppo, bc_only)와 ``train.budget_accounting``, 실제 총 환경 결정 수
    (``effective_decisions``, BC 포함·올림 이후)를 함께 보인다."""
    rows = []
    for label, s in matrix:
        maps = sum(set_counts.get(e, 0) for e in s.course.eval_sets)
        episodes = maps * s.eval.seeds_per_map * len(s.link.eval_conditions)
        td = s.train.total_decisions
        learned = s.method.kind == "learned"
        rows.append({"arm": label, "종류": "학습" if learned else "비학습",
                     "학습 결정 수(시드당)": (f"{int(td * s.train.budget_factor):,}" if td is not None else
                                        f"미정({s.train.budget_note})") if learned else "-",
                     "배수": s.train.budget_factor if learned else "-", "학습 시드": len(s.train.seeds) if learned else "-",
                     "평가 지도 수": maps, "평가 조건 수": len(s.link.eval_conditions),
                     "평가 에피소드(시드당)": episodes, "평가 최대 결정 수(시드당)": f"{episodes * s.eval.horizon:,}",
                     **_effective_cells(s)})
    return rows


def bench_command(spec_path: str = "<OUT_DIR>/arms/<arm>.json", python: Optional[str] = None) -> str:
    """처리량 측정 명령 미리보기(실행하지 않는다). ``sim2d_gen3.learn.bench``의 필수 인자 ``--spec``만 보인다(다른 인자:
    ``--decisions``, ``--robots``, ``--with-update``, ``--device``, ``--out``)."""
    exe = python or sys.executable
    return f'"{exe}" -m sim2d_gen3.learn.bench --spec "{spec_path}"'


# ==================================================================================================== 9. 저장과 사전등록 초안
def prereg_draft(matrix, report, base_spec, hypotheses: Sequence[str] = (), created: str = "") -> str:
    """사전등록 초안(마크다운). **동결 기록이 아니다.** 성능 목표는 제안값이며 '미동결'로 표시한다."""
    from sim2d_gen3.experiment import GENERALIZATION_GRID, generalization_grid
    s = base_spec
    t = s.targets
    lines = [
        "# 사전등록 초안 (PREREG_DRAFT, 미동결)",
        "",
        f"- 상태: **초안, 미동결**. 생성 {created or '-'}. 이 파일은 동결 기록(FROZEN)이 아니며 동결은 사용자만 한다.",
        "- 계약: `docs/research/stage1_experiment_framework_plan_20261118.md`.",
        f"- 링크 한계: {LINK_NOTICE}",
        "",
        "## 1. 가설",
    ]
    hyp = list(hypotheses) or [
        "H1(P-min): 학습 arm 가운데 하나 이상이 가장 강한 비학습 기준선보다 미관측 지도에서 D95 RMST를 "
        f"{t.p_min_rel_reduction:.0%} 이상 줄인다(제안값).",
        "H2(P-robust): 열화 강건 학습 arm이 열화 조건에서 D95 증가폭을 열화 일치 기준선보다 "
        f"{t.p_robust_rel_reduction:.0%} 이상 줄인다(제안값).",
        "H3: 이득은 정보 등급별로 따로 보고한다(heuristic_guided arm의 이득을 self arm과 섞지 않는다).",
    ]
    lines += [f"- {h}" for h in hyp]
    lines += ["", "## 2. arm 목록과 해시", "",
              "| arm | ID | 종류 | 정보 등급 | spec_sha256 |", "|---|---|---|---|---|"]
    for label, sp in matrix:
        lines.append(f"| {label} | {sp.method.plan_id} | {sp.method.kind} | {sp.method.info_class} | `{sp.spec_sha256()}` |")
    if matrix.dropped_duplicates:
        lines += ["", f"- 내용이 같아 빠진 arm: {matrix.dropped_duplicates}"]
    lines += ["", "## 3. 공정성 점검 결과", "",
              f"- 판정: {'통과' if report.ok else '실패'} (오류 {len(report.errors)}, 경고 {len(report.warnings)}, "
              f"참고 {len(report.info)})"]
    lines += [f"- {SEVERITY_KO[f.severity]} {f.check_id}: {f.message}" for f in [*report.errors, *report.warnings]]
    lines += ["", "## 4. 통신 일반화 배정(학습 전 동결 대상)", "",
              f"- 학습 프로필: {', '.join(s.link.train_profiles)}; 학습 규약: {', '.join(s.link.train_protocols)}; "
              f"정보 구조 {s.link.info_structure}"]
    grid = generalization_grid(s)          # [F3, F2 연계] spec 전체: 모듈 옵션까지 반영한 실제 학습 분포로 분류
    lines += [f"- {GENERALIZATION_GRID[k]}: {', '.join(v) or '(없음)'}" for k, v in grid.items()]
    lines += ["", "## 5. 성능 목표(제안값, 미동결)", "",
              f"- P-min {t.p_min_rel_reduction:.0%}, P-robust {t.p_robust_rel_reduction:.0%}, 판정 규칙 "
              f"`{t.decision_rule}`, 상태 `{t.status}`. R0/R2 재측정 뒤 사용자가 동결한다.",
              "", "## 6. 선택 규칙", "",
              f"- `{s.train.selection_rule}`, 선택 집합 `{s.train.selection_split}`에서만. 조기 종료 "
              f"`{s.train.early_stopping}`. 사후 선택 금지(F11).",
              "", "## 7. 통계 방법", "",
              f"- 지표: {', '.join(s.eval.metrics)}. 보고: {', '.join(s.eval.report)}.",
              f"- 부트스트랩: {dict(s.eval.bootstrap)}. 짝: `{s.eval.pairing}`. 지평 {s.eval.horizon} 결정(검열).",
              f"- 학습 시드: {list(s.train.seeds)}; 학습 예산: "
              f"{s.train.total_decisions if s.train.total_decisions is not None else '미정(' + s.train.budget_note + ')'}.",
              "", "## 8. 보류 집합 사용 규칙", "",
              "- `test_id`, `test_family`, `test_external`은 이 초안을 사용자가 동결하고 FROZEN 기록을 만든 뒤에만 "
              "평가한다(F10). 선택·조기 종료는 검증 집합에서만 한다.",
              f"- 현재 평가 집합: {', '.join(s.course.eval_sets)}.", ""]
    return "\n".join(lines)


def export_design(matrix, out_dir, prereg_text: str, report=None, overwrite: bool = False) -> List[Path]:
    """``out_dir``에 ``matrix.json``, ``arms/*.json``, ``PREREG_DRAFT.md``(와 공정성 보고 JSON)를 쓴다.

    이미 ``matrix.json``이 있으면 ``overwrite=True``가 아닌 한 거부한다. 동결 기록 파일은 만들지 않는다.
    """
    out = Path(out_dir)
    if (out / "matrix.json").exists() and not overwrite:
        raise NotebookToolError(f"{out / 'matrix.json'}이 이미 있다. 다른 OUT_SUBDIR을 쓰거나 덮어쓸 때만 "
                                f"overwrite=True로 부른다.")
    if "FROZEN" in prereg_text.splitlines()[0]:
        raise NotebookToolError("초안 제목에 FROZEN이 들어가면 안 된다. 동결 기록은 사용자만 만든다.")
    written = [matrix.save(out)]
    written += sorted((out / "arms").glob("*.json"))
    p = safe_join(out, "PREREG_DRAFT.md")
    p.write_text(prereg_text, encoding="utf-8")
    written.append(p)
    if report is not None:
        q = safe_join(out, "fairness_report.json")
        q.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(q)
    return written
