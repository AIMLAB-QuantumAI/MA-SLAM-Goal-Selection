"""[Gen.3.7] 통신 규약 연구(P1, S1, S2, S3, S4 사전등록, 실제 통신 스택 재생) 결과를 역할 노트북에서 읽는 도구.

역할 노트북 ``00_setup``, ``03_aux``, ``04_benchmark``, ``05_mockup``의 Generation 3 절이 쓴다.

* 저장된 결과 파일(``outputs/gen3/`` 아래 JSON)과 코드의 공개 상수·함수만 읽는다. 시뮬레이션과 평가를 실행하지 않고 어떤 파일도
  쓰지 않는다.
* 판정(G1-S, G1-N, E0 가설, G2)은 판정기가 저장한 값을 그대로 옮긴다. 이 모듈은 판정을 다시 계산하거나 문구를 바꾸지 않는다.
* 모든 함수는 값(표 행 목록, 사전, ``matplotlib.figure.Figure``)을 돌려준다. 파일이 없으면 ``None`` 또는 빈 목록이다.

결과 위치(``outputs/gen3`` 아래 상대 경로)는 아래 상수가 기본값이고, 노트북 셀의 변수로 바꿀 수 있다.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from matplotlib.figure import Figure

#: P1 평가 결과(분석 요약) 폴더. ``outputs/gen3`` 아래 상대 경로.
P1_EVAL_REL = "p1_protocol_20261201/eval_out"
#: P1 분석 요약 묶음: 표 제목 -> 폴더 이름(``results_summary.json``을 담는다).
P1_ANALYSES = {"시드 0": "analysis_p1", "시드 0, 1, 2 합산": "analysis_p1_seeds012"}
#: S1 판정기 원문(``benchmark_s1_queue.py analyze``의 출력).
S1_REPORT_REL = "s1_20261201/analysis/report.json"
#: 실제 통신 스택 재생 결과 폴더(``exp_real_report.py``의 ``report.json``과 실행별 JSON).
REAL_RESULTS_REL = "p1_protocol_20261201/handoff/real/results"
#: 근거 문서(프로젝트 루트 기준).
DOCS = {"p1": "docs/research/proposal/20261201_p1_protocol_results.md",
        "s1": "docs/research/proposal/20261201_s1_results.md",
        "s1_prereg": "docs/research/proposal/20261201_s1_prereg.md",
        "s2_spec": "docs/research/proposal/20261201_s2_baseline_fidelity_spec.md",
        "s3_spec": "docs/research/proposal/20261202_s3_hybrid_spec.md",
        "s3_prereg": "docs/research/proposal/20261202_s3_prereg.md",
        "s4_prereg": "docs/research/proposal/20261207_gen38_prereg.md",
        "wsl": "docs/research/proposal/20261201_wsl_linux_environment.md",
        "real": "scripts/gen3/real_protocol/README.md"}

#: P1 분석기의 팔 키 -> (표기, 공유 정책과 전송 규약의 코드 이름). 표기는 노트북 용어 표의 이름과 같다.
P1_ARMS: Dict[str, Tuple[str, str]] = {
    "bjson": ("현행 방식(json 인코딩)", "all_pairs, e2e_message_arq, json"),
    "bcompact": ("현행 방식(기준)", "all_pairs, e2e_message_arq, compact"),
    "tcp": ("TCP형 전송", "all_pairs, tcp_like"),
    "ddsadj": ("DDS형 전송(조정 설정)", "all_pairs, dds_reliable_like"),
    "ddsspec": ("DDS형 전송(지도 공유 설정)", "all_pairs, dds_reliable_like"),
    "relay": ("이웃 중계", "neighbor_relay"),
    "relaycap": ("이웃 중계+묶음 상한", "neighbor_relay_cap"),
    "relaydedup": ("이웃 중계+중복 억제", "neighbor_relay_dedup"),
    "relayprio": ("이웃 중계+근접 우선", "neighbor_relay_prio"),
    "relaysync": ("이웃 중계+비트맵 요약", "neighbor_relay_sync"),
    "relaysyncb": ("이웃 중계+영역 요약", "neighbor_relay_syncb"),
    "relayprio_tcp": ("이웃 중계+근접 우선(TCP형 전송 위)", "neighbor_relay_prio, tcp_like"),
    "ideal": ("이상 링크 참조", "all_pairs, legacy_ideal"),
    "nominal": ("보통 Wi-Fi 링크 참조", "all_pairs, nominal"),
}
#: 보조 프로필 요약의 ``bestrelay`` 키는 사전 지정 제안(이웃 중계+근접 우선)이다(분석 요약의 ``meta.aux_conditions``).
P1_AUX_ALIAS = {"bestrelay": "relayprio"}
#: 기준선 키 -> 표기(S1 판정기의 ``tcp``, ``ddsadj``, ``bcompact``).
S1_BASELINES = {"bcompact": "현행 방식", "tcp": "TCP형 전송", "ddsadj": "DDS형 전송"}
POLICY_LABELS = {"r1": "R1", "r1ab": "R1+AB", "pooled": "두 정책 합산"}


# ------------------------------------------------------------------------------------------------ 공통
def gen3_out(root: Path) -> Path:
    """Generation 3 결과 폴더(``outputs/gen3``, 환경변수 ``MA_SLAM_GEN3_OUT``가 있으면 그 폴더)."""
    from sim2d_gen3.nbtools.common import output_root
    return output_root(Path(root))


def read_json(path: Path) -> Optional[Any]:
    """JSON 파일을 읽는다. 없거나 비어 있으면 ``None``(파일을 만들지 않는다)."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _num(v: Any, fmt: str = "{:.3f}") -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "-"
    return fmt.format(v)


def _ci(lo: Any, hi: Any, fmt: str = "{:.3f}") -> str:
    if lo is None or hi is None:
        return "-"
    return f"[{_num(lo, fmt)}, {_num(hi, fmt)}]"


def _signed(v: Any) -> str:
    return "-" if v is None else f"{v:+.2f}"


# ------------------------------------------------------------------------------------------------ P1
def load_p1_summaries(root: Path, eval_rel: str = P1_EVAL_REL) -> Dict[str, Optional[Dict[str, Any]]]:
    """P1 분석 요약(``results_summary.json``) 묶음: 표 제목 -> 요약(없으면 ``None``)."""
    base = gen3_out(root) / eval_rel
    return {title: read_json(base / folder / "results_summary.json") for title, folder in P1_ANALYSES.items()}


def p1_arm_label(key: str) -> str:
    return P1_ARMS.get(P1_AUX_ALIAS.get(key, key), (key, key))[0]


def _p1_row(arm: str, stats: Mapping[str, Any], policy: str, ref: str) -> Dict[str, Any]:
    label, codename = P1_ARMS.get(P1_AUX_ALIAS.get(arm, arm), (arm, arm))
    is_ref = arm == ref
    return {"팔": label, "코드 이름": f"`{codename}`", "정책": POLICY_LABELS.get(policy, policy),
            "지도 수": stats.get("n_maps"), "D95 평균": _num(stats.get("d95_mean"), "{:.1f}"),
            "기준 대비 비": "1.000(기준)" if is_ref else _num(stats.get("ratio")),
            "95% 구간": "-" if is_ref else _ci(stats.get("ci_lo"), stats.get("ci_hi")),
            "빠른 지도 / 느린 지도": "-" if is_ref else f"{stats.get('faster', '-')} / {stats.get('slower', '-')}",
            "검열": stats.get("censored"), "전달 %": _num(stats.get("deliv"), "{:.1f}"),
            "생성 MB": _num(stats.get("mb"), "{:.2f}")}


def p1_main_rows(summary: Optional[Mapping[str, Any]], policies: Sequence[str] = ("pooled",)) -> List[Dict[str, Any]]:
    """주 조건(rate1e4, compact) 팔별 행. 순서는 :data:`P1_ARMS`의 순서, 분석기에만 있는 팔은 그 뒤."""
    if not summary:
        return []
    main = summary.get("main") or {}
    ref = (summary.get("meta") or {}).get("ref_arm", "bcompact")
    order = [k for k in P1_ARMS if k in main] + [k for k in main if k not in P1_ARMS]
    return [_p1_row(arm, main[arm][pol], pol, ref) for arm in order for pol in policies if pol in (main[arm] or {})]


def p1_aux_rows(summary: Optional[Mapping[str, Any]], policy: str = "pooled") -> List[Dict[str, Any]]:
    """보조 프로필(rate1e5, loss30, nominal) 팔별 행. 프로필 열을 앞에 붙인다."""
    if not summary:
        return []
    ref = (summary.get("meta") or {}).get("ref_arm", "bcompact")
    rows = []
    for profile, arms in (summary.get("aux") or {}).items():
        for arm, by_policy in arms.items():
            if policy in (by_policy or {}):
                rows.append({"프로필": profile, **_p1_row(arm, by_policy[policy], policy, ref)})
    return rows


