"""노트북 13의 12절 도구: TMC 기여 후보별 근거 현황표와 쓰면 안 되는 표현 검사.

근거 현황표
-----------
문제 정의 v2 5절의 기여 후보(CA: 후보 구조화·휴리스틱 안내 학습 정책의 성능 개선, CB: 정보 나이·우선순위를 반영한 교환과
재동기화, CE: 평가 프로토콜과 기준선 감사)마다 필요한 증거 목록을 두고, **입력 데이터에서만** 확보 상태(없음/부분/있음)와
근거(결과 파일 수, 노트북 표 번호)를 계산한다.

* **기여가 입증되었다는 판정을 자동으로 내리지 않는다.** 표의 '확보 상태'는 "그 증거에 해당하는 결과가 있는가, 구간이 귀무값
  밖인가" 같은 사실 확인일 뿐이며, 기여 성립 여부는 사용자가 동결한 사전등록과 게이트(G1, G2)로 판단한다.
* 문장 초안을 만들지 않는다.

금지 표현 검사
--------------
문제 정의 1.7절("능동 SLAM", "정책은 전달된 정보만으로 결정", "실제 무선·외부 산업 지도·보지 않은 건물에서 일반화·4~64대 확장",
"통신이 팀 지도를 잃게 한다")과 계약 5.3절(합성 링크를 실측처럼 쓰지 않는다)의 표현을 입력 텍스트에서 찾는다. 영어 원고용
변형도 함께 찾는다. 찾기만 하고 고치지 않는다.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

STATUS_NONE, STATUS_PARTIAL, STATUS_PRESENT = "없음", "부분", "있음"
NO_VERDICT = "자동 판정 안 함(사용자가 동결한 사전등록과 게이트로 판단)"

CLAIMS: Dict[str, Dict[str, str]] = {
    "CA": {"이름": "후보 구조화·휴리스틱 안내 학습 정책의 성능 개선",
           "검증 실험": "1단계 S1-5(M1+M2a), S1-6(결합), 3단계 확증", "성립 조건": "G1 통과, 미관측 지도(보류 집합)에서 유지"},
    "CB": {"이름": "정보 나이·우선순위를 반영한 의도·지도 교환과 재동기화(열화 강건성)",
           "검증 실험": "2단계 M4~M8(I2), 3단계", "성립 조건": "G2 통과(I2 기준, 명목 절대 성능 비열등)"},
    "CE": {"이름": "검열을 다루는 평가 프로토콜과 기준선 감사(R0, R2, R3)",
           "검증 실험": "0단계", "성립 조건": "지원 기여(단독 성능 기여가 아님)"},
}
#: CA의 주 대상 방법(문제 정의 5절 CA의 검증 실험 S1-5, S1-6).
CA_PRIMARY = ("M1+M2a", "M1+M2a+M3")
#: CB 쪽 방법 이름 머리(계획서 3절 M4, M5, M6, M8과 열화 강건 학습 M7).
CB_PREFIXES = ("M4", "M5", "M6", "M8", "M7")
AUDIT_BASELINES = ("R0", "R2", "R3")
P_ROBUST_CONDITIONS = ("legacy_rate100", "legacy_loss30")


@dataclass
class Evidence:
    """근거 계산의 입력(노트북 13의 변수에서 만든다). 모든 필드는 이미 계산된 값이다(이 파일은 통계를 다시 하지 않는다)."""

    rows: Sequence[Mapping[str, Any]]                      # benchmark.Results.rows(얇은 행)
    comparisons: Sequence[Mapping[str, Any]] = ()          # benchmark.compare_all 결과
    degradations: Sequence[Mapping[str, Any]] = ()         # benchmark.degradation_all 결과
    integrity: Sequence[Mapping[str, Any]] = ()            # benchmark.integrity_check 첫 값
    frozen: Mapping[str, Any] = field(default_factory=dict)  # benchmark.frozen_status
    reference: str = "R1"
    nominal: str = "nominal"
    reference_note: str = ""
    n_files: int = 0
    flagged: Any = None                                    # [F3 X4B-03] benchmark.integrity_check 둘째 값(무결성 오류 대상)
    robust: Sequence[Mapping[str, Any]] = ()               # [F3 8번] benchmark.robust_all 결과(P-robust 공동 재표집)


def _methods(rows: Sequence[Mapping[str, Any]]) -> Dict[str, List[Mapping[str, Any]]]:
    out: Dict[str, List[Mapping[str, Any]]] = {}
    for r in rows:
        out.setdefault(str(r.get("arm")), []).append(r)
    return out


def _method_name(rs: Sequence[Mapping[str, Any]]) -> Optional[str]:
    names = {r.get("method_name") for r in rs if r.get("method_name")}
    return next(iter(names)) if len(names) == 1 else None


def _arms_by(rows, pred) -> List[str]:
    return sorted(a for a, rs in _methods(rows).items() if pred(a, rs))


def _learned(rs) -> bool:
    return any(r.get("arm_kind") == "learned" for r in rs)


def _ok(c: Mapping[str, Any]) -> bool:
    """[F3] 오류·무결성 차단이 없고 짝이 완전한 비교만 증거로 센다(불완전 짝의 점추정은 탐색 참고일 뿐이다)."""
    return not c.get("error") and c.get("ratio") is not None and c.get("complete") is not False


def _flagged(flagged: Any, arm: Any, cond: Any) -> bool:
    if not flagged:
        return False
    return (arm, cond) in flagged or ("*", cond) in flagged


def _below_one(c: Mapping[str, Any]) -> bool:
    hi = c["ratio"]["ci"][1]
    return math.isfinite(hi) and hi < 1.0


def evidence_rows(ev: Evidence) -> List[Dict[str, Any]]:
    """기여 후보별 증거 목록과 확보 상태. 상태는 입력에서만 계산하고 '판정' 열은 항상 자동 판정 안 함."""
    # [F3 X4B-03] 무결성 오류가 있는 (arm, 조건)의 행·비교·열화는 계산에서 뺀다(기준의 (arm, 조건)이 오류면 그 조건의 비교도 뺀다).
    fl = ev.flagged
    rows = [r for r in ev.rows if not _flagged(fl, r.get("arm"), r.get("condition"))]
    excluded_rows = len(ev.rows) - len(rows)
    comparisons = [c for c in ev.comparisons if not _flagged(fl, c.get("arm"), c.get("condition"))
                   and not _flagged(fl, c.get("reference", ev.reference), c.get("condition"))]
    degradations = [d for d in ev.degradations if not _flagged(fl, d.get("arm"), d.get("condition"))
                    and not _flagged(fl, d.get("arm"), ev.nominal)]
    arms = _methods(rows)
    nominal_comps = [c for c in comparisons if c.get("condition") == ev.nominal and _ok(c)]
    out: List[Dict[str, Any]] = []

    def add(claim, eid, need, status, source, how):
        out.append({"기여": claim, "증거 ID": eid, "필요한 증거": need, "확보 상태": status, "근거": source,
                    "계산 근거": how, "판정": NO_VERDICT})

    # ------------------------------------------------------------------------------------------- CA
    primary = _arms_by(rows, lambda a, rs: _method_name(rs) in CA_PRIMARY)
    learned = _arms_by(rows, lambda a, rs: _learned(rs))
    prim_nom = [a for a in primary if any(r.get("condition") == ev.nominal for r in arms[a])]
    add("CA", "CA-1", "S1-5(M1+M2a)·S1-6(결합) arm의 명목 조건 결과",
        STATUS_PRESENT if prim_nom else (STATUS_PARTIAL if learned else STATUS_NONE),
        f"표 6(모델별 벤치마크), 결과 파일 {ev.n_files}개",
        f"주 대상 arm {prim_nom or '없음'}; 다른 학습 arm {sorted(set(learned) - set(primary)) or '없음'}")
    prim_better = [c["arm"] for c in nominal_comps if c["arm"] in primary and _below_one(c)]
    prim_point = [c["arm"] for c in nominal_comps if c["arm"] in primary and c["ratio"]["point"] < 1.0]
    other_better = [c["arm"] for c in nominal_comps if c["arm"] in learned and c["arm"] not in primary and _below_one(c)]
    add("CA", "CA-2", f"기준({ev.reference}) 대비 명목 D95 짝 비의 층화 부트스트랩 구간이 1 아래",
        STATUS_PRESENT if prim_better else (STATUS_PARTIAL if (prim_point or other_better) else STATUS_NONE),
        "표 7(짝 비교), 그림 7(forest)",
        f"구간이 1 아래인 주 대상 arm {prim_better or '없음'}; 점추정만 1 아래 {sorted(set(prim_point) - set(prim_better)) or '없음'}; "
        f"다른 학습 arm 중 구간 1 아래 {other_better or '없음'}. {ev.reference_note}".strip())
    audit = [b for b in AUDIT_BASELINES if any(c["arm"] == b for c in nominal_comps)]
    add("CA", "CA-3", "G0: 가장 강한 비학습 기준선 확인(R0, R2, R3를 R1과 짝 비교)",
        STATUS_PRESENT if (len(audit) == len(AUDIT_BASELINES) and ev.reference == "R1")
        else (STATUS_PARTIAL if audit else STATUS_NONE),
        "표 7(기준 R1일 때의 기준선 행)",
        f"기준 {ev.reference}, 짝 비교가 있는 감사 기준선 {audit or '없음'}(기준을 R1로 두어야 G0 비교가 된다)")
    seeds = {a: len({r.get("training_seed") for r in arms[a] if r.get("training_seed") is not None}) for a in primary}
    add("CA", "CA-4", "주 대상 arm의 학습 시드 5개 이상",
        STATUS_PRESENT if seeds and all(n >= 5 for n in seeds.values())
        else (STATUS_PARTIAL if any(n >= 1 for n in seeds.values()) else STATUS_NONE),
        "표 6(학습 시드 열)", f"arm별 학습 시드 수 {seeds or '주 대상 결과 없음'}")
    unknown_info = sum(1 for r in rows if not r.get("info_class"))
    add("CA", "CA-5", "정보 등급(self / heuristic_guided / train_privileged) 병기(F5)",
        STATUS_NONE if not rows else (STATUS_PRESENT if unknown_info == 0 else STATUS_PARTIAL),
        "표 6, 표 7(정보 등급 열)", f"정보 등급이 없는 행 {unknown_info}/{len(rows)}")
    held = [r for r in rows if r.get("split") in ("test_id", "test_family", "test_external", "test_arena") and r.get("unlock")]
    add("CA", "CA-6", "동결 뒤 보류 집합(test_id 등) 결과",
        STATUS_PRESENT if held and ev.frozen.get("frozen") else (STATUS_PARTIAL if held else STATUS_NONE),
        "표 5(무결성), 표 11(판정)", f"보류 집합 행 {len(held)}개, 동결 기록 {'확인' if ev.frozen.get('frozen') else '없음'}")
    params_known = [a for a in primary if all(r.get("params") is not None for r in arms[a])]
    add("CA", "CA-7", "용량 기록(F6: 파라미터 수, 결정당 추론 시간)",
        STATUS_PRESENT if primary and len(params_known) == len(primary) else (STATUS_PARTIAL if params_known else STATUS_NONE),
        "표 10(용량)", f"파라미터 수가 기록된 주 대상 arm {params_known or '없음'}")
    b0 = _arms_by(rows, lambda a, rs: _method_name(rs) == "B0")
    bx5 = _arms_by(rows, lambda a, rs: _method_name(rs) == "B0-budget-x5")
    add("CA", "CA-8", "원인 대조 쌍의 기준 arm(S1-0 B0, S1-7 학습량 x5)",
        STATUS_PRESENT if (b0 and bx5) else (STATUS_PARTIAL if (b0 or bx5) else STATUS_NONE),
        "표 6, 표 7", f"B0 {b0 or '없음'}, 학습량 x5 {bx5 or '없음'}")

    # ------------------------------------------------------------------------------------------- CB
    i2 = sum(1 for r in rows if r.get("information_structure") == "I2")
    add("CB", "CB-1", "정보 구조 I2(이웃·의도도 패킷) 결과",
        STATUS_PRESENT if i2 else STATUS_NONE, "표 5, 표 6", f"I2 행 {i2}개(Gen3Env에 I2가 없으면 3물결 전까지 없음)")
    cb_arms = _arms_by(rows, lambda a, rs: any(str(_method_name(rs) or "").startswith(p) for p in CB_PREFIXES))
    comm_design = [a for a in cb_arms if not str(_method_name(arms[a]) or "").startswith("M7")]
    add("CB", "CB-2", "교환·재동기화 설계 arm(M4, M5, M6, M8) 결과",
        STATUS_PRESENT if comm_design else (STATUS_PARTIAL if cb_arms else STATUS_NONE), "표 6",
        f"설계 arm {comm_design or '없음'}; 열화 학습 arm(M7) {sorted(set(cb_arms) - set(comm_design)) or '없음'}")
    have = {(d["arm"], d["condition"]) for d in degradations if not d.get("error") and d.get("complete") is not False}
    ladder_ok = [a for a in arms if all((a, c) in have for c in P_ROBUST_CONDITIONS)]
    ladder_part = [a for a in arms if any((a, c) in have for c in P_ROBUST_CONDITIONS)]
    add("CB", "CB-3", "열화 사다리(명목, Rate/100, Loss 0.3)의 열화 비와 구간",
        STATUS_PRESENT if (ladder_ok and ev.reference in ladder_ok) else (STATUS_PARTIAL if ladder_part else STATUS_NONE),
        "표 8(열화 사다리), 그림 8", f"두 열화 조건이 모두 있는 arm {ladder_ok or '없음'}")
    rob_ok = [d for d in ev.robust if not d.get("error") and not _flagged(fl, d.get("arm"), d.get("condition"))
              and not _flagged(fl, d.get("arm"), ev.nominal)
              and math.isfinite(((d.get("degradation_diff") or {}).get("ci") or [math.nan])[0])]
    rob_arms = sorted({d["arm"] for d in rob_ok})
    add("CB", "CB-4", "열화 비 비교(P-robust)의 구간", STATUS_PRESENT if rob_ok else STATUS_NONE, "표 11(판정)",
        f"공동 재표집(metrics.degradation_ratio_bootstrap) 구간이 있는 arm {rob_arms or '없음'}"
        + ("" if ev.robust else "(robust_all 결과를 넘기지 않았다)"))
    cb_nom = [c["arm"] for c in nominal_comps if c["arm"] in cb_arms]
    add("CB", "CB-5", "명목 조건 절대 성능 비열등(G2)",
        STATUS_PARTIAL if cb_nom else STATUS_NONE, "표 7, 표 8",
        f"명목 짝 비교가 있는 CB arm {cb_nom or '없음'}. 비열등 여유(margin)가 사전등록에 없어 '있음'으로 셀 수 없다")
    matched = _arms_by(rows, lambda a, rs: _method_name(rs) == "B0-degmatched")
    add("CB", "CB-6", "열화 일치 기준선(F8, S1-11) 결과",
        STATUS_PRESENT if matched else STATUS_NONE, "표 6", f"열화 일치 기준선 arm {matched or '없음'}")

    # ------------------------------------------------------------------------------------------- CE
    add("CE", "CE-1", "검열 비율·RMST·성공률을 함께 보고",
        STATUS_PRESENT if rows else STATUS_NONE, "표 6", f"결과 행 {len(rows)}개")
    strat = [c for c in comparisons if _ok(c) and c.get("n_training_seeds", 0) >= 2 and c.get("n_maps", 0) >= 2]
    any_c = [c for c in comparisons if _ok(c)]
    add("CE", "CE-2", "학습 시드 x 지도 층화 부트스트랩 구간과 개선 확률",
        STATUS_PRESENT if strat else (STATUS_PARTIAL if any_c else STATUS_NONE), "표 7",
        f"학습 시드 2개 이상·지도 2장 이상인 비교 {len(strat)}개 / 전체 {len(any_c)}개")
    present_bl = [b for b in AUDIT_BASELINES if b in arms]
    add("CE", "CE-3", "기준선 감사(R0, R2, R3)의 같은 하네스 결과",
        STATUS_PRESENT if len(present_bl) == len(AUDIT_BASELINES) else (STATUS_PARTIAL if present_bl else STATUS_NONE),
        "표 6", f"결과가 있는 감사 기준선 {present_bl or '없음'}")
    has_travel = sum(1 for r in rows if ((r.get("gen2") or {}).get("travel") or {}).get("distance_m_total") is not None)
    has_bytes = sum(1 for r in rows if ((r.get("gen2") or {}).get("transport") or {}).get("app_bytes_generated") is not None)
    add("CE", "CE-4", "이동 거리와 생성·전달 바이트 보고",
        STATUS_PRESENT if rows and has_travel == len(rows) and has_bytes == len(rows)
        else (STATUS_PARTIAL if (has_travel or has_bytes) else STATUS_NONE),
        "표 6", f"이동 거리 있는 행 {has_travel}/{len(rows)}, 바이트 있는 행 {has_bytes}/{len(rows)}")
    errors = [r for r in ev.integrity if r.get("등급") == "오류"]
    add("CE", "CE-5", "결과 무결성 검사에 오류 없음",
        STATUS_NONE if not ev.rows else (STATUS_PRESENT if not errors else STATUS_PARTIAL), "표 5",
        f"오류 {len(errors)}건" + (f": {errors[0]['점검']}" if errors else "")
        + (f"; 무결성 오류로 이 표의 계산에서 뺀 행 {excluded_rows}개" if excluded_rows else ""))
    rec = [r for r in rows if r.get("link_record")]
    measured = [r for r in rec if (r.get("link_record") or {}).get("measured")]
    add("CE", "CE-6", "링크 조건 기록(합성 링크, measured=False) 병기",
        STATUS_PRESENT if rows and len(rec) == len(rows) and not measured else (STATUS_PARTIAL if rec else STATUS_NONE),
        "표 5", f"link_record 있는 행 {len(rec)}/{len(rows)}, measured=True {len(measured)}")
    return out


def summary_rows(ev_rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """기여 후보별 상태 개수. '입증 여부'는 항상 자동 판정하지 않는다."""
    out = []
    for cid, meta in CLAIMS.items():
        rs = [r for r in ev_rows if r["기여"] == cid]
        out.append({"기여": cid, "이름": meta["이름"], "검증 실험": meta["검증 실험"], "성립 조건": meta["성립 조건"],
                    "있음": sum(r["확보 상태"] == STATUS_PRESENT for r in rs),
                    "부분": sum(r["확보 상태"] == STATUS_PARTIAL for r in rs),
                    "없음": sum(r["확보 상태"] == STATUS_NONE for r in rs), "입증 여부": NO_VERDICT})
    return out


# ==================================================================================================== 금지 표현
#: (표현, 정규식, 출처). 대소문자 무시. 영어 원고용 변형 포함.
BANNED_PHRASES: Tuple[Tuple[str, str, str], ...] = (
    ("능동 SLAM", r"능동\s*SLAM", "문제 정의 1.7절"),
    ("active SLAM", r"\bactive[\s-]*SLAM\b", "문제 정의 1.7절(영문)"),
    ("정책은 전달된 정보만으로 결정", r"전달(된|받은)\s*정보만으로\s*결정", "문제 정의 1.7절"),
    ("decides only from communicated information", r"only\s+(on|from)\s+(the\s+)?(communicated|received|transmitted)\s+information",
     "문제 정의 1.7절(영문)"),
    ("실제 무선(에서 일반화)", r"실제\s*무선", "문제 정의 1.7절"),
    ("real wireless / real-world radio", r"\breal(-|\s)?(world\s+)?(wireless|radio)", "문제 정의 1.7절(영문)"),
    ("외부 산업 지도(에서 일반화)", r"외부\s*산업\s*지도", "문제 정의 1.7절"),
    ("보지 않은 건물(에서 일반화)", r"보지\s*않은\s*건물", "문제 정의 1.7절"),
    ("unseen buildings", r"\bunseen\s+buildings?\b", "문제 정의 1.7절(영문)"),
    ("4~64대 확장", r"4\s*[~\-]\s*64\s*대", "문제 정의 1.7절"),
    ("scales to 64 robots", r"\bscal\w*\s+(up\s+)?to\s+64\b", "문제 정의 1.7절(영문)"),
    ("통신이 팀 지도를 잃게 한다", r"통신(이|은)\s*팀\s*지도를\s*잃", "문제 정의 1.7절"),
    ("communication makes the team lose its map", r"communication\s+\w*\s*(causes|makes)\s+the\s+team\s+(to\s+)?lose",
     "문제 정의 1.7절(영문)"),
    ("실측 링크·실측 일반화(합성 링크를 실측처럼)", r"실측\s*(링크|일반화|통신|채널)", "계약 5.3절"),
    ("measured / real channel data", r"\b(measured|real)\s+(channel|link)\s+(data|traces?|measurements?)\b", "계약 5.3절(영문)"),
)


def check_phrases(text: str, extra: Iterable[Tuple[str, str, str]] = ()) -> List[Dict[str, Any]]:
    """입력 텍스트에서 금지 표현을 찾는다(고치지 않는다). 결과: 표현, 출처, 줄 번호, 문맥."""
    found: List[Dict[str, Any]] = []
    lines = str(text).splitlines()
    for label, pattern, source in tuple(BANNED_PHRASES) + tuple(extra):
        rx = re.compile(pattern, re.IGNORECASE)
        for i, line in enumerate(lines, start=1):
            for m in rx.finditer(line):
                a, b = max(0, m.start() - 25), min(len(line), m.end() + 25)
                found.append({"표현": label, "출처": source, "줄": i, "찾은 글자": m.group(0),
                              "문맥": ("..." if a else "") + line[a:b] + ("..." if b < len(line) else "")})
    return found


__all__ = ["Evidence", "evidence_rows", "summary_rows", "check_phrases", "BANNED_PHRASES", "CLAIMS", "NO_VERDICT",
           "STATUS_NONE", "STATUS_PARTIAL", "STATUS_PRESENT", "CA_PRIMARY"]
