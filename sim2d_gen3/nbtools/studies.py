"""[Gen.3.7] 통신 규약 연구(P1, S1, S2, S3, 실제 통신 스택 재생) 결과를 역할 노트북에서 읽는 도구.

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