def p1_conditions(summary: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """분석 요약의 팔 -> 평가 조건 이름 대응(``meta.main_conditions``)."""
    if not summary:
        return []
    cond = (summary.get("meta") or {}).get("main_conditions") or {}
    return [{"팔": p1_arm_label(k), "평가 조건 이름": f"`{v}`"} for k, v in cond.items()]


def p1_ratio_figure(summary: Optional[Mapping[str, Any]], title: str, policy: str = "pooled") -> Figure:
    """주 조건 팔별 기준 대비 D95 비와 95% 구간(가로 막대 구간 그림). 1.0 = 현행 방식과 같음, 작을수록 빠름."""
    fig = Figure(figsize=(7.5, 4.8))
    ax = fig.add_subplot(1, 1, 1)
    rows = []
    if summary:
        main = summary.get("main") or {}
        ref = (summary.get("meta") or {}).get("ref_arm", "bcompact")
        for arm in [k for k in P1_ARMS if k in main] + [k for k in main if k not in P1_ARMS]:
            st = (main.get(arm) or {}).get(policy)
            if arm == ref or not st or st.get("ratio") is None:
                continue
            rows.append((p1_arm_label(arm), st["ratio"], st.get("ci_lo"), st.get("ci_hi")))
    if not rows:
        ax.text(0.5, 0.5, "저장된 P1 분석 요약이 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    ys = list(range(len(rows)))[::-1]
    for y, (label, r, lo, hi) in zip(ys, rows):
        color = "#2ca02c" if (hi is not None and hi < 1.0) else ("#d62728" if (lo is not None and lo > 1.0) else "#7f7f7f")
        if lo is not None and hi is not None:
            ax.plot([lo, hi], [y, y], color=color, lw=2)
        ax.plot([r], [y], "o", color=color)
    ax.axvline(1.0, color="black", lw=1, ls="--")
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlabel("현행 방식 대비 D95 비(작을수록 빠름, 점은 비, 선은 95% 구간)")
    ax.set_title(title)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    return fig


# ------------------------------------------------------------------------------------------------ S1
def load_s1_report(root: Path, rel: str = S1_REPORT_REL) -> Optional[Dict[str, Any]]:
    return read_json(gen3_out(root) / rel)


def s1_status_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """판정기의 상태와 요약 문구를 그대로 옮긴 행."""
    if not report:
        return []
    s1a = report.get("s1a") or {}
    fails = s1a.get("g1n_fail_cells") or []
    fail_txt = "<br>".join(f"{c.get('profile')}, {c.get('model')}, {S1_BASELINES.get(c.get('baseline'), c.get('baseline'))}: "
                           f"{c.get('label_final', c.get('label'))}" for c in fails) or "없음"
    return [{"항목": "판정기 상태", "값": report.get("status")},
            {"항목": "판정 요약", "값": report.get("summary")},
            {"항목": "G1-S", "값": s1a.get("g1s_status")},
            {"항목": "G1-N", "값": s1a.get("g1n_status")},
            {"항목": "G1-N 미통과 칸", "값": fail_txt},
            {"항목": "분석 시드, 정책, 지도 수", "값": f"{s1a.get('seeds')}, {s1a.get('models')}, {s1a.get('n_maps')}"}]


def s1_g1s_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not report:
        return []
    rows = []
    for profile, by_base in ((report.get("s1a") or {}).get("g1s") or {}).items():
        for base, c in by_base.items():
            rows.append({"프로필": profile, "비교 기준선": S1_BASELINES.get(base, base), "비(제안 / 기준선)": _num(c.get("ratio")),
                         "95% 구간": _ci(c.get("ci_lo"), c.get("ci_hi")), "판정기 표시": c.get("label"),
                         "빠른 지도 / 느린 지도": f"{c.get('faster_maps')} / {c.get('slower_maps')}",
                         "검열 의존": c.get("censoring_dependent") or "-"})
    return rows


def s1_g1n_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not report:
        return []
    rows = []
    for profile, by_model in ((report.get("s1a") or {}).get("g1n") or {}).items():
        for model, by_base in by_model.items():
            for base, c in by_base.items():
                rows.append({"프로필": profile, "정책": model, "비교 기준선": S1_BASELINES.get(base, base),
                             "비": _num(c.get("ratio")), "95% 구간": _ci(c.get("ci_lo"), c.get("ci_hi")),
                             "제안만 검열 쌍": c.get("cens_excess"),
                             "칸 판정": c.get("label_final", c.get("label"))})
    return rows


def s1_descriptive_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """기술 통계(판정에 쓰지 않음): 여유 비 H, 현행 방식의 전파 점유율·지연·전달 비율·성분 수, 기준선별 현행 대비 비."""
    if not report:
        return []
    rows = []
    for profile, d in ((report.get("s1a") or {}).get("descriptive") or {}).items():
        h = d.get("H") or {}
        b = d.get("bcompact") or {}
        pv = d.get("pooled_vs_bcompact") or {}
        ci = h.get("ci") or [None, None]
        row = {"프로필": profile, "H(현행 / 이상 링크)": _num(h.get("value")), "H 95% 구간": _ci(ci[0], ci[1]),
               "현행 전파 점유율": _num(b.get("util")), "현행 평균 지연 s": _num(b.get("lat"), "{:.2f}"),
               "현행 전달 비율": _num(b.get("deliv")), "현행 평균 성분 수": _num(b.get("comp"), "{:.2f}")}
        for key, label in (("tcp", "TCP형 / 현행"), ("ddsadj", "DDS형 / 현행"), ("relayprio", "제안 / 현행")):
            c = pv.get(key) or {}
            row[label] = f"{_num(c.get('ratio'))} {_ci(c.get('ci_lo'), c.get('ci_hi'))}" if c else "-"
        rows.append(row)
    return rows


def e0_contrast_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not report:
        return []
    rows = []
    for name, c in ((report.get("e0") or {}).get("contrasts") or {}).items():
        rows.append({"대비": name, "평균(결정)": _signed(c.get("mean")),
                     "95% 구간": "-" if c.get("ci_lo") is None else f"[{c['ci_lo']:+.2f}, {c['ci_hi']:+.2f}]",
                     "지도 수": c.get("n_maps"), "검열 지도": c.get("censored_maps"),
                     "판정기 표시": c.get("label_final", c.get("label"))})
    return rows


def e0_hypothesis_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not report:
        return []
    e0 = report.get("e0") or {}
    rows = [{"구분": "가설 판정", "항목": k, "판정기 출력": v} for k, v in (e0.get("hypotheses") or {}).items()]
    rows += [{"구분": "S3 행동", "항목": k, "판정기 출력": v} for k, v in (e0.get("s3_actions") or {}).items()]
    return rows


# ------------------------------------------------------------------------------------------------ S2(기존 방법 기준선)
#: 기준선 정책 이름 -> 표준 표기(명세 v3.1 1절, 원문 서지 키는 3절).
BASELINE_LABELS = {"marble_diff": "MARBLE형", "mocha_pull": "MOCHA형", "delta_crdt": "δ-CRDT형",
                   "shi_ogm_sync": "Shi형", "no_map": "지도 미공유 대조군"}


def _spec_text(spec: Any) -> Dict[str, str]:
    """``share_baselines.common.OptionSpec``(또는 기존 정책의 ``(형, None 허용)`` 쌍)을 표 칸으로."""
    if isinstance(spec, tuple):
        typ, nullable = spec
        return {"형": getattr(typ, "__name__", str(typ)), "기본값": "-", "허용 값": "None 허용" if nullable else "-"}
    out = {"형": str(getattr(spec, "kind", "-")), "기본값": repr(getattr(spec, "default", "-"))}
    choices = getattr(spec, "choices", None)
    lo, hi = getattr(spec, "lo", None), getattr(spec, "hi", None)
    if choices:
        out["허용 값"] = ", ".join(map(str, choices))
    elif lo is not None and hi is not None:
        out["허용 값"] = f"{'(' if getattr(spec, 'lo_open', False) else '['}{lo}, {hi}]"
    elif lo is not None:
        out["허용 값"] = f"{'>' if getattr(spec, 'lo_open', False) else '>='} {lo}"
    elif hi is not None:
        out["허용 값"] = f"<= {hi}"
    else:
        out["허용 값"] = "-"
    return out


def baseline_registry_rows() -> List[Dict[str, Any]]:
    """기준선 등록부(``sim2d_gen3.share_baselines.REGISTRY``)의 정책 이름, 모듈, 클래스, 구현 여부, 팔 표현·direct 선언."""
    from sim2d_gen3.share_baselines import REGISTRY, policy_class
    rows = []
    for name, (module, cls_name) in REGISTRY.items():
        cls = policy_class(name)
        implemented = bool(getattr(cls, "IMPLEMENTED", False))
        try:
            traits = dict(cls.arm_traits({})) if implemented else {}
        except Exception as exc:                    # 선언 함수가 옵션을 요구하면 그 사유를 보인다
            traits = {"representation": f"확인 불가({type(exc).__name__})", "direct": "-"}
        rows.append({"정책 이름": f"`{name}`", "표기": BASELINE_LABELS.get(name, name),
                     "모듈": f"`sim2d_gen3/share_baselines/{module}.py`", "클래스": f"`{cls_name}`",
                     "구현": "됨" if implemented else "자리만", "옵션 수": len(getattr(cls, "OPTION_SCHEMA", {}) or {}),
                     "지도 표현": traits.get("representation", "-"), "direct 사용": traits.get("direct", "-")})
    return rows


def baseline_option_rows(names: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """정책별 옵션 스키마(``sim2d_gen3.share.option_schema``): 옵션 이름, 형, 기본값, 허용 값."""
    from sim2d_gen3.share import BASELINE_SHARE_POLICIES, option_schema
    rows = []
    for name in (list(names) if names is not None else list(BASELINE_SHARE_POLICIES)):
        schema = option_schema(name)
        if not schema:
            rows.append({"정책 이름": f"`{name}`", "옵션": "(옵션 없음)", "형": "-", "기본값": "-", "허용 값": "-"})
        for opt, spec in schema.items():
            rows.append({"정책 이름": f"`{name}`", "옵션": f"`{opt}`", **_spec_text(spec)})
    return rows


def baseline_arm_rows(profile: str = "rate1e4", protocol: str = "e2e_message_arq", encoding: str = "compact",
                      names: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """정책별 기본 옵션 설정의 팔 식별자(``share_baselines.arm.arm_identity_from_setting``, 명세 C9). 소스 해시는 지금 작업 트리 기준이다."""
    from sim2d_gen3.share import BASELINE_SHARE_POLICIES
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    rows = []
    for name in (list(names) if names is not None else ["all_pairs", "neighbor_relay_syncb", *BASELINE_SHARE_POLICIES]):
        setting = {"share": name, "options": {}, "protocol": protocol, "encoding": encoding}
        try:
            out = arm_identity_from_setting(setting, profile)
            ident = out["identity"]
            rows.append({"정책 이름": f"`{name}`", "팔 식별자": f"`{out['arm_id']}`", "지도 표현": ident["representation"],
                         "direct": ident["direct"], "큐": ident["queue"], "정보 구조": ident["info"],
                         "소스 해시 앞 12자": ident["source"][:12]})
        except Exception as exc:                    # 구현 전 정책 등: 사유만 보인다
            rows.append({"정책 이름": f"`{name}`", "팔 식별자": f"계산 불가({type(exc).__name__}: {str(exc)[:80]})",
                         "지도 표현": "-", "direct": "-", "큐": "-", "정보 구조": "-", "소스 해시 앞 12자": "-"})
    return rows


def load_tuning_plan_module(root: Path):
    """조정 도구 ``scripts/gen3/tune_select.py``를 경로로 불러온다(Generation 3 스크립트, 공개 함수만 쓴다)."""
    import importlib.util
    path = Path(root) / "scripts" / "gen3" / "tune_select.py"
    spec = importlib.util.spec_from_file_location("_gen3_tune_select_for_notebook", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_g2_module(root: Path):
    """G2 판정 도구 ``scripts/gen3/analysis/g2_decide.py``를 경로로 불러온다(공개 함수만 쓴다)."""
    import importlib.util
    path = Path(root) / "scripts" / "gen3" / "analysis" / "g2_decide.py"
    spec = importlib.util.spec_from_file_location("_gen3_g2_decide_for_notebook", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tuning_plan_rows(plan: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """동결 조정 계획의 방법별 후보 수, F-A 통과 수, 실행 설정(명세 11.3~11.4절)."""
    if not plan:
        return []
    rows = []
    for method, entry in (plan.get("methods") or {}).items():
        cands = entry.get("candidates") or []
        passed = [c for c in cands if str(c.get("fa", "")).lower() not in ("exclude", "excluded", "fail", "제외")]
        setting = entry.get("setting") or {}
        rows.append({"방법": BASELINE_LABELS.get(method, "제안(이웃 중계+영역 요약)" if method == "neighbor_relay_syncb" else method),
                     "정책 이름": f"`{method}`", "후보 수": len(cands), "F-A 판정 값": ", ".join(sorted({str(c.get('fa')) for c in cands})),
                     "실행 후보 수": len(passed), "전송·인코딩": f"{setting.get('protocol', '-')}, {setting.get('encoding', '-')}",
                     "direct": setting.get("direct", "-")})
    return rows


def tuning_condition_rows(plan: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    if not plan:
        return []
    cond = plan.get("condition") or {}
    maps = plan.get("maps") or []
    return [{"항목": "분할, 지도", "값": f"{plan.get('split')}, {len(maps)}장(" + ", ".join(m.get("map_id", "?") for m in maps) + ")"},
            {"항목": "시드, 지평, 로봇 수", "값": f"{plan.get('seeds')}, {plan.get('horizon')}결정, {plan.get('agents')}대"},
            {"항목": "조건", "값": ", ".join(f"{k}={v}" for k, v in cond.items())},
            {"항목": "시점 기록, 검열 한도", "값": f"{plan.get('checkpoint_decision')}결정, {plan.get('max_censored')}개"}]


def selection_rows(records: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """``tune_select.py select --out``이 저장한 선택 기록(방법 -> 기록)의 요약."""
    rows = []
    for method, rec in records.items():
        chosen = rec.get("chosen") or rec.get("selected") or {}
        if isinstance(chosen, Mapping):
            name, opts = chosen.get("name", "-"), chosen.get("options", {})
        else:
            name, opts = chosen, rec.get("options", {})
        rows.append({"방법": BASELINE_LABELS.get(method, method), "상태": rec.get("status", "-"), "선택 후보": name,
                     "옵션": ", ".join(f"{k}={v}" for k, v in (opts or {}).items()) or "-"})
    return rows


def g2_result_rows(result: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """``g2_decide.py judge --out``이 저장한 판정의 상태와 실패 코드(판정기 출력 그대로)."""
    if not result:
        return []
    keep = ("state", "codes", "plan_sha256", "reasons", "errors")
    return [{"항목": k, "판정기 출력": json.dumps(result.get(k), ensure_ascii=False) if not isinstance(result.get(k), str) else result.get(k)}
            for k in keep if k in result]


def find_s2_outputs(root: Path, folder: Optional[str]) -> Dict[str, Any]:
    """S2 결과 폴더(``outputs/gen3`` 아래 상대 이름)의 선택 기록(``selection_*.json``)과 G2 판정(``g2_judge*.json``)을 찾는다.
    폴더를 주지 않으면 ``outputs/gen3/s2_*`` 가운데 이름순 마지막 폴더를 본다. 아무것도 만들지 않는다."""
    base = gen3_out(root)
    if folder:
        cand = base / folder
    else:
        dirs = sorted(p for p in base.glob("s2_*") if p.is_dir())
        cand = dirs[-1] if dirs else None
    out: Dict[str, Any] = {"folder": None, "selections": {}, "judge": None, "judge_file": None}
    if cand is None or not cand.is_dir():
        return out
    out["folder"] = cand
    for p in sorted(cand.rglob("selection_*.json")):
        rec = read_json(p)
        if isinstance(rec, Mapping):
            out["selections"][str(rec.get("method") or p.stem.replace("selection_", ""))] = rec
    judges = sorted(cand.rglob("g2_judge*.json"))
    if judges:
        out["judge_file"] = judges[-1]
        out["judge"] = read_json(judges[-1])
    return out


# ------------------------------------------------------------------------------------------------ S3(하이브리드)
HYBRID_POLICY = "hybrid_rah"


def hybrid_status() -> Dict[str, Any]:
    """하이브리드 공유 정책(``hybrid_rah``)이 공유 정책 목록에 등록됐는지(구현 여부). 등록 전이면 ``registered``가 거짓이다."""
    from sim2d_gen3 import share
    registered = HYBRID_POLICY in getattr(share, "SHARE_POLICIES", ())
    out: Dict[str, Any] = {"policy": HYBRID_POLICY, "registered": registered, "options": []}
    if registered:
        try:
            out["options"] = sorted(share.option_schema(HYBRID_POLICY))
        except Exception as exc:                    # 등록됐지만 스키마를 읽지 못하면 사유를 남긴다
            out["options_error"] = f"{type(exc).__name__}: {exc}"
    return out


S3_PREREG_REL = "docs/research/proposal/20261202_s3_prereg.json"
S3_TUNE_REPORT_REL = "s3_tune_20261204/analysis/s3_tune_select.json"
S3_DEMO_REL = "simulate_s3_20261204"
S3_METHOD_ORDER = ("H", "TCP", "DDS", "E2E")
S3_METHOD_LABELS: Dict[str, str] = {
    "H": "하이브리드(H, hybrid_rah)",
    "TCP": "재조정 TCP형(TCP)",
    "DDS": "재조정 DDS형(DDS)",
    "E2E": "재조정 e2e(E2E)",
}


def load_s3_prereg(root: Path, rel: str = S3_PREREG_REL) -> Optional[Dict[str, Any]]:
    """S3 사전등록 사양 JSON(``docs/research/proposal/20261202_s3_prereg.json``)을 읽는다(쓰기 없음)."""
    return read_json(Path(root) / rel)


def load_s3_tune_report(root: Path, rel: str = S3_TUNE_REPORT_REL) -> Optional[Dict[str, Any]]:
    """S3 조정 선택 보고 JSON(``s3_tune_select.json``)을 읽는다(쓰기 없음)."""
    return read_json(gen3_out(root) / rel)


def s3_selected_rows(prereg: Optional[Mapping[str, Any]],
                     tune_report: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """S3 네 조정 팔(H, TCP, DDS, E2E)의 선택 후보, 설정, 조정 점수, 바이트 비, 비고를 표 행으로 만든다."""
    selected = ((prereg or {}).get("phase2_freeze") or {}).get("selected") or {}
    methods = (tune_report or {}).get("methods") or {}
    if not selected and not methods:
        return []
    rows = []
    for m in S3_METHOD_ORDER:
        s_entry = selected.get(m) or {}
        m_res = methods.get(m) or {}
        if not s_entry and not m_res:
            continue
        table = m_res.get("table") or {}
        cand = s_entry.get("candidate") or m_res.get("chosen") or "-"
        opts = s_entry.get("share_options" if m == "H" else "protocol_params")
        if opts is None:
            opts = m_res.get("value")
        opts_txt = ", ".join(f"{k}={v}" for k, v in opts.items()) if isinstance(opts, Mapping) and opts else "-"
        cand_row = table.get(cand) or {}
        if table:
            feas_txt = f"{sum(1 for v in table.values() if v.get('state') == 'feasible')}/{len(table)}"
        else:
            feas_txt = "-"
        rows.append({
            "방법": S3_METHOD_LABELS.get(m, m),
            "선택 후보": cand,
            "선택 설정": opts_txt,
            "최적 점수 후보(c*)": m_res.get("c_star") or "-",
            "조정 점수(CUR=1)": _num(cand_row.get("score"), "{:.4f}"),
            "25결정 응용 바이트 비": _num(cand_row.get("bapp25_norm"), "{:.4f}"),
            "검열": cand_row.get("censored", "-"),
            "실행 가능": feas_txt,
            "비고": s_entry.get("note") or "-",
        })
    return rows


def s3_candidate_rows(tune_report: Optional[Mapping[str, Any]], method: str) -> List[Dict[str, Any]]:
    """S3 조정 격자 안에서 한 방법의 후보별 점수, 지도 SE, 1 SE 띠, 바이트 비를 표 행으로 만든다."""
    res = ((tune_report or {}).get("methods") or {}).get(method) or {}
    table = res.get("table") or {}
    if not table:
        return []
    band = set(res.get("band") or ())
    chosen = res.get("chosen")
    c_star = res.get("c_star")
    rows = []
    for name, entry in table.items():
        marks = []
        if name == c_star:
            marks.append("c*")
        if name == chosen:
            marks.append("선택")
        rows.append({
            "후보": name,
            "상태": entry.get("state", "-"),
            "조정 점수": _num(entry.get("score"), "{:.4f}"),
            "지도 SE": _num(entry.get("se"), "{:.4f}"),
            "1 SE 띠": "예" if name in band else "아니오",
            "25결정 응용 바이트 비": _num(entry.get("bapp25_norm"), "{:.4f}"),
            "25결정 제어 바이트 비": _num(entry.get("bctrl25_norm"), "{:.4f}"),
            "검열": entry.get("censored", "-"),
            "선택": ", ".join(marks) if marks else "-",
        })
    return rows


def s3_tune_score_figure(tune_report: Optional[Mapping[str, Any]]) -> Figure:
    """S3 네 조정 팔(H, TCP, DDS, E2E) 후보별 정규화 D95 점수(CUR=1)와 지도 군집 1 SE 그림."""
    import numpy as np
    fig = Figure(figsize=(11.0, 7.5), layout="constrained")
    methods = (tune_report or {}).get("methods") or {}
    if not methods:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "저장된 S3 조정 선택 보고가 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    for idx, m in enumerate(S3_METHOD_ORDER):
        ax = fig.add_subplot(2, 2, idx + 1)
        res = methods.get(m) or {}
        table = res.get("table") or {}
        if not table:
            ax.text(0.5, 0.5, f"{m}: 후보 없음", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
            continue
        names = list(table.keys())
        xs = np.arange(len(names))
        chosen = res.get("chosen")
        c_star = res.get("c_star")
        band = set(res.get("band") or ())
        scores = [table[n].get("score") if table[n].get("state") == "feasible" else None for n in names]
        ses = [table[n].get("se", 0.0) if table[n].get("state") == "feasible" else 0.0 for n in names]
        feas_scores = [s for s in scores if s is not None and math.isfinite(float(s))]
        ax.axhline(1.0, color="#555555", lw=1.0, ls="--", label="CUR(1.0)")
        if c_star in table and table[c_star].get("score") is not None:
            ax.axhline(float(table[c_star]["score"]), color="#1f77b4", lw=0.8, ls=":", alpha=0.6)
        for x, n, sc, se in zip(xs, names, scores, ses):
            if sc is None or not math.isfinite(float(sc)):
                continue
            if n == chosen:
                color, marker, ms = "#2ca02c", "*", 11
            elif n == c_star:
                color, marker, ms = "#1f77b4", "D", 7
            elif n in band:
                color, marker, ms = "#ff7f0e", "o", 6
            else:
                color, marker, ms = "#7f7f7f", "o", 5
            ax.errorbar([x], [float(sc)], yerr=[float(se or 0.0)], fmt=marker, color=color,
                        markersize=ms, capsize=3, lw=1.2, zorder=3)
        if feas_scores:
            ymin = min(feas_scores) - 0.03
            ymax = max(1.02, max(feas_scores) + 0.04)
            ax.set_ylim(ymin, ymax)
        ax.set_xticks(xs)
        ax.set_xticklabels(names, rotation=35, ha="right", fontsize=8)
        ax.set_ylabel("조정 점수(작을수록 빠름)")
        ax.set_title(f"{S3_METHOD_LABELS.get(m, m)} | c*={c_star}, 선택={chosen}", fontsize=10)
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("S3 조정(train_v2, 7개 조건 x 6장 x 2시드): 후보별 정규화 D95 점수(초록 별=선택, 파랑 마름모=c*, 주황=1 SE 띠)",
                 fontsize=11)
    return fig


def s3_eval_freeze_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """S3 사전등록 사양의 단계, 선택 상태, 평가 동결 조각·해시 요약 표."""
    if not prereg:
        return []
    p2 = prereg.get("phase2_freeze") or {}
    sel = p2.get("selected") or {}
    ev_plan = (p2.get("plans") or {}).get("eval") or {}
    shards = ev_plan.get("shards") or []
    by_prio = {}
    for s in shards:
        p = int(s.get("priority", 0))
        by_prio[p] = by_prio.get(p, 0) + 1
    ev_cfg = prereg.get("evaluation") or {}
    n_maps = len(ev_plan.get("maps") or (ev_cfg.get("maps") or {}).get("ids") or ())
    n_seeds = len(ev_cfg.get("seeds") or ())
    arm_sha = str(p2.get("arm_source_sha256") or "")
    h_sha = str(p2.get("harness_sha256") or "")
    s_sha = str(p2.get("source_sha256") or "")
    prio_txt = ", ".join(f"P{p}:{cnt}" for p, cnt in sorted(by_prio.items())) if shards else "동결 전"
    return [
        {"항목": "사전등록 단계(phase)", "값": prereg.get("phase")},
        {"항목": "조정 선택 상태", "값": sel.get("status") or "미완료"},
        {"항목": "평가 분할 / 지도 / 시드", "값": f"{ev_plan.get('split') or 'val_v2'} / {n_maps}장 / {ev_cfg.get('seeds') or '-'} ({n_seeds}시드)"},
        {"항목": "동결 평가 조각 수", "값": f"총 {len(shards)}개 ({prio_txt})" if shards else "동결 전"},
        {"항목": "동결 팔 소스 해시(앞 12자)", "값": arm_sha[:12] or "-"},
        {"항목": "동결 하네스 해시(앞 12자)", "값": h_sha[:12] or "-"},
        {"항목": "동결 소스 묶음 해시(앞 12자)", "값": s_sha[:12] or "-"},
    ]


def find_s3_eval_decision(root: Path, folder: Optional[str] = None) -> Dict[str, Any]:
    """저장된 S3 G3 평가 판정 JSON을 찾는다(읽기 전용, 파일 쓰지 않음)."""
    base = gen3_out(root)
    cands = [base / folder] if folder else (sorted(p for p in base.glob("s3_eval_*") if p.is_dir()) if base.is_dir() else [])
    for cand in reversed(cands):
        if not cand.is_dir():
            continue
        analysis = cand / "analysis"
        search_dirs = [analysis] if analysis.is_dir() else [cand]
        files = sorted({p for d in search_dirs for pat in ("*report*.json", "*decide*.json", "*judge*.json")
                        for p in d.glob(pat) if p.is_file()})
        for p in reversed(files):
            doc = read_json(p)
            if isinstance(doc, Mapping) and "state" in doc and "first_line" in doc:
                return {"folder": cand, "decision": doc, "file": p}
    return {"folder": cands[-1] if cands and cands[-1].is_dir() else None, "decision": None, "file": None}


def load_s3_demo(root: Path, rel: str = S3_DEMO_REL) -> Optional[Dict[str, Any]]:
    """저장된 S3 하이브리드 시연 기록(``manifest.json`` + ``playback/``)을 읽는다(시뮬레이션을 실행하지 않는다)."""
    from sim2d_gen3.nbtools.simulate import load_record
    base = gen3_out(root) / rel
    manifest = read_json(base / "manifest.json")
    if not isinstance(manifest, Mapping):
        return None
    records: Dict[str, Any] = {}
    for entry in manifest.get("entries") or []:
        stem = entry.get("file_stem")
        if stem:
            rec = load_record(base / "playback" / stem)
            if rec is not None:
                records[stem] = rec
    return {"dir": base, "manifest": manifest, "records": records}


def s3_demo_summary_rows(demo: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """저장된 S3 시연 기록 요약 표(단일 에피소드 동작 확인용)."""
    if not demo:
        return []
    manifest = demo.get("manifest") or {}
    records = demo.get("records") or {}
    rows = []
    for entry in manifest.get("entries") or []:
        rec = records.get(entry.get("file_stem"))
        if rec is None:
            continue
        meta = rec.get("meta") or {}
        res = meta.get("result") or {}
        g = res.get("gen2") or {}
        tr = g.get("transport") or {}
        sh = g.get("share") or {}
        H = int((meta.get("episode") or {}).get("max_decisions") or 1200)
        d95 = f"검열(>{H})" if res.get("censored") else res.get("d95")
        bgen = tr.get("app_bytes_generated")
        bdel = tr.get("app_bytes_delivered")
        deliv_pct = "-" if not bgen else _num(100.0 * float(bdel or 0) / float(bgen), "{:.1f}")
        rf = sh.get("relay_fraction")
        rmax = sh.get("rho_hat_max")
        rows.append({
            "조건": entry.get("profile"),
            "팔": entry.get("arm_label") or entry.get("arm"),
            "D95": d95,
            "마지막 탐색률": _num(res.get("coverage")),
            "생성 응용 MB": "-" if bgen is None else _num(float(bgen) / 1e6, "{:.3f}"),
            "전달 %": deliv_pct,
            "평균 지연(s)": _num(tr.get("latency_mean_s"), "{:.2f}"),
            "중계 모드 비율": "-" if rf is None else _num(rf),
            "모드 전환": sh.get("mode_switches", "-"),
            "정지 포기": sh.get("stall_abandons", "-"),
            "최대 부하 비": "-" if rmax is None else _num(rmax, "{:.2f}"),
        })
    return rows


def s3_hybrid_mode_figure(record: Optional[Mapping[str, Any]], title: Optional[str] = None) -> Figure:
    """하이브리드 재생 기록에서 결정별 R 모드 로봇 비율과 로봇별 R/D 타임라인 히트맵(2단)을 그린다."""
    import numpy as np
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    fig = Figure(figsize=(10.5, 4.2), layout="constrained")
    hm = (record or {}).get("arrays", {}).get("hybrid_mode")
    if hm is None or np.asarray(hm).size == 0:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "이 기록에는 하이브리드 모드 이력이 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    arr = np.asarray(hm, dtype=np.int8)
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 1.8])
    ax1 = fig.add_subplot(gs[0])
    xs = np.arange(arr.shape[0])
    frac_r = (arr == 1).mean(axis=1)
    ax1.step(xs, frac_r, where="post", color="#d62728", lw=1.6)
    ax1.set_ylim(-0.05, 1.05)
    ax1.set_xlim(0, max(1, arr.shape[0] - 1))
    ax1.set_ylabel("R 모드 비율")
    ax1.grid(alpha=0.3)
    lbl = ((record or {}).get("meta") or {}).get("model", {}).get("label", "H")
    ax1.set_title(title or f"{lbl}: 결정별 중계(R)/직접(D) 모드 타임라인", fontsize=10)

    ax2 = fig.add_subplot(gs[1], sharex=ax1)
    cmap = ListedColormap(["#1f77b4", "#d62728"])
    ax2.imshow(arr.T, aspect="auto", interpolation="nearest", cmap=cmap, vmin=0, vmax=1, origin="lower")
    ax2.set_xlabel("결정")
    ax2.set_ylabel("로봇 ID")
    n = arr.shape[1]
    ax2.set_yticks(list(range(0, n, max(1, n // 8))))
    ax2.legend(handles=[Patch(color="#1f77b4", label="직접 모드(D)"), Patch(color="#d62728", label="중계 모드(R)")],
               loc="upper right", fontsize=8, framealpha=0.9)
    return fig


# ------------------------------------------------------------------------------------------------ Linux(WSL2) 복제본 점검
MAP_BUNDLE_REL = "assets/map/scale_suite_v2_20261118"


def bundle_manifest_mismatches(root: Path, bundle_rel: str = MAP_BUNDLE_REL) -> Dict[str, Any]:
    """지도 번들 매니페스트(``bundle_manifest.json``)의 파일별 원시 바이트 SHA-256과 작업 폴더 파일을 대조한다(읽기만).
    해시는 Windows 작업 폴더(CRLF) 기준이므로 Linux 복제본에서는 ``.git/info/attributes``의 ``text eol=crlf`` 규칙이 필요하다."""
    import hashlib
    base = Path(root) / bundle_rel
    manifest = read_json(base / "bundle_manifest.json")
    if not isinstance(manifest, Mapping) or not isinstance(manifest.get("files"), Mapping):
        return {"manifest": False, "files": 0, "mismatched": [], "missing": []}
    mismatched, missing = [], []
    for name, want in manifest["files"].items():
        path = base / name
        if not path.is_file():
            missing.append(name)
        elif hashlib.sha256(path.read_bytes()).hexdigest() != want:
            mismatched.append(name)
    return {"manifest": True, "files": len(manifest["files"]), "mismatched": mismatched, "missing": missing}


def clone_check_rows(root: Path) -> List[Dict[str, Any]]:
    """실행 중인 커널의 운영체제, 프로젝트 루트 판정 파일, 지도 번들 해시, 결과 폴더, 훅 실행 권한을 점검한다(쓰기 없음)."""
    import os
    import platform
    root = Path(root)
    bundle = bundle_manifest_mismatches(root)
    hooks = root / "scripts" / "governance" / "hooks"
    if os.name == "posix":
        hook_files = [p for p in (hooks / "pre-commit", hooks / "commit-msg") if p.is_file()]
        hook_txt = ("실행 권한 있음" if hook_files and all(os.access(p, os.X_OK) for p in hook_files)
                    else "실행 권한 없음(`chmod +x` 필요)")
    else:
        hook_txt = "Windows에서는 확인하지 않음"
    marker = [n for n in ("CLAUDE.md", "pyproject.toml") if (root / n).is_file()]
    if not bundle["manifest"]:
        bundle_txt = "매니페스트 없음"
    elif bundle["mismatched"] or bundle["missing"]:
        bundle_txt = f"불일치 {len(bundle['mismatched'])}개, 없음 {len(bundle['missing'])}개(전체 {bundle['files']}개)"
    else:
        bundle_txt = f"일치(전체 {bundle['files']}개)"
    return [{"항목": "운영체제", "값": f"{platform.system()} {platform.release()}"},
            {"항목": "프로젝트 루트 판정 파일", "값": ", ".join(marker) if marker else "없음(Linux 복제본이면 `CLAUDE.md`를 복사한다)"},
            {"항목": "지도 번들 원시 바이트 해시", "값": bundle_txt},
            {"항목": "결과 폴더(`MA_SLAM_GEN3_OUT`)", "값": os.environ.get("MA_SLAM_GEN3_OUT") or "설정 안 됨(기본 `outputs/gen3`)"},
            {"항목": "커밋 규칙 훅", "값": hook_txt}]


# ------------------------------------------------------------------------------------------------ 실제 통신 스택 재생
REAL_STACK_LABELS = {"sim:": "시뮬레이터 전송 계층", "quic": "QUIC(aioquic)", "tcp": "TCP(운영체제 커널)",
                     "mqtt": "MQTT(amqtt 브로커, paho-mqtt)", "dds": "DDS(cyclonedds)"}
REAL_COLUMNS = (("delivery_ratio", "전달 비율", "{:.3f}"), ("latency_mean_s", "평균 지연 s", "{:.2f}"),
                ("latency_p95_s", "지연 95% 분위 s", "{:.2f}"), ("throughput_bps", "처리량 bit/s", "{:.0f}"),
                ("wire_to_app_ratio", "와이어 / 응용 바이트", "{:.2f}"))


def load_real_report(root: Path, rel: str = REAL_RESULTS_REL) -> Optional[Dict[str, Any]]:
    """``exp_real_report.py``가 저장한 요약(``report.json``). 키: ``all``(전체 부하), ``busiest_sender``(가장 많이 보낸 출발지만)."""
    return read_json(gen3_out(root) / rel / "report.json")


def real_stack_label(stack: str) -> str:
    for prefix, label in REAL_STACK_LABELS.items():
        if stack.startswith(prefix):
            return f"{label} `{stack}`"
    return f"`{stack}`"


def _stack_order(stack: str) -> Tuple[int, str]:
    for i, prefix in enumerate(REAL_STACK_LABELS):
        if stack.startswith(prefix):
            return (i, stack)
    return (len(REAL_STACK_LABELS), stack)


def real_report_rows(report: Optional[Mapping[str, Any]], variant: str = "all",
                     conditions: Sequence[str] = ("nominal", "rate1e4", "loss30")) -> List[Dict[str, Any]]:
    """조건 x 스택 행(실행 전체의 평균 +- 표준편차). 지연은 전달된 메시지만의 값이다."""
    if not report or variant not in report:
        return []
    rows = []
    entries = report[variant]
    for cond in conditions:
        keys = sorted((k for k in entries if k.split("|", 1)[0] == cond), key=lambda k: _stack_order(k.split("|", 1)[1]))
        for key in keys:
            e = entries[key]
            stack = key.split("|", 1)[1]
            row = {"조건": cond, "스택": real_stack_label(stack), "실행 수": e.get("n_runs")}
            for col, label, fmt in REAL_COLUMNS:
                v = e.get(col)
                row[label] = "-" if not v else f"{fmt.format(v['mean'])} ± {fmt.format(v['sd'])}"
            rows.append(row)
    return rows


def real_harness_rows(root: Path) -> List[Dict[str, Any]]:
    """재생 하니스 파일(``scripts/gen3/real_protocol/``)과 실행 환경. 파일이 없으면 '없음'으로 표시한다."""
    base = Path(root) / "scripts" / "gen3" / "real_protocol"
    plan = [("exp_real_trace_export.py", "궤적 내보내기: `Gen3Env` 한 에피소드가 전송 계층에 넣은 메시지를 JSONL로", "시뮬레이터 환경"),
            ("exp_real_make_links.py", "조건별 링크 값(속도, 손실, 대기열)을 프로필에서 읽어 JSON으로", "시뮬레이터 환경"),
            ("exp_real_sim_matrix.py", "같은 궤적을 시뮬레이터 전송 계층의 2노드 링크에 넣는 비교", "시뮬레이터 환경"),
            ("lib_real_linkemu.py", "사용자 공간 링크 모사기(UDP 패킷 단위, TCP 바이트열 중계)", "표준 라이브러리"),
            ("exp_real_replay_quic.py", "QUIC 재생", "실제 스택 가상환경"),
            ("exp_real_replay_tcp.py", "TCP 재생", "실제 스택 가상환경"),
            ("exp_real_replay_mqtt.py", "MQTT 재생(QoS 0, 1, 2)", "실제 스택 가상환경"),
            ("exp_real_replay_dds.py", "DDS 재생(신뢰 전달, 전체 이력)", "실제 스택 가상환경"),
            ("exp_real_report.py", "결과 JSON을 모아 조건별 비교표와 요약 JSON", "어느 쪽이든")]
    return [{"파일": f"`{name}`", "역할": role, "실행 환경": env, "있음": "있음" if (base / name).is_file() else "없음"}
            for name, role, env in plan]


def real_venv_status(env_name: str = "MA_SLAM_REAL_VENV_PYTHON") -> Dict[str, Any]:
    """실제 스택 가상환경 파이썬 경로(환경변수)와 그 파일이 있는지. 가상환경을 실행하지 않는다."""
    import os
    value = os.environ.get(env_name)
    return {"env": env_name, "set": bool(value), "exists": bool(value) and Path(value).is_file()}


# ------------------------------------------------------------------------------------------------ S3 종합 비교(04 12절, 1세대 5절 형식)
S3_COND_ORDER = ("rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office")
S3_CAP_CONDS = ("rate1e4", "sub_ghz_lowrate")
S3_NONCAP_CONDS = ("rate1e5", "loss30", "cluttered_degraded", "wifi24_office", "wifi5_office")

S3_ARM_META: Dict[str, Dict[str, str]] = {
    "H": {
        "label_ko": "제안 하이브리드 H(H10)",
        "algo_en": "Proposed Hybrid RAH (hybrid_rah + Design A, tcp_like H10)",
        "plot_label": "Proposed Hybrid H(H10)",
        "track": "Proposed",
        "color": "#dc143c",
        "protocol": "tcp_like",
        "share": "hybrid_rah",
        "lit_ref": "This Work (Spec v3.1 B1-B5 + A1-A5)",
        "summary_ko": "국소 부하 비 히스테리시스(0.25/0.125, 체류 30초)로 중계(R)·직접(D) 모드 전환 + 통합 확인 장부 + 적응 정지 창(window=3, floor=10s, kappa=2.0)",
        "tune_shard": "s3t_H10",
    },
    "TCP": {
        "label_ko": "재조정 TCP형(TCP08)",
        "algo_en": "Tuned TCP-like All-Pairs (tcp_like TCP08, RTO 1/0.2/10s)",
        "plot_label": "Track A: Tuned TCP (TCP08)",
        "track": "Track A",
        "color": "#1f77b4",
        "protocol": "tcp_like",
        "share": "all_pairs",
        "lit_ref": "RFC 6298 / E0 Exploration",
        "summary_ko": "전쌍 직접 전송 + TCP형 적응 재전송 타이머(give-up 100s, RFC 6298 권고 밖 조정)",
        "tune_shard": "s3t_TCP08",
    },
    "DDS": {
        "label_ko": "재조정 DDS형(DDS00)",
        "algo_en": "Tuned DDS Reliable-Like All-Pairs (dds_reliable_like DDS00)",
        "plot_label": "Track A: Tuned DDS (DDS00)",
        "track": "Track A",
        "color": "#2ca02c",
        "protocol": "dds_reliable_like",
        "share": "all_pairs",
        "lit_ref": "OMG DDS-RTPS (hb=3.0s, volatile)",
        "summary_ko": "전쌍 직접 전송 + DDS 신뢰 전송(volatile 내구성, heartbeat 3.0초)",
        "tune_shard": "s3t_DDS00",
    },
    "E2E": {
        "label_ko": "재조정 E2E-ARQ(E2E01)",
        "algo_en": "Tuned E2E Message ARQ All-Pairs (e2e_message_arq E2E01)",
        "plot_label": "Track A: Tuned E2E (E2E01)",
        "track": "Track A",
        "color": "#ff7f0e",
        "protocol": "e2e_message_arq",
        "share": "all_pairs",
        "lit_ref": "S1a/S3 ARQ Control (ack=10s, r=9)",
        "summary_ko": "전쌍 직접 전송 + 응용 계층 ARQ 재조정(ACK 10초, 최대 재시도 9회)",
        "tune_shard": "s3t_E2E01",
    },
    "CUR": {
        "label_ko": "현행 기준 방식(CUR)",
        "algo_en": "Current Baseline All-Pairs E2E ARQ (CUR, ack=10s, r=3)",
        "plot_label": "Track A: Current CUR (Ref)",
        "track": "Track A",
        "color": "#6c757d",
        "protocol": "e2e_message_arq",
        "share": "all_pairs",
        "lit_ref": "Gen 3 Reference (compact)",
        "summary_ko": "전쌍 직접 전송 + 기본 ARQ(ACK 10초, 재시도 3회). 모든 정규화 비의 1.000 기준선",
        "tune_shard": "s3t_CUR",
    },
    "RP": {
        "label_ko": "P1 이웃 중계+근접 우선(RP)",
        "algo_en": "P1 Neighbor Relay Priority (neighbor_relay_prio, E2E)",
        "plot_label": "Track A: Relay Prio (RP)",
        "track": "Track A",
        "color": "#8c564b",
        "protocol": "e2e_message_arq",
        "share": "neighbor_relay_prio",
        "lit_ref": "P1 Proposal (S1a Tested)",
        "summary_ko": "1홉 이웃 중계 + 근접 로봇 우선 전송(E2E ARQ 기반 P1 제안 팔)",
        "tune_shard": "",
    },
    "RS": {
        "label_ko": "이웃 중계+영역 요약(RS)",
        "algo_en": "Neighbor Relay Region Summary (neighbor_relay_syncb, E2E)",
        "plot_label": "Track A: Relay SyncB (RS)",
        "track": "Track A",
        "color": "#17becf",
        "protocol": "e2e_message_arq",
        "share": "neighbor_relay_syncb",
        "lit_ref": "P1/S2 Synced Relay Baseline",
        "summary_ko": "1홉 이웃 중계 + 영역 비트맵 요약으로 중복 칸 전송을 억제하는 순수 중계 팔",
        "tune_shard": "",
    },
    "TCP_P1": {
        "label_ko": "P1 고정 TCP형(TCP_P1)",
        "algo_en": "P1 Frozen TCP-like Reference (tcp_like P1 defaults)",
        "plot_label": "Track A: P1 TCP (TCP_P1)",
        "track": "Track A",
        "color": "#4e79a7",
        "protocol": "tcp_like",
        "share": "all_pairs",
        "lit_ref": "P1/S1a Baseline",
        "summary_ko": "P1/S1a에서 검증한 기본 TCP형 설정 보조 비교 팔(우선순위 2)",
        "tune_shard": "",
    },
    "DDS_P1": {
        "label_ko": "P1 고정 DDS형(DDS_P1)",
        "algo_en": "P1 Frozen DDS-like Reference (dds_reliable_like P1)",
        "plot_label": "Track A: P1 DDS (DDS_P1)",
        "track": "Track A",
        "color": "#59a14f",
        "protocol": "dds_reliable_like",
        "share": "all_pairs",
        "lit_ref": "P1/S1a Baseline",
        "summary_ko": "P1/S1a에서 검증한 기본 DDS형 설정 보조 비교 팔(우선순위 2)",
        "tune_shard": "",
    },
    "HB": {
        "label_ko": "제거 대조 B: 설계 A 끔(HB)",
        "algo_en": "Ablation HB: Hybrid without Design A (W=1, no gates, no stall cap)",
        "plot_label": "Track B: Ablation HB (No A)",
        "track": "Track B",
        "color": "#9467bd",
        "protocol": "tcp_like",
        "share": "hybrid_rah",
        "lit_ref": "Spec v3.1 Design-A Ablation",
        "summary_ko": "모드 전환(B1-B5)은 유지하되 이웃별 창·정지 상한(설계 A)만 제거한 절제 대조군",
        "tune_shard": "",
    },
    "HR": {
        "label_ko": "모드 고정 R(HR, 중계+설계 A)",
        "algo_en": "Ablation HR: Fixed Relay Mode R + Design A",
        "plot_label": "Track B: Fixed Relay (HR)",
        "track": "Track B",
        "color": "#bcbd22",
        "protocol": "tcp_like",
        "share": "hybrid_rah",
        "lit_ref": "Spec v3.1 Mode-Pin Ablation",
        "summary_ko": "부하 적응 전환을 끄고 중계 모드(R)로만 고정한 보조 비교 팔(우선순위 3)",
        "tune_shard": "",
    },
    "HD": {
        "label_ko": "모드 고정 D(HD, 직접+설계 A)",
        "algo_en": "Ablation HD: Fixed Direct Mode D + Design A",
        "plot_label": "Track B: Fixed Direct (HD)",
        "track": "Track B",
        "color": "#e377c2",
        "protocol": "tcp_like",
        "share": "hybrid_rah",
        "lit_ref": "Spec v3.1 Mode-Pin Ablation",
        "summary_ko": "부하 적응 전환을 끄고 직접 모드(D)로만 고정한 보조 비교 팔(우선순위 3)",
        "tune_shard": "",
    },
}

S2_LIT_BASELINES_META: Tuple[Dict[str, str], ...] = (
    {"code": "marble_diff", "label": "MARBLE형", "year": "2022", "name_en": "MARBLE Diff-Map Sharing",
     "ref": "Biggie et al. (2022)", "summary": "소유 영역 증분 차분(diff)을 이웃에게 광고·전달하는 분산 지도 공유(S2 조정 대상)"},
    {"code": "mocha_pull", "label": "MOCHA형", "year": "2024", "name_en": "MOCHA Pull-Based Tile Sync",
     "ref": "MOCHA (2024)", "summary": "요청-응답(pull)과 헤더 상한으로 대역폭을 절약하는 타일 동기화(S2 조정 대상)"},
    {"code": "delta_crdt", "label": "δ-CRDT형", "year": "2018", "name_en": "Delta-State CRDT Map Merge",
     "ref": "Almeida et al. (2018)", "summary": "교환·결합 법칙을 만족하는 델타 상태 병합으로 재전송 순서를 단순화(S2 조정 대상)"},
    {"code": "shi_ogm_sync", "label": "Shi형", "year": "2025", "name_en": "Shi et al. Opportunistic OGM Sync",
     "ref": "Shi et al. (2025)", "summary": "재접속 시 미동기 구간 스냅샷을 일괄 교환하는 기회적 격자 동기화(S2 조정 대상)"},
    {"code": "no_map", "label": "지도 미공유(no_map)", "year": "Ref", "name_en": "No-Map-Sharing Lower Bound",
     "ref": "Gen 3 Lower Bound", "summary": "동료와 격자 지도를 전혀 공유하지 않는 독립 탐색 하한 기준선"},
)


def _gini(vals: Sequence[float]) -> float:
    import numpy as np
    arr = np.sort(np.asarray(vals, dtype=float))
    if arr.size == 0 or float(arr.sum()) <= 0.0:
        return 0.0
    n = arr.size
    idx = np.arange(1, n + 1, dtype=float)
    return float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1.0) / n)


def _cv(vals: Sequence[float]) -> float:
    import numpy as np
    arr = np.asarray(vals, dtype=float)
    if arr.size == 0:
        return 0.0
    m = float(arr.mean())
    return float(arr.std() / m) if m > 0.0 else 0.0


def _stats_for_arm_rows(arm: str, rows: Sequence[Mapping[str, Any]], horizon: int = 1200) -> Dict[str, Any]:
    import numpy as np
    meta = S3_ARM_META.get(arm, {
        "label_ko": arm, "algo_en": arm, "plot_label": arm, "track": "Other",
        "color": "#7f7f7f", "protocol": "-", "share": "-", "lit_ref": "-", "summary_ko": "-", "tune_shard": "",
    })
    n = len(rows)
    d95_raw = [min(int(r.get("d95") or horizon), horizon) for r in rows]
    cov_pct = [100.0 * float(r.get("coverage") or 0.0) for r in rows]
    succ_pct = [0.0 if bool(r.get("censored")) else 100.0 for r in rows]
    cens_n = sum(1 for r in rows if bool(r.get("censored")))

    by_cond: Dict[str, List[float]] = {}
    k25_list, bapp_mb, bapp25_kb, bctrl25_kb, batt_mb = [], [], [], [], []
    wire_ratios, deliv_pcts, lat_s, ovlps, colls = [], [], [], [], []
    trav_cells, ginis, cvs, min_means = [], [], [], []
    relay_fracs, switches = [], []

    for r in rows:
        lp = str(r.get("link_profile") or "-")
        by_cond.setdefault(lp, []).append(float(min(int(r.get("d95") or horizon), horizon)))
        g2 = r.get("gen2") or {}
        tr = g2.get("transport") or {}
        sh = g2.get("share") or {}
        cp = (g2.get("checkpoints") or {}).get("25") or {}
        tv = g2.get("travel") or {}

        k25_list.append(100.0 * float(cp.get("min_robot_knowledge") or 0.0))
        bg = float(tr.get("app_bytes_generated") or 0.0)
        bd = float(tr.get("app_bytes_delivered") or 0.0)
        ba = float(tr.get("bytes_attempted") or 0.0)
        b25 = float(cp.get("app_bytes_generated") or 0.0)
        bc25 = float(cp.get("control_app_bytes") or 0.0)
        bapp_mb.append(bg / 1e6)
        bapp25_kb.append(b25 / 1e3)
        bctrl25_kb.append(bc25 / 1e3)
        batt_mb.append(ba / 1e6)
        if bg > 0.0:
            wire_ratios.append(ba / bg)
            deliv_pcts.append(100.0 * bd / bg)
        if tr.get("latency_mean_s") is not None:
            lat_s.append(float(tr["latency_mean_s"]))
        ovlps.append(100.0 * float(g2.get("overlap_ratio") or 0.0))
        colls.append(float(r.get("collisions") or 0.0))

        dist_vec = [float(x) for x in (tv.get("distance_cells") or ())]
        if dist_vec:
            trav_cells.append(float(tv.get("distance_cells_total") or sum(dist_vec)))
            ginis.append(_gini(dist_vec))
            cvs.append(_cv(dist_vec))
            m_d = sum(dist_vec) / len(dist_vec)
            min_means.append(100.0 * min(dist_vec) / m_d if m_d > 0.0 else 0.0)
        if sh.get("relay_fraction") is not None:
            relay_fracs.append(100.0 * float(sh["relay_fraction"]))
        if sh.get("mode_switches") is not None:
            switches.append(float(sh["mode_switches"]))

    def _mean(xs: Sequence[float]) -> float:
        return float(np.mean(xs)) if xs else 0.0

    def _std(xs: Sequence[float]) -> float:
        return float(np.std(xs)) if xs else 0.0

    by_cond_mean = {c: _mean(vs) for c, vs in by_cond.items()}
    cap_vals = [by_cond_mean[c] for c in S3_CAP_CONDS if c in by_cond_mean]
    noncap_vals = [by_cond_mean[c] for c in S3_NONCAP_CONDS if c in by_cond_mean]
    d95_arr = np.asarray(d95_raw, dtype=float) if d95_raw else np.asarray([0.0])
    d95_mean = float(d95_arr.mean())
    bapp_mean = _mean(bapp_mb)
    b25_mean = _mean(bapp25_kb)
    bc25_mean = _mean(bctrl25_kb)
    cov_m = _mean(cov_pct)
    maps = sorted({str(r.get("map_id") or "") for r in rows if r.get("map_id")})
    seeds = sorted({int(r.get("seed")) for r in rows if r.get("seed") is not None})
    conds_seen = [c for c in S3_COND_ORDER if c in by_cond_mean] + [c for c in sorted(by_cond_mean) if c not in S3_COND_ORDER]

    return {
        "arm": arm,
        **meta,
        "n_episodes": n,
        "n_maps": len(maps),
        "seeds": seeds,
        "n_conds": len(conds_seen),
        "censored": cens_n,
        "censored_pct": (100.0 * cens_n / n) if n else 0.0,
        "sr_pct": _mean(succ_pct),
        "cov_mean_pct": cov_m,
        "cov_std_pct": _std(cov_pct),
        "d95_raw": d95_raw,
        "d95_mean": d95_mean,
        "d95_std": float(d95_arr.std()),
        "d95_med": float(np.median(d95_arr)),
        "d95_p90": float(np.percentile(d95_arr, 90)),
        "d95_max": int(np.max(d95_arr)),
        "by_cond_d95": by_cond_mean,
        "cond_min_d95": min(by_cond_mean.values()) if by_cond_mean else 0.0,
        "cond_max_d95": max(by_cond_mean.values()) if by_cond_mean else 0.0,
        "cap_d95_mean": _mean(cap_vals),
        "noncap_d95_mean": _mean(noncap_vals),
        "k25_mean_pct": _mean(k25_list),
        "k25_min_pct": min(k25_list) if k25_list else 0.0,
        "bapp_mb_mean": bapp_mean,
        "bapp25_kb_mean": b25_mean,
        "bctrl25_kb_mean": bc25_mean,
        "bdata25_kb_mean": max(0.0, b25_mean - bc25_mean),
        "batt_mb_mean": _mean(batt_mb),
        "wire_ratio": _mean(wire_ratios),
        "deliv_pct": _mean(deliv_pcts),
        "lat_mean_s": _mean(lat_s),
        "overlap_pct": _mean(ovlps),
        "collisions_mean": _mean(colls),
        "travel_cells_mean": _mean(trav_cells),
        "travel_gini": _mean(ginis),
        "travel_cv": _mean(cvs),
        "min_mean_travel_pct": _mean(min_means),
        "speed_per_1k_dec": (1000.0 / d95_mean) if d95_mean > 0.0 else 0.0,
        "cov_per_mb": (cov_m / bapp_mean) if bapp_mean > 0.0 else 0.0,
        "relay_frac_pct": _mean(relay_fracs) if relay_fracs else None,
        "mode_switches_mean": _mean(switches) if switches else None,
        "d95_norm_cur": 1.0,
        "cap_gain_pct": 0.0,
        "noncap_gain_pct": 0.0,
    }


def _finalize_cur_relatives(records: List[Dict[str, Any]]) -> None:
    cur = next((r for r in records if r["arm"] == "CUR"), None)
    if cur is None:
        return
    # 조건별 CUR 대비 비 평균(노트북 11 조정 점수와 같은 정의)
    c_conds = cur["by_cond_d95"]
    for rec in records:
        ratios = [rec["by_cond_d95"][c] / c_conds[c] for c in S3_COND_ORDER if c in rec["by_cond_d95"] and c in c_conds and c_conds[c] > 0]
        rec["d95_norm_cur"] = (sum(ratios) / len(ratios)) if ratios else (rec["d95_mean"] / cur["d95_mean"] if cur["d95_mean"] else 1.0)
        if cur["cap_d95_mean"] > 0 and rec["cap_d95_mean"] > 0:
            rec["cap_gain_pct"] = 100.0 * (cur["cap_d95_mean"] - rec["cap_d95_mean"]) / cur["cap_d95_mean"]
        if cur["noncap_d95_mean"] > 0 and rec["noncap_d95_mean"] > 0:
            rec["noncap_gain_pct"] = 100.0 * (cur["noncap_d95_mean"] - rec["noncap_d95_mean"]) / cur["noncap_d95_mean"]


def load_s3_comparison_bundle(root: Path, eval_subdir: Optional[str] = None,
                              tune_subdir: str = "s3_tune_20261204") -> Dict[str, Any]:
    """04 12절용 S3 통신·지도 공유 비교 데이터를 읽는다(읽기 전용).

    G3 판정 보고(`g3_report.json`)가 있으면 완료된 ``val_v2`` 본 평가 결과를 읽고,
    평가 완료 전에는 완료된 ``train_v2`` 조정 결과(선정 5팔: ``H``, ``TCP``, ``DDS``, ``E2E``, ``CUR``)를 읽는다.
    평가 완료 전 ``s3_eval_*`` 결과 JSONL은 열람하지 않는다(사전등록 1.4절).
    """
    root = Path(root)
    base = gen3_out(root)
    prereg = load_s3_prereg(root) or {}
    horizon = int(((prereg.get("evaluation") or {}).get("horizon")) or 1200)
    ev_found = find_s3_eval_decision(root, eval_subdir)

    arm_rows: Dict[str, List[Mapping[str, Any]]] = {}
    stage = "tune"
    split = "train_v2"
    source_folder: Optional[Path] = None

    if ev_found.get("decision") is not None and ev_found.get("folder") is not None:
        ev_dir = Path(ev_found["folder"])
        ev_plan = ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval") or {}
        shards_meta = {s["shard"]: s for s in (ev_plan.get("shards") or []) if "shard" in s}
        arm_of_cond = ev_plan.get("condition_arm") or {}
        for sh_name, s_meta in sorted(shards_meta.items()):
            u_dir = ev_dir / sh_name / "results" / "units"
            if not u_dir.is_dir():
                continue
            arm = s_meta.get("arm") or ((arm_of_cond.get((s_meta.get("conditions") or [""])[0]) or [None])[0])
            if not arm:
                continue
            for jf in sorted(u_dir.glob("*.jsonl")):
                for line in jf.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        arm_rows.setdefault(str(arm), []).append(json.loads(line))
        if arm_rows:
            stage = "eval"
            split = str(ev_plan.get("split") or "val_v2")
            source_folder = ev_dir

    if not arm_rows:
        t_dir = base / tune_subdir
        if t_dir.is_dir():
            source_folder = t_dir
            for arm, meta in S3_ARM_META.items():
                sh = meta.get("tune_shard")
                if not sh:
                    continue
                u_dir = t_dir / sh / "results" / "units"
                if not u_dir.is_dir():
                    continue
                for jf in sorted(u_dir.glob("*.jsonl")):
                    for line in jf.read_text(encoding="utf-8").splitlines():
                        if line.strip():
                            arm_rows.setdefault(arm, []).append(json.loads(line))

    order = [a for a in S3_ARM_META if a in arm_rows] + sorted(a for a in arm_rows if a not in S3_ARM_META)
    records = [_stats_for_arm_rows(a, arm_rows[a], horizon=horizon) for a in order]
    _finalize_cur_relatives(records)
    return {
        "stage": stage,
        "split": split,
        "folder": source_folder,
        "decision": ev_found.get("decision"),
        "prereg": prereg,
        "records": records,
    }


def load_s3_best_demo(root: Path, demo_subdir: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """최신 S3 시연 재생 폴더(``simulate_s3_eval_*`` 우선, 없으면 ``simulate_s3_20261204``)를 읽는다."""
    base = gen3_out(root)
    if demo_subdir:
        return load_s3_demo(root, demo_subdir)
    ev_demos = sorted(p for p in base.glob("simulate_s3_eval_*") if (p / "manifest.json").is_file()) if base.is_dir() else []
    if ev_demos:
        return load_s3_demo(root, ev_demos[-1].name)
    return load_s3_demo(root, S3_DEMO_REL)


def s3_method_rows() -> List[Dict[str, Any]]:
    """S3 제안 방식(`hybrid_rah`)의 4대 핵심 구성 요소와 코드 매핑."""
    return [
        {"핵심 구성 요소": "1. 국소 부하 비 및 모드 판정 (B1-B3)",
         "하는 일": "주어진 링크에서 부하 비가 높으면 1홉 중계(R), 여유가 있으면 전쌍 직접(D)으로 로봇별 독립 전환",
         "모듈 및 파라미터": "`hybrid_rah.py` (히스테리시스 `0.25 / 0.125`, 최소 체류 `30.0s`, `tcp_like` 고정)"},
        {"핵심 구성 요소": "2. 통합 확인 장부 및 영역 요약 (B5)",
         "하는 일": "R 모드와 D 모드 전환 중에도 확인 장부와 영역 요약을 합쳐 중복 전송과 상태 유실을 방지",
         "모듈 및 파라미터": "`hybrid_rah.py` (`sync_messages`, `sync_bytes`, `sync_corrections`)"},
        {"핵심 구성 요소": "3. 이웃별 창 및 적응 정지 상한 (A1-A3)",
         "하는 일": "미결 메시지가 RTT 기반 정지 상한을 넘기면 포기하고 칸을 다시 대기열로 되돌려 막힘 차단",
         "모듈 및 파라미터": "`window = 3`, `stall_floor_s = 10.0`, `stall_kappa = 2.0` (`H10`)"},
        {"핵심 구성 요소": "4. 보류 타이머 분리 (A5)",
         "하는 일": "삼각 억제 보류 시간을 규약 ACK 시간이 아닌 설계 A 정지 상한에 묶어 불필요한 대기 제거",
         "모듈 및 파라미터": "`hybrid_rah.py` (`gate_deferrals`, S1a E0 H4 근거)"},
    ]


def s3_control_taxonomy_rows(bundle: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """S3 비교군 분류표(제안 H + Track A 공정 대조군 + Track B 절제 대조군 + S2 문헌 기준선)."""
    loaded = {r["arm"] for r in ((bundle or {}).get("records") or ())}
    is_eval = (bundle or {}).get("stage") == "eval"
    # 본 평가(val_v2)에서 돌지 않은 팔의 사유(사전등록 3절, 13.2절)
    not_run = {"DDS_P1": "본 평가 계획에 없음(재조정 선택값이 P1 설정과 같음)",
               "HR": "본 평가에서 건너뜀(우선순위 3, 시작 18시간 규칙)",
               "HD": "본 평가에서 건너뜀(우선순위 3, 시작 18시간 규칙)"}
    rows: List[Dict[str, Any]] = []
    for arm, meta in S3_ARM_META.items():
        if arm in loaded:
            st = "본 표에 집계"
        elif is_eval:
            st = not_run.get(arm, "본 평가 결과 없음")
        else:
            st = "평가 완료 대기 중" if not loaded or meta["tune_shard"] == "" else "조정 집계"
        rows.append({
            "트랙": meta["track"],
            "팔 / 코드": f"`{arm}` ({meta['label_ko']})",
            "공유·전송 규약": f"`{meta['share']}`, `{meta['protocol']}`",
            "근거": meta["lit_ref"],
            "상태": st,
            "핵심 설계 요약": meta["summary_ko"],
        })
    for lit in S2_LIT_BASELINES_META:
        rows.append({
            "트랙": f"S2 문헌 ({lit['year']})",
            "팔 / 코드": f"`{lit['code']}` ({lit['label']})",
            "공유·전송 규약": lit["name_en"],
            "근거": lit["ref"],
            "상태": "10절 S2 기준선",
            "핵심 설계 요약": lit["summary"],
        })
    return rows


def s3_cmp_basic_table_rows(bundle: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """표 12.4-1. 제안 기준선 대 대조군 기본 정량 비교표."""
    recs = (bundle or {}).get("records") or []
    return [{
        "알고리즘 (트랙)": r["plot_label"],
        "에피소드": r["n_episodes"],
        "완주율 %": _num(r["sr_pct"], "{:.1f}"),
        "커버리지 %": _num(r["cov_mean_pct"], "{:.1f}"),
        "D95 평균": _num(r["d95_mean"], "{:.1f}"),
        "D95 중앙 / p90": f"{_num(r['d95_med'], '{:.1f}')} / {_num(r['d95_p90'], '{:.1f}')}",
        "CUR 대비 비": _num(r["d95_norm_cur"], "{:.4f}"),
        "전달 %": _num(r["deliv_pct"], "{:.1f}"),
        "생성 MB": _num(r["bapp_mb_mean"], "{:.2f}"),
        "이동 거리(칸)": _num(r["travel_cells_mean"], "{:.0f}"),
        "충돌": _num(r["collisions_mean"], "{:.1f}"),
    } for r in recs]


def s3_cmp_condition_table_rows(bundle: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """표 12.4-2. 조건별 D95 및 25결정 지식·오버헤드·공정성 심화 비교표."""
    recs = (bundle or {}).get("records") or []
    rows = []
    for r in recs:
        bc = r["by_cond_d95"]
        rows.append({
            "알고리즘": r["plot_label"],
            "용량 제한 D95": _num(r["cap_d95_mean"], "{:.1f}"),
            "비제한 D95": _num(r["noncap_d95_mean"], "{:.1f}"),
            "rate1e4": _num(bc.get("rate1e4"), "{:.1f}"),
            "sub_ghz": _num(bc.get("sub_ghz_lowrate"), "{:.1f}"),
            "loss30": _num(bc.get("loss30"), "{:.1f}"),
            "wifi5": _num(bc.get("wifi5_office"), "{:.1f}"),
            "25결정 최소지식 %": _num(r["k25_mean_pct"], "{:.1f}"),
            "25결정 KB(데이터/제어)": f"{_num(r['bdata25_kb_mean'], '{:.0f}')} / {_num(r['bctrl25_kb_mean'], '{:.0f}')}",
            "중복률 %": _num(r["overlap_pct"], "{:.1f}"),
            "이동 Gini": _num(r["travel_gini"], "{:.3f}"),
        })
    return rows


def s3_cmp_provenance_table_rows(bundle: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """표 12.4-3. 영문 알고리즘 명칭·규약·근거 및 속도·효율 지표표."""
    recs = (bundle or {}).get("records") or []
    return [{
        "트랙": r["track"],
        "영문 알고리즘 명칭": r["algo_en"],
        "근거": r["lit_ref"],
        "평균 지연(s)": _num(r["lat_mean_s"], "{:.2f}"),
        "전송 증폭비(wire/app)": _num(r["wire_ratio"], "{:.2f}"),
        "탐색 속도(1k/D95)": _num(r["speed_per_1k_dec"], "{:.2f}"),
        "트래픽 효율(Cov%/MB)": _num(r["cov_per_mb"], "{:.1f}"),
        "R 모드 %": "-" if r["relay_frac_pct"] is None else _num(r["relay_frac_pct"], "{:.1f}"),
    } for r in recs]


def s3_arm_episode_figure(record: Mapping[str, Any]) -> Figure:
    """팔 하나의 대표 에피소드 탐색·통신·16대 이동 거리 분담 2x2 그림(04 12.1절 그림 4 대응)."""
    import numpy as np

    a, m = record["arrays"], record["meta"]
    res = m.get("result") or {}
    g2 = res.get("gen2") or {}
    label = (m.get("model") or {}).get("label", "arm")
    cov = np.asarray(a["coverage"], dtype=float)
    b_cov = np.asarray(a["belief_cov"], dtype=float)
    steps = np.arange(1, len(cov) + 1)

    fig = Figure(figsize=(12.2, 7.6), layout="constrained")
    ax00 = fig.add_subplot(2, 2, 1)
    ax01 = fig.add_subplot(2, 2, 2)
    ax10 = fig.add_subplot(2, 2, 3)
    ax11 = fig.add_subplot(2, 2, 4)

    # (a) 팀 탐색률 vs 로봇 믿음 평균/최소
    ax00.plot(steps, 100.0 * cov, color="#dc143c", lw=2.0, label="Team Coverage")
    if b_cov.shape[0] > 1:
        bc = b_cov[1:len(steps) + 1]
        ax00.plot(steps[:len(bc)], 100.0 * bc.mean(axis=1), color="#1f77b4", lw=1.6, label="Mean Robot Belief")
        ax00.plot(steps[:len(bc)], 100.0 * bc.min(axis=1), color="#ff7f0e", ls="--", lw=1.4, label="Min Robot Belief")
    ax00.axhline(95.0, color="black", ls=":", lw=1.0, label="95% Target")
    ax00.set_title("Team Coverage vs. Robot Knowledge", fontsize=10.5, fontweight="bold")
    ax00.set_xlabel("Decision Step")
    ax00.set_ylabel("Coverage (%)")
    ax00.set_ylim(0, 103)
    ax00.grid(alpha=0.25)
    ax00.legend(fontsize=8, loc="lower right")

    # (b) 연결 성분 수 및 링크 속도 / R 모드 비율
    comps = np.asarray(a.get("n_components", np.ones_like(steps)), dtype=float)
    rate_kbps = np.asarray(a.get("mean_rate_bps", np.zeros_like(steps)), dtype=float) / 1e3
    ax01.plot(steps[:len(comps)], comps, color="#2ca02c", lw=1.6, label="Connected Components")
    ax01.set_title("Connectivity Components & Link Rate", fontsize=10.5, fontweight="bold")
    ax01.set_xlabel("Decision Step")
    ax01.set_ylabel("Components", color="#2ca02c")
    ax01.set_ylim(0, max(3.5, float(comps.max()) + 0.5) if comps.size else 4)
    ax01.grid(alpha=0.25)
    ax01_r = ax01.twinx()
    ax01_r.plot(steps[:len(rate_kbps)], rate_kbps, color="#9467bd", lw=1.1, alpha=0.75, label="Mean Rate (kbps)")
    ax01_r.set_ylabel("Mean Link Rate (kbps)", color="#9467bd")
    ax01.legend(fontsize=8, loc="upper left")
    ax01_r.legend(fontsize=8, loc="upper right")

    # (c) 로봇 16대 이동 거리 분담 + Gini/CV
    d_arr = np.asarray(a.get("distance_cells", np.zeros((1, 16))), dtype=float)
    per_rob = d_arr.sum(axis=0) if d_arr.ndim == 2 else d_arr.ravel()
    gini_v, cv_v = _gini(per_rob), _cv(per_rob)
    mean_v = float(per_rob.mean()) if per_rob.size else 0.0
    min_mean = (100.0 * float(per_rob.min()) / mean_v) if mean_v > 0 else 0.0
    rids = np.arange(len(per_rob))
    ax10.barh(rids, per_rob, color="#1f77b4", edgecolor="black", alpha=0.82)
    if mean_v > 0:
        ax10.axvline(mean_v, color="#dc143c", ls="--", lw=1.3, label=f"Mean={mean_v:.0f}")
    ax10.set_yticks(rids[::2])
    ax10.set_yticklabels([f"R{i}" for i in rids[::2]], fontsize=8)
    ax10.invert_yaxis()
    ax10.set_title(f"Agent Travel Balance (Gini={gini_v:.3f}, CV={cv_v:.3f}, Min/Mean={min_mean:.1f}%)",
                   fontsize=10.0, fontweight="bold")
    ax10.set_xlabel("Travel Distance (cells)")
    ax10.grid(axis="x", alpha=0.25)
    if mean_v > 0:
        ax10.legend(fontsize=8, loc="lower right")

    # (d) 결정별 충돌 및 링크 단절 드롭
    colls = np.asarray(a.get("collisions", np.zeros_like(steps)), dtype=float)
    drops = np.asarray(a.get("link_down_drops", np.zeros_like(steps)), dtype=float)
    ax11.plot(steps[:len(colls)], np.cumsum(colls), color="#d62728", lw=1.7, label=f"Cum Collisions ({int(colls.sum())})")
    ax11.plot(steps[:len(drops)], np.cumsum(drops), color="#8c564b", lw=1.5, ls="--",
              label=f"Cum Link Drops ({int(drops.sum())})")
    ax11.set_title("Cumulative Collisions & Link-Down Drops", fontsize=10.5, fontweight="bold")
    ax11.set_xlabel("Decision Step")
    ax11.set_ylabel("Cumulative Count")
    ax11.grid(alpha=0.25)
    ax11.legend(fontsize=8, loc="upper left")

    d95_txt = f">{m.get('episode', {}).get('max_decisions', 1200)}" if res.get("censored") else str(res.get("d95"))
    ov_v = float(g2.get("overlap_ratio") or 0.0) * 100.0
    fig.suptitle(f"{label} | D95={d95_txt} | Cov={100.0 * float(res.get('coverage') or 0.0):.1f}% | "
                 f"Overlap={ov_v:.1f}% | Total Travel={per_rob.sum():.0f} cells", fontsize=11.2, fontweight="bold")
    return fig


def s3_cmp_dashboard_figure(bundle: Mapping[str, Any]) -> Figure:
    """그림 5. 통신 조건별 다중 지표 종합 대시보드(2x2)."""
    import numpy as np

    recs = (bundle or {}).get("records") or []
    if not recs:
        fig = Figure(figsize=(10.5, 4.5))
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "S3 비교 데이터가 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig

    fig = Figure(figsize=(14.5, 9.2), layout="constrained")
    ax00 = fig.add_subplot(2, 2, 1)
    ax01 = fig.add_subplot(2, 2, 2)
    ax10 = fig.add_subplot(2, 2, 3)
    ax11 = fig.add_subplot(2, 2, 4)

    conds = [c for c in S3_COND_ORDER if any(c in r["by_cond_d95"] for r in recs)]
    short_cond = {"rate1e4": "rate1e4", "rate1e5": "rate1e5", "loss30": "loss30", "sub_ghz_lowrate": "sub_ghz",
                  "cluttered_degraded": "cluttered", "wifi24_office": "wifi24", "wifi5_office": "wifi5"}
    xs = np.arange(len(conds))
    for r in recs:
        ys = [r["by_cond_d95"].get(c, float("nan")) for c in conds]
        lw = 2.6 if r["arm"] == "H" else 1.6
        mk = "*" if r["arm"] == "H" else "o"
        ms = 9 if r["arm"] == "H" else 5.5
        ax00.plot(xs, ys, marker=mk, ms=ms, lw=lw, color=r["color"], label=r["arm"])
    ax00.set_xticks(xs)
    ax00.set_xticklabels([short_cond.get(c, c) for c in conds], rotation=22, ha="right", fontsize=8.5)
    ax00.set_ylabel("Mean D95 (decisions)")
    ax00.set_title("(a) Mean D95 Across 7 Link Conditions", fontsize=10.5, fontweight="bold")
    ax00.grid(alpha=0.28)
    ax00.legend(fontsize=8, ncol=2, loc="upper left")

    y = np.arange(len(recs))
    h = 0.34
    cur = next((r for r in recs if r["arm"] == "CUR"), None)
    cap_r = [100.0 * (r["cap_d95_mean"] / cur["cap_d95_mean"]) if (cur and cur["cap_d95_mean"]) else 100.0 for r in recs]
    ncap_r = [100.0 * (r["noncap_d95_mean"] / cur["noncap_d95_mean"]) if (cur and cur["noncap_d95_mean"]) else 100.0 for r in recs]
    cols = [r["color"] for r in recs]
    ax01.barh(y - h / 2, cap_r, h, color=cols, edgecolor="black", alpha=0.9, label="Capacity-Limited (CUR=100%)")
    ax01.barh(y + h / 2, ncap_r, h, color=cols, edgecolor="black", alpha=0.45, hatch="//", label="Non-Cap Regime (CUR=100%)")
    ax01.axvline(100.0, color="black", ls="--", lw=1.1)
    ax01.set_yticks(y)
    ax01.set_yticklabels([r["arm"] for r in recs], fontsize=9, fontweight="bold")
    ax01.invert_yaxis()
    ax01.set_xlabel("Relative D95 (% of CUR, lower=faster)")
    ax01.set_title("(b) Capacity-Limited vs Non-Limited Normalized D95", fontsize=10.5, fontweight="bold")
    ax01.grid(axis="x", alpha=0.28)
    ax01.legend(fontsize=8, loc="lower right")

    for r in recs:
        ax10.scatter([r["bapp_mb_mean"]], [r["k25_mean_pct"]], s=140 if r["arm"] == "H" else 85,
                     color=r["color"], edgecolor="black", marker="*" if r["arm"] == "H" else "o", zorder=4)
        ax10.annotate(r["arm"], (r["bapp_mb_mean"], r["k25_mean_pct"]), xytext=(6, 4),
                      textcoords="offset points", fontsize=8.5, fontweight="bold")
    ax10.set_xlabel("Generated Application Traffic (MB / ep)")
    ax10.set_ylabel("25-Dec Min Robot Knowledge (%)")
    ax10.set_title("(c) Early Knowledge Sync (d=25) vs Total Traffic", fontsize=10.5, fontweight="bold")
    ax10.grid(alpha=0.28)

    ax11.barh(y - h / 2, [r["overlap_pct"] for r in recs], h, color=cols, edgecolor="black", alpha=0.9, label="Path Overlap (%)")
    ax11.barh(y + h / 2, [r["travel_gini"] * 100.0 for r in recs], h, color=cols, edgecolor="black", alpha=0.48, hatch="..", label="Travel Gini x100")
    ax11.set_yticks(y)
    ax11.set_yticklabels([r["arm"] for r in recs], fontsize=9, fontweight="bold")
    ax11.invert_yaxis()
    ax11.set_xlabel("Percentage / Scaled Index")
    ax11.set_title("(d) Spatial Path Overlap & Travel Inequality", fontsize=10.5, fontweight="bold")
    ax11.grid(axis="x", alpha=0.28)
    ax11.legend(fontsize=8, loc="lower right")

    stage = bundle.get("stage", "tune").upper()
    split = bundle.get("split", "train_v2")
    n_ep = recs[0]["n_episodes"] if recs else 0
    fig.suptitle(f"S3 Communication & Map-Sharing Comparison Dashboard ({stage} / {split}, {n_ep} eps/arm)",
                 fontsize=12.0, fontweight="bold")
    return fig


def s3_cmp_single_figures(bundle: Optional[Mapping[str, Any]]) -> Dict[str, Figure]:
    """04 12.4절용 1세대 5.1.4 형식의 8종 독립 단일 차트(1x1)를 만든다."""
    import numpy as np

    recs = (bundle or {}).get("records") or []
    keys = (
        "fig01_completion_coverage",
        "fig02_d95_distribution",
        "fig03_condition_dumbbell",
        "fig04_knowledge_overhead_lollipop",
        "fig05_balance_bullet",
        "fig06_traffic_stacked",
        "fig07_efficiency_bubble",
        "fig08_gain_diverging",
    )
    if not recs:
        figs = {}
        for k in keys:
            fg = Figure(figsize=(8.0, 3.2))
            ax = fg.subplots(1, 1)
            ax.text(0.5, 0.5, "S3 비교 데이터가 없다", ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
            figs[k] = fg
        return figs

    n = len(recs)
    y = np.arange(n)
    ylabels = [r["plot_label"] for r in recs]
    cols = [r["color"] for r in recs]
    h_fig = max(4.8, 0.58 * n + 2.2)
    bbox_white = dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.88, edgecolor="none")

    def _style_h(ax, xlabel: str, title: str, xlim: Tuple[float, float]) -> None:
        ax.set_yticks(y)
        ax.set_yticklabels(ylabels, fontsize=9.2, fontweight="bold")
        ax.invert_yaxis()
        ax.set_xlim(*xlim)
        ax.set_xlabel(xlabel, fontsize=10.0, fontweight="bold")
        ax.set_title(title, fontsize=11.4, fontweight="bold", pad=10)
        ax.grid(axis="x", alpha=0.32)

    figs: Dict[str, Figure] = {}

    # 1. Grouped Horizontal Bar + SD Whiskers (Completion & Coverage)
    f1 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f1.subplots(1, 1)
    bh = 0.34
    sr = [r["sr_pct"] for r in recs]
    cov = [r["cov_mean_pct"] for r in recs]
    csd = [r["cov_std_pct"] for r in recs]
    ax.barh(y - bh / 2, sr, bh, color=cols, edgecolor="black", alpha=0.92, label="Non-Censored Completion Rate (%)")
    ax.barh(y + bh / 2, cov, bh, xerr=csd, capsize=3, color=cols, edgecolor="black", alpha=0.52, hatch="//", label="Mean Final Coverage +- SD (%)")
    ax.axvline(95.0, color="#dc143c", ls="--", lw=1.4, label="95% Target Threshold")
    for i, (s_v, c_v, sd_v) in enumerate(zip(sr, cov, csd)):
        ax.text(max(s_v - 1.5, 4.0) if s_v >= 65 else s_v + 1.2, i - bh / 2, f"{s_v:.1f}%",
                va="center", ha="right" if s_v >= 65 else "left", fontsize=8.4, fontweight="bold",
                color="white" if s_v >= 65 else "black")
        lbl = f"{c_v:.1f}% +- {sd_v:.1f}%"
        ax.text(max(c_v - sd_v - 1.5, 4.0) if c_v >= 65 else c_v + sd_v + 1.2, i + bh / 2, lbl,
                va="center", ha="right" if c_v >= 65 else "left", fontsize=8.1, fontweight="bold",
                color="white" if c_v >= 65 else "black")
    _style_h(ax, "Percentage (%)", "Completion Rate (<=1200 Decisions) and Final Map Coverage", (0, 108))
    ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True)
    figs["fig01_completion_coverage"] = f1

    # 2. Horizontal Boxplot + Jitter Strip + Mean/p90 Markers (D95 Distribution)
    f2 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f2.subplots(1, 1)
    d_lists = [r["d95_raw"] for r in recs]
    bp = ax.boxplot(d_lists, positions=y, orientation="horizontal", widths=0.44, patch_artist=True, showmeans=False, showfliers=False)
    for patch, c in zip(bp["boxes"], cols):
        patch.set_facecolor(c)
        patch.set_alpha(0.68)
        patch.set_edgecolor("black")
    for ml in bp["medians"]:
        ml.set_color("black")
        ml.set_linewidth(1.8)
    rng = np.random.default_rng(7)
    for i, (dl, c) in enumerate(zip(d_lists, cols)):
        jit = rng.uniform(-0.15, 0.15, size=len(dl))
        ax.scatter(dl, np.full(len(dl), i, dtype=float) + jit, color=c, edgecolor="black", s=16, alpha=0.55, zorder=3)
    ax.scatter([r["d95_mean"] for r in recs], y, color=cols, edgecolor="white", linewidth=1.3, s=68, marker="o", zorder=5, label="Mean D95")
    ax.scatter([r["d95_p90"] for r in recs], y, color="white", edgecolor="black", linewidth=1.4, s=58, marker="D", zorder=5, label="90th Percentile (p90)")
    max_x = max([r["d95_max"] for r in recs] + [100])
    x_lim2 = max_x * 1.42
    for i, r in enumerate(recs):
        txt = f"Mean {r['d95_mean']:.1f} | Med {r['d95_med']:.1f} | p90 {r['d95_p90']:.1f} | Max {r['d95_max']}"
        ax.text(max(r["d95_max"], r["d95_p90"]) + max_x * 0.02, i, txt, va="center", ha="left", fontsize=8.0, fontweight="bold")
    _style_h(ax, "D95 (Decision Steps)", "D95 Completion Steps Distribution and Tail Latency", (0, x_lim2))
    ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig02_d95_distribution"] = f2

    # 3. Multi-Condition Connected Dumbbell Range Plot (Best / Overall Mean / Cap-Limited / Worst D95)
    f3 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f3.subplots(1, 1)
    for i, r in enumerate(recs):
        ax.plot([r["cond_min_d95"], r["cond_max_d95"]], [i, i], color=r["color"], lw=4.0, alpha=0.86, zorder=2)
    ax.scatter([r["cond_min_d95"] for r in recs], y, color="white", edgecolor=cols, linewidth=2.0, s=74, marker="o", zorder=4, label="Best Condition Mean D95")
    ax.scatter([r["d95_mean"] for r in recs], y, color=cols, edgecolor="black", linewidth=1.2, s=84, marker="s", zorder=5, label="Overall Mean D95")
    ax.scatter([r["cap_d95_mean"] for r in recs], y, color=cols, edgecolor="white", linewidth=1.2, s=82, marker="^", zorder=5, label="Capacity-Limited Mean (rate1e4/sub_ghz)")
    ax.scatter([r["cond_max_d95"] for r in recs], y, color="black", edgecolor="white", linewidth=1.0, s=70, marker="v", zorder=4, label="Worst Condition Mean D95")
    w_max = max([r["cond_max_d95"] for r in recs] + [50.0])
    for i, r in enumerate(recs):
        lbl = f"Min {r['cond_min_d95']:.1f} | Mean {r['d95_mean']:.1f} | Cap {r['cap_d95_mean']:.1f} | Max {r['cond_max_d95']:.1f}"
        ax.text(r["cond_max_d95"] + w_max * 0.02, i, lbl, va="center", ha="left", fontsize=8.0, fontweight="bold")
    _style_h(ax, "Mean D95 (Decision Steps)", "Multi-Condition D95 Spread Across Link Regimes", (0, w_max * 1.46))
    ax.legend(fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig03_condition_dumbbell"] = f3

    # 4. Dual-Metric Cleveland Lollipop (25-Dec Min Robot Knowledge % vs Normalized D95 % of CUR)
    f4 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f4.subplots(1, 1)
    off = 0.17
    k25_v = [r["k25_mean_pct"] for r in recs]
    norm_v = [100.0 * r["d95_norm_cur"] for r in recs]
    for i, r in enumerate(recs):
        ax.plot([0, r["k25_mean_pct"]], [i - off, i - off], color=r["color"], lw=3.0, zorder=2)
        ax.plot([0, 100.0 * r["d95_norm_cur"]], [i + off, i + off], color=r["color"], lw=2.2, ls="--", zorder=2)
    ax.scatter(k25_v, y - off, color=cols, edgecolor="black", s=80, marker="o", zorder=4, label="25-Decision Min Robot Knowledge (%)")
    ax.scatter(norm_v, y + off, color="white", edgecolor=cols, linewidth=2.0, s=72, marker="D", zorder=4, label="CUR-Normalized D95 Ratio (% of CUR, lower=faster)")
    ax.axvline(100.0, color="#6c757d", ls=":", lw=1.2)
    x_max4 = max(max(k25_v + [50]), max(norm_v + [100]))
    for i, r in enumerate(recs):
        ax.text(r["k25_mean_pct"] + 2.0, i - off, f"d=25 Min Know: {r['k25_mean_pct']:.1f}%", va="center", ha="left", fontsize=8.1, fontweight="bold")
        ax.text(100.0 * r["d95_norm_cur"] + 2.0, i + off, f"Norm D95: {r['d95_norm_cur']:.3f}x", va="center", ha="left", fontsize=8.1, fontweight="bold")
    _style_h(ax, "Percentage (%)", "Early Min Robot Knowledge (d=25) and CUR-Normalized D95 Ratio", (0, x_max4 + 34.0))
    ax.legend(fontsize=8.4, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig04_knowledge_overhead_lollipop"] = f4

    # 5. Bullet Progress Bar + Inequality Markers (Agent Travel Balance & Spatial Overlap)
    f5 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f5.subplots(1, 1)
    ax.barh(y, [100.0] * n, 0.56, color="#eaeaea", edgecolor="#bbbbbb", alpha=0.75, zorder=1, label="100% Ideal Equal Travel Reference")
    mm_t = [r["min_mean_travel_pct"] for r in recs]
    g_100 = [r["travel_gini"] * 100.0 for r in recs]
    cv_100 = [r["travel_cv"] * 100.0 for r in recs]
    ax.barh(y, mm_t, 0.40, color=cols, edgecolor="black", alpha=0.88, zorder=2, label="Min-to-Mean Agent Travel Ratio (%)")
    ax.scatter(g_100, y, color="white", edgecolor="black", linewidth=1.7, s=82, marker="o", zorder=5, label="Travel Gini x 100")
    ax.scatter(cv_100, y, color="#1f1f1f", edgecolor="white", linewidth=1.3, s=78, marker="D", zorder=5, label="Travel CV x 100")
    ax.axvline(100.0, color="#dc143c", ls=":", lw=1.3)
    for i, r in enumerate(recs):
        ax.text(101.8, i, f"Min/Mean {r['min_mean_travel_pct']:.1f}% | Gini {r['travel_gini']:.3f} | Overlap {r['overlap_pct']:.1f}%",
                va="center", ha="left", fontsize=8.0, fontweight="bold")
    _style_h(ax, "Percentage / Scaled Index (%)", "Multi-Robot Travel Balance, Inequality (Gini/CV), and Path Overlap", (0, 148))
    ax.legend(fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig05_balance_bullet"] = f5

    # 6. Horizontal Grouped & Stacked Bar (Total App Traffic MB & 25-Dec Data+Control KB)
    f6 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f6.subplots(1, 1)
    tot_mb = [r["bapp_mb_mean"] for r in recs]
    d25_mb = [r["bdata25_kb_mean"] / 1000.0 for r in recs]
    c25_mb = [r["bctrl25_kb_mean"] / 1000.0 for r in recs]
    ax.barh(y - bh / 2, tot_mb, bh, color=cols, edgecolor="black", alpha=0.92, label="Total Episode App Traffic (MB)")
    ax.barh(y + bh / 2, d25_mb, bh, color=cols, edgecolor="white", alpha=0.72, hatch="//", lw=0, label="25-Dec Data Bytes (MB)")
    ax.barh(y + bh / 2, c25_mb, bh, left=d25_mb, color=cols, edgecolor="white", alpha=0.95, hatch="xx", lw=0, label="25-Dec Control/Sync Bytes (MB)")
    ax.barh(y + bh / 2, [a_ + b_ for a_, b_ in zip(d25_mb, c25_mb)], bh, fill=False, edgecolor="black", lw=1.0)
    mb_max = max(tot_mb + [1.0])
    for i, r in enumerate(recs):
        ax.text(r["bapp_mb_mean"] + mb_max * 0.02, i - bh / 2, f"App: {r['bapp_mb_mean']:.2f} MB (Wire {r['wire_ratio']:.2f}x)",
                va="center", ha="left", fontsize=8.0, fontweight="bold")
        ax.text((d25_mb[i] + c25_mb[i]) + mb_max * 0.02, i + bh / 2,
                f"d=25: {r['bapp25_kb_mean']:.0f} KB (Ctrl {r['bctrl25_kb_mean']:.0f} KB)",
                va="center", ha="left", fontsize=8.0, fontweight="bold")
    _style_h(ax, "Application Bytes (MB)", "Traffic Composition: Episode App MB and 25-Decision Data + Control Bytes", (0, mb_max * 1.48))
    h_, l_ = ax.get_legend_handles_labels()
    ax.legend(h_[:3], l_[:3], fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True)
    figs["fig06_traffic_stacked"] = f6

    # 7. Horizontal Proportional-Bubble Lollipop + Efficiency Diamond (Speed & Coverage/MB)
    f7 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f7.subplots(1, 1)
    sp_max = max([r["speed_per_1k_dec"] for r in recs] + [1.0])
    eff_max = max([r["cov_per_mb"] / 2.5 for r in recs] + [1.0])
    x_top7 = max(sp_max, eff_max) * 1.50
    for i, r in enumerate(recs):
        sp = r["speed_per_1k_dec"]
        eff_scaled = r["cov_per_mb"] / 2.5
        ax.plot([0, sp], [i, i], color=r["color"], lw=3.2, alpha=0.85, zorder=2)
        sz = max(90.0, (r["cov_mean_pct"] ** 1.6) * 0.14)
        ax.scatter([sp], [i], s=sz, color=r["color"], edgecolor="black", lw=1.5, zorder=4)
        ax.scatter([eff_scaled], [i], s=66, color="white", edgecolor="black", lw=1.6, marker="D", zorder=5)
        right_x = max(sp, eff_scaled)
        lbl = f"{sp:.2f} (1k/D95) | {r['cov_per_mb']:.1f} Cov%/MB | Travel {r['travel_cells_mean']:.0f}"
        ax.text(right_x + x_top7 * 0.02, i, lbl, va="center", ha="left", fontsize=8.0, fontweight="bold", bbox=bbox_white)
    ax.scatter([], [], s=130, color="#dc143c", edgecolor="black", label="Exploration Speed 1000/D95 (Bubble Area ~ Coverage %)")
    ax.scatter([], [], s=66, color="white", edgecolor="black", marker="D", label="Traffic Efficiency: Final Coverage % per MB (scaled /2.5)")
    _style_h(ax, "Speed (1000 / D95) / Scaled Traffic Efficiency", "Exploration Speed Productivity and Coverage-per-MB Efficiency", (0, x_top7))
    ax.legend(fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig07_efficiency_bubble"] = f7

    # 8. Diverging Horizontal Bar (Relative D95 Gain vs CUR by Regime)
    f8 = Figure(figsize=(12.2, h_fig), layout="constrained")
    ax = f8.subplots(1, 1)
    cg = [r["cap_gain_pct"] for r in recs]
    ng = [r["noncap_gain_pct"] for r in recs]
    ax.barh(y - bh / 2, cg, bh, color=cols, edgecolor="black", alpha=0.92, label="D95 Gain vs CUR: Capacity-Limited (%)")
    ax.barh(y + bh / 2, ng, bh, color=cols, edgecolor="black", alpha=0.48, hatch="//", label="D95 Gain vs CUR: Non-Limited (%)")
    ax.axvline(0.0, color="black", lw=1.2)
    min_g = min(min(cg), min(ng), -2.0)
    max_g = max(max(cg), max(ng), 8.0)
    span_g = max(max_g - min_g, 10.0)
    for i, r in enumerate(recs):
        lbl = f"Cap {r['cap_gain_pct']:+.1f}% | NonCap {r['noncap_gain_pct']:+.1f}% (Deliv {r['deliv_pct']:.1f}%, Lat {r['lat_mean_s']:.2f}s)"
        anchor = max(r["cap_gain_pct"], r["noncap_gain_pct"], 0.0) + span_g * 0.025
        ax.text(anchor, i, lbl, va="center", ha="left", fontsize=8.0, fontweight="bold", bbox=bbox_white)
    _style_h(ax, "Relative D95 Improvement Over CUR (%, positive = faster than CUR)",
             "Regime-Split Speedup Over CUR, Delivery Ratio, and Mean Latency", (min_g - span_g * 0.12, max_g + span_g * 0.65))
    ax.legend(fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
    figs["fig08_gain_diverging"] = f8

    return figs


# ------------------------------------------------------------------------------------------------ S3 독립 감사 대응(2026-12-07)
#: 모드 고정 팔 비교(``scripts/gen3/analysis/s3_modelock.py``)와 조정·개발 밖 지도 점검(``s3_unseen.py``) 보고. ``outputs/gen3`` 기준.
S3_MODELOCK_REPORT_REL = "s3_modelock_20261207/analysis/s3_modelock_report.json"
S3_UNSEEN_REPORT_REL = "s3_unseen_20261207/analysis/s3_unseen_report.json"
#: 시드 0에서 고르지 않은 모드가 빨랐던 두 칸의 시드 1~4 확인(``scripts/gen3/analysis/s3_modelock_seeds.py``).
S3_MODELOCK_SEEDS_REPORT_REL = "s3_modelock_seeds_20261207/analysis/s3_modelock_seeds_report.json"
#: 시드 묶음 이름(보고의 키) -> 표에 쓰는 이름. 주 대상은 시드 1~4다.
S3_SEED_SET_LABELS = {"seeds_1_4": "시드 1~4 (주 대상)", "seeds_0_4": "시드 0~4", "seed_0": "시드 0 (발견)"}
#: 감사 원문과 분류 문서(프로젝트 루트 기준).
S3_AUDIT_DIR_REL = "docs/research/audit/20261207_tmc_v06_review"
#: 판정기 조건 이름 -> 짧은 이름(조정·개발 밖 지도 보고는 짧은 이름을 쓴다).
S3_COND_SHORT = {"rate1e4": "r4", "rate1e5": "r5", "loss30": "l30", "sub_ghz_lowrate": "sg",
                 "cluttered_degraded": "cl", "wifi24_office": "w24", "wifi5_office": "w5"}
S3_COND_LABELS = {"r4": "10 kbit/s", "r5": "100 kbit/s", "l30": "30% 손실", "sg": "sub-GHz",
                  "cl": "혼잡 Wi-Fi", "w24": "사무실 Wi-Fi 2.4 GHz", "w5": "사무실 Wi-Fi 5 GHz"}
S3_AUDIT_ARM_LABELS = {"H": "RAH (H)", "HR": "모드 R 고정 (HR)", "HD": "모드 D 고정 (HD)", "CUR": "CAP (CUR)",
                       "TCP": "TCP형", "DDS": "DDS형", "E2E": "E2E", "RP": "NR (RP)", "RS": "NR+S (RS)"}
#: 감사 지적의 분류 요약(``triage.md`` 1절 표와 같은 내용).
S3_AUDIT_TRIAGE = (
    ("W1", "적응 전환 효과 분리", "타당", "모드 고정 팔 HR·HD 14조각 실행, 원고 VII-C와 보충 표"),
    ("W2", "혼합 모드 전파", "타당(지연이며 손실은 아님)", "V절에 전달 범위 한 문장, H 대 HR 비교로 비용 상한"),
    ("W3", "창 관리자의 실제 전송 의미", "부분 타당", "메시지 단위 의미와 QUIC 스트림·SCTP 부분 신뢰성 대응 명시"),
    ("W4", "개발 지도 반복 사용", "타당", "조정 격자·개발 세트 밖 train_v2 지도 12장에서 일곱 주 팔 재측정(S1 E0 탐색 비교에는 쓰인 지도)"),
    ("W5", "국소 부하 추정의 정보 의존", "부분 타당", "추정 입력을 자기 링크와 성분 상태로 정정"),
    ("W6", "구성요소를 맞춘 대조군", "부분 타당", "HD 대 TCP형, HR 대 NR+S 비교로 일부 분리, S2 문헌 기준선은 연구 책임자 결정"),
    ("W7", "D95와 공유 완전성 구분", "타당(보고 보강)", "최소 지식 로봇과 바이트를 VII-B에 함께 제시"),
    ("W8", "서술 불일치", "절반 타당", "DDS 두 타이머 구분 명확화, TCP형 segment 표현 정정"),
    ("C2", "초록에 판정 실패 명시", "반영하지 않음", "초록은 기여 중심, 판정 결과는 VII절에 유지"),
    ("C3", "최속 팔 집합", "타당", "비교한 일곱 방법(제거 변형 제외) 명시"),
    ("C4", "창 관리자 구성요소 분해", "부분 타당", "TCP형 최소 점수 설정을 S10 표와 연결, 재실행은 하지 않음"),
    ("C5", "Algorithm 1 상태 갱신", "타당", "정산 메시지 제거 줄과 중계 대기 추가 줄을 코드와 맞춤"),
    ("C6", "정밀도와 약력 자리", "타당", "1.000으로 반올림되는 비와 0.1 s 미만 지연의 자릿수 보강"),
)


def s3_audit_triage_rows() -> List[Dict[str, Any]]:
    """감사 지적별 판정과 이번 개정의 조치 표."""
    return [{"항목": k, "지적": t, "판정": v, "조치": a} for k, t, v, a in S3_AUDIT_TRIAGE]


def load_s3_audit_reports(root: Path, modelock_rel: str = S3_MODELOCK_REPORT_REL,
                          unseen_rel: str = S3_UNSEEN_REPORT_REL,
                          modelock_seeds_rel: str = S3_MODELOCK_SEEDS_REPORT_REL) -> Dict[str, Any]:
    """모드 고정 비교, 그 시드 1~4 확인, 조정·개발 밖 지도 점검 보고(없으면 ``None``), 감사 문서 폴더 존재 여부."""
    out = gen3_out(root)
    return {"modelock": read_json(out / modelock_rel), "unseen": read_json(out / unseen_rel),
            "modelock_seeds": read_json(out / modelock_seeds_rel),
            "modelock_path": out / modelock_rel, "unseen_path": out / unseen_rel,
            "modelock_seeds_path": out / modelock_seeds_rel,
            "audit_dir": Path(root) / S3_AUDIT_DIR_REL, "audit_dir_exists": (Path(root) / S3_AUDIT_DIR_REL).is_dir()}


def _ratio_ci(v: Optional[Mapping[str, Any]]) -> str:
    if not v:
        return "-"
    ci = v.get("ci") or [None, None]
    return f"{_num(v.get('point'))} {_ci(ci[0], ci[1])}"


def _cond_short(cond: str) -> str:
    return S3_COND_SHORT.get(cond, cond)


def s3_modelock_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """조건별 H(시드 0)와 모드 고정 팔 HR·HD의 평균 D95, H/고정 팔 비와 95% 부트스트랩 구간(1 미만이면 H가 빠름)."""
    if not report:
        return []
    rows = []
    for cond, row in (report.get("conditions") or {}).items():
        s = row.get("summary") or {}
        hv = row.get("H_vs") or {}
        bf = row.get("best_fixed") or {}
        rows.append({
            "조건": S3_COND_LABELS.get(_cond_short(cond), cond),
            "H D95": _num((s.get("H") or {}).get("d95_mean"), "{:.1f}"),
            "HR D95": _num((s.get("HR") or {}).get("d95_mean"), "{:.1f}"),
            "HD D95": _num((s.get("HD") or {}).get("d95_mean"), "{:.1f}"),
            "H/HR [95% 구간]": _ratio_ci(hv.get("HR")),
            "H/HD [95% 구간]": _ratio_ci(hv.get("HD")),
            "빠른 고정 모드(사후)": {"HR": "R", "HD": "D"}.get(bf.get("arm"), "-"),
            "완료 팔": ", ".join(row.get("complete") or []) or "-",
        })
    return rows


def s3_modelock_matched_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """구성요소를 맞춘 비교(감사 W6): 고정 팔/같은 전달 구조의 기존 팔 비와 95% 구간(1 미만이면 고정 팔이 빠름)."""
    if not report:
        return []
    pairs = (("HR", "RP"), ("HR", "RS"), ("HD", "TCP"), ("HD", "CUR"))
    rows = []
    for cond, row in (report.get("conditions") or {}).items():
        m = row.get("matched") or {}
        r: Dict[str, Any] = {"조건": S3_COND_LABELS.get(_cond_short(cond), cond)}
        for a, b in pairs:
            r[f"{a}/{S3_AUDIT_ARM_LABELS[b]}"] = _ratio_ci(m.get(f"{a}|{b}"))
        fb = row.get("fastest_baseline") or {}
        r["가장 빠른 기존 팔(사후)"] = S3_AUDIT_ARM_LABELS.get(fb.get("arm"), "-") if fb.get("arm") else "-"
        for a in ("H", "HR", "HD"):
            r[f"{a}/가장 빠른 기존 팔"] = _ratio_ci(fb.get(a))
        rows.append(r)
    return rows


def s3_modelock_seeds_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """두 칸(30% 손실의 HR, sub-GHz의 HD)의 시드 묶음별 H/고정 팔 비와 사전 기준 판정(1보다 크면 고정 팔이 빠름)."""
    rows = []
    for short, t in ((report or {}).get("targets") or {}).items():
        arm = t.get("locked_arm")
        for key, label in S3_SEED_SET_LABELS.items():
            row = (t.get("sets") or {}).get(key) or {}
            if not row.get("complete"):
                rows.append({"조건": S3_COND_LABELS.get(short, short), "고정 팔": S3_AUDIT_ARM_LABELS.get(arm, arm),
                             "시드 묶음": label, "H/고정 팔 [95% 구간]": "미완료"})
                continue
            pp = row.get("h_over_locked_per_policy") or {}
            ps = list((row.get("h_over_locked_per_seed") or {}).values())
            fb = row.get("fastest_baseline")
            by = row.get("bytes") or {}
            rows.append({
                "조건": S3_COND_LABELS.get(short, short),
                "고정 팔": S3_AUDIT_ARM_LABELS.get(arm, arm),
                "시드 묶음": label,
                "H/고정 팔 [95% 구간]": _ratio_ci(row.get("h_over_locked")),
                "FP 점 비": _num(pp.get("R1")),
                "FP+C 점 비": _num(pp.get("R1+AB")),
                "시드별 점 비 범위": f"{_num(min(ps))}~{_num(max(ps))}" if ps else "-",
                "사전 기준": "확인" if row.get("confirmed") else "확인 안 됨",
                "가장 빠른 기존 팔(사후)": S3_AUDIT_ARM_LABELS.get(fb, "-") if fb else "-",
                "고정 팔/가장 빠른 기존 팔": _ratio_ci((row.get("locked_vs") or {}).get(fb)) if fb else "-",
                "생성 바이트 고정 팔/CAP": _num(by.get("locked_over_cap"), "{:.2f}"),
            })
    return rows


def s3_modelock_seeds_baseline_rows(report: Optional[Mapping[str, Any]], key: str = "seeds_1_4") -> List[Dict[str, Any]]:
    """한 시드 묶음에서 고정 팔과 H의 기존 여섯 팔 대비 비와 95% 구간(1 미만이면 앞의 팔이 빠름), 전달률과 최소 지식."""
    rows = []
    for short, t in ((report or {}).get("targets") or {}).items():
        arm = t.get("locked_arm")
        row = (t.get("sets") or {}).get(key) or {}
        if not row.get("complete"):
            continue
        s = row.get("summary") or {}
        for a, vs in ((arm, row.get("locked_vs") or {}), ("H", row.get("h_vs") or {})):
            r: Dict[str, Any] = {"조건": S3_COND_LABELS.get(short, short), "팔": S3_AUDIT_ARM_LABELS.get(a, a)}
            for b in ("CUR", "TCP", "DDS", "E2E", "RP", "RS"):
                r[f"/{S3_AUDIT_ARM_LABELS[b]}"] = _ratio_ci(vs.get(b))
            r["전달률 %"] = _num((s.get(a) or {}).get("deliv_pct"), "{:.1f}")
            r["최소 지식"] = _num((s.get(a) or {}).get("min_know"))
            rows.append(r)
    return rows


def s3_unseen_rows(report: Optional[Mapping[str, Any]], which: str = "unseen") -> List[Dict[str, Any]]:
    """조정·개발 밖 지도(``which='unseen'``) 또는 조정 지도(``'tuning'``, 참고)에서 조건별 H/비교 팔 비와 최속 팔 대비 부족분."""
    part = (report or {}).get(which) or {}
    rows = []
    for cond, row in (part.get("conditions") or {}).items():
        hv = row.get("H_vs") or {}
        gap = row.get("gap_to_fastest_pct") or {}
        r: Dict[str, Any] = {"조건": S3_COND_LABELS.get(_cond_short(cond), cond)}
        for a in ("CUR", "TCP", "DDS", "E2E", "RP", "RS"):
            r[f"H/{S3_AUDIT_ARM_LABELS[a]}"] = _ratio_ci(hv.get(a))
        r["최속 팔"] = S3_AUDIT_ARM_LABELS.get(row.get("fastest"), "-") if row.get("fastest") else "-"
        r["H 부족분 %"] = _num(gap.get("H"), "{:.1f}")
        rows.append(r)
    return rows


def s3_unseen_summary_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """조정·개발 밖 지도와 조정 지도의 요약 지표(초록·결론 문장과 같은 정의)."""
    if not report:
        return []
    keys = (("gap_h", "RAH의 최속 팔 대비 최대 부족분 %"),
            ("gap_allpairs_min", "전 쌍 전송 네 방법의 최대 부족분 가운데 최소 %"),
            ("gap_relay_min", "중계 두 방법의 최대 부족분 가운데 최소 %"),
            ("capgain_min", "용량 제한 두 조건의 전 쌍 대비 결정 감소 최소 %"),
            ("capgain_max", "용량 제한 두 조건의 전 쌍 대비 결정 감소 최대 %"),
            ("gain_cur_l30", "30% 손실에서 CAP 대비 결정 감소 %"))
    rows = []
    for k, label in keys:
        rows.append({"지표": label,
                     "조정·개발 밖 지도": _num(((report.get("unseen") or {}).get(k)), "{:.1f}"),
                     "조정 지도(참고)": _num(((report.get("tuning") or {}).get(k)), "{:.1f}")})
    return rows


# ------------------------------------------------------------------------------------------------ S4(Gen.3.8 사전등록, 2026-12-07)
#: S4 사전등록 사양 JSON과 본문(프로젝트 루트 기준). 노트북 표는 사양 JSON에서 읽고, JSON에 없는 서술 표(사전 예상,
#: 연구 책임자 결정, 목업 계획)는 본문의 같은 절을 옮긴 아래 상수를 쓴다(시험이 본문과 대조한다).
S4_PREREG_REL = "docs/research/proposal/20261207_gen38_prereg.json"
S4_PREREG_MD_REL = "docs/research/proposal/20261207_gen38_prereg.md"
S4_AUDIT_DIR_REL = "docs/research/audit/20261207_gen38_prereg_audit"
#: 평가 판정 보고(구현 단계의 ``scripts/gen3/analysis/g4_decide.py``가 ``outputs/gen3/s4_eval_*/analysis/``에 쓴다).
S4_EVAL_GLOB = "s4_eval_*"
S4_REPORT_NAME = "g4_report.json"
#: 목업 기록(v1.0의 여덟 팔로 돌린 결정 전 자료)을 읽는 함수가 쓰는 모듈 순서. 평가 설계에는 쓰지 않는다.
S4_MODULE_ORDER = ("L", "G", "B")
#: 평가 설계(사전등록 v1.1)의 모듈 순서. G는 평가 설계에서 빠졌다(시운전 신호 분리 실패, 사전등록 15절 결정 7).
S4_EVAL_MODULE_ORDER = ("L", "B")
#: 모듈 설명(사전등록 0절, 3.3~3.5절 요약). G는 목업 기록과 정의 보존을 위해 남긴다.
S4_MODULE_INFO: Dict[str, Dict[str, str]] = {
    "L": {"name": "손실 인지 R 전환",
          "signal": "D 모드 지도 메시지의 종단 실패율 f̂_D(최근 40개), 1홉 시도 손실률 q̂_1(최근 60초)",
          "rule": "D 모드에서 f̂_D ≥ φ_hi, ρ̂ ≤ 0.05, κ < 1이면 R로 걸쇠를 걸고, q̂_1 ≤ 0.10이면 푼다",
          "basis": "모드 고정 시드 1~4에서 30% 손실 H/HR 1.060 [1.027, 1.094]"},
    "G": {"name": "직접 도달 D 허용",
          "signal": "직접 도달 비 κ(같은 성분 구성원 가운데 1홉 이웃의 비율)",
          "rule": "R 모드에서 κ ≥ κ_min이면 D로 간다(설계 A가 켜진 팔에서만)",
          "basis": "모드 고정 시드 1~4에서 sub-GHz H/HD 1.083 [1.059, 1.108]"},
    "B": {"name": "로봇별 바이트 예산",
          "signal": "사용량 S_i와 전대전 등가 허용량 A_i(같은 궤적에서 all_pairs였다면 만들었을 지도 바이트)",
          "rule": "자기 칸의 첫 송신은 보호하고, 중계 칸·재송신 칸·블록 요약은 S_i + 크기 ≤ β·A_i + B0일 때만 보낸다",
          "basis": "사무실 5 GHz 바이트 초과분의 97.4%가 블록 요약, 30% 손실 R 고정의 생성 바이트는 CAP의 1.45배"},
}
#: 평가 설계의 제안 계열 2² 요인 배치 네 팔(사전등록 5.1절, v1.1). 여덟 팔은 목업 기록(``S4_MOCKUP_ARM_STATES``)에만 남는다.
S4_FACTORIAL_ORDER = ("H38", "H37", "H-L", "H-B")
S4_ROLE_LABELS = {"proposal (judged); L + B": "제안(판정 대상), L과 B", "proposal (judged)": "제안(판정 대상)",
                  "Gen.3.7 reference (share_options = S3 H)": "Gen.3.7 기준(S3의 H와 같은 동작)",
                  "add-one (L); H38 without B": "하나 더하기(L), B를 뺀 H38",
                  "add-one (B); H38 without L": "하나 더하기(B), L을 뺀 H38",
                  "add-one": "하나 더하기", "leave-one-out": "하나 빼기"}
#: G4 부분 -> (표기, 실패 코드). 순서는 사전등록 9.3절 표와 같다(v1.1은 (b-G)와 FAIL-MOD-G가 없다).
S4_G4_PARTS = (("a_gain", "(a) 개정 이득", "FAIL-GAIN"), ("b_L", "(b-L) L 기여", "FAIL-MOD-L"),
               ("b_B", "(b-B) B 기여", "FAIL-MOD-B"),
               ("c_bytes", "(c) 바이트", "FAIL-BYTES"), ("d_no_regression", "(d) 무회귀", "FAIL-REG"),
               ("d_censoring", "(d-cens) 검열", "FAIL-CENS"), ("e_misfire", "(e) 오작동 없음", "FAIL-MISFIRE"))
#: 사전등록 11절 표(사전 예상과 위험 칸 예보, 판정과 무관). 본문 표의 세 열을 그대로 옮긴다.
S4_PRE_EXPECTATIONS = (
    ("L 발동", "30% 손실에서 R 시간 비율 0.8 이상, 빠른 네 조건에서 0.05 미만", "표 1-1 전달률과 ρ̂ 분포"),
    ("G 발동", "sub-GHz에서 D 시간 비율 0.8 이상, 10 kbit/s에서 0.10 미만", "sub-GHz ρ̂ 최대 3.3~3.4, 한 충돌 영역"),
    ("(a) 크기", "상한은 고정 팔: 30% 손실 약 0.94(1/1.060), sub-GHz 약 0.92(1/1.083). B가 30% 손실에서 R 모드의 중계를 줄이면 "
                 "이득 일부가 줄 수 있음", "시드 1~4"),
    ("G3r (a)", "30% 손실 대 TCP 우위는 실패 가능성이 높음(R 고정 상한이 TCP와 같은 수준 0.990). 대 E2E는 통과 예상(0.840)",
     "시드 1~4"),
    ("G3r (b)", "30% 손실 대 TCP 3칸은 L로 풀릴 수 있음. 10 kbit/s 대 RS·RP 4칸과 100 kbit/s 2칸은 세 모듈이 겨냥하지 않아 남을 "
                "가능성이 높음. 벽이 많은 Wi-Fi 12칸과 사무실 2.4 GHz 6칸(점추정 1.0007~1.011)은 H가 D 모드로 CUR과 같은 지도 "
                "바이트를 보내고 요약만 더 보내는 조건이라(표 1-2), B가 요약을 줄이면 일부가 풀릴 수 있음(기전 가설, 미확인)",
     "G3 보고, 표 1-2"),
    ("G3r (c)", "사무실 5 GHz 에피소드 바이트 1.270이 B로 약 1.16까지 내려와 1.20 아래가 될 것으로 예상", "표 1-2, 3.5절 산술"),
    ("G2r", "사전 자료 없음(S2 기준선은 아직 한 번도 평가하지 않음)", ""),
)
#: 사전등록 15절(연구 책임자 결정 항목) 요약. 번호와 순서는 본문과 같다.
S4_PI_DECISIONS = (
    ("Gen.3.8 범위 승인", "모듈 L, G, B와 기존 방법 네 종 편입, `share.py` 개정과 새 동결"),
    ("평가 자료", "val_v2 새 시드 5~9(권장), 봉인 시험은 계속 닫는다"),
    ("계산 예산 약 64시간", "줄이는 안 (가) 하나 더하기와 하나 빼기 여섯 팔을 시드 5~7로만(약 5.4시간 절약), "
                       "(나) 기존 방법 조정을 시드 하나로(약 5.5시간 절약)"),
    ("근소 초과 칸과 네 번째 모듈 F", "B의 요약 예산 가설로 두고 모듈을 더하지 않는다(권장). F를 넣으면 2⁴ 16팔, 평가 필수 약 18시간 증가"),
    ("G2r 보조 가설", "sub-GHz와 30% 손실 우위를 판정 칸으로 올릴지"),
    ("일정", "기존 방법 조정은 Gen.3.8 구현 동결 뒤에 시작한다(팔 소스 해시가 같은 코드에서 조정과 평가를 한다)"),
    ("G 모듈 제외(2026-12-12 추가)", "시운전의 G 신호 분리 실패로 안 (가)를 채택한다. G를 평가 설계에서 빼고 L과 B의 2² 요인 배치로 평가한다. "
                               "G의 구현은 코드에 남기고 모든 팔에서 `off`로 둔다"),
    ("FAIL-FUTILE 뒤 9.7절 경로(2026-12-15 추가)", "tune_a 무익 검사 FAIL-FUTILE 뒤 H37을 제안 팔로 하는 G2r만 평가한다(v1.3). "
                                            "G4는 통계 없이 FAIL, G3r은 돌리지 않는다. 다음 연구(S5)를 병행 설계한다"),
)
#: 사전등록 10.1절 목업 계획(05_mockup, 판정에 쓰지 않음).
S4_MOCKUP_PLAN = (
    ("합성 신호 목업 L", "실패 열을 넣어 걸쇠가 걸리고 풀리는 시점을 보인다", "시뮬레이터 없이 `rah_modules`의 클래스만 쓴다"),
    ("합성 신호 목업 G", "인접 행렬별 κ와 모드 결정을 보인다", "시뮬레이터 없이 `rah_modules`의 클래스만 쓴다"),
    ("합성 신호 목업 B", "허용량과 사용량 곡선, 미룸 시점을 보인다", "시뮬레이터 없이 `rah_modules`의 클래스만 쓴다"),
    ("재생 목업", "`simulate_gen38.py`가 요인 여덟 팔을 네 조건(30% 손실, sub-GHz, 사무실 5 GHz, 10 kbit/s)으로 재생한다",
     "train_v2 앞 지도 1장, 시드 0, R1, 팔마다 4 에피소드(합 32)"),
    ("재생 목업 표시", "팔별 D95·생성 바이트·전달률·모드 사유별 시간 비율·모듈 발동 수, 로봇별 모드 타임라인, 하나 더하기와 하나 빼기 비",
     "\"시연용, 판정 아님\" 표시"),
)
#: 구현 단계에서 생길 파일(사양 JSON ``implementation.new_files``가 없을 때의 기본값, 시험 파일 제외).
S4_IMPL_FILES = ("sim2d_gen3/rah_modules.py", "scripts/gen3/simulate_gen38.py", "scripts/gen3/benchmark_s4_queue.py",
                 "scripts/gen3/benchmark_s4_tune.py", "scripts/gen3/analysis/g4_decide.py")
S4_MODULE_OPTIONS = ("mod_loss", "mod_reach", "mod_budget")


def load_s4_prereg(root: Path, rel: str = S4_PREREG_REL) -> Optional[Dict[str, Any]]:
    """S4 사전등록 사양 JSON(``docs/research/proposal/20261207_gen38_prereg.json``)을 읽는다(쓰기 없음)."""
    return read_json(Path(root) / rel)


def _cond_label(cond: str) -> str:
    return S3_COND_LABELS.get(_cond_short(cond), cond)


def _n_cells(v: Any) -> int:
    if isinstance(v, bool):
        return 0
    if isinstance(v, int):
        return v
    if isinstance(v, Mapping):
        return sum(_n_cells(x) for x in v.values())
    if isinstance(v, (list, tuple)):
        return len(v)
    return 0


def _opts_text(opts: Optional[Mapping[str, Any]]) -> str:
    if not opts:
        return "없음"
    return ", ".join(f"`{k}={v}`" for k, v in opts.items())


def s4_status_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """S4 사전등록의 판, 단계, 기준 코드, 독립 감사 이력, 2단계 동결 상태 표."""
    if not prereg:
        return []
    rows: List[Dict[str, Any]] = [
        {"항목": "판", "값": prereg.get("version", "-")},
        {"항목": "단계(phase)", "값": prereg.get("phase", "-")},
        {"항목": "기준 코드", "값": f"`{prereg.get('base_commit', '-')}` ({prereg.get('revision_from', '-')})"},
        {"항목": "개정 대상", "값": prereg.get("revision_to", "-")},
    ]
    for ver, a in (prereg.get("audit") or {}).items():
        f = a.get("findings") or {}
        counts = ", ".join(f"{k} {v}" for k, v in f.items())
        rows.append({"항목": f"독립 감사 ({ver})",
                     "값": f"{a.get('verdict', '-')} ({counts}), 대상 `{a.get('target_commit', '-')}`, `{a.get('report', '-')}`"})
    p2 = prereg.get("phase2_freeze") or {}
    filled = [k for k, v in p2.items() if v not in (None, {}, [])]
    rows.append({"항목": "2단계 동결", "값": "동결 전" if not filled else "기록됨: " + ", ".join(filled)})
    ev = prereg.get("evaluation") or {}
    rows.append({"항목": "평가 자료(예정)",
                 "값": f"{ev.get('split', '-')}, 시드 {ev.get('seeds', '-')}, 정책 {', '.join(ev.get('policies') or [])}, "
                       f"팔과 조건마다 {ev.get('episodes_per_arm_condition', '-')} 에피소드"})
    nb = prereg.get("novelty_boundary") or {}
    if not nb:
        rows.append({"항목": "선행 연구 경계", "값": "미확인(1단계 동결 전에 로컬 문헌부터 확인, 사전등록 2절)"})
    else:
        pending = [str(x).split(" (")[0] for key in ("novelty_1", "novelty_2")
                   for x in ((nb.get(key) or {}).get("unverified_no_local_text") or [])]
        rows.append({"항목": "선행 연구 경계",
                     "값": f"로컬 원문 확인({nb.get('checked_on', '-')}), 사전등록 2절. "
                           + ("원문 없어 미확인: " + ", ".join(pending) if pending else "미확인 항목 없음")})
    return rows


def s4_module_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """평가 설계의 모듈 L, B의 옵션, 판정 목표, 신호, 규칙, 조정 격자, 고정 값, 근거 표(v1.1: G는 평가 설계에서 뺐다)."""
    if not prereg:
        return []
    mods = prereg.get("modules") or {}
    g4 = prereg.get("g4") or {}
    targets = {"L": _cond_label((g4.get("b_L") or {}).get("condition", "-")) + "(D95)",
               "B": ", ".join(_cond_label(c[0]) for c in (g4.get("b_B") or {}).get("cells") or []) + "(생성 바이트)"}
    rows = []
    for m in S4_EVAL_MODULE_ORDER:
        spec = mods.get(m) or {}
        info = S4_MODULE_INFO[m]
        tuned = spec.get("tuned") or {}
        fixed = spec.get("fixed") or {}
        rows.append({
            "모듈": f"{m} {info['name']}",
            "옵션": f"`{spec.get('option', '-')}`",
            "판정 목표": targets[m],
            "신호": info["signal"],
            "규칙": info["rule"],
            "조정 격자": ", ".join(f"`{k}` ∈ {{{', '.join(str(x) for x in v)}}}" for k, v in tuned.items()) or "-",
            "고정 값": _opts_text(fixed) if fixed else "-",
            "근거": info["basis"],
        })
    return rows


def s4_factorial_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """제안 계열 2² 요인 배치 네 팔의 모듈 상태, 역할, H10 옵션에 더하는 키 표(v1.1: G는 모든 팔에서 꺼져 열을 두지 않는다)."""
    fac = ((prereg or {}).get("arms") or {}).get("factorial") or {}
    rows = []
    for name in S4_FACTORIAL_ORDER:
        a = fac.get(name)
        if not a:
            continue
        added = a.get("added_share_options") or {}
        rows.append({
            "팔": name,
            "L": a.get("mod_loss", "-"), "B": a.get("mod_budget", "-"),
            "역할": S4_ROLE_LABELS.get(a.get("role"), a.get("role", "-")),
            "H10 옵션에 더하는 키": ", ".join(f"`{k}`" for k in added) if added else "없음(S3 H와 같음)",
        })
    return rows


def s4_comparator_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """비교 팔 표: 전송 규약 여섯(S3 동결 설정), 기존 지도 공유 방법 넷(S2 명세 v3.1), 보조 셋."""
    arms = (prereg or {}).get("arms") or {}
    rows = []
    for name, a in (arms.get("transport_comparators") or {}).items():
        if not isinstance(a, Mapping):
            continue
        rows.append({"팔": name, "구분": "전송 규약(S3 동결 설정, 재조정 없음)", "공유 정책": f"`{a.get('share', '-')}`",
                     "전송": f"`{a.get('protocol', '-')}`", "설정": a.get("candidate") or "S3 고정값",
                     "우선순위": a.get("priority", 1)})
    lit_prio = (arms.get("literature_baselines") or {}).get("priority", 1)
    for name, a in (arms.get("literature_baselines") or {}).items():
        if not isinstance(a, Mapping):
            continue
        label = BASELINE_LABELS.get(a.get("share"), a.get("share", "-"))
        rows.append({"팔": name, "구분": f"기존 지도 공유 방법({label})", "공유 정책": f"`{a.get('share', '-')}`",
                     "전송": "T1 또는 TCP08(조정에서 사전 선택)", "설정": f"S2 격자 {a.get('grid_count', '-')}개에서 조정",
                     "우선순위": lit_prio})
    for name, a in (arms.get("auxiliary") or {}).items():
        if not isinstance(a, Mapping):
            continue
        if "base" in a:
            share, proto = f"{a['base']} 설정", "`tcp_like`"
            setting = _opts_text(a.get("added_share_options")) + f", 시드 {a.get('seeds', '-')}"
        else:
            share, proto, setting = f"`{a.get('share', '-')}`", f"`{a.get('protocol', '-')}`", "T1 규칙(CUR과 같은 ACK와 재시도)"
        rows.append({"팔": name, "구분": "보조(판정 상태를 바꾸지 않음)", "공유 정책": share, "전송": proto, "설정": setting,
                     "우선순위": a.get("priority", "-")})
    return rows


def _g4_cell_text(key: str, part: Mapping[str, Any]) -> str:
    if key == "a_gain":
        return ", ".join(_cond_label(c[0]) for c in part.get("cells") or []) + f" (풀링), {part.get('ratio', '')}"
    if key == "b_L":
        return f"{_cond_label(part.get('condition', '-'))}: " + ", ".join(part.get("cells") or [])
    if key == "b_B":
        return ", ".join(_cond_label(c[0]) for c in part.get("cells") or []) + " (풀링), 하나 빼기 R(H38:H-L)의 생성 바이트"
    if key == "e_misfire":
        cells = part.get("cells") or {}
        return ", ".join(f"{k} {len(v)}조건" for k, v in cells.items()) + " (풀링, 목표 조건 제외)"
    if key == "c_bytes":
        return f"7조건 x {{에피소드, 25결정}}, {part.get('ratio', '')}"
    if key == "d_no_regression":
        return f"7조건 x {{R1, R1+AB, 풀링}}, {part.get('ratio', '')}"
    return "7조건 x 두 정책, H38과 H37"


def s4_g4_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """G4(개정 채택 판정)의 부분별 칸, 칸 수, 통과 조건(사양 JSON의 규칙 그대로), 실패 코드 표."""
    g4 = (prereg or {}).get("g4") or {}
    rows = []
    for key, label, code in S4_G4_PARTS:
        part = g4.get(key)
        if not part:
            continue
        n = part.get("count") if key == "e_misfire" else (len(part.get("cells") or []) if key == "b_L"
                                                           else _n_cells(part.get("cells")))
        rows.append({"부분": label, "칸": _g4_cell_text(key, part), "칸 수": n,
                     "통과 조건": f"`{part.get('rule', '-')}`", "실패 코드": code})
    return rows


def s4_verdict_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """세 판정(G4, G3r, G2r)의 역할, 칸 수, 실패 코드 수 표."""
    if not prereg:
        return []
    g4 = prereg.get("g4") or {}
    g3r = prereg.get("g3r") or {}
    g2r = prereg.get("g2r") or {}
    g4_n = sum(int(r["칸 수"] or 0) for r in s4_g4_rows(prereg))
    g2r_n = sum(_n_cells((g2r.get(k) or {}).get("cells"))
                for k in ("superiority", "no_harm", "censoring", "knowledge", "baseline_censoring"))
    return [
        {"판정": "G4", "역할": "Gen.3.8 채택 판정(제안 H38 대 Gen.3.7 기준 H37, 요인 배치로 모듈 기여 분리)",
         "칸 수": g4_n, "실패 코드 수": len(g4.get("fail_codes") or [])},
        {"판정": "G3r", "역할": "G3 규칙을 문턱 그대로 H38에 다시 적용(보고용, 채택을 정하지 않음), 비교 상대 "
                               + ", ".join(g3r.get("comparators") or []),
         "칸 수": _n_cells(g3r.get("cells")), "실패 코드 수": "S3 7.6절과 같음"},
        {"판정": "G2r", "역할": "기존 지도 공유 방법 " + ", ".join(g2r.get("baselines") or []) + " 대비(S2 G2 개정판, 7조건)",
         "칸 수": g2r_n, "실패 코드 수": len(g2r.get("fail_codes") or [])},
    ]


def s4_pre_expectation_rows() -> List[Dict[str, Any]]:
    """사전등록 11절의 사전 예상과 위험 칸 예보(결과를 보기 전에 적은 것, 판정과 무관)."""
    return [{"항목": k, "예상": e, "근거": b or "-"} for k, e, b in S4_PRE_EXPECTATIONS]


def s4_scale_rows(prereg: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """사전등록 13절 실행 규모(사양 JSON ``scale``) 표. 기존 방법과 NM의 시간은 미측정 가정이다."""
    sc = (prereg or {}).get("scale") or {}
    if not sc:
        return []
    rows = [{"단계": "회귀(6.1절)", "에피소드": "486", "벽시계(시간)": _num(sc.get("regression_h"), "{:.1f}")},
            {"단계": "신호 시운전(6.2절)", "에피소드": "14", "벽시계(시간)": _num(sc.get("pilot_h"), "{:.1f}")}]
    for key, label in (("tuning", "조정(train_v2)"), ("evaluation_required", "평가 필수(val_v2)"),
                       ("evaluation_auxiliary", "평가 보조")):
        v = sc.get(key) or {}
        rows.append({"단계": label, "에피소드": f"{v.get('episodes', 0):,}", "벽시계(시간)": _num(v.get("h"), "{:.1f}")})
    rows.append({"단계": "합계", "에피소드": "-", "벽시계(시간)": f"약 {sc.get('total_h', '-')}"})
    return rows


def s4_pi_decision_rows() -> List[Dict[str, Any]]:
    """사전등록 15절 연구 책임자 결정 항목(1단계 동결 전에 정한다)."""
    return [{"번호": i, "항목": k, "내용": v} for i, (k, v) in enumerate(S4_PI_DECISIONS, start=1)]


def find_s4_eval_report(root: Path, folder: Optional[str] = None) -> Dict[str, Any]:
    """저장된 S4 판정 보고(``outputs/gen3/s4_eval_*/analysis/g4_report.json``)를 찾는다(읽기 전용, 파일 쓰지 않음).

    보고는 구현 단계의 판정기가 쓴다. 이 노트북 도구가 읽는 키는 ``first_lines``(사전등록 9.6절의 첫 세 줄 문자열 목록)와
    ``module_summary``(모듈 L, B마다 ``d95r``, ``bytes``, ``misfire`` 문자열)이며, 없는 키는 "보고에 없음"으로 보인다.
    """
    base = gen3_out(root)
    if folder:
        cands = [base / folder]
    else:
        cands = sorted(p for p in base.glob(S4_EVAL_GLOB) if p.is_dir()) if base.is_dir() else []
    for cand in reversed(cands):
        p = cand / "analysis" / S4_REPORT_NAME
        doc = read_json(p)
        if isinstance(doc, Mapping):
            return {"folder": cand, "report": doc, "file": p}
    last = cands[-1] if cands and cands[-1].is_dir() else None
    return {"folder": last, "report": None, "file": None}


def s4_first_line_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """세 판정의 첫 줄(보고 원문 그대로). 보고가 없으면 모두 "평가 전"이다."""
    lines = [str(x) for x in ((report or {}).get("first_lines") or [])]
    rows = []
    for g in ("G4", "G3r", "G2r"):
        if not report:
            text = "평가 전"
        else:
            text = next((ln for ln in lines if ln.startswith(f"{g}:")), "보고에 없음")
        rows.append({"판정": g, "첫 줄": f"`{text}`" if text not in ("평가 전", "보고에 없음") else text})
    return rows


def s4_module_contribution_rows(prereg: Optional[Mapping[str, Any]],
                                report: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """모듈 기여 요약(사전등록 10.2절): 모듈마다 D95r 기여 칸, 바이트 기여 칸, 비목표 조건 오작동 검사 칸과 그 결과.

    결과 열은 판정 보고의 ``module_summary``를 그대로 옮기고, 보고가 없으면 "평가 전"이다. 세 칸은 같은 요인 배치와
    같은 부트스트랩 색인 행렬에서 나온다. v1.1은 모듈이 L과 B 둘이다(G는 평가 설계에서 뺐다).
    """
    if not prereg:
        return []
    g4 = prereg.get("g4") or {}
    mis = (g4.get("e_misfire") or {}).get("cells") or {}
    b_b = g4.get("b_B") or {}
    d95_cells = {
        "L": _g4_cell_text("b_L", g4.get("b_L") or {}),
        "B": "판정 칸 없음(D95r 요인 효과 표로 보고)",
    }
    byte_cells = {
        "L": "판정 칸 없음(바이트 요인 효과 표로 보고)",
        "B": _g4_cell_text("b_B", b_b),
    }
    summary = (report or {}).get("module_summary") or {}
    pending = "평가 전" if not report else "보고에 없음"
    rows = []
    for m in S4_EVAL_MODULE_ORDER:
        s = summary.get(m) or {}
        conds = mis.get(f"ME_{m}") or []
        rows.append({
            "모듈": f"{m} {S4_MODULE_INFO[m]['name']}",
            "D95r 기여 칸": d95_cells[m],
            "바이트 기여 칸": byte_cells[m],
            "오작동 검사 칸": f"ME_{m} {len(conds)}조건(풀링)",
            "D95r 기여": s.get("d95r", pending),
            "바이트 기여": s.get("bytes", pending),
            "오작동 검사": s.get("misfire", pending),
        })
    return rows


def s4_impl_status(root: Path, prereg: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Gen.3.8 구현 상태: 구현 단계에서 생길 파일의 존재와 ``hybrid_rah`` 옵션 스키마의 모듈 옵션 등록 여부(쓰기 없음)."""
    files = [f for f in (((prereg or {}).get("implementation") or {}).get("new_files") or S4_IMPL_FILES)
             if not f.startswith("tests/")]
    exists = {f: (Path(root) / f).is_file() for f in files}
    hy = hybrid_status()
    opts = set(hy.get("options") or ())
    options = {k: (k in opts) for k in S4_MODULE_OPTIONS}
    return {"files": exists, "options": options, "implemented": all(exists.values()) and all(options.values())}


def s4_impl_rows(status: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """:func:`s4_impl_status` 결과를 표 행으로 만든다."""
    rows = [{"항목": f"`{f}`", "상태": "있음" if ok else "구현 전"} for f, ok in (status.get("files") or {}).items()]
    rows += [{"항목": f"`hybrid_rah` 옵션 `{k}`", "상태": "등록됨" if ok else "구현 전"}
             for k, ok in (status.get("options") or {}).items()]
    return rows


def s4_mockup_plan_rows() -> List[Dict[str, Any]]:
    """사전등록 10.1절 목업 계획(구현 뒤 05_mockup에 들어갈 내용, 판정에 쓰지 않음)."""
    return [{"목업": k, "보이는 것": v, "범위": r} for k, v, r in S4_MOCKUP_PLAN]


# ------------------------------------------------------------------------------------------------ S4 목업 기록(시연용)
#: 목업 기록 폴더(``outputs/gen3`` 아래). ``scripts/gen3/simulate_gen38.py run``과 ``summarize``가 쓴다. 판정에 쓰지 않는다.
S4_MOCKUP_REL = "s4_mockup_20261208"
#: 요인 여덟 팔의 모듈 상태(L, G, B 순서, 켬 1 / 끔 0).
S4_MOCKUP_ARM_STATES = {"H38": (1, 1, 1), "H37": (0, 0, 0), "H-L": (1, 0, 0), "H-G": (0, 1, 0), "H-B": (0, 0, 1),
                        "H-GB": (0, 1, 1), "H-LB": (1, 0, 1), "H-LG": (1, 1, 0)}
#: 모드 사유 이름(``rah_modules``의 기록 키): 첫 결정, 부하 비, L 걸쇠, G 직접 도달, 모드 고정.
S4_REASON_LABELS = {"start": "첫 결정", "rho": "부하 비", "loss": "L 손실 걸쇠", "reach": "G 직접 도달", "lock": "모드 고정"}


def _arm_state_text(arm: str) -> str:
    st = S4_MOCKUP_ARM_STATES.get(arm)
    if st is None:
        return "-"
    on = [m for m, s in zip(S4_MODULE_ORDER, st) if s]
    return "모두 끔(Gen.3.7 기준)" if not on else "+".join(on)


def load_s4_mockup(root: Path, rel: str = S4_MOCKUP_REL) -> Optional[Dict[str, Any]]:
    """저장된 S4 목업(``mockup_summary.json``과 ``episodes/<조건>__<팔>.json``)을 읽는다. 시뮬레이션을 실행하지 않는다.

    돌려주는 사전: ``dir``, ``summary``(요약 원문), ``episodes``(``(조건, 팔)`` → 에피소드 기록). 요약이 없으면 ``None``.
    """
    base = gen3_out(root) / rel
    summary = read_json(base / "mockup_summary.json")
    if not isinstance(summary, Mapping):
        return None
    episodes: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for e in summary.get("episodes") or []:
        doc = read_json(base / str(e.get("episode_file", "")))
        if isinstance(doc, Mapping) and isinstance(doc.get("record"), Mapping):
            episodes[(e.get("condition"), e.get("arm"))] = dict(doc["record"])
    return {"dir": base, "summary": dict(summary), "episodes": episodes}


def s4_mockup_info_rows(mock: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """목업 실행 정보(지도, 시드, 지평, 모듈 값, 코드 커밋, 에피소드 수)."""
    s = (mock or {}).get("summary") or {}
    if not s:
        return []
    vals = s.get("module_values") or {}
    return [
        {"항목": "표시", "값": s.get("notice", "-")},
        {"항목": "지도와 시드", "값": f"{s.get('split', '-')} `{s.get('map_id', '-')}`, 시드 {s.get('seed', '-')}"},
        {"항목": "지평", "값": f"{s.get('horizon', '-')} 결정(D95가 지평을 넘으면 검열)"},
        {"항목": "모듈 값(사전등록 조정 첫 후보)", "값": _opts_text(vals)},
        {"항목": "코드 커밋", "값": ", ".join(f"`{str(c)[:7]}`" for c in s.get("commits") or []) or "-"},
        {"항목": "에피소드", "값": f"{len(s.get('arms') or [])}팔 x {len(s.get('conditions') or [])}조건 = "
                                  f"{len(s.get('episodes') or [])}"},
    ]


def s4_mockup_metric_rows(mock: Optional[Mapping[str, Any]], metric: str = "d95r") -> List[Dict[str, Any]]:
    """팔별 조건별 지표 표. ``metric``: ``d95r``(D95, 결정 수), ``bytes``(생성 응용 바이트, MB), ``delivery``(전달률 %)."""
    s = (mock or {}).get("summary") or {}
    if not s:
        return []
    conds = list(s.get("conditions") or [])
    by = {(e.get("condition"), e.get("arm")): e for e in s.get("episodes") or []}
    rows = []
    for arm in s.get("arms") or []:
        r: Dict[str, Any] = {"팔": arm, "켠 모듈": _arm_state_text(arm)}
        for c in conds:
            e = by.get((c, arm)) or {}
            if metric == "d95r":
                v = e.get("d95r")
                text = "-" if v is None else (f"검열(>{s.get('horizon')})" if e.get("censored") else str(int(v)))
            elif metric == "bytes":
                v = e.get("app_bytes_generated")
                text = "-" if v is None else _num(float(v) / 1e6, "{:.2f}")
            elif metric == "delivery":
                v = e.get("delivery_fraction")
                text = "-" if v is None else _num(100.0 * float(v), "{:.1f}")
            else:
                raise ValueError(f"unknown metric {metric!r}")
            r[_cond_label(c)] = text
        rows.append(r)
    return rows


def s4_mockup_ratio_rows(mock: Optional[Mapping[str, Any]], metric: str = "d95r") -> List[Dict[str, Any]]:
    """모듈별 하나 더하기 비(모듈 하나만 켠 팔 : H37)와 하나 빼기 비(H38 : 그 모듈만 끈 팔). 1보다 작으면 그 모듈이 줄였다.

    ``metric``: ``d95r`` 또는 ``app_bytes_generated``. ``풀링``은 네 조건 합의 비다(목업 요약 원문 그대로)."""
    s = (mock or {}).get("summary") or {}
    ratios = (s.get("ratios") or {}).get(metric) or {}
    if not ratios:
        return []
    conds = list(s.get("conditions") or [])
    rows = []
    for kind, label in (("add_one", "하나 더하기"), ("leave_one_out", "하나 빼기")):
        for m in S4_MODULE_ORDER:
            v = (ratios.get(kind) or {}).get(m) or {}
            r: Dict[str, Any] = {"비교": label, "모듈": m, "팔": v.get("arms", "-")}
            for c in conds:
                r[_cond_label(c)] = _num(v.get(c))
            r["풀링"] = _num(v.get("pooled"))
            rows.append(r)
    return rows


def s4_mockup_module_rows(mock: Optional[Mapping[str, Any]], arm: str = "H38") -> List[Dict[str, Any]]:
    """한 팔의 조건별 모드 사유 시간 비율(로봇-초 기준), 중계 모드 비율, 모드 전환, L 걸쇠, G 사유 전환, B 미룸 수."""
    s = (mock or {}).get("summary") or {}
    rows = []
    for e in s.get("episodes") or []:
        if e.get("arm") != arm:
            continue
        rf = e.get("reason_fraction") or {}
        mc = e.get("module_counts") or {}
        lm, gm, bm = mc.get("L") or {}, mc.get("G") or {}, mc.get("B") or {}
        reasons = ", ".join(f"{S4_REASON_LABELS.get(k, k)} {_num(100.0 * float(v), '{:.0f}')}%"
                            for k, v in sorted(rf.items(), key=lambda kv: -float(kv[1] or 0)) if v)
        rows.append({
            "조건": _cond_label(e.get("condition", "-")),
            "모드 사유(로봇-초 비율)": reasons or "-",
            "중계 모드 비율": _num(e.get("relay_fraction")),
            "모드 전환": e.get("mode_switches", "-"),
            "L 걸쇠/해제": f"{lm.get('latch_count', '-')}/{lm.get('unlatch_count', '-')}" if lm else "-",
            "G 사유 전환": gm.get("reason_switches", "-") if gm else "-",
            "B 미룸(지도/요약)": f"{bm.get('deferred_map', '-')}/{bm.get('deferred_summary', '-')}" if bm else "-",
        })
    return rows


def s4_mockup_mode_figure(record: Optional[Mapping[str, Any]], title: Optional[str] = None) -> Figure:
    """목업 에피소드 기록의 ``timeline``(로봇별 [시작 시각, 모드, 사유] 구간)으로 위에는 R 모드 로봇 비율, 아래에는
    로봇별 R/D 타임라인을 그린다. 가로축은 시뮬레이션 시각(초)이다."""
    import numpy as np
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    fig = Figure(figsize=(10.5, 4.0), layout="constrained")
    line = (record or {}).get("timeline") or {}
    segs = line.get("segments") or []
    end_t = line.get("end_t")
    if not segs or not end_t:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "이 기록에는 모드 타임라인이 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    n_t = max(2, int(math.ceil(float(end_t))) + 1)
    arr = np.zeros((n_t, len(segs)), dtype=np.int8)
    for i, seg in enumerate(segs):
        for k, (t0, mode, _reason) in enumerate(seg):
            t1 = seg[k + 1][0] if k + 1 < len(seg) else n_t
            arr[int(t0):int(math.ceil(t1)), i] = 1 if mode == "R" else 0
    gs = fig.add_gridspec(2, 1, height_ratios=[1.0, 1.8])
    ax1 = fig.add_subplot(gs[0])
    xs = np.arange(n_t)
    ax1.step(xs, (arr == 1).mean(axis=1), where="post", color="#d62728", lw=1.6)
    ax1.set_ylim(-0.05, 1.05)
    ax1.set_xlim(0, n_t - 1)
    ax1.set_ylabel("R 모드 비율")
    ax1.grid(alpha=0.3)
    ax1.set_title(title or "결정 시각별 중계(R)/직접(D) 모드", fontsize=10)
    ax2 = fig.add_subplot(gs[1], sharex=ax1)
    ax2.imshow(arr.T, aspect="auto", interpolation="nearest", cmap=ListedColormap(["#1f77b4", "#d62728"]),
               vmin=0, vmax=1, origin="lower", extent=(0, n_t - 1, -0.5, len(segs) - 0.5))
    ax2.set_xlabel("시뮬레이션 시각(초)")
    ax2.set_ylabel("로봇 ID")
    ax2.set_yticks(list(range(0, len(segs), max(1, len(segs) // 8))))
    ax2.legend(handles=[Patch(color="#1f77b4", label="직접 모드(D)"), Patch(color="#d62728", label="중계 모드(R)")],
               loc="upper right", fontsize=8, framealpha=0.9)
    return fig


def s4_synthetic_loss_rows(mock: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """합성 신호 목업 L: 모드나 걸쇠가 바뀐 시점과 처음, 끝 행(f̂_D, q̂_1, 모드, 걸쇠)."""
    loss = (((mock or {}).get("summary") or {}).get("synthetic") or {}).get("loss") or {}
    rows_in = loss.get("rows") or []
    rows, prev = [], None
    for k, r in enumerate(rows_in):
        key = (r.get("mode"), r.get("latched"))
        if k in (0, len(rows_in) - 1) or key != prev or r.get("event"):
            rows.append({"시각(s)": _num(r.get("t"), "{:.0f}"), "f̂_D": _num(r.get("f_D")), "q̂_1": _num(r.get("q_1")),
                         "모드": r.get("mode", "-"), "걸쇠": "걸림" if r.get("latched") else "풀림",
                         "사건": r.get("event") or "-"})
        prev = key
    return rows


def s4_synthetic_reach_rows(mock: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """합성 신호 목업 G: 인접 행렬(완전, 사슬, 허브)별 로봇의 직접 도달 비 κ와 모드."""
    reach = (((mock or {}).get("summary") or {}).get("synthetic") or {}).get("reach") or {}
    names = {"full": "완전 연결", "line": "사슬", "hub": "허브(0번 중심)"}
    out: Dict[str, Dict[str, Any]] = {}
    for r in reach.get("rows") or []:
        sc = r.get("scenario")
        row = out.setdefault(sc, {"인접 행렬": names.get(sc, sc)})
        row[f"로봇 {r.get('robot')}"] = f"κ {_num(r.get('kappa'), '{:.2f}')} → {r.get('mode', '-')}"
    return list(out.values())


def s4_synthetic_budget_rows(mock: Optional[Mapping[str, Any]], n: int = 8) -> List[Dict[str, Any]]:
    """합성 신호 목업 B: 처음 두 시점과 미룸이 생긴 시점(합 ``n``개까지)의 허용량 A, 사용량 S, 한도 β·A + B0, 보낸 것과
    미룬 것."""
    bud = (((mock or {}).get("summary") or {}).get("synthetic") or {}).get("budget") or {}
    src = list(bud.get("rows") or [])
    picked = [r for k, r in enumerate(src) if k < 2 or r.get("deferred")][:n]
    rows = []
    for r in picked:
        rows.append({"시각(s)": _num(r.get("t"), "{:.0f}"), "허용량 A": r.get("A", "-"), "사용량 S": r.get("S", "-"),
                     "한도": _num(r.get("limit"), "{:.0f}"),
                     "보냄": ", ".join(f"{k} {v}" for k, v in r.get("sent") or []) or "-",
                     "미룸": ", ".join(f"{k} {v}" for k, v in r.get("deferred") or []) or "-"})
    return rows


# ------------------------------------------------------------------------------------------------ S4 평가 결과(9.7절 경로)
#: S4 평가 폴더(``outputs/gen3`` 아래). 원본 행은 WSL에 두고, Windows에는 판정 보고와 대기열 기록만 복사했다.
S4_EVAL_REL = "s4_eval_20261215"
#: 9.7절 경로의 팔: 제안 H37(S3 RAH, 모듈 L과 B 꺼짐)과 기존 지도 공유 방법 네 종(사전등록 7.2절 조정 선택).
S4_G2R_ARMS = ("H37", "MB", "MO", "DC", "SH")
S4_G2R_BASELINES = ("MB", "MO", "DC", "SH")
S4_ARM_LABELS = {"H37": "H37 (S3 RAH)", "MB": "MB (MARBLE형)", "MO": "MO (MOCHA형)", "DC": "DC (δ-CRDT형)",
                 "SH": "SH (Shi형)"}
S4_POLICY_ORDER = ("R1", "R1+AB", "pooled")
S4_POLICY_LABELS = {"R1": "R1", "R1+AB": "R1+AB", "pooled": "풀링"}
#: G2r 칸 종류 -> (표기, 실패 코드). 실패 코드는 판정기(``g4_decide.py``)의 대응과 같다.
S4_G2R_KINDS = (("superiority", "우위 (10 kbit/s, 풀링)", "FAIL-PERF"), ("no_harm", "무해 (D95)", "FAIL-NEG"),
                ("censoring", "검열 보호", "FAIL-CENS"), ("knowledge", "최저 로봇 지식 K25", "FAIL-KNOW"),
                ("baseline_censoring", "기준선 검열", "FAIL-BCENS"), ("exchange", "교환 완료율 (10 kbit/s)", "FAIL-XCHG"))
#: 사양 JSON에 규칙 문자열이 없을 때 쓰는 통과 조건(사전등록 9.5절, 사양 JSON ``g2r.<칸>.rule``과 같은 뜻).
S4_G2R_RULES = {"superiority": "p_sup <= 0.025 (intersection)",
                "no_harm": "p_ni(1.05) <= 0.025 and p_worse > 0.025 and point <= 1.00",
                "censoring": "c_H38 <= min(c_B + 0.02, 0.05)", "knowledge": "p_kni(0.95) <= 0.025",
                "baseline_censoring": "c_B <= 0.25 else FAIL-BCENS", "exchange": ">= 0.50 for every baseline"}
#: 팔별 평균 지표(판정 보고 ``arms``의 키) -> (표기, 형식, 나눌 값).
S4_ARM_METRICS = {"d95": ("D95 (결정 수, 작을수록 빠름)", "{:.1f}", 1.0),
                  "k25": ("최저 로봇 지식 K25 (클수록 좋음)", "{:.3f}", 1.0),
                  "bapp": ("에피소드 생성 응용 바이트 (MB)", "{:.2f}", 1e6),
                  "bapp25": ("25결정까지 생성 응용 바이트 (MB)", "{:.2f}", 1e6),
                  "censored": ("검열률", "{:.4f}", 1.0)}


def s4_arm_label(arm: str) -> str:
    return S4_ARM_LABELS.get(arm, arm)


def _s4_g2r(report: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    return dict((((report or {}).get("gates") or {}).get("G2r")) or {})


def _p_text(p: Any) -> str:
    if p is None:
        return "-"
    return "<0.0001" if float(p) < 1e-4 else _num(float(p), "{:.4f}")


def _pass_text(ok: Any) -> str:
    return "통과" if ok else "실패"


def _split_cell_key(key: str) -> Tuple[str, str, str]:
    """판정 보고의 칸 키 ``<조건>|<기준선>|<정책>``을 나눈다(모자라는 부분은 빈 문자열)."""
    parts = (str(key).split("|") + ["", "", ""])[:3]
    return parts[0], parts[1], parts[2]


def s4_g2r_status_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """G2r 판정의 상태, 실패 코드, 제안 팔, 경로, 진술 범위, 부트스트랩 정보(보고 원문 그대로)."""
    g = _s4_g2r(report)
    if not g:
        return []
    return [
        {"항목": "판정", "값": f"`{g.get('first_line', '-')}`"},
        {"항목": "실패 코드", "값": ", ".join(g.get("codes") or []) or "없음"},
        {"항목": "제안 팔", "값": s4_arm_label(str(g.get("proposed_arm", "-")))},
        {"항목": "경로", "값": f"`{(report or {}).get('route', '-')}` (사전등록 9.7절)"},
        {"항목": "진술 범위", "값": (report or {}).get("statement_scope", "-")},
        {"항목": "부트스트랩", "값": f"B = {(report or {}).get('b', '-')}, 재표집 색인 해시 "
                                   f"`{str((report or {}).get('resample_sha256', '-'))[:16]}`"},
        {"항목": "판정기 오류", "값": f"{len((report or {}).get('errors') or [])}건"},
    ]


def s4_g2r_summary_rows(report: Optional[Mapping[str, Any]],
                        prereg: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """G2r 칸 종류별 칸 수, 통과 칸, 실패 칸, 통과 조건(사양 JSON 규칙 문자열이 있으면 그것), 결과(통과 또는 실패 코드)."""
    cells = _s4_g2r(report).get("cells") or {}
    if not cells:
        return []
    spec = (prereg or {}).get("g2r") or {}
    rows = []
    for kind, label, code in S4_G2R_KINDS:
        part = cells.get(kind) or {}
        n_pass = sum(1 for v in part.values() if v.get("pass"))
        rule = (spec.get(kind) or {}).get("rule") or S4_G2R_RULES.get(kind, "-")
        if kind == "exchange" and (spec.get(kind) or {}).get("threshold") is not None:
            rule = f"완료율 ≥ {spec[kind]['threshold']} (기준선마다)"
        rows.append({"판정 부분": label, "칸 수": len(part), "통과": n_pass, "실패": len(part) - n_pass,
                     "통과 조건": f"`{rule}`", "결과": "통과" if part and n_pass == len(part) else code})
    return rows


def s4_g2r_superiority_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """10 kbit/s 우위 4칸: 기준선별 비 R(H37 : B)(풀링), 95% 구간, p_sup, 표시, 정책별 비, 평균 D95, 통과, Holm 개별 문장."""
    g = _s4_g2r(report)
    sup = (g.get("cells") or {}).get("superiority") or {}
    statements = set(g.get("individual_statements") or [])
    arms = (report or {}).get("arms") or {}
    h = ((arms.get(str(g.get("proposed_arm") or "H37")) or {}).get("rate1e4") or {}).get("pooled") or {}
    rows = []
    for base in [b for b in S4_G2R_BASELINES if b in sup] + [b for b in sup if b not in S4_G2R_BASELINES]:
        c = sup[base]
        ci = c.get("ci") or [None, None]
        per = c.get("per_policy") or {}
        b_mean = ((arms.get(base) or {}).get("rate1e4") or {}).get("pooled") or {}
        rows.append({"기준선": s4_arm_label(base), "비 (풀링)": _num(c.get("point")), "95% 구간": _ci(ci[0], ci[1]),
                     "p_sup": _p_text(c.get("p_sup")), "표시": c.get("label", "-"),
                     "R1 비": _num((per.get("R1") or {}).get("point")),
                     "R1+AB 비": _num((per.get("R1+AB") or {}).get("point")),
                     "평균 D95 (H37 / 기준선)": f"{_num(h.get('d95'), '{:.1f}')} / {_num(b_mean.get('d95'), '{:.1f}')}",
                     "통과": _pass_text(c.get("pass")),
                     "개별 우위 문장": "있음(Holm)" if base in statements else "없음"})
    return rows


def s4_g2r_failed_rows(report: Optional[Mapping[str, Any]], kind: str) -> List[Dict[str, Any]]:
    """한 칸 종류(``no_harm`` 또는 ``knowledge``)에서 실패한 칸: 조건, 기준선, 정책, 비, 95% 구간, p 값, 비고."""
    if kind not in ("no_harm", "knowledge"):
        raise ValueError(f"kind must be no_harm or knowledge, not {kind!r}")
    part = (_s4_g2r(report).get("cells") or {}).get(kind) or {}
    rows = []
    for key, c in part.items():
        if c.get("pass"):
            continue
        cond, base, pol = _split_cell_key(key)
        ci = c.get("ci") or [None, None]
        r: Dict[str, Any] = {"조건": _cond_label(cond), "기준선": s4_arm_label(base),
                             "정책": S4_POLICY_LABELS.get(pol, pol), "비": _num(c.get("point")),
                             "95% 구간": _ci(ci[0], ci[1])}
        if kind == "no_harm":
            r.update({"p_ni": _p_text(c.get("p_ni")), "p_worse": _p_text(c.get("p_worse")), "표시": c.get("label", "-"),
                      "비고": c.get("remark") or "-"})
        else:
            r.update({"p_kni": _p_text(c.get("p_kni"))})
        rows.append(r)
    return rows


def s4_g2r_matrix_rows(report: Optional[Mapping[str, Any]], kind: str = "knowledge",
                       policy: str = "pooled") -> List[Dict[str, Any]]:
    """조건 x 기준선 표: 칸마다 비(H37 : 기준선)와 통과 여부. ``kind``는 ``no_harm``(D95 비, 1 미만이 빠름) 또는
    ``knowledge``(K25 비, 1 초과가 더 앎)."""
    if kind not in ("no_harm", "knowledge"):
        raise ValueError(f"kind must be no_harm or knowledge, not {kind!r}")
    part = (_s4_g2r(report).get("cells") or {}).get(kind) or {}
    if not part:
        return []
    conds: List[str] = []
    for key in part:
        c = _split_cell_key(key)[0]
        if c not in conds:
            conds.append(c)
    order = [c for c in S3_COND_ORDER if c in conds] + [c for c in conds if c not in S3_COND_ORDER]
    rows = []
    for cond in order:
        r: Dict[str, Any] = {"조건": _cond_label(cond)}
        for base in S4_G2R_BASELINES:
            c = part.get(f"{cond}|{base}|{policy}")
            r[s4_arm_label(base)] = "-" if c is None else f"{_num(c.get('point'))}{'' if c.get('pass') else ' (실패)'}"
        rows.append(r)
    return rows


def s4_g2r_secondary_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """사전 지정 보조 가설 8칸(sub-GHz와 30% 손실의 우위, Holm, 판정 아님): 비, 95% 구간, p_sup, 검열 의존, Holm 결과."""
    sec = _s4_g2r(report).get("secondary") or {}
    rejected = set(sec.get("rejected") or [])
    rows = []
    for key, c in (sec.get("cells") or {}).items():
        cond, base = (str(key).split("|") + [""])[:2]
        ci = c.get("ci") or [None, None]
        rows.append({"조건": _cond_label(cond), "기준선": s4_arm_label(base), "비 (풀링)": _num(c.get("point")),
                     "95% 구간": _ci(ci[0], ci[1]), "p_sup": _p_text(c.get("p_sup")), "표시": c.get("label", "-"),
                     "검열 의존": "예" if c.get("censor_dependent") else "아니오",
                     "Holm": "기각(H37이 빠름)" if key in rejected else "미결"})
    return rows


def s4_g2r_exchange_rows(report: Optional[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """10 kbit/s 교환 완료율 4칸(S2 명세 12.3절 분자와 분모의 300 에피소드 합)."""
    part = (_s4_g2r(report).get("cells") or {}).get("exchange") or {}
    return [{"기준선": s4_arm_label(b), "분자": f"{int(c.get('num') or 0):,}", "분모": f"{int(c.get('den') or 0):,}",
             "완료율": _num(c.get("rate")), "통과 (≥ 0.50)": _pass_text(c.get("pass"))} for b, c in part.items()]


def s4_arm_metric_rows(report: Optional[Mapping[str, Any]], metric: str = "d95",
                       policy: str = "pooled") -> List[Dict[str, Any]]:
    """조건 x 팔 평균 지표 표(판정 보고 ``arms``, 지도 30장 x 시드 5개 평균). ``metric``은 :data:`S4_ARM_METRICS`의 키."""
    if metric not in S4_ARM_METRICS:
        raise ValueError(f"unknown metric {metric!r}")
    arms = (report or {}).get("arms") or {}
    if not arms:
        return []
    _label, fmt, scale = S4_ARM_METRICS[metric]
    order = [a for a in S4_G2R_ARMS if a in arms] + [a for a in arms if a not in S4_G2R_ARMS]
    conds: List[str] = []
    for a in order:
        for c in arms[a] or {}:
            if c not in conds:
                conds.append(c)
    conds = [c for c in S3_COND_ORDER if c in conds] + [c for c in conds if c not in S3_COND_ORDER]
    rows = []
    for cond in conds:
        r: Dict[str, Any] = {"조건": _cond_label(cond)}
        for a in order:
            v = (((arms.get(a) or {}).get(cond) or {}).get(policy) or {}).get(metric)
            r[s4_arm_label(a)] = "-" if v is None else _num(float(v) / scale, fmt)
        rows.append(r)
    return rows


def s4_g2r_ratio_figure(report: Optional[Mapping[str, Any]], policy: str = "pooled") -> Figure:
    """G2r 비의 구간 그림 두 칸: 왼쪽은 D95 비(무해 칸, 1 미만이 빠름, 점선 1.05는 무해 문턱), 오른쪽은 K25 비(지식 칸,
    1 초과가 더 앎, 점선 0.95는 지식 문턱, 로그 축). 점은 비, 선은 95% 구간, 초록은 통과, 빨강은 실패다."""
    fig = Figure(figsize=(11.0, 6.4), layout="constrained")
    cells = _s4_g2r(report).get("cells") or {}
    nh, kn = cells.get("no_harm") or {}, cells.get("knowledge") or {}
    if not nh and not kn:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "저장된 S4 판정 보고가 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    conds = [c for c in S3_COND_ORDER if any(k.startswith(c + "|") for k in list(nh) + list(kn))]
    markers = {"MB": "o", "MO": "s", "DC": "^", "SH": "D"}
    offsets = {b: (1.5 - i) * 0.18 for i, b in enumerate(S4_G2R_BASELINES)}
    panels = ((nh, "D95 비 H37 : 기준선 (1 미만이면 H37이 빠름)", (1.0, 1.05), False),
              (kn, "K25 비 H37 : 기준선 (1 초과면 H37 최저 로봇이 더 앎)", (1.0, 0.95), True))
    axes = [fig.add_subplot(1, 2, i + 1) for i in range(2)]
    for ax, (part, xlabel, (ref, margin), logx) in zip(axes, panels):
        for gi, cond in enumerate(conds):
            y0 = len(conds) - 1 - gi
            for base in S4_G2R_BASELINES:
                c = part.get(f"{cond}|{base}|{policy}")
                if c is None or c.get("point") is None:
                    continue
                y = y0 + offsets[base]
                color = "#2ca02c" if c.get("pass") else "#d62728"
                ci = c.get("ci") or [None, None]
                if ci[0] is not None and ci[1] is not None:
                    ax.plot([ci[0], ci[1]], [y, y], color=color, lw=1.8)
                ax.plot([c["point"]], [y], markers[base], color=color, ms=5.5, mec="black", mew=0.5)
        ax.axvline(ref, color="black", lw=1.0)
        ax.axvline(margin, color="black", lw=1.0, ls="--")
        if logx:
            from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter, NullLocator
            ax.set_xscale("log")
            ax.xaxis.set_major_locator(FixedLocator([0.25, 0.5, 1.0, 2.0, 4.0, 8.0]))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _pos: f"{v:g}"))
            ax.xaxis.set_minor_locator(NullLocator())
            ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_yticks(list(range(len(conds)))[::-1])
        ax.set_yticklabels([_cond_label(c) for c in conds])
        ax.set_ylim(-0.6, len(conds) - 0.4)
        ax.set_xlabel(xlabel)
        ax.grid(axis="x", alpha=0.3)
    axes[0].set_title("무해 칸 (D95)", fontsize=10)
    axes[1].set_title("최저 로봇 지식 칸 (K25)", fontsize=10)
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker=markers[b], color="#7f7f7f", ls="", mec="black", mew=0.5, label=s4_arm_label(b))
               for b in S4_G2R_BASELINES]
    handles += [Line2D([], [], color="#2ca02c", lw=2, label="통과"), Line2D([], [], color="#d62728", lw=2, label="실패")]
    fig.legend(handles=handles, loc="outside lower center", ncol=len(handles), fontsize=8, frameon=False)
    fig.suptitle(f"S4 G2r: H37 대 기존 지도 공유 방법 ({S4_POLICY_LABELS.get(policy, policy)}, 점은 비, 선은 95% 구간)",
                 fontsize=11)
    return fig


# ------------------------------------------------------------------------------------------------ S4 평가 장면 재생(05_mockup)
#: 장면 재생 기록 폴더(``outputs/gen3`` 아래). 05_mockup 7.5절이 스위치를 켰을 때만 쓴다.
S4_SCENE_REL = "s4_eval_scenes_20261216"
#: 평가 조건 이름의 접미사(사전등록 ``phase2_freeze.plans.eval.custom_conditions``의 ``s4e_<팔>_<접미사>``).
S4_COND_SUFFIX = {"rate1e4": "r4", "rate1e5": "r5", "loss30": "l30", "sub_ghz_lowrate": "sg",
                  "cluttered_degraded": "cl", "wifi24_office": "w24", "wifi5_office": "w5"}
#: K25를 읽는 결정 번호(S2 명세 12.4절).
S4_KNOW_DECISION = 25


def s4_scene_plan(prereg: Optional[Mapping[str, Any]], conditions: Sequence[str] = ("rate1e4", "sub_ghz_lowrate"),
                  arms: Sequence[str] = S4_G2R_ARMS, *, map_index: int = 0, seed_index: int = 0,
                  policy: str = "R1") -> Dict[str, Any]:
    """S4 평가 계획에서 장면 재생 목록을 만든다(결과를 보기 전에 정한 규칙: 평가 지도 목록의 ``map_index`` 번째 지도,
    평가 시드 목록의 ``seed_index`` 번째 시드, 정책 ``policy``). 평가 조건 설정은 사양 JSON의 동결 값을 그대로 쓴다.

    돌려주는 사전: ``split``, ``map_id``, ``seed``, ``policy``, ``entries``(조건, 팔, 평가 조건 이름, 조건 설정, 파일 줄기).
    보류 집합(``test*``)이면 ``ValueError``. 사양에 없는 평가 조건은 ``missing``에 남기고 목록에서 뺀다."""
    p2 = (prereg or {}).get("phase2_freeze") or {}
    plan = (p2.get("plans") or {}).get("eval") or {}
    if not plan:
        return {"split": None, "map_id": None, "seed": None, "policy": policy, "entries": [], "missing": []}
    split = str(plan.get("split"))
    if split.startswith("test"):
        raise ValueError(f"{split}은 봉인 시험 세트라 재생하지 않는다")
    ev = (prereg or {}).get("evaluation") or {}
    maps = list(plan.get("maps") or (ev.get("maps") or {}).get("ids") or [])
    seeds = [int(s) for s in (ev.get("seeds") or [])]
    if not seeds:
        seeds = sorted({int(s) for sh in plan.get("shards") or [] for s in sh.get("seeds") or []})
    custom = plan.get("custom_conditions") or {}
    entries, missing = [], []
    for cond in conditions:
        suffix = S4_COND_SUFFIX.get(cond, cond)
        for arm in arms:
            name = f"s4e_{arm}_{suffix}"
            cc = custom.get(name)
            if not cc:
                missing.append(name)
                continue
            if cc.get("profile") != cond:
                raise ValueError(f"{name}의 프로필 {cc.get('profile')}이 {cond}과 다르다")
            entries.append({"condition": cond, "arm": arm, "condition_name": name, "custom": dict(cc),
                            "label": f"{s4_arm_label(arm)} [{_cond_label(cond)}]", "file_stem": f"{cond}__{arm}"})
    return {"split": split, "map_id": maps[map_index] if len(maps) > map_index else None,
            "seed": seeds[seed_index] if len(seeds) > seed_index else None, "policy": policy,
            "entries": entries, "missing": missing}


def _robot_knowledge_curve(record: Mapping[str, Any]):
    """재생 기록의 결정별 최저 로봇 지식(활성 로봇의 ``belief_cov`` 최솟값). ``belief_cov[t]``는 결정 t를 고르기 직전,
    곧 t번째 결정이 끝난 뒤의 값이다. 합성 지도는 평가 마스크가 정답 자유 칸과 같아 판정기의 K25 정의와 같다."""
    import numpy as np
    arr = (record or {}).get("arrays") or {}
    bc = arr.get("belief_cov")
    if bc is None or np.asarray(bc).size == 0:
        return None
    bc = np.asarray(bc, dtype=float)
    act = arr.get("active")
    act = np.ones_like(bc, dtype=bool) if act is None else np.asarray(act, dtype=bool)
    masked = np.where(act, bc, np.nan)
    with np.errstate(all="ignore"):
        return np.nanmin(masked, axis=1)


def s4_scene_k25(record: Optional[Mapping[str, Any]], decision: int = S4_KNOW_DECISION) -> Optional[float]:
    """재생 기록의 ``decision`` 결정 시점 최저 로봇 지식(에피소드가 먼저 끝났으면 마지막 값)."""
    curve = _robot_knowledge_curve(record or {})
    if curve is None or len(curve) == 0:
        return None
    v = float(curve[min(int(decision), len(curve) - 1)])
    return None if math.isnan(v) else v


def s4_scene_summary_rows(plan: Mapping[str, Any], records: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """장면 재생 요약 표(에피소드 하나의 시연 값, 판정 아님): D95, K25, 25결정 시점 팀 탐색률, 생성 응용 MB, 전달률."""
    rows = []
    for e in plan.get("entries") or []:
        rec = records.get(e["file_stem"])
        if rec is None:
            rows.append({"조건": _cond_label(e["condition"]), "팔": s4_arm_label(e["arm"]), "D95": "기록 없음",
                         "K25 (최저 로봇)": "-", "25결정 팀 탐색률": "-", "생성 응용 MB": "-", "전달 %": "-"})
            continue
        meta = rec.get("meta") or {}
        res = meta.get("result") or {}
        tr = ((res.get("gen2") or {}).get("transport")) or {}
        H = int((meta.get("episode") or {}).get("max_decisions") or 1200)
        cov = ((rec.get("arrays") or {}).get("coverage"))
        cov25 = None
        if cov is not None and len(cov) > 0:
            cov25 = float(cov[min(S4_KNOW_DECISION, len(cov)) - 1])
        bgen, bdel = tr.get("app_bytes_generated"), tr.get("app_bytes_delivered")
        rows.append({"조건": _cond_label(e["condition"]), "팔": s4_arm_label(e["arm"]),
                     "D95": f"검열(>{H})" if res.get("censored") else res.get("d95", "-"),
                     "K25 (최저 로봇)": _num(s4_scene_k25(rec)),
                     "25결정 팀 탐색률": _num(cov25),
                     "생성 응용 MB": "-" if bgen is None else _num(float(bgen) / 1e6, "{:.2f}"),
                     "전달 %": "-" if not bgen else _num(100.0 * float(bdel or 0) / float(bgen), "{:.1f}")})
    return rows


def s4_scene_knowledge_figure(plan: Mapping[str, Any], records: Mapping[str, Any], condition: str,
                              max_decision: Optional[int] = None) -> Figure:
    """한 조건의 팔별 곡선 두 칸: 왼쪽은 결정별 팀 탐색률(팀 전체가 아는 자유 칸 비율), 오른쪽은 결정별 최저 로봇 지식
    (가장 적게 아는 로봇의 비율). 세로 점선은 K25를 읽는 25결정이다. 가로축은 가장 늦은 D95의 1.2배까지 보인다."""
    import numpy as np
    fig = Figure(figsize=(11.0, 3.8), layout="constrained")
    ents = [e for e in plan.get("entries") or [] if e["condition"] == condition and records.get(e["file_stem"])]
    if not ents:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, f"{_cond_label(condition)} 장면 재생 기록이 없다", ha="center", va="center",
                transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    ax1, ax2 = fig.add_subplot(1, 2, 1), fig.add_subplot(1, 2, 2)
    colors = {"H37": "#d62728", "MB": "#1f77b4", "MO": "#ff7f0e", "DC": "#2ca02c", "SH": "#9467bd"}
    last = 0
    for e in ents:
        rec = records[e["file_stem"]]
        res = (rec.get("meta") or {}).get("result") or {}
        cov_raw = (rec.get("arrays") or {}).get("coverage")
        cov = np.zeros(0) if cov_raw is None else np.asarray(cov_raw, dtype=float)
        know = _robot_knowledge_curve(rec)
        col = colors.get(e["arm"], None)
        lw = 2.2 if e["arm"] == "H37" else 1.3
        if cov.size:
            ax1.plot(np.arange(1, cov.size + 1), cov, color=col, lw=lw, label=s4_arm_label(e["arm"]))
        if know is not None:
            ax2.plot(np.arange(len(know)), know, color=col, lw=lw, label=s4_arm_label(e["arm"]))
        d95 = res.get("d95")
        if d95 is not None and not res.get("censored"):
            last = max(last, int(d95))
        else:
            last = max(last, cov.size)
    xmax = int(max_decision) if max_decision else max(40, int(math.ceil(last * 1.2)))
    for ax, ylabel in ((ax1, "팀 탐색률"), (ax2, "최저 로봇 지식")):
        ax.axvline(S4_KNOW_DECISION, color="black", lw=1.0, ls="--")
        ax.set_xlim(0, xmax)
        ax.set_ylim(0, 1.02)
        ax.set_xlabel("결정")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3)
    ax1.axhline(0.95, color="#7f7f7f", lw=0.8, ls=":")
    ax1.set_title(f"{_cond_label(condition)}: 팀 탐색률 (가로 점선 0.95, 세로 점선 25결정)", fontsize=10)
    ax2.set_title(f"{_cond_label(condition)}: 최저 로봇 지식", fontsize=10)
    ax2.legend(loc="lower right", fontsize=8, framealpha=0.9)
    return fig
