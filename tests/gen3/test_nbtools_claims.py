"""노트북 13 12절 도구(``sim2d_gen3.nbtools.claims``) 시험: 근거 현황표는 입력에서만 상태를 계산하고 자동 판정을 하지 않는다,
금지 표현 검사는 문제 정의 1.7절·계약 5.3절 표현을 한국어·영어로 찾는다.
"""
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen3.nbtools import claims as nbcl  # noqa: E402


def _helper():
    spec = importlib.util.spec_from_file_location("bench_helper", Path(__file__).with_name("test_nbtools_benchmark.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _status(rows, eid):
    return next(r["확보 상태"] for r in rows if r["증거 ID"] == eid)


def test_empty_input_has_no_evidence_and_no_verdict():
    rows = nbcl.evidence_rows(nbcl.Evidence(rows=[]))
    assert {r["기여"] for r in rows} == {"CA", "CB", "CE"}
    assert all(r["판정"] == nbcl.NO_VERDICT for r in rows)
    assert all(r["확보 상태"] == nbcl.STATUS_NONE for r in rows)
    summ = nbcl.summary_rows(rows)
    assert [s["기여"] for s in summ] == ["CA", "CB", "CE"] and all(s["입증 여부"] == nbcl.NO_VERDICT for s in summ)


def test_statuses_follow_input_data(tmp_path):
    h = _helper()
    res = nbb.load_results([h.scenario(tmp_path)])
    comps = nbb.compare_all(res, reference="R1", n_boot=100)
    degs = nbb.degradation_all(res, n_boot=100)
    integ, _f, _p = nbb.integrity_check(res, reference="R1")
    ev = nbcl.Evidence(rows=res.rows, comparisons=comps, degradations=degs, integrity=integ, frozen={"frozen": False},
                       reference="R1", n_files=len(res.files))
    rows = nbcl.evidence_rows(ev)
    assert _status(rows, "CA-1") == nbcl.STATUS_PRESENT            # M1+M2a 명목 결과
    assert _status(rows, "CA-2") == nbcl.STATUS_PRESENT            # 구간 1 아래(합성 비 0.8)
    assert _status(rows, "CA-3") == nbcl.STATUS_NONE               # R0, R2, R3 결과 없음
    assert _status(rows, "CA-4") == nbcl.STATUS_PARTIAL            # 학습 시드 3개(< 5)
    assert _status(rows, "CA-6") == nbcl.STATUS_NONE               # 보류 집합 결과 없음
    assert _status(rows, "CB-1") == nbcl.STATUS_NONE and _status(rows, "CB-4") == nbcl.STATUS_NONE
    assert _status(rows, "CB-3") == nbcl.STATUS_PARTIAL            # loss30만 있음(rate100 없음)
    assert _status(rows, "CE-2") == nbcl.STATUS_PRESENT and _status(rows, "CE-5") == nbcl.STATUS_PRESENT
    assert _status(rows, "CE-6") == nbcl.STATUS_PRESENT
    assert all(r["판정"] == nbcl.NO_VERDICT for r in rows)
    # 같은 데이터에서 효과가 없으면(비 1.0) CA-2는 '있음'이 될 수 없다
    res2 = nbb.load_results([h.scenario(tmp_path / "b", ratio=1.0)])
    rows2 = nbcl.evidence_rows(nbcl.Evidence(rows=res2.rows, comparisons=nbb.compare_all(res2, reference="R1",
                                                                                           n_boot=100)))
    assert _status(rows2, "CA-2") == nbcl.STATUS_NONE


def test_unknown_info_class_makes_f5_partial(tmp_path):
    h = _helper()
    rows = [h.make_row("r1_local_window", "nominal", m, 0, None, 50) for m in h.MAPS]
    rows += [h.make_row(h.LEARNED.format(7), "nominal", m, 0, 7, 40, meta=False) for m in h.MAPS]
    res = nbb.load_results([h.write_units(tmp_path / "u", rows, "x")])
    ev = nbcl.evidence_rows(nbcl.Evidence(rows=res.rows))
    assert _status(ev, "CA-5") == nbcl.STATUS_PARTIAL


def test_banned_phrases_found_in_korean_and_english():
    text = "\n".join([
        "본 연구는 능동 SLAM 문제를 푼다.",
        "We address active-SLAM for robot teams.",
        "정책은 전달된 정보만으로 결정한다.",
        "제안 정책은 실제 무선 환경과 보지 않은 건물에서 일반화되며 4~64대 확장이 된다.",
        "The policy generalizes to unseen buildings and scales to 64 robots over real wireless links.",
        "통신이 팀 지도를 잃게 한다.",
        "실측 링크에서 검증하였다.",
    ])
    hits = nbcl.check_phrases(text)
    labels = {h["표현"] for h in hits}
    for want in ("능동 SLAM", "active SLAM", "정책은 전달된 정보만으로 결정", "실제 무선(에서 일반화)",
                 "보지 않은 건물(에서 일반화)", "4~64대 확장", "unseen buildings", "scales to 64 robots",
                 "real wireless / real-world radio", "통신이 팀 지도를 잃게 한다", "실측 링크·실측 일반화(합성 링크를 실측처럼)"):
        assert want in labels, want
    assert all(h["줄"] >= 1 and h["문맥"] for h in hits)
    assert {h["줄"] for h in hits if h["표현"] == "능동 SLAM"} == {1}


def test_clean_text_has_no_hits_and_extra_patterns_work():
    clean = ("합성 링크(실제와 비슷하게 설계한 합성 링크) 위에서 다중 로봇 탐색의 목표 선택을 평가한다. "
             "The evaluation uses a synthetic link model that is not calibrated by measurement.")
    assert nbcl.check_phrases(clean) == []
    extra = [("significantly", r"\bsignificantly\b", "연구실 논문 규칙 4.2")]
    assert nbcl.check_phrases("This is significantly better.", extra=extra)[0]["출처"] == "연구실 논문 규칙 4.2"
