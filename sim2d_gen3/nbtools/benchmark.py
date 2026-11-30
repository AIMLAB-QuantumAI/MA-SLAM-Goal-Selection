"""노트북 13(모델별 벤치마크)의 도구: 평가 계획, 독립 프로세스 평가 시작과 상태, 결과 적재와 무결성 검사, 표와 그림,
짝 비교(층화 부트스트랩), 열화 사다리, 일반화 2x2, 용량표, 사전등록 목표 판정표(동결 전에는 "미동결: 참고용").

계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 4절(F3, F4, F5, F6, F8, F9, F10, F12), 5절(열화 사다리,
2x2), 7절(노트북 13). 문제 정의 v2 1.4절(지표), 4절(G0~G2), 6절(P-min, P-robust).

평가 경로
---------
평가 에피소드는 ``scripts/gen3/run_benchmark.py``가 ``scripts/gen3/eval_suite.py``의 ``run``을 **평가 단위**(모델 x 링크 조건 x
에피소드 시드, 지도 전부)마다 한 번씩 불러 만든다. 그래서 결과 행은 하네스 행 그대로이고(F9), 학습된 정책은 하네스의
``gen2:<체크포인트>`` 분기(``sim2d_gen3.learn.evaluate.harness_setup``)로 같은 경로를 지난다. 이 파일은 평가를 직접 돌리지 않고
계획을 쓰고, 실행기를 독립 프로세스로 띄우고, 실행기가 쓴 파일을 읽기만 한다.

통계
----
통계 로직은 새로 만들지 않는다. 지도별 짝 비, 차이, 개선 확률과 층화 부트스트랩 구간은
:func:`sim2d_gen3.metrics.paired_ratio_bootstrap`, 제한 평균·중앙값·성공률·검열 비율은 ``metrics``의 같은 이름 함수,
이동 거리와 통신 요약은 ``metrics.travel_summary``와 ``metrics.comm_summary``를 쓴다. 이 파일은 행을 고르고 짝을 맞추고
결과를 표로 옮긴다. 열화 비끼리의 비교(P-robust)는 ``metrics.degradation_ratio_bootstrap``(F3 추가, 공동 재표집)을
:func:`robust_all`이 부른다.

F3 수정(감사 X4b)
-----------------
* X4B-01: 얇은 행이 지도 해시와 실현 조건(``conditions``)을 유지하고, 짝 안에서 조건 필드(``PAIR_MATCH_FIELDS``)가 다르면
  비교를 막는다. 조건 기록이 없는 옛 형식 행은 "검증 불가"로 탐색용 표에만 쓴다.
* X4B-02: 짝이 완전 격자가 아니면 점추정만 내고 목표 판정은 "판정 불가: 짝 불완전(이유)"이다.
* X4B-03: ``integrity_check``의 오류 대상(``Flagged``)을 비교·열화·목표 판정·근거 현황에 넘기면 그 (arm, 조건)은 빠진다.
* X4B-05: ``start_eval``은 잠금을 잡은 뒤 실행기 잠금과 최근 시작 기록의 살아 있는 pid를 다시 읽어 중복 시작을 막는다.

F4 수정(평가 조건 전용 해시)
----------------------------
* 결과 행의 ``eval_condition_sha256``(``experiment.manifest.eval_condition_sha256``: 지도 집합, 해석된 평가 링크 조건, 평가에
  영향을 주는 환경 설정, 환경·링크·전송·지표 소스. 학습 링크 분포·학습 시드·모델 구조 제외)을 얇은 행에 남긴다.
* 모델 사이 조건 일치 검사와 짝 판정(:func:`pair_condition_diff`)은 이 값을 쓴다. 같은 규칙 이름의 arm 사이에서 다르면
  ``조건 불일치(평가 조건 해시)`` 오류와 ``조건 불일치(짝)`` 오류로 비교를 막는다.
* ``run_manifest_sha256``의 모델 사이 차이는 경고가 아니라 ``정보`` 행과 짝 비율 표의 정보 열(``학습·평가 manifest(정보)``)로만
  보인다(``learn.evaluate`` 행은 학습 링크 분포를 담아 모델마다 다를 수 있다). 같은 arm 안의 혼합은 여전히 경고다.
* 새 키가 없는 옛 형식 행은 해시 비교에서 빠지고 ``평가 조건 해시 없음(검증 불가)`` 경고가 뜬다(필드 단위 짝 검사는 그대로).

결과 행 메타데이터
------------------
``ROW_META_KEYS``(``method_name``, ``spec_sha256``, ``info_class``, ``needs_teacher_at_inference``, ``decoder``, ``params``,
``per_decision_inference_ms``, ``training_seed``)와 ``link_record``는 **있으면 쓰고 없으면 "알 수 없음"으로 표시하며 경고**한다.
기본값을 조용히 채우지 않는다.

메모리
------
결과를 읽을 때 행을 하나씩 읽어 탐색률 궤적(``coverage_trace``)과 로봇별 배열을 버린 **얇은 행**으로 바꾼다(D95 재계산과
99% 시점은 버리기 전에 구한다). 상태 셀은 진행 파일(작은 JSON)과 표준 출력 끝 몇 줄만 읽는다. 그림 함수는 ``Figure``를
돌려주고 호출자가 닫는다.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .common import NotebookToolError, safe_join, training_distribution  # noqa: F401  (training_distribution: 노트북 9절·4절 표시용)

PLAN_FORMAT = "gen2_nb13_plan_v1"
UNIT_FORMAT = "gen2_nb13_unit_v1"
PROGRESS_FORMAT = "gen2_nb13_progress_v1"
LAUNCH_FORMAT = "gen2_nb13_launch_v1"
COMPARE_FORMAT = "gen2_nb13_compare_v2"          # [F3] v2: 조건 검사·짝 완전성·무결성 차단을 담는다(v1 저장본은 다시 계산)
HELD_OUT_SETS = ("test_id", "test_family", "test_external", "test_arena")    # [F5] test_arena: Arena 산업 OOD 보조 집합
EVAL_SETS = ("train_v2", "val_v2") + HELD_OUT_SETS
UNKNOWN = "알 수 없음"
ROW_SCHEMA = "gen2_eval_v1"
#: ``scripts/gen3/eval_suite.py``의 ``ROW_META_KEYS``와 같다(시험으로 대조).
META_KEYS = ("method_name", "spec_sha256", "info_class", "needs_teacher_at_inference", "decoder", "params",
             "per_decision_inference_ms", "training_seed")
RECORD_KEY = "link_record"
#: 비학습 기준선 이름 -> (하네스 정책 이름, 규칙). 노트북 12(``simulate.BASELINE_MODELS``)와 같고 R0b 선언 변형을 더한다.
BASELINE_MODELS: Dict[str, Tuple[str, str]] = {
    "R0": ("r0_nearest", "off"), "R0b": ("r0_cost_utility", "off"), "R0b-norm": ("r0_cost_utility_norm", "off"),
    "R1": ("r1_local_window", "off"), "R2": ("r2_distance_advantage", "off"), "R3": ("r3_voronoi", "off"),
    "R1+AB": ("r1_local_window", "ab")}
_BASELINE_BY_POLICY = {v: k for k, v in BASELINE_MODELS.items()}
INFO_CLASSES = ("self", "heuristic_guided", "train_privileged", "heuristic_guided+train_privileged")
INFO_COLORS = {"self": "#1f77b4", "heuristic_guided": "#ff7f0e", "train_privileged": "#2ca02c",
               "heuristic_guided+train_privileged": "#9467bd", UNKNOWN: "#7f7f7f"}
LINK_NOTICE = ("링크는 측정으로 보정되지 않은 표준 모형 기반 합성 링크(실제와 비슷하게 설계한 합성 링크)다. "
               "모든 표의 값은 이 합성 링크 위의 값이며 실측 일반화를 뜻하지 않는다.")
UNFROZEN = "미동결: 참고용"
EXPLORATORY_NOTE = "다중 arm 선택에 쓴 구간은 확증 구간이 아니다(동결 뒤 보류 집합에서 하나의 주가설만 확증)"
DEFAULT_LADDER = ("nominal", "office24", "cluttered", "subghz", "legacy_rate100", "legacy_loss30")
PROTOCOL_ORDER = ("e2e_message_arq", "fragment_selective_repeat", "hop_arq_only", "unreliable")
P_ROBUST_CONDITIONS = ("legacy_rate100", "legacy_loss30")
#: [F3 11번] ``scripts/gen3/eval_suite.py``의 ``CAPACITY_META_KEYS``와 같다(시험으로 대조).
CAPACITY_KEYS = ("trainable_params", "actor_params", "params_scope")
#: [F3, F2 연계] ``eval_suite.EXTRA_ROW_KEYS``·``learn.evaluate.EXTRA_ROW_KEYS``와 같다(시험으로 대조). 결과 적재가 버리지 않는다.
EXTRA_KEYS = CAPACITY_KEYS + ("train_budget", "run_manifest_sha256")
#: [F4] 평가 조건 전용 해시 키(``eval_suite.EVAL_CONDITION_KEY``, ``learn.evaluate.EVAL_CONDITION_KEY``와 같다. 시험으로 대조).
EVAL_CONDITION_KEY = "eval_condition_sha256"
#: [F5 X5-02] 평가 조건 해시 방식(``experiment.manifest.EVAL_CONDITION_SCHEME_KEY``). 방식이 다른 행은 섞지 않는다.
EVAL_CONDITION_SCHEME_KEY = "eval_condition_scheme"
LEGACY_SCHEME = "legacy-raw"
#: [F5 X5-01] 정책 체크포인트의 manifest 검증 상태(``experiment.manifest.MANIFEST_STATUS_KEY``)와 검증 불가 값.
MANIFEST_STATUS_KEY = "manifest_status"
UNVERIFIED_MANIFEST = ("missing", "partial", "mismatch_allowed")
#: [F3 X4B-01] 결과 행 ``conditions``의 스키마(``eval_suite.CONDITIONS_SCHEMA``와 같다).
CONDITIONS_SCHEMA = "gen2_conditions_v1"
#: 짝(같은 지도·배치 시드·학습 시드의 두 행) 안에서 같아야 하는 조건 필드. ``slim_row``가 ``pair_cond``로 모은다.
PAIR_MATCH_FIELDS = ("map_sha256", "map_content_sha256", "local_window", "lidar_radius", "max_travel_per_decision",
                     "micro_step_s", "horizon", "target_coverage", "num_agents", "spawn_mode", "rules_name", "rules_config",
                     "link_profile_hash", "protocol", "encoding", "information_structure", "protocol_config_sha256")
#: 같은 arm의 조건 사이 비교(열화 비)에서는 링크·규약 조건이 설계상 다르므로 이 필드는 비교하지 않는다.
LINK_FIELDS = ("link_profile_hash", "protocol", "encoding", "information_structure", "protocol_config_sha256",
               "micro_step_s")
#: 조건 기록(``conditions``)이 있는 행에서 반드시 값이 있어야 "검증됨"이 되는 필드(지도 원본 해시는 내용 해시로 대신할 수 있다).
PAIR_REQUIRED_FIELDS = tuple(f for f in PAIR_MATCH_FIELDS if f != "map_sha256")
#: P-robust의 명목 비열등 여유(사전등록에 값이 없으면 0: 명목 비 구간 상단 <= 1, 성공률 차이 구간 하단 >= 0).
P_ROBUST_NOMINAL_MARGIN = 0.0
INTEGRITY_BLOCK = "무결성 오류로 판정 불가"
INCOMPLETE_BLOCK = "판정 불가: 짝 불완전"
UNVERIFIED_BLOCK = "판정 불가: 조건 검증 불가(옛 형식 행, 탐색용 표에만)"
EXPLORATORY_ONLY = "탐색용(확증 판정 불가)"

#: 6절 표의 열 안내: (열 이름, 단위, 좋은 방향, 정의).
COLUMN_GUIDE: Tuple[Tuple[str, str, str, str], ...] = (
    ("D95 RMST", "결정", "작을수록 좋음", "탐색률 95% 도달 결정 수. 지평에서 검열한 값을 넣은 평균(= 제한 평균 생존 시간)"),
    ("D95 중앙값", "결정", "작을수록 좋음", "검열값을 넣은 표본의 중앙값. 절반 이상 검열이면 정의되지 않음(-)"),
    ("성공률", "비율", "클수록 좋음", "지평 안에 95%에 도달한 에피소드 비율"),
    ("검열 비율", "비율", "작을수록 좋음", "지평까지 95%에 도달하지 못한 비율(= 1 - 성공률)"),
    ("90% 시점", "결정", "작을수록 좋음", "90%에 도달한 에피소드의 평균(도달 수를 함께 표시)"),
    ("99% 시점", "결정", "작을수록 좋음", "99% 도달 시점. 환경이 목표 탐색률 0.95에서 끝나므로 보통 관측되지 않는다"),
    ("겹침 비율", "비율", "작을수록 좋음", "둘 이상의 로봇이 각자 자기 라이다로 처음 알아낸 칸의 비율"),
    ("이동 거리", "m(팀 합)", "작을수록 좋음", "로봇 변위의 팀 합(칸 x 칸 크기)"),
    ("충돌/결정", "회", "작을수록 좋음", "결정당 충돌 수 평균"),
    ("거절 목표", "회(에피소드)", "작을수록 좋음", "환경이 거절한 목표 수 평균(invalid_goals)"),
    ("생성 바이트", "바이트(에피소드)", "작을수록 좋음(같은 성능이면)", "응용 계층이 만든 바이트 평균"),
    ("전달률", "비율", "클수록 좋음", "전달 바이트 합 / 생성 바이트 합"),
    ("지연", "초", "작을수록 좋음", "전달된 메시지의 평균 지연"),
    ("재전송", "회(에피소드)", "작을수록 좋음", "링크 계층 재전송 수 평균"),
    ("단절 폐기", "회(에피소드)", "작을수록 좋음", "링크가 끊겨 버린 메시지 수 평균"),
)


# ==================================================================================================== 작은 도우미
def _sha(obj: Any, n: int = 16) -> str:
    text = json.dumps(obj, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def slug(text: str, limit: int = 48) -> str:
    return re.sub(r"[^A-Za-z0-9_.=+-]+", "_", str(text))[:limit].strip("_") or "x"


def _read_json(path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _write_json(path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def fmt(v: Any, nd: int = 3) -> str:
    """표 값: None·NaN은 '-', 실수는 유효 숫자 ``nd``자리."""
    if v is None:
        return "-"
    if isinstance(v, (bool, np.bool_)):
        return "예" if v else "아니오"
    if isinstance(v, (int, np.integer)):
        return f"{int(v):,}" if abs(int(v)) >= 10000 else str(int(v))
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if not math.isfinite(f):
        return "-"
    return f"{f:.{nd}g}" if abs(f) < 1e5 else f"{f:,.0f}"


def fmt_ci(ci: Optional[Sequence[float]], nd: int = 3) -> str:
    if not ci or any(c is None or not math.isfinite(float(c)) for c in ci):
        return "-"
    return f"[{float(ci[0]):.{nd}g}, {float(ci[1]):.{nd}g}]"


def fmt_duration(seconds: Optional[float]) -> str:
    if seconds is None or not math.isfinite(float(seconds)):
        return "미정"
    s = int(round(float(seconds)))
    if s < 90:
        return f"{s}초"
    if s < 5400:
        return f"{s / 60:.0f}분"
    return f"{s / 3600:.1f}시간"


def bench_dirs(out_dir: Path) -> Dict[str, Path]:
    """노트북 13 출력 폴더 구조(만들지 않는다). 결과 단위 파일은 계획과 무관하게 ``results/units``에 모인다
    (같은 단위는 다른 계획에서도 다시 계산하지 않는다)."""
    out = Path(out_dir)
    res = safe_join(out, "results")
    return {"out": out, "results": res, "units": res / "units", "plans": safe_join(out, "plans"),
            "cache": safe_join(out, "cache"), "exports": safe_join(out, "exports"), "stop": res / "STOP",
            "lock": res / "run.lock"}


# ==================================================================================================== 보류 집합
def frozen_status(root: Path, record: Optional[str], split: Optional[str] = None) -> Dict[str, Any]:
    """동결 기록 확인. 하네스 ``require_unlock``(FROZEN, 64자리 protocol_sha256, protocol_path 해시, allowed_splits)을
    그대로 쓴다. 노트북은 동결 기록을 만들지 않는다. ``split``이 없으면 기록이 허용하는 첫 보류 집합으로 확인한다."""
    if not record:
        return {"frozen": False, "message": "동결 기록 없음(UNLOCK_RECORD=None): 판정 표는 모두 '미동결: 참고용'",
                "record": None}
    from .design import load_eval_suite
    h = load_eval_suite(Path(root))
    data = _read_json(record) or {}
    allowed = data.get("allowed_splits") or list(HELD_OUT_SETS)
    target = split if split in HELD_OUT_SETS else (allowed[0] if allowed else "test_id")
    try:
        info = h.require_unlock(target, str(record))
    except (RuntimeError, OSError, ValueError) as exc:
        return {"frozen": False, "message": f"동결 기록을 받아들이지 않았다: {exc}", "record": str(record)}
    return {"frozen": True, "message": f"동결 기록 확인(protocol_sha256 {info['protocol_sha256'][:12]}...)",
            "record": str(record), "unlock": info}


def lock_check(root: Path, split: str, unlock_record: Optional[str]) -> Dict[str, Any]:
    """평가 집합 잠금 상태. 보류 집합은 동결 기록이 있을 때만 연다(이유를 메시지로)."""
    if split not in EVAL_SETS:
        raise NotebookToolError(f"평가 집합 {split!r}은 없다. {EVAL_SETS} 중에서 고른다.")
    if split not in HELD_OUT_SETS:
        return {"open": True, "split": split, "message": f"{split}: 잠금 없음(선택·개발용, 보류 집합 아님)"}
    if not unlock_record:
        return {"open": False, "split": split,
                "message": (f"{split}은 보류 집합이다(F10). 사용자가 사전등록을 동결한 기록(status FROZEN, protocol_sha256)이 "
                            f"있어야 평가할 수 있다. 동결 전에는 EVAL_SET='val_v2'로 둔다. 이 노트북은 동결 기록을 만들지 않는다.")}
    st = frozen_status(root, unlock_record, split)
    if not st["frozen"]:
        return {"open": False, "split": split, "message": f"{split} 잠금 해제 실패: {st['message']}. "
                                                           f"UNLOCK_RECORD가 사용자가 만든 FROZEN 기록인지 확인한다."}
    return {"open": True, "split": split, "message": f"{split}: {st['message']}", "unlock": st.get("unlock")}


# ==================================================================================================== 모델
@dataclass
class ModelSpec:
    """평가할 모델 하나. ``policy``는 하네스 정책 문자열(기준선 이름 또는 ``gen2:<체크포인트>``)."""

    label: str
    kind: str
    policy: str
    rules: str = "off"
    info_class: Optional[str] = None
    checkpoint: Optional[str] = None
    checkpoint_sha256: Optional[str] = None
    run_name: Optional[str] = None
    spec: Optional[Dict[str, Any]] = None

    def identity(self) -> Dict[str, Any]:
        """평가 단위 해시에 들어가는 모델 정체(체크포인트는 경로가 아니라 내용 해시)."""
        if self.kind == "gen2":
            return {"kind": "gen2", "checkpoint_sha256": self.checkpoint_sha256, "rules": self.rules}
        return {"kind": "baseline", "policy": self.policy, "rules": self.rules}

    def as_dict(self) -> Dict[str, Any]:
        return {"label": self.label, "kind": self.kind, "policy": self.policy, "rules": self.rules,
                "info_class": self.info_class, "checkpoint": self.checkpoint,
                "checkpoint_sha256": self.checkpoint_sha256, "run_name": self.run_name}


def baseline_models(names: Sequence[str]) -> List[ModelSpec]:
    out = []
    for n in names:
        if n not in BASELINE_MODELS:
            raise NotebookToolError(f"기준선 {n!r}을 모른다. {list(BASELINE_MODELS)} 중에서 고른다.")
        pol, rules = BASELINE_MODELS[n]
        out.append(ModelSpec(label=n, kind="baseline", policy=pol, rules=rules, info_class="self"))
    return out


def trained_models(selection: Any, learn_root: Path) -> Tuple[List[ModelSpec], List[Dict[str, Any]]]:
    """학습된 모델 목록과 스캔 표. ``selection``: ``"scan"``(학습기 출력의 모든 실행, 선택 체크포인트), 참조 목록
    (``run:<실행 이름>``, ``run:<실행 이름>:<파일>``, ``ckpt:<경로>``), 또는 빈 목록·None."""
    from .simulate import resolve_model, scan_models
    scan = scan_models(Path(learn_root))
    if not selection:
        return [], scan
    refs = [f"run:{r['실행']}" for r in scan] if selection == "scan" else [str(x) for x in selection]
    out = []
    for ref in refs:
        m = resolve_model(ref, scan, Path(learn_root))
        ck = Path(m["checkpoint"])
        spec = _read_json(ck.parent / "spec.json")
        run = ck.parent.name if ref.startswith("run:") else None
        label = run or m["label"]
        info = (spec or {}).get("method", {}).get("info_class") if spec else None
        out.append(ModelSpec(label=label, kind="gen2", policy=m["policy"], rules="off", info_class=info,
                             checkpoint=str(ck), checkpoint_sha256=m["checkpoint_sha256"], run_name=run, spec=spec))
    labels = [m.label for m in out]
    dup = sorted({l for l in labels if labels.count(l) > 1})
    if dup:
        raise NotebookToolError(f"모델 이름 {dup}가 겹친다. 같은 실행의 체크포인트를 두 번 고르지 않았는지 본다.")
    return out, scan


def model_budget(m: ModelSpec) -> Dict[str, Any]:
    """[F3, F2 연계] 학습 모델의 실제 예산(``experiment.effective_decisions(spec)``: BC 포함, 올림 이후). 노트북은 따로 계산하지
    않는다. 비학습 기준선과 spec 없는 모델은 해당 없음."""
    if m.kind != "gen2" or not m.spec:
        return {"budget_kind": None, "budget_accounting": None, "total_env_decisions": None, "error": None}
    try:
        from sim2d_gen3.experiment import effective_decisions
        e = effective_decisions(m.spec)
        return {"budget_kind": e.get("budget_kind"), "budget_accounting": e.get("budget_accounting"),
                "total_env_decisions": e.get("total_env_decisions"), "bc_env_decisions": e.get("bc_env_decisions"),
                "ppo_updates": e.get("ppo_updates"), "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"budget_kind": None, "budget_accounting": None, "total_env_decisions": None,
                "error": f"{type(exc).__name__}: {exc}"}


def _budget_cells(m: ModelSpec) -> Dict[str, Any]:
    b = model_budget(m)
    if m.kind != "gen2":
        return {"예산 종류": "-", "예산 계산": "-", "실제 총 환경 결정(BC 포함)": "-"}
    if b["error"]:
        return {"예산 종류": f"오류: {b['error'][:80]}", "예산 계산": "-", "실제 총 환경 결정(BC 포함)": "-"}
    tot = b["total_env_decisions"]
    return {"예산 종류": b["budget_kind"] or UNKNOWN, "예산 계산": b["budget_accounting"] or UNKNOWN,
            "실제 총 환경 결정(BC 포함)": f"{int(tot):,}" if tot is not None else "미정"}


def model_rows(models: Sequence[ModelSpec]) -> List[Dict[str, Any]]:
    rows = []
    for m in models:
        spec = m.spec or {}
        rows.append({"모델": m.label, "종류": "비학습 기준선" if m.kind == "baseline" else "학습된 정책",
                     "하네스 정책": m.policy if m.kind == "baseline" else "gen2:<체크포인트>", "규칙": m.rules,
                     "방법": (spec.get("method") or {}).get("name") or (m.label if m.kind == "baseline" else UNKNOWN),
                     "정보 등급": m.info_class or UNKNOWN,
                     "디코더": "결정적" if m.kind == "baseline" else (spec.get("eval") or {}).get("decoder", UNKNOWN),
                     "체크포인트 해시": (m.checkpoint_sha256 or "-")[:12], **_budget_cells(m)})
    return rows


# ==================================================================================================== 조건
def resolve_conditions(names: Sequence[str], custom: Optional[Mapping[str, Mapping]] = None) -> List[Any]:
    """조건 이름 -> ``levels.LinkCondition``(없는 이름은 가까운 후보와 함께 오류)."""
    from sim2d_gen3.experiment.levels import get_condition
    if len(set(names)) != len(list(names)):
        raise NotebookToolError(f"평가 조건 목록에 중복이 있다: {list(names)}")
    out = []
    for n in names:
        try:
            out.append(get_condition(str(n), dict(custom or {}) or None))
        except (KeyError, ValueError) as exc:
            raise NotebookToolError(f"평가 조건 {n!r}: {exc}") from None
    return out


def condition_rows(conds: Sequence[Any]) -> List[Dict[str, Any]]:
    return [{"조건": c.name, "프로필": c.profile, "규약": c.protocol, "인코딩": c.encoding, "정보 구조": c.info_structure,
             "평가 가능": "예" if c.info_structure == "I0" else "아니오(I2는 Gen3Env에 없음, 3물결)",
             "설명": c.notes or "-"} for c in conds]


def condition_key_map(custom: Optional[Mapping[str, Mapping]] = None) -> Dict[Tuple[str, str, str, str], str]:
    """(프로필, 규약, 인코딩, 정보 구조) -> 조건 이름. ``custom``이 먼저, 그다음 등록 순서에서 **먼저 등록된 이름**이 이긴다
    (``nominal``과 ``proto_e2e_message_arq``처럼 같은 튜플이면 ``nominal``). 노트북 실행기가 만든 결과는 단위 기록
    (``<단위>.meta.json``)의 조건 이름을 쓰므로 이 대응은 외부 결과 파일에만 쓰인다."""
    from sim2d_gen3.experiment.levels import LEVELS, get_condition
    out: Dict[Tuple[str, str, str, str], str] = {}
    for name in (custom or {}):
        out.setdefault(get_condition(name, custom).key(), name)
    for name, c in LEVELS.items():
        out.setdefault(c.key(), name)
    return out


# ==================================================================================================== 계획
def unit_id(model: ModelSpec, cond: Any, *, seed: int, split: str, maps: Sequence[str], n_robots: int,
            map_profile: int, horizon: int, target_coverage: float, spawn_mode: str, routing: str,
            suite_dir: Optional[str]) -> str:
    """평가 단위 이름: 읽기 쉬운 앞부분 + 내용 해시. 같은 내용이면 어느 계획에서든 같은 이름이다(다시 계산하지 않음)."""
    ident = {"model": model.identity(), "cond": list(cond.key()), "seed": int(seed), "split": split,
             "maps": list(maps), "n_robots": int(n_robots), "map_profile": int(map_profile), "horizon": int(horizon),
             "target_coverage": float(target_coverage), "spawn_mode": spawn_mode, "routing": routing,
             "suite": str(suite_dir) if suite_dir else "default"}
    return f"{slug(model.label, 32)}__{slug(cond.name, 32)}__s{int(seed)}__{_sha(ident, 12)}"


def make_plan(*, models: Sequence[ModelSpec], conditions: Sequence[Any], split: str, maps: Sequence[str],
              seeds: Sequence[int], n_robots: int, horizon: int, spawn_mode: str = "random", map_profile: int = 16,
              target_coverage: float = 0.95, routing: str = "etx", suite_dir: Optional[str] = None,
              unlock_record: Optional[str] = None, custom_conditions: Optional[Mapping[str, Any]] = None,
              reference: Optional[str] = None, allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    """평가 계획(조건 x 모델 x 에피소드 시드, 단위마다 지도 전부). 모든 모델이 같은 지도·시드·지평·팀·배치·조건을 쓴다(F3).

    ``allow_manifest_mismatch=True``(F2 연계)이면 계획에 그 표지를 넣고 실행기가 하네스에 ``--allow-manifest-mismatch``를 넘긴다
    (학습 때와 지도 내용·조건·소스가 달라도 체크포인트 평가를 거부하지 않음). 기본 False이면 계획에 키를 넣지 않는다(계획 이름 불변)."""
    if not models:
        raise NotebookToolError("평가할 모델이 없다. BASELINES나 TRAINED를 확인한다.")
    if not maps:
        raise NotebookToolError("평가 지도가 없다. EVAL_SET, SUITE_DIR, MAX_MAPS를 확인한다.")
    if not seeds or len(set(seeds)) != len(list(seeds)):
        raise NotebookToolError(f"에피소드 시드 목록이 비었거나 중복이 있다: {list(seeds)}")
    if spawn_mode not in ("random", "clustered"):
        raise NotebookToolError("SPAWN_MODE는 'random' 또는 'clustered'.")
    if not 1 <= int(n_robots) <= 64 or int(horizon) < 1:
        raise NotebookToolError("N_ROBOTS는 1~64, HORIZON은 1 이상.")
    seen_keys: Dict[Tuple[str, str, str, str], str] = {}
    for cond in conditions:
        if cond.key() in seen_keys:
            raise NotebookToolError(f"조건 {seen_keys[cond.key()]!r}와 {cond.name!r}는 같은 (프로필, 규약, 인코딩, 정보 구조) "
                                    f"{cond.key()}다. 같은 평가를 두 번 하게 되므로 하나만 남긴다.")
        seen_keys[cond.key()] = cond.name
    units = []
    for cond in conditions:
        for m in models:
            for s in seeds:
                supported = cond.info_structure == "I0"
                units.append({"unit_id": unit_id(m, cond, seed=s, split=split, maps=maps, n_robots=n_robots,
                                                 map_profile=map_profile, horizon=horizon,
                                                 target_coverage=target_coverage, spawn_mode=spawn_mode,
                                                 routing=routing, suite_dir=suite_dir),
                              "model": m.label, "policy": m.policy, "rules": m.rules, "condition": cond.name,
                              "profile": cond.profile, "protocol": cond.protocol, "encoding": cond.encoding,
                              "info_structure": cond.info_structure, "seed": int(s), "supported": supported,
                              "reason": None if supported else "정보 구조 I2는 Gen3Env에 없다(3물결)",
                              **({"share": cond.share} if cond.share != "all_pairs" else {}),
                              **({"protocol_params": dict(cond.protocol_params)} if cond.protocol_params else {})})
    body = {"format": PLAN_FORMAT, "split": split, "suite_dir": suite_dir, "unlock_record": unlock_record,
            "maps": list(maps), "max_maps": len(maps), "seeds": [int(s) for s in seeds], "n_robots": int(n_robots),
            "map_profile": int(map_profile), "horizon": int(horizon), "target_coverage": float(target_coverage),
            "spawn_mode": spawn_mode, "routing": routing, "custom_conditions": dict(custom_conditions or {}),
            "models": [m.as_dict() for m in models], "conditions": [c.as_dict() for c in conditions],
            "reference": reference, "units": units}
    if allow_manifest_mismatch:
        body["allow_manifest_mismatch"] = True
    body["plan_id"] = _sha({k: v for k, v in body.items() if k != "reference"}, 12)
    body["created_at"] = datetime.now().isoformat(timespec="seconds")
    return body


def unit_paths(units_dir: Path, uid: str) -> Dict[str, Path]:
    d = Path(units_dir)
    return {"final": d / f"{uid}.jsonl", "part": d / f"{uid}.jsonl.part", "meta": d / f"{uid}.meta.json",
            "failed": d / f"{uid}.failed.json"}


def unit_state(units_dir: Path, uid: str) -> str:
    p = unit_paths(units_dir, uid)
    if p["final"].is_file():
        return "완료"
    if p["failed"].is_file():
        return "실패"
    if p["part"].is_file():
        return "진행 중 또는 중단"
    return "대기"


def plan_status_rows(plan: Mapping[str, Any], units_dir: Path,
                     episode_seconds: Optional[Mapping[str, float]] = None,
                     models: Optional[Sequence[ModelSpec]] = None) -> List[Dict[str, Any]]:
    """모델 x 조건별 단위·에피소드 수, 이미 있는 결과, 남은 예상 시간(측정값이 있을 때만, 없으면 '미정').
    ``models``를 주면 학습 모델의 예산 종류와 실제 총 환경 결정 수(``effective_decisions``, F2 연계) 열을 더한다."""
    budget = {m.label: _budget_cells(m) for m in (models or ())}
    n_maps = len(plan["maps"])
    groups: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for u in plan["units"]:
        g = groups.setdefault((u["model"], u["condition"]), {"모델": u["model"], "조건": u["condition"], "단위": 0,
                                                              "완료 단위": 0, "실패 단위": 0, "에피소드": 0,
                                                              "완료 에피소드": 0, "평가 가능": "예", "_pending": 0})
        st = unit_state(units_dir, u["unit_id"]) if u["supported"] else "제외"
        g["단위"] += 1
        g["에피소드"] += n_maps
        if not u["supported"]:
            g["평가 가능"] = "아니오(I2)"
        if st == "완료":
            g["완료 단위"] += 1
            g["완료 에피소드"] += n_maps
        elif st == "실패":
            g["실패 단위"] += 1
        elif st != "제외":
            g["_pending"] += n_maps
    rows = []
    for (model, _c), g in groups.items():
        sec = (episode_seconds or {}).get(model)
        g["남은 예상 시간"] = fmt_duration(sec * g["_pending"]) if sec else ("0초" if not g["_pending"] else "미정")
        g.pop("_pending")
        if budget:
            g.update(budget.get(model) or {})
        rows.append(g)
    return rows


def plan_totals(plan: Mapping[str, Any], units_dir: Path,
                episode_seconds: Optional[Mapping[str, float]] = None) -> Dict[str, Any]:
    n_maps = len(plan["maps"])
    sup = [u for u in plan["units"] if u["supported"]]
    done = [u for u in sup if unit_state(units_dir, u["unit_id"]) == "완료"]
    pending = [u for u in sup if unit_state(units_dir, u["unit_id"]) != "완료"]
    secs = [episode_seconds.get(u["model"]) for u in pending] if episode_seconds else []
    known = all(s for s in secs) if pending else True
    est = sum(float(s) for s in secs) * n_maps if (pending and known and secs) else (0.0 if not pending else None)
    return {"계획 이름": plan["plan_id"], "평가 집합": plan["split"], "모델": len(plan["models"]),
            "조건": len(plan["conditions"]), "지도": n_maps, "에피소드 시드": len(plan["seeds"]),
            "단위(평가 가능)": f"{len(plan['units'])}({len(sup)})", "에피소드 총수": len(sup) * n_maps,
            "이미 있는 에피소드": len(done) * n_maps, "남은 에피소드": len(pending) * n_maps,
            "최대 결정 수(남은 것)": len(pending) * n_maps * int(plan["horizon"]),
            "남은 예상 시간": fmt_duration(est) if est is not None else "미정(처리량 측정 전)"}


def episode_seconds_from_rows(rows: Sequence[Mapping[str, Any]], models: Sequence[ModelSpec]) -> Dict[str, float]:
    """이미 있는 결과의 에피소드당 실제 시간(중앙값)을 모델별로. 측정값이 없는 모델은 빠진다(임의 값을 만들지 않는다)."""
    by_policy: Dict[Tuple[str, str], List[float]] = defaultdict(list)
    for r in rows:
        if r.get("wall_seconds") is not None:
            by_policy[(str(r.get("policy")), str(r.get("rules")))].append(float(r["wall_seconds"]))
    out = {}
    for m in models:
        vals = by_policy.get((m.policy, m.rules))
        if vals:
            out[m.label] = float(np.median(vals))
    return out


def episode_seconds_from_meta(plan: Mapping[str, Any], units_dir: Path) -> Dict[str, float]:
    """끝난 단위 기록(``<단위>.meta.json``의 걸린 시간 / 지도 수)에서 모델별 에피소드당 시간(중앙값). 같은 모델의 끝난
    단위가 없으면 빠진다(임의 값을 만들지 않는다). 결과 행 전체를 읽지 않아 가볍다."""
    per: Dict[str, List[float]] = defaultdict(list)
    for u in plan["units"]:
        meta = _read_json(unit_paths(units_dir, u["unit_id"])["meta"])
        if meta and meta.get("seconds") is not None and meta.get("maps"):
            per[u["model"]].append(float(meta["seconds"]) / max(1, len(meta["maps"])))
    return {m: float(np.median(v)) for m, v in per.items() if v}


def plan_fairness_rows(plan: Mapping[str, Any], models: Sequence[ModelSpec], *, lock: Mapping[str, Any],
                       grid_link: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """계획 수준 공정성 점검(F3, F4, F5, F8, F9, F10, 2x2 배정). 등급: 통과/경고/오류."""
    rows: List[Dict[str, Any]] = []

    def add(level, cid, text):
        rows.append({"등급": level, "ID": cid, "내용": text})

    # F3: 계획이 모든 모델에 같은 격자를 준다(구성상). 학습 spec과 다른 평가 조건은 경고로 알린다.
    add("통과", "F3", f"모든 모델이 같은 지도 {len(plan['maps'])}장, 에피소드 시드 {plan['seeds']}, 지평 {plan['horizon']}, "
                      f"팀 {plan['n_robots']}대, 배치 {plan['spawn_mode']}, 조건 {len(plan['conditions'])}개로 평가된다(짝: 지도와 시드)")
    for m in models:
        if m.kind != "gen2" or not m.spec:
            continue
        team = m.spec.get("team") or {}
        if team.get("n_robots") is not None and int(team["n_robots"]) != int(plan["n_robots"]):
            add("경고", "F3", f"{m.label}: 학습 팀 {team['n_robots']}대, 평가 {plan['n_robots']}대(팀 크기 일반화로 읽는다)")
        if team.get("spawn_mode") and team["spawn_mode"] != plan["spawn_mode"]:
            add("경고", "F3", f"{m.label}: 학습 배치 {team['spawn_mode']}, 평가 배치 {plan['spawn_mode']}(모든 모델이 같은 평가 배치)")
        ev = m.spec.get("eval") or {}
        if ev.get("horizon") is not None and int(ev["horizon"]) != int(plan["horizon"]):
            add("경고", "F3", f"{m.label}: spec의 eval.horizon {ev['horizon']}과 평가 지평 {plan['horizon']}이 다르다")
    # F4: 디코더
    kinds = {}
    for m in models:
        kinds[m.label] = "deterministic" if m.kind == "baseline" else ((m.spec or {}).get("eval") or {}).get("decoder", UNKNOWN)
    learned = {v for k, v in kinds.items() if v != "deterministic"}
    if len(learned) > 1:
        add("경고", "F4", f"학습 모델의 평가 디코더가 섞였다: {kinds}. 같은 종류끼리만 비교한다")
    elif UNKNOWN in learned:
        add("경고", "F4", "디코더를 알 수 없는 학습 모델이 있다(spec.json 없음)")
    else:
        add("통과", "F4", f"디코더: {sorted(set(kinds.values()))}")
    # F5
    unknown = [m.label for m in models if not m.info_class]
    add("오류" if unknown else "통과", "F5",
        f"정보 등급을 알 수 없는 모델: {unknown}" if unknown else "모든 모델의 정보 등급이 있다(표에 병기)")
    # F8
    def _spread(m):
        return float(((m.spec or {}).get("link") or {}).get("train_randomize_spread") or 0.0)
    degr = [m.label for m in models if m.kind == "gen2" and _spread(m) > 0
            and not ((m.spec or {}).get("link") or {}).get("degradation_matched_training")]
    matched = [m.label for m in models if ((m.spec or {}).get("link") or {}).get("degradation_matched_training")]
    if degr and not matched:
        add("오류", "F8", f"열화 강건 학습 모델 {degr}가 있는데 열화 일치 기준선(degradation_matched_training=True)이 평가 목록에 없다")
    elif degr:
        add("통과", "F8", f"열화 학습 모델 {degr}, 열화 일치 기준선 {matched}")
    # F9
    bl = [m.label for m in models if m.kind == "baseline"]
    add("통과" if bl else "경고", "F9", f"비학습 기준선 {bl}이 같은 하네스·조건에서 평가된다" if bl
        else "비학습 기준선이 계획에 없다(짝 비교 기준이 학습 모델뿐)")
    # F10
    if plan["split"] in HELD_OUT_SETS:
        add("통과" if lock.get("open") else "오류", "F10", lock.get("message", ""))
    else:
        add("통과", "F10", f"{plan['split']}은 보류 집합이 아니다(선택용). 보류 집합 평가는 동결 기록 뒤 한 번")
    # 2x2 배정 일치. [F3, F2 연계] 링크 구획이 아니라 실제 학습 분포(levels.training_distribution_of: 모듈 옵션 반영)로 비교한다.
    if grid_link is not None:
        tp, tq = _train_dist(grid_link)
        for m in models:
            if m.kind != "gen2" or not m.spec:
                continue
            mp, mq = _train_dist(m.spec)
            if mp != tp or mq != tq:
                add("경고", "2x2", f"{m.label}: 실제 학습 프로필·규약 {sorted(mp)}/{sorted(mq)}가 "
                                   f"2x2 분류 배정 {sorted(tp)}/{sorted(tq)}와 다르다(이 모델의 칸 해석 주의)")
    return rows


def _train_dist(spec_or_link: Any) -> Tuple[set, set]:
    """실제 학습 분포의 (프로필 집합, 규약 집합). spec 전체(``method``와 ``link``)면 ``training_distribution_of``(모듈 옵션 반영),
    링크 구획만이면 ``train_profiles``·``train_protocols``(예전 동작)."""
    from sim2d_gen3.experiment.levels import training_distribution_of

    def get(o, k):
        return o.get(k) if isinstance(o, Mapping) else getattr(o, k, None)
    if get(spec_or_link, "method") is not None and get(spec_or_link, "link") is not None:
        d = training_distribution_of(spec_or_link)
        return set(d.get("profiles") or ()), set(d.get("protocols") or ())
    return set(get(spec_or_link, "train_profiles") or ()), set(get(spec_or_link, "train_protocols") or ())


# ==================================================================================================== 독립 프로세스
def write_plan(plan: Mapping[str, Any], out_dir: Path) -> Path:
    """계획을 ``plans/<plan_id>.json``에 쓴다(같은 이름이면 그대로 둔다: 내용이 같다)."""
    d = bench_dirs(out_dir)["plans"]
    path = d / f"{plan['plan_id']}.json"
    if not path.is_file():
        _write_json(path, plan)
    return path


def runner_command(plan_path: Path, *, root: Path, python: Optional[str] = None,
                   max_units: Optional[int] = None) -> List[str]:
    cmd = [python or sys.executable, str(Path(root) / "scripts" / "gen3" / "run_benchmark.py"), "--plan", str(plan_path)]
    if max_units is not None:
        cmd += ["--max-units", str(int(max_units))]
    return cmd


def lock_owner(out_dir: Path) -> Dict[str, Any]:
    """평가 실행기 잠금(``results/run.lock``)과 그 프로세스가 살아 있는지."""
    from .train import pid_alive
    lk = _read_json(bench_dirs(out_dir)["lock"])
    if not lk:
        return {"locked": False, "alive": False, "pid": None}
    return {"locked": True, "alive": pid_alive(lk.get("pid"), lk.get("create_time")), "pid": lk.get("pid"),
            "plan_id": lk.get("plan_id"), "since": lk.get("since")}


def start_eval(plan: Mapping[str, Any], *, enabled: bool, root: Path, out_dir: Path, preflight_report: Any = None,
               python: Optional[str] = None, command_builder: Optional[Callable[..., List[str]]] = None,
               max_units: Optional[int] = None) -> Dict[str, Any]:
    """평가 실행기를 독립 프로세스로 시작한다. 꺼져 있으면 아무것도 하지 않는다.

    거부: 보류 집합 잠금, 시작 전 점검 실패, 이미 도는 평가(잠금의 프로세스가 살아 있음), 남은 단위 없음."""
    from .train import child_env, launch_detached
    if not enabled:
        return {"결과": "시작 안 함(스위치 꺼짐)"}
    lk = lock_check(root, plan["split"], plan.get("unlock_record"))
    if not lk["open"]:
        raise NotebookToolError("시작을 거부한다: " + lk["message"])
    from .train import _claim, require_preflight
    require_preflight(preflight_report, n=1, what="평가 시작", purpose="eval")   # [F6] 노트북 11·12와 같은 공용 점검 확인
    owner = lock_owner(out_dir)
    if owner["alive"]:
        raise NotebookToolError(f"평가 실행기가 이미 돌고 있다(pid {owner['pid']}, 계획 {owner.get('plan_id')}). "
                                f"끝난 뒤 시작하거나 4절 상태 셀로 진행을 본다.")
    dirs = bench_dirs(out_dir)
    start_lock = dirs["results"] / "start.lock"
    # [F3 X4B-05] 시작 잠금을 잡은 뒤에 실행기 잠금과 시작 기록(살아 있는 pid·생성 시각)을 다시 읽는다. 셀을 다시 실행하거나
    # 오래된 계획 객체로 시작해도 이미 도는 실행기가 있으면 시작하지 않는다.
    if not _claim(start_lock):
        return {"결과": "건너뜀: 다른 셀이 평가 실행기를 시작하는 중(시작 잠금)"}
    try:
        owner = lock_owner(out_dir)
        if owner["alive"]:
            return {"결과": f"건너뜀: 이미 실행 중(pid {owner['pid']}, 계획 {owner.get('plan_id')})",
                    "pid": owner["pid"]}
        running = _alive_launches(dirs["plans"])
        if running:
            r0 = running[0]
            return {"결과": f"건너뜀: 이미 실행 중(시작 기록 pid {r0.get('pid')}, 계획 {r0.get('plan_id')})",
                    "pid": r0.get("pid")}
        pending = [u for u in plan["units"] if u["supported"] and unit_state(dirs["units"], u["unit_id"]) != "완료"]
        if not pending:
            return {"결과": "시작 안 함: 남은 단위가 없다(모두 완료). 5절에서 결과를 읽는다."}
        path = write_plan(plan, out_dir)
        if dirs["stop"].is_file():
            dirs["stop"].unlink()
        build = command_builder or runner_command
        cmd = build(path, root=root, python=python, max_units=max_units)
        log = dirs["plans"] / f"{plan['plan_id']}.out"
        proc = launch_detached(cmd, cwd=Path(root), log_path=log, env=child_env())
        forced = list(getattr(preflight_report, "forced", None) or [])
        rec = {"format": LAUNCH_FORMAT, "plan_id": plan["plan_id"], "pid": proc["pid"], "create_time": proc["create_time"],
               "cmd": [str(c) for c in cmd], "stdout_log": str(log), "plan_path": str(path),
               "started_at": datetime.now().isoformat(timespec="seconds"), "pending_units": len(pending),
               "forced_unchecked": forced}
        _write_json(dirs["plans"] / f"{plan['plan_id']}.launch.json", rec)
    finally:
        try:
            start_lock.unlink()
        except FileNotFoundError:
            pass
    out = {"결과": "시작함", "pid": proc["pid"], "계획": plan["plan_id"], "남은 단위": len(pending), "표준 출력": str(log)}
    if forced:
        out["강제 시작(확인하지 못한 점검)"] = "; ".join(forced)
    return out


def _alive_launches(plans_dir: Path) -> List[Dict[str, Any]]:
    """``plans/*.launch.json`` 중 pid와 생성 시각이 맞는 살아 있는 실행기 기록(계획과 무관하게 한 번에 하나만 돈다)."""
    from .train import pid_alive
    d = Path(plans_dir)
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("*.launch.json"):
        rec = _read_json(p)
        if isinstance(rec, dict) and rec.get("format") == LAUNCH_FORMAT and pid_alive(rec.get("pid"), rec.get("create_time")):
            out.append(rec)
    return out


def request_stop(out_dir: Path) -> Dict[str, Any]:
    """평가 실행기에 멈춤을 요청한다(``results/STOP`` 파일). 실행기는 지금 단위를 끝낸 뒤 멈춘다(결과 손실 없음)."""
    dirs = bench_dirs(out_dir)
    dirs["results"].mkdir(parents=True, exist_ok=True)
    dirs["stop"].write_text(datetime.now().isoformat(timespec="seconds") + "\n", encoding="utf-8")
    return {"결과": "멈춤 요청을 남겼다(지금 단위가 끝나면 멈춘다)", "파일": str(dirs["stop"])}


def tail_lines(path, n: int = 8, max_bytes: int = 32768) -> List[str]:
    """텍스트 파일 끝 ``n``줄(끝 ``max_bytes``만 읽는다)."""
    from .train import tail_lines as _tail
    return _tail(path, n, max_bytes)


def eval_status(plan: Mapping[str, Any], out_dir: Path, tail: int = 6) -> Dict[str, Any]:
    """진행 파일·시작 기록·잠금을 읽어 상태 사전을 만든다(파일을 바꾸지 않는다)."""
    from .train import pid_alive, process_memory_mb
    dirs = bench_dirs(out_dir)
    pid_ = plan["plan_id"]
    prog = _read_json(dirs["plans"] / f"{pid_}.progress.json") or {}
    launch = _read_json(dirs["plans"] / f"{pid_}.launch.json") or {}
    alive = pid_alive(launch.get("pid"), launch.get("create_time")) if launch else False
    state = prog.get("state") or ("시작 대기" if launch else "시작 기록 없음")
    if state == "RUNNING" and not alive:
        state = "중단(비정상 종료)"
    sup = [u for u in plan["units"] if u["supported"]]
    counts = Counter(unit_state(dirs["units"], u["unit_id"]) for u in sup)
    return {"state": state, "alive": alive, "pid": launch.get("pid"), "progress": prog, "launch": launch,
            "memory_mb": process_memory_mb(launch.get("pid")) if alive else None, "counts": dict(counts),
            "total": len(sup), "tail": tail_lines(launch["stdout_log"], tail) if launch.get("stdout_log") else [],
            "stop_requested": dirs["stop"].is_file()}


def status_rows(st: Mapping[str, Any]) -> List[Dict[str, Any]]:
    prog = st.get("progress") or {}
    c = st.get("counts") or {}
    return [{"항목": "상태", "값": st["state"]}, {"항목": "pid", "값": st.get("pid") or "-"},
            {"항목": "단위(완료/전체)", "값": f"{c.get('완료', 0)}/{st['total']}"},
            {"항목": "실패 단위", "값": c.get("실패", 0)}, {"항목": "지금 단위", "값": prog.get("current") or "-"},
            {"항목": "이 실행에서 끝낸 단위", "값": prog.get("done_this_run", "-")},
            {"항목": "최근 갱신", "값": prog.get("updated_at") or "-"},
            {"항목": "프로세스 메모리(MB)", "값": fmt(st.get("memory_mb"), 4) if st.get("memory_mb") else "-"},
            {"항목": "멈춤 요청", "값": "있음" if st.get("stop_requested") else "없음"},
            {"항목": "오류", "값": (prog.get("error") or "-")[:300]}]


def watch_loop(read: Callable[[], Any], show: Callable[[Any], None], *, refresh_s: float = 60.0,
               max_refresh: int = 30, max_seconds: float = 1800.0, done: Callable[[Any], bool] = lambda s: True,
               sleep: Callable[[float], None] = time.sleep) -> int:
    """주기 감시. ``read()``로 상태를 읽고 ``show(state)``가 화면을 다시 그린다(호출자가 ``clear_output(wait=True)``와
    ``plt.close``를 책임). 최대 갱신 횟수·최대 시간에 닿거나 ``done(state)``이면 멈춘다. 갱신 횟수를 돌려준다.
    상태를 쌓지 않는다(매번 새로 읽고 버린다)."""
    t0 = time.time()
    n = 0
    while n < int(max_refresh) and time.time() - t0 <= float(max_seconds):
        state = read()
        show(state)
        n += 1
        if done(state):
            break
        sleep(float(refresh_s))
    return n


# ==================================================================================================== 결과 적재
@dataclass
class Results:
    """얇은 결과 행과 적재 기록."""

    rows: List[Dict[str, Any]]
    files: List[str]
    bad_lines: int = 0
    warnings: List[str] = field(default_factory=list)
    meta_missing: Dict[str, int] = field(default_factory=dict)

    def fingerprint(self) -> str:
        # [F3] 조건 지문과 상태도 넣는다(조건 기록이 달라지면 저장본을 다시 계산한다).
        return _sha(sorted((r["arm"], r["condition"], r["split"], r["map_id"], r["seed"], r["training_seed"], r["d95"],
                            r["censored"], _sha(r.get("pair_cond"), 12), r.get("cond_status"),
                            r.get(EVAL_CONDITION_KEY), r.get(EVAL_CONDITION_SCHEME_KEY), r.get(MANIFEST_STATUS_KEY))
                           for r in self.rows), 16)

    def arms(self) -> List[str]:
        return sorted({r["arm"] for r in self.rows})

    def conditions(self) -> List[str]:
        return sorted({r["condition"] for r in self.rows})

    def select(self, arm: Optional[str] = None, condition: Optional[str] = None,
               split: Optional[str] = None) -> List[Dict[str, Any]]:
        return [r for r in self.rows if (arm is None or r["arm"] == arm) and (condition is None or r["condition"] == condition)
                and (split is None or r["split"] == split)]

    def splits(self) -> List[str]:
        """[F5 X5-03] 결과에 든 평가 집합 이름(정렬)."""
        return sorted({str(r.get("split")) for r in self.rows})


def split_results(res: Results, split: str) -> Results:
    """[F5 X5-03] 한 평가 집합의 행만 담은 ``Results``(같은 파일 목록, 경고는 원본 것을 그대로). 서로 다른 집합의 행을 한
    추정량으로 합치지 않기 위해 비교·열화·목표 판정은 집합마다 이것으로 나눈 결과를 쓴다."""
    rows = [r for r in res.rows if str(r.get("split")) == str(split)]
    if not rows and res.rows:
        raise NotebookToolError(f"평가 집합 {split!r}의 결과 행이 없다. 있는 집합: {res.splits()}")
    return Results(rows=rows, files=list(res.files), bad_lines=res.bad_lines, warnings=list(res.warnings),
                   meta_missing=dict(res.meta_missing))


def flagged_for(flagged: Optional[set], split: Optional[str]) -> Optional[set]:
    """[F5 X5-03] 무결성 오류 대상 중 한 평가 집합의 것. :func:`integrity_check`의 둘째 값은 집합별 대상(``by_split``)을 함께
    담는다. 집합별 기록이 없으면(옛 호출) 받은 값을 그대로 돌려준다(보수적: 모든 집합의 대상이 막힌다)."""
    if flagged is None or split is None:
        return flagged
    per = getattr(flagged, "by_split", None)
    if per and str(split) in per:
        return per[str(split)]
    return flagged


def _per_split(fn: Callable[..., List[Dict[str, Any]]]) -> Callable[..., List[Dict[str, Any]]]:
    """[F5 X5-03] 결과에 평가 집합이 여럿이면 집합마다 나눠 계산하고(무결성 대상도 그 집합 것만) 항목에 ``split``을 붙인다.
    집합이 하나면 예전과 같다."""
    def wrapper(res: Results, *args: Any, flagged: Optional[set] = None, **kw: Any) -> List[Dict[str, Any]]:
        splits = res.splits()
        if len(splits) <= 1:
            return fn(res, *args, flagged=flagged_for(flagged, splits[0] if splits else None), **kw)
        items: List[Dict[str, Any]] = []
        for s in splits:
            for it in fn(split_results(res, s), *args, flagged=flagged_for(flagged, s), **kw):
                it = dict(it)
                it.setdefault("split", s)
                items.append(it)
        return items
    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    wrapper.__wrapped__ = fn  # type: ignore[attr-defined]
    return wrapper


def _encoding_of(row: Mapping[str, Any]) -> Optional[str]:
    rec = row.get(RECORD_KEY)
    if isinstance(rec, Mapping) and rec.get("encoding"):
        return str(rec["encoding"])
    g = row.get("gen2") or {}
    return (g.get("protocol_config") or {}).get("encoding") or (g.get("transport") or {}).get("encoding")


def _canon(v: Any) -> Any:
    """비교용 정규화: 실수는 9자리로 반올림, 사전·목록은 정렬한 JSON 문자열."""
    if v is None:
        return None
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v, sort_keys=True, ensure_ascii=True, default=str)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return None if not math.isfinite(f) else round(f, 9)
    return str(v)


def condition_fingerprint(row: Mapping[str, Any], encoding: Optional[str] = None) -> Tuple[Dict[str, Any], str, List[str]]:
    """[F3 X4B-01] 하네스 행의 짝 조건 필드(``PAIR_MATCH_FIELDS``), 상태(``verified``/``unverifiable``), 빠진 필드.

    ``conditions``(스키마 ``gen2_conditions_v1``)가 있으면 그 값을 쓰고 상태는 ``verified``(필수 필드가 모두 있을 때)다. 없는
    옛 형식 행은 ``env``, ``map_sha256``, ``link_record`` 등 남아 있는 값으로 채우되 상태는 ``unverifiable``이다(남은 값끼리
    다르면 여전히 불일치로 잡는다)."""
    c = row.get("conditions")
    c = c if isinstance(c, Mapping) and c.get("schema") == CONDITIONS_SCHEMA else None
    env = row.get("env") or {}
    rec = row.get(RECORD_KEY) if isinstance(row.get(RECORD_KEY), Mapping) else {}
    enc = encoding if encoding is not None else _encoding_of(row)

    def pick(ckey, fallback):
        if c is not None and c.get(ckey) is not None:
            return c.get(ckey)
        return fallback

    fp = {"map_sha256": pick("map_sha256", row.get("map_sha256")),
          "map_content_sha256": pick("map_content_sha256", None),
          "local_window": pick("local_window", env.get("local_window")),
          "lidar_radius": pick("lidar_radius_cells", env.get("lidar_radius")),
          "max_travel_per_decision": pick("max_travel_per_decision", env.get("max_travel_per_decision")),
          "micro_step_s": pick("micro_step_s", None),
          "horizon": pick("horizon", row.get("horizon")),
          "target_coverage": pick("target_coverage", env.get("target_coverage")),
          "num_agents": pick("num_agents", row.get("num_agents")),
          "spawn_mode": pick("spawn_mode", env.get("spawn_mode")),
          "rules_name": row.get("rules", "off"),
          "rules_config": pick("rules_config", None),
          "link_profile_hash": pick("link_profile_hash", rec.get("profile_hash")),
          "protocol": row.get("protocol"), "encoding": enc,
          "information_structure": pick("information_structure", row.get("information_structure")),
          "protocol_config_sha256": pick("protocol_config_sha256", None)}
    fp = {k: _canon(v) for k, v in fp.items()}
    missing = [k for k in PAIR_REQUIRED_FIELDS if fp.get(k) is None]
    status = "verified" if (c is not None and not missing) else "unverifiable"
    return fp, status, missing


def pair_condition_diff(a: Mapping[str, Any], b: Mapping[str, Any], ignore: Sequence[str] = (),
                        rules_contrast: bool = False) -> Tuple[List[Tuple[str, Any, Any]], bool]:
    """두 얇은 행의 짝 조건 비교. (다른 필드 목록 ``[(필드, a값, b값)]``, 검증됨 여부). 한쪽이라도 값이 없으면 그 필드는
    다르다고 하지 않고 검증되지 않은 것으로 센다. 두 행이 모두 ``verified``이고 필수 필드가 양쪽에 있어야 검증됨이다.

    ``rules_contrast=True``(서로 다른 arm 사이)이면 규칙 **이름**이 다른 경우(예: R1 대 R1+AB)를 설계된 대조로 보고 규칙
    필드를 비교하지 않는다. 규칙 이름이 다르면 arm 이름도 다르게 붙으므로(``+AB``) 표에서 드러난다. 이름이 같은데 설정
    (``rules_config``, 예: 양보 반경)이 다르면 불일치다."""
    fa, fb = a.get("pair_cond") or {}, b.get("pair_cond") or {}
    diffs = []
    verified = a.get("cond_status") == "verified" and b.get("cond_status") == "verified"
    skip = set(ignore)
    if rules_contrast and fa.get("rules_name") != fb.get("rules_name"):
        skip.update(("rules_name", "rules_config"))
    for f in PAIR_MATCH_FIELDS:
        if f in skip:
            continue
        va, vb = fa.get(f), fb.get(f)
        if va is None or vb is None:
            if f in PAIR_REQUIRED_FIELDS:
                verified = False
            continue
        if va != vb:
            diffs.append((f, va, vb))
    # [F4] 평가 조건 전용 해시. 링크·규약 필드를 비교하지 않는 짝(같은 arm의 조건 사이)과 규칙 대조 짝은 해시가 설계상 다르므로
    # 비교하지 않는다(해시가 링크 조건과 규칙 설정을 담는다). 한쪽이라도 없으면(옛 형식 행) 비교하지 않는다.
    if EVAL_CONDITION_KEY not in skip and not (skip & set(LINK_FIELDS)) and "rules_config" not in skip:
        ea, eb = a.get(EVAL_CONDITION_KEY), b.get(EVAL_CONDITION_KEY)
        sa, sb = a.get(EVAL_CONDITION_SCHEME_KEY), b.get(EVAL_CONDITION_SCHEME_KEY)
        if ea and eb and sa and sb and sa != sb:              # [F5 X5-02] 해시 방식이 다르면 값 비교가 무의미하다
            diffs.append((EVAL_CONDITION_SCHEME_KEY, sa, sb))
        elif ea and eb and ea != eb:
            diffs.append((EVAL_CONDITION_KEY, str(ea)[:12], str(eb)[:12]))
    return diffs, verified and not diffs


def slim_row(row: Mapping[str, Any], source: str, cond_names: Mapping[Tuple[str, str, str, str], str]) -> Dict[str, Any]:
    """하네스 행 -> 얇은 행. 궤적에서 D95를 다시 계산해 기록과 대조하고(``d95_recheck``), 99% 시점을 구한 뒤 궤적을 버린다.

    [F3 X4B-01] 지도 해시(``map_sha256``), 실현 조건(``conditions``: 창, 센서, 이동량, 지평, 규칙, 규약·링크 등)과 짝 조건
    지문(``pair_cond``, ``cond_status``, ``cond_missing``)을 버리지 않는다."""
    from sim2d_gen3.metrics import d95_with_censoring, time_to_fraction
    horizon = int(row.get("horizon") or 0)
    trace = row.get("coverage_trace")
    recheck, t99 = None, None
    if isinstance(trace, list) and trace and horizon >= 1 and row.get("d95") is not None:
        d, c = d95_with_censoring(trace, horizon, threshold=0.95)      # 하네스와 같은 문턱(0.95)
        recheck = (int(d) == int(row["d95"])) and (bool(c) == bool(row.get("censored")))
        t99 = time_to_fraction(trace, 0.99)
    g = row.get("gen2") or {}
    tr = g.get("travel") or {}
    tp = g.get("transport") or {}
    enc = _encoding_of(row)
    key = (str(row.get("link_profile")), str(row.get("protocol")), str(enc), str(row.get("information_structure")))
    if row.get("share_policy"):                      # [Gen.3.6] 기본이 아닌 공유 정책만 행에 있다(LinkCondition.key와 같은 규칙)
        key = key + (str(row["share_policy"]),)
    if row.get("protocol_params"):                   # [Gen.3.6] 기본 매개변수가 아닌 행만 키가 있다(LinkCondition.key와 같은 규칙)
        from sim2d_gen3.experiment.levels import protocol_params_key
        key = key + (protocol_params_key(tuple(dict(row["protocol_params"]).items())),)
    cond = cond_names.get(key) or "custom:" + "|".join(key)
    rec = row.get(RECORD_KEY)
    out = {"source": source, "schema": row.get("schema"), "policy": row.get("policy"), "rules": row.get("rules", "off"),
           "condition": cond, "condition_label": row.get("condition"), "link_profile": row.get("link_profile"),
           "protocol": row.get("protocol"), "encoding": enc, "information_structure": row.get("information_structure"),
           "split": row.get("split"), "map_id": str(row.get("map_id")), "map_family": row.get("map_family"),
           "seed": row.get("seed"), "training_seed": row.get("training_seed"), "num_agents": row.get("num_agents"),
           "horizon": horizon, "steps": row.get("steps"), "d95": row.get("d95"), "censored": bool(row.get("censored")),
           "t50": row.get("t50"), "t90": row.get("t90"), "t99": t99, "d95_recheck": recheck,
           "coverage": row.get("coverage"), "invalid_goals": row.get("invalid_goals"),
           "collisions_per_decision": row.get("collisions_per_decision"), "wall_seconds": row.get("wall_seconds"),
           "gen2": {"travel": {k: tr.get(k) for k in ("distance_cells_total", "distance_m_total", "moves_total")},
                    "transport": {k: tp.get(k) for k in ("app_bytes_generated", "app_bytes_delivered", "app_bytes_dropped",
                                                         "latency_mean_s", "link_retry_count", "drop_reasons")},
                    "mean_components": g.get("mean_components"), "overlap_ratio": g.get("overlap_ratio")},
           "env": {k: (row.get("env") or {}).get(k) for k in ("spawn_mode", "target_coverage", "harness_sha256",
                                                              "local_window", "lidar_radius", "max_travel_per_decision",
                                                              "aux_obs", "suite_kind")},
           "map_sha256": row.get("map_sha256"),
           "conditions": (dict(row["conditions"]) if isinstance(row.get("conditions"), Mapping) else None),
           "policy_meta": {k: (row.get("policy_meta") or {}).get(k) for k in ("kind", "path", "sha256", "method",
                                                                            "info_class")},
           "unlock": row.get("unlock"),
           RECORD_KEY: ({k: rec.get(k) for k in ("profile_name", "profile_hash", "measured", "protocol", "encoding",
                                                  "information_structure")} if isinstance(rec, Mapping) else None),
           "missing_meta": [k for k in META_KEYS if k not in row] + ([] if isinstance(rec, Mapping) else [RECORD_KEY])}
    for k in META_KEYS:
        if k in row and k != "training_seed":
            out[k] = row[k]
        elif k != "training_seed":
            out[k] = None
    for k in EXTRA_KEYS:                                      # [F3 11번, F2 연계] 없으면 None(채우지 않는다)
        out[k] = row.get(k)
    out[EVAL_CONDITION_KEY] = row.get(EVAL_CONDITION_KEY)     # [F4] 없으면 None(옛 형식 행: 해시 비교에서 빠진다)
    # [F5 X5-02] 평가 조건 해시 방식. 해시가 있는데 방식 키가 없으면 옛 방식(원시 바이트 소스 해시).
    out[EVAL_CONDITION_SCHEME_KEY] = (row.get(EVAL_CONDITION_SCHEME_KEY) or LEGACY_SCHEME) if row.get(EVAL_CONDITION_KEY) \
        else None
    # [F5 X5-01] 정책 체크포인트의 manifest 검증 상태(없으면 None: F5 전 행).
    out[MANIFEST_STATUS_KEY] = row.get(MANIFEST_STATUS_KEY) or (row.get("policy_meta") or {}).get(MANIFEST_STATUS_KEY)
    out["pair_cond"], out["cond_status"], out["cond_missing"] = condition_fingerprint(row, enc)
    if out[MANIFEST_STATUS_KEY] in UNVERIFIED_MANIFEST:       # 실행 정체성을 확인하지 못한 체크포인트: 탐색용 표에만
        out["cond_status"] = "unverifiable"
        out["cond_missing"] = list(out["cond_missing"]) + [f"{MANIFEST_STATUS_KEY}={out[MANIFEST_STATUS_KEY]}"]
    return out


def assign_arms(rows: List[Dict[str, Any]]) -> None:
    """행마다 ``arm``(표 이름)을 붙인다. 비학습 기준선은 R 이름, 학습된 정책은 ``method_name``(같은 이름에 spec 해시가
    여럿이면 ``이름#해시8``). ``method_name``이 없으면 '알 수 없음(체크포인트 폴더)'이다(기본값을 채우지 않는다)."""
    groups: Dict[str, set] = defaultdict(set)
    for r in rows:
        base = _BASELINE_BY_POLICY.get((str(r.get("policy")), str(r.get("rules"))))
        if base is not None:
            r["arm_kind"] = "baseline"
            r["_arm_base"] = base
            continue
        r["arm_kind"] = "learned" if str(r.get("policy", "")).startswith("gen2:") else "other"
        name = r.get("method_name")
        if not name:
            folder = Path(str((r.get("policy_meta") or {}).get("path") or r.get("policy") or "?")).parent.name or "?"
            name = f"{UNKNOWN}({folder})"
        if r.get("rules") not in (None, "off"):
            name = f"{name}+{str(r['rules']).upper()}"
        r["_arm_base"] = name
        groups[name].add(r.get("spec_sha256"))
    for r in rows:
        base = r.pop("_arm_base")
        if r["arm_kind"] != "baseline" and len(groups.get(base, ())) > 1:
            sha = r.get("spec_sha256")
            base = f"{base}#{str(sha)[:8] if sha else '?'}"
        r["arm"] = base


def iter_result_files(paths: Iterable[Any], unit_ids: Optional[Iterable[str]] = None) -> List[Path]:
    """결과 JSONL 파일 목록. 폴더면 그 안의 ``*.jsonl``(진행 중 ``.part`` 제외). ``unit_ids``가 있으면 그 단위 파일만."""
    want = set(unit_ids) if unit_ids is not None else None
    out: List[Path] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for f in sorted(p.glob("*.jsonl")):
                if want is None or f.stem in want:
                    out.append(f)
        elif p.is_file():
            out.append(p)
    seen, uniq = set(), []
    for f in out:
        k = str(f.resolve())
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return uniq


def load_results(paths: Iterable[Any], *, unit_ids: Optional[Iterable[str]] = None,
                 custom_conditions: Optional[Mapping[str, Mapping]] = None, max_rows: Optional[int] = None) -> Results:
    """결과 JSONL을 한 줄씩 읽어 얇은 행으로 바꾼다. 빠진 메타데이터 키는 세어 경고로 돌려준다(값을 채우지 않는다)."""
    names = condition_key_map(custom_conditions)
    files = iter_result_files(paths, unit_ids)
    rows: List[Dict[str, Any]] = []
    bad = 0
    missing: Counter = Counter()
    for f in files:
        meta = _read_json(f.with_name(f.stem + ".meta.json")) or {}
        unit_cond = (meta.get("unit") or {}).get("condition") if meta.get("format") == UNIT_FORMAT else None
        with open(f, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except ValueError:
                    bad += 1
                    continue
                r = slim_row(raw, f.name, names)
                del raw
                if unit_cond:
                    r["condition"] = unit_cond          # 실행기 단위 기록의 조건 이름(튜플이 같은 조건 이름 구분)
                for k in r["missing_meta"]:
                    missing[k] += 1
                rows.append(r)
                if max_rows is not None and len(rows) >= int(max_rows):
                    break
    assign_arms(rows)
    warn = []
    for k, n in sorted(missing.items()):
        warn.append(f"결과 행 {n}개에 '{k}' 키가 없다(I1 통합 전 결과일 수 있다). 해당 칸은 '{UNKNOWN}'으로 표시한다.")
    if bad:
        warn.append(f"읽지 못한 줄 {bad}개(JSON 오류). 쓰는 중인 파일이 섞였을 수 있다.")
    return Results(rows=rows, files=[str(f) for f in files], bad_lines=bad, warnings=warn, meta_missing=dict(missing))


def arm_info(res: Results) -> Dict[str, Dict[str, Any]]:
    """arm별 메타데이터 요약(정보 등급, 교사 호출, 파라미터, 디코더, 학습 시드). 값이 여럿이면 모두, 없으면 '알 수 없음'."""
    out: Dict[str, Dict[str, Any]] = {}
    for arm in res.arms():
        rs = res.select(arm=arm)

        def vals(k):
            v = sorted({json.dumps(r.get(k), sort_keys=True, default=str) for r in rs})
            parsed = [json.loads(x) for x in v]
            if all(x is None for x in parsed):
                return UNKNOWN
            shown = [UNKNOWN if x is None else x for x in parsed]
            return shown[0] if len(shown) == 1 else shown
        ts = sorted({r.get("training_seed") for r in rs if r.get("training_seed") is not None})
        out[arm] = {"kind": rs[0]["arm_kind"], "info_class": vals("info_class"),
                    "needs_teacher_at_inference": vals("needs_teacher_at_inference"), "params": vals("params"),
                    "decoder": vals("decoder"), "spec_sha256": vals("spec_sha256"), "method_name": vals("method_name"),
                    "training_seeds": ts, "n_rows": len(rs)}
    return out


# ==================================================================================================== 무결성
class Flagged(set):
    """무결성 오류 대상 ``(arm, 조건)``(``("*", 조건)``은 조건 전체)의 집합. ``reasons``에 대상별 점검 이름이 있다(F3 X4B-03).
    보통 ``set``처럼 쓰며, 판정 함수는 :func:`flag_reason`으로 이유를 읽는다."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.reasons: Dict[Tuple[str, str], List[str]] = defaultdict(list)

    def add_reason(self, target: Tuple[str, str], reason: str) -> None:
        self.add(target)
        if reason not in self.reasons[target]:
            self.reasons[target].append(reason)


def flag_reason(flagged: Optional[set], arm: str, condition: str) -> Optional[str]:
    """``(arm, 조건)``이 무결성 오류 대상이면 이유 문자열, 아니면 None."""
    if not flagged or not is_flagged(flagged, arm, condition):
        return None
    reasons = getattr(flagged, "reasons", None) or {}
    found: List[str] = []
    for t in ((arm, condition), ("*", condition)):
        for r in reasons.get(t, ()):
            if r not in found:
                found.append(r)
    return ", ".join(found) if found else "무결성 오류"


def blocking_reason(flagged: Optional[set], pairs: Sequence[Tuple[str, str]]) -> Optional[str]:
    """여러 ``(arm, 조건)`` 중 무결성 오류가 있는 것의 이유를 모은다(없으면 None)."""
    parts = []
    for arm, cond in pairs:
        r = flag_reason(flagged, arm, cond)
        if r:
            parts.append(f"{arm}/{cond}: {r}")
    return "; ".join(parts) if parts else None


def _flag_key(flagged: Optional[set]) -> List[Any]:
    if not flagged:
        return []
    reasons = getattr(flagged, "reasons", {}) or {}
    return sorted([list(t), sorted(reasons.get(t, []))] for t in flagged)


def integrity_check(res: Results, *, plan: Optional[Mapping[str, Any]] = None, reference: Optional[str] = None,
                    units_dir: Optional[Path] = None) -> Tuple[List[Dict[str, Any]], set, List[Dict[str, Any]]]:
    """(검사 행, 경고 표시 대상 집합, 짝 비율 행). 아래 :func:`_integrity_one`의 검사를 **평가 집합별로** 한다(F5 X5-03).

    결과에 평가 집합이 하나면 예전과 같다. 여럿이면 집합마다 따로 검사하고(조건 일치, 평가 조건 해시, 짝 조건, 짝 비율 등),
    검사 행과 짝 비율 행에 ``집합`` 열을 붙인다. 둘째 값(:class:`Flagged`)의 ``by_split``에 집합별 오류 대상이 있고
    (:func:`flagged_for`로 꺼낸다), 집합 자체는 모든 집합 대상의 합집합이다(집합을 모르는 호출자에게는 보수적으로 막힌다).
    ``compare_all``·``degradation_all``·``robust_all``·``target_rows``는 집합별로 나눠 계산하므로 한 집합의 오류가 다른 집합을
    막지 않는다. 서로 다른 집합의 행을 한 추정량으로 합치지 않는다."""
    splits = res.splits()
    if len(splits) <= 1:
        out, flagged, pairs = _integrity_one(res, plan=plan, reference=reference, units_dir=units_dir)
        flagged.by_split = {splits[0]: flagged} if splits else {}
        return out, flagged, pairs
    out: List[Dict[str, Any]] = [{"등급": "정보", "점검": "평가 집합 여럿(집합별 검사)",
                                  "내용": f"평가 집합 {splits}의 결과가 함께 적재됐다. 무결성, 짝 비교, 열화, 목표 판정을 집합마다 따로 "
                                        f"하고 서로 다른 집합을 한 추정량으로 합치지 않는다(X5-03)"}]
    for w in res.warnings:
        out.append({"등급": "경고", "점검": "메타데이터·읽기", "내용": w})
    flagged = Flagged()
    flagged.by_split = {}
    pairs: List[Dict[str, Any]] = []
    for s in splits:
        sub = split_results(res, s)
        sub.warnings = []                                   # 위에서 한 번만 보였다
        sub_plan = plan if (plan is not None and str(plan.get("split")) == s) else None
        o, f, p = _integrity_one(sub, plan=sub_plan, reference=reference, units_dir=units_dir if sub_plan else None)
        out.extend({"집합": s, **row} for row in o)
        pairs.extend({"집합": s, **row} for row in p)
        for t in f:
            for reason in f.reasons.get(t, ["무결성 오류"]):
                flagged.add_reason(t, f"{reason}({s})")
        flagged.by_split[s] = f
    return out, flagged, pairs


def _integrity_one(res: Results, *, plan: Optional[Mapping[str, Any]] = None, reference: Optional[str] = None,
                   units_dir: Optional[Path] = None) -> Tuple[List[Dict[str, Any]], set, List[Dict[str, Any]]]:
    """한 평가 집합의 검사. (검사 행, 경고 표시 대상 집합, 짝 비율 행). 경고 표시 대상은 ``(arm, 조건)``이고 ``("*", 조건)``은
    조건 전체다.

    [F3 X4B-03] 둘째 값은 :class:`Flagged`(이유를 담은 집합)이다. 이 값을 ``compare_all``, ``degradation_all``,
    ``robust_all``, ``target_rows``, ``claims.Evidence``에 넘기면 오류가 있는 (arm, 조건)은 계산·판정에서 빠지고 각 판정 행에
    "무결성 오류로 판정 불가(이유)"가 붙는다. [F3 X4B-01] 같은 (조건, 집합, 지도, 배치 시드) 안의 arm 사이에서 짝 조건
    필드(``PAIR_MATCH_FIELDS``: 지도 해시, 창, 센서, 이동량, 지평, 규칙, 규약·링크)가 다르면 오류, 조건 기록이 없는
    옛 형식 행은 경고(검증 불가: 확증 판정에서 막힘)다."""
    rows = res.rows
    out: List[Dict[str, Any]] = []
    flagged = Flagged()

    def add(level, check, text, targets=()):
        out.append({"등급": level, "점검": check, "내용": text})
        if level == "오류":
            for t in targets:
                flagged.add_reason(t, check)

    if not rows:
        add("경고", "결과 없음", "읽은 결과 행이 없다. 4절에서 평가를 시작하거나 EXTRA_RESULT_FILES를 지정한다.")
        return out, flagged, []
    for w in res.warnings:
        add("경고", "메타데이터·읽기", w)
    bad_schema = Counter(r.get("schema") for r in rows if r.get("schema") != ROW_SCHEMA)
    if bad_schema:
        add("경고", "스키마", f"하네스 스키마({ROW_SCHEMA})가 아닌 행: {dict(bad_schema)}")
    # 중복
    keys = Counter((r["arm"], r["condition"], r["split"], r["map_id"], r["seed"], r["training_seed"]) for r in rows)
    dups = [k for k, n in keys.items() if n > 1]
    if dups:
        add("오류", "중복", f"같은 (arm, 조건, 집합, 지도, 시드, 학습 시드) 행이 {len(dups)}종 겹친다(예: {dups[0]}). "
                          f"같은 결과를 두 번 읽었거나 같은 단위를 두 번 돌렸다. 해당 (arm, 조건)은 판정에서 빠진다.",
            {(k[0], k[1]) for k in dups})
    # 조건 일치(F3)
    by_cond: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_cond[r["condition"]].append(r)
    for cond, rs in sorted(by_cond.items()):
        for field_, label in (("horizon", "지평"), ("num_agents", "팀 크기")):
            vals = {r.get(field_) for r in rs}
            if len(vals) > 1:
                add("오류", f"조건 불일치({label})", f"{cond}: arm 사이 {label}이 다르다 {sorted(map(str, vals))}(F3)", {("*", cond)})
        for field_, label in (("spawn_mode", "배치"), ("target_coverage", "목표 탐색률")):
            vals = {(r.get("env") or {}).get(field_) for r in rs}
            if len(vals) > 1:
                add("오류", f"조건 불일치({label})", f"{cond}: arm 사이 {label}이 다르다 {sorted(map(str, vals))}(F3)", {("*", cond)})
        hashes = {(r.get(RECORD_KEY) or {}).get("profile_hash") for r in rs if r.get(RECORD_KEY)}
        if len(hashes) > 1:
            add("오류", "조건 불일치(링크)", f"{cond}: 같은 이름 조건에 프로필 파라미터 해시가 {len(hashes)}가지다", {("*", cond)})
        if any((r.get(RECORD_KEY) or {}).get("measured") for r in rs):
            add("경고", "링크 기록", f"{cond}: measured=True인 링크 기록이 있다(기본 프로필은 모두 합성). 출처를 확인한다")
        splits = {r["split"] for r in rs}
        if len(splits) > 1:
            add("경고", "평가 집합 혼합", f"{cond}: 여러 평가 집합 {sorted(map(str, splits))}이 섞였다. 표는 집합을 나누지 않으니 "
                                     f"LOAD_SCOPE와 EXTRA_RESULT_FILES를 확인한다", {("*", cond)})
        # [F3 X4B-01] 짝 조건: 같은 (집합, 지도, 배치 시드)의 arm 사이에서 지도 해시·창·센서·이동량·지평·규칙·규약·링크가 같아야 한다.
        cells: Dict[Tuple[Any, Any, Any], List[Dict[str, Any]]] = defaultdict(list)
        for r in rs:
            cells[(r["split"], r["map_id"], r["seed"])].append(r)
        bad_fields: Counter = Counter()
        bad_arms: set = set()
        example = None
        for key, cell in cells.items():
            heads: Dict[Any, Dict[str, Any]] = {}
            for other in cell:
                rname = (other.get("pair_cond") or {}).get("rules_name")
                checks = [(cell[0], True)]
                if rname in heads:
                    checks.append((heads[rname], False))      # 같은 규칙 이름끼리는 규칙 설정까지 같아야 한다
                else:
                    heads[rname] = other
                for first, contrast in checks:
                    if first is other:
                        continue
                    diffs, _ver = pair_condition_diff(first, other, rules_contrast=contrast)
                    if diffs:
                        for f, va, vb in diffs:
                            bad_fields[f] += 1
                        bad_arms.update({first["arm"], other["arm"]})
                        if example is None:
                            example = (key, first["arm"], other["arm"], diffs[0])
        if bad_fields:
            (k, a1, a2, (f, va, vb)) = example
            add("오류", "조건 불일치(짝)", f"{cond}: 같은 지도·배치 시드인데 arm 사이 조건이 다르다 "
                                       f"{dict(bad_fields)}(예: 지도 {k[1]} 시드 {k[2]}, {a1} {f}={va} / {a2} {f}={vb}). "
                                       f"다른 지도 내용이나 관측·이동 조건의 결과를 짝으로 쓸 수 없다(X4B-01)",
                {("*", cond)})
        unver = [r for r in rs if r.get("cond_status") != "verified"]
        if unver:
            add("경고", "조건 검증 불가", f"{cond}: 조건 기록(conditions, {CONDITIONS_SCHEMA})이 없거나 모자란 행 {len(unver)}개"
                                     f"(arm {sorted({r['arm'] for r in unver})}). 이 행이 든 비교는 탐색용 표에만 쓰고 "
                                     f"목표 판정은 '판정 불가'다(F3 수정 전에 만든 결과일 수 있다)")
    # [F4] 평가 조건 전용 해시(지도 집합, 해석된 링크 조건, 환경 설정, 환경·링크·전송·지표 소스). 학습 정체성은 담지 않는다.
    for cond, rs in sorted(by_cond.items()):
        ec_arm: Dict[str, set] = defaultdict(set)
        ec_rules: Dict[str, Dict[str, set]] = defaultdict(lambda: defaultdict(set))
        missing_ec = sorted({r["arm"] for r in rs if not r.get(EVAL_CONDITION_KEY)})
        # [F5 X5-02] 해시 방식(옛 방식 legacy-raw: 원시 바이트 소스 해시, 새 방식 lf-normalized-v1). 옛 방식끼리, 새 방식끼리는
        # 그대로 검사한다. 섞이면 같은 평가 조건도 해시가 달라 비교가 무의미하므로 이 조건을 막고 안내한다.
        schemes: Dict[str, set] = defaultdict(set)
        for r in rs:
            if r.get(EVAL_CONDITION_KEY):
                schemes[str(r.get(EVAL_CONDITION_SCHEME_KEY) or LEGACY_SCHEME)].add(r["arm"])
        if len(schemes) > 1:
            add("오류", "평가 조건 해시 방식 혼합",
                f"{cond}: 평가 조건 해시 방식이 섞였다 {({k: sorted(v) for k, v in sorted(schemes.items())})}. 옛 방식({LEGACY_SCHEME}, "
                f"F5 이전 원시 바이트 소스 해시) 행과 새 방식 행은 같은 평가 조건이어도 해시가 달라 짝 비교를 막는다. 옛 결과 "
                f"단위를 지금 코드로 다시 평가하거나, 한 방식의 결과만 적재한다(EXTRA_RESULT_FILES, LOAD_SCOPE)", {("*", cond)})
            continue
        if LEGACY_SCHEME in schemes:
            add("정보", "옛 방식 평가 조건 해시", f"{cond}: 모든 행이 옛 방식({LEGACY_SCHEME}) 평가 조건 해시다. 옛 방식 행끼리는 "
                                            f"그대로 비교한다(F5 이전 결과)")
        for r in rs:
            v = r.get(EVAL_CONDITION_KEY)
            if v:
                ec_arm[r["arm"]].add(v)
                ec_rules[str(r.get("rules", "off"))][r["arm"]].add(v)
        mixed_ec = sorted(a for a, v in ec_arm.items() if len(v) > 1)
        if mixed_ec:
            add("경고", "평가 조건 해시 혼합(같은 arm)", f"{cond}: 같은 arm 안에 eval_condition_sha256이 여럿인 arm {mixed_ec}. 결과 단위 "
                                               f"사이에 지도 집합, 링크 조건 정의, 환경 설정 또는 환경·링크 소스가 바뀌었을 수 있다")
        for rname, per in sorted(ec_rules.items()):
            vals = set().union(*per.values())
            if len(vals) > 1:
                ex = sorted((a, sorted(str(x)[:12] for x in v)) for a, v in per.items())
                add("오류", "조건 불일치(평가 조건 해시)",
                    f"{cond}: 규칙 {rname!r}인 arm 사이 eval_condition_sha256이 {len(vals)}가지다({ex[:4]}). 지도 집합, 링크 조건, "
                    f"지평·목표 탐색률·팀·배치·창·센서·이동량·보상 설정이나 환경·링크 소스가 다른 평가의 결과다. 이 조건의 비교를 "
                    f"막는다(F4)", {("*", cond)})
        if missing_ec:
            add("경고", "평가 조건 해시 없음(검증 불가)",
                f"{cond}: eval_condition_sha256이 없는 행의 arm {missing_ec}. F4 수정 전에 만든 결과이며 모델 사이 평가 조건 해시 "
                f"검사에서 빠진다(조건 필드 단위 짝 검사는 그대로 한다)")
    # [F3, F2 연계] 실행 manifest(학습 정체성: learn.evaluate 행은 학습 링크 분포를 담는다). 같은 arm 안의 혼합만 경고하고,
    # 모델 사이 차이는 정보로만 보인다(F4: 모델마다 학습 분포가 다른 것은 정상).
    for cond, rs in sorted(by_cond.items()):
        per_arm: Dict[str, set] = defaultdict(set)
        for r in rs:
            if r.get("run_manifest_sha256"):
                per_arm[r["arm"]].add(r["run_manifest_sha256"])
        mixed = sorted(a for a, v in per_arm.items() if len(v) > 1)
        if mixed:
            add("경고", "실행 manifest 혼합", f"{cond}: 같은 arm 안에 run_manifest_sha256이 여럿인 arm {mixed}. 결과 단위 사이에 지도 "
                                         f"스위트 내용, 평가 조건 정의 또는 소스가 바뀌었을 수 있다(평가기·지도 수정 전후 결과)")
        allv = set().union(*per_arm.values()) if per_arm else set()
        if len(allv) > 1 and not mixed:
            add("정보", "실행 manifest 다름(모델 사이)", f"{cond}: 모델 사이 run_manifest_sha256이 {len(allv)}가지다. 학습 정체성 값이라 "
                                                   f"모델마다 학습 링크 분포가 다르면 정상이다. 평가 조건 일치는 "
                                                   f"eval_condition_sha256으로 검사한다(짝 비율 표의 정보 열)")
    # [F5 X5-01] 정책 체크포인트의 manifest 검증 상태. 없음·부분·불일치 허용으로 평가한 행은 실행 정체성(지도 내용, 링크 조건,
    # 소스)을 확인하지 못했다: 검증 불가로 표시하고 그 행이 든 비교는 탐색용(목표 판정 불가)이다.
    unver_m = Counter((r["arm"], str(r.get(MANIFEST_STATUS_KEY))) for r in rows if r.get(MANIFEST_STATUS_KEY) in UNVERIFIED_MANIFEST)
    if unver_m:
        shown = sorted({f"{a}={s}" for (a, s) in unver_m})
        add("경고", "실행 manifest 검증 불가", f"manifest 없음·부분 누락·불일치 허용으로 평가한 행 {sum(unver_m.values())}개"
                                        f"({shown}). 학습 때와 같은 지도 내용·링크 조건·소스인지 확인하지 못했다. 이 행이 든 비교는 "
                                        f"탐색용 표에만 쓰고 목표 판정은 '판정 불가'다(X5-01)")
    no_status = sorted({r["arm"] for r in rows if r.get("arm_kind") == "learned" and not r.get(MANIFEST_STATUS_KEY)})
    if no_status:
        add("정보", "manifest 상태 기록 없음", f"학습 arm {no_status}의 행에 manifest_status가 없다(F5 이전 평가 결과). 그때의 "
                                         f"평가 경로는 manifest 부재를 거부하지 않았다")
    # 검열 처리
    bad_c =[r for r in rows if r.get("d95") is None or (r["censored"] and int(r["d95"]) != int(r["horizon"]))
             or ((not r["censored"]) and int(r["d95"]) > int(r["horizon"]))]
    if bad_c:
        add("오류", "검열 처리", f"검열 표시와 D95가 맞지 않는 행 {len(bad_c)}개(검열이면 D95 = 지평이어야 한다)",
            {(r["arm"], r["condition"]) for r in bad_c})
    rech = [r for r in rows if r.get("d95_recheck") is False]
    if rech:
        add("오류", "D95 재계산", f"탐색률 궤적에서 다시 계산한 D95가 기록과 다른 행 {len(rech)}개",
            {(r["arm"], r["condition"]) for r in rech})
    norech = sum(1 for r in rows if r.get("d95_recheck") is None)
    if norech:
        add("경고", "D95 재계산", f"궤적이 없어 D95를 다시 계산하지 못한 행 {norech}개")
    horizons = {r["horizon"] for r in rows}
    if len(horizons) > 1:
        add("경고", "지평", f"결과 전체에 지평이 여럿이다 {sorted(horizons)}(조건별 표는 조건 안에서만 비교한다)")
    # 디코더(F4)
    dec = {r["arm"]: r.get("decoder") for r in rows if r["arm_kind"] != "baseline"}
    kinds = {str(v).split(" ")[0] for v in dec.values() if v is not None}
    if len(kinds) > 1:
        add("경고", "디코더(F4)", f"학습 arm의 디코더 종류가 섞였다 {sorted(kinds)}. 같은 종류끼리만 비교한다")
    # 하네스
    hs = {(r.get("env") or {}).get("harness_sha256") for r in rows}
    if len(hs) > 1:
        add("경고", "하네스 판", f"서로 다른 하네스 파일 해시 {len(hs)}가지의 결과가 섞였다(평가기 수정 전후 결과)")
    # 보류 집합
    heldout_no_unlock = [r for r in rows if r["split"] in HELD_OUT_SETS and not r.get("unlock")]
    if heldout_no_unlock:
        add("오류", "보류 집합(F10)", f"동결 기록 없이 만든 보류 집합 행 {len(heldout_no_unlock)}개",
            {(r["arm"], r["condition"]) for r in heldout_no_unlock})
    # 계획 대비 누락
    if plan is not None and units_dir is not None:
        missing_units = [u for u in plan["units"] if u["supported"] and unit_state(units_dir, u["unit_id"]) != "완료"]
        if missing_units:
            per = Counter((u["model"], u["condition"]) for u in missing_units)
            add("경고", "누락(계획 대비)", f"끝나지 않은 단위 {len(missing_units)}개(모델 x 조건 {len(per)}칸). "
                                       f"예: {next(iter(per))}. 표는 있는 결과만 쓴다")
    # 짝 비율
    pair_rows = []
    for cond, rs in sorted(by_cond.items()):
        arms = sorted({r["arm"] for r in rs})
        ref = reference if reference in arms else None
        ref_keys = {(r["map_id"], r["seed"]) for r in rs if r["arm"] == ref} if ref else set()
        union = {(r["map_id"], r["seed"]) for r in rs}
        for a in arms:
            ak = {(r["map_id"], r["seed"]) for r in rs if r["arm"] == a}
            ecs = sorted({str(r.get(EVAL_CONDITION_KEY))[:12] for r in rs if r["arm"] == a and r.get(EVAL_CONDITION_KEY)})
            rms = sorted({str(r.get("run_manifest_sha256"))[:12] for r in rs
                          if r["arm"] == a and r.get("run_manifest_sha256")})
            pair_rows.append({"조건": cond, "arm": a, "(지도, 시드) 수": len(ak),
                              "전체 대비": f"{len(ak)}/{len(union)}",
                              "기준과 짝 비율": (f"{len(ak & ref_keys) / len(ref_keys):.2f}" if ref_keys else
                                            ("기준 없음" if a != ref else "-")),
                              "평가 조건 해시": ", ".join(ecs) or "없음(검증 불가)",       # [F4] 검사에 쓰는 값
                              "학습·평가 manifest(정보)": ", ".join(rms) or "-"})
            if ref_keys and a != ref and (len(ak & ref_keys) < len(ref_keys) or ak - ref_keys):
                add("경고", "짝 불완전", f"{cond}/{a}: 기준 {ref}의 (지도, 시드) {len(ref_keys)}개 중 {len(ak & ref_keys)}개만 있고 "
                                       f"기준에 없는 (지도, 시드) {len(ak - ref_keys)}개. 이 비교는 점추정만 보이고 목표 판정은 "
                                       f"'{INCOMPLETE_BLOCK}'이다(X4B-02)")
    if not any(r["등급"] == "오류" for r in out):
        out.insert(0, {"등급": "통과", "점검": "오류 없음", "내용": f"행 {len(rows)}개, 파일 {len(res.files)}개"})
    return out, flagged, pair_rows


def _require_single_split(res: Results, what: str) -> None:
    """[F5 X5-03] (arm, 조건)으로만 묶는 표는 평가 집합이 하나일 때만 만든다(집합을 섞은 요약을 막는다)."""
    splits = res.splits()
    if len(splits) > 1:
        raise NotebookToolError(f"{what}: 결과에 평가 집합 {splits}이 섞였다. 집합을 섞어 요약하지 않는다. "
                                f"split_results(RES, <집합>)로 한 집합을 고른다(노트북 13의 ANALYSIS_SPLIT).")


def is_flagged(flagged: set, arm: str, condition: str) -> bool:
    return (arm, condition) in flagged or ("*", condition) in flagged


# ==================================================================================================== 요약 표
def _mean(xs: Sequence[Any]) -> Optional[float]:
    v = [float(x) for x in xs if x is not None and math.isfinite(float(x))]
    return float(np.mean(v)) if v else None


def arm_condition_summary(rs: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """한 (arm, 조건) 묶음의 요약. 통계는 ``metrics``의 함수로만 계산한다."""
    from sim2d_gen3 import metrics as M
    d95 = [float(r["d95"]) for r in rs]
    cens = [bool(r["censored"]) for r in rs]
    horizon = int(rs[0]["horizon"])
    out: Dict[str, Any] = {"n": len(rs), "n_maps": len({r["map_id"] for r in rs}),
                           "n_training_seeds": len({r["training_seed"] for r in rs if r["training_seed"] is not None}),
                           "horizon": horizon, "rmst": None, "median": None, "success": M.success_rate(cens),
                           "censor": M.censoring_rate(cens), "error": None}
    try:
        out["rmst"] = M.restricted_mean(d95, cens, horizon)
    except ValueError as exc:
        out["error"] = f"RMST 계산 불가: {exc}"
    try:
        out["median"] = M.median_with_censoring(d95, cens, horizon)
    except ValueError:
        pass
    t90 = [r["t90"] for r in rs if r.get("t90") is not None]
    t99 = [r["t99"] for r in rs if r.get("t99") is not None]
    out.update(t90_mean=_mean(t90), t90_n=len(t90), t99_mean=_mean(t99), t99_n=len(t99),
               overlap=_mean([(r.get("gen2") or {}).get("overlap_ratio") for r in rs]),
               collisions=_mean([r.get("collisions_per_decision") for r in rs]),
               invalid=_mean([r.get("invalid_goals") for r in rs]))
    try:
        tr = M.travel_summary(rs)
        out["travel_m"] = tr["distance_m_total"]["mean"]
    except (KeyError, TypeError):
        out["travel_m"] = None
    try:
        cm = M.comm_summary(rs)
        out.update(bytes=cm["app_bytes_generated"]["mean"], delivery=cm["delivery_fraction"],
                   latency=cm["latency_mean_s"]["mean"], retry=cm["link_retry_count"]["mean"],
                   link_down=cm["link_down_drops"]["mean"])
    except (KeyError, TypeError):
        out.update(bytes=None, delivery=None, latency=None, retry=None, link_down=None)
    return out


def summaries(res: Results) -> Dict[Tuple[str, str], Dict[str, Any]]:
    _require_single_split(res, "summaries")
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in res.rows:
        groups[(r["arm"], r["condition"])].append(r)
    return {k: arm_condition_summary(v) for k, v in groups.items()}


def _info_str(v: Any) -> str:
    return " / ".join(map(str, v)) if isinstance(v, list) else str(v)


def benchmark_rows(res: Results, condition: str, *, flagged: Optional[set] = None,
                   summ: Optional[Mapping[Tuple[str, str], Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """6절 모델별 벤치마크 표(한 조건). 열 이름에 방향(↓ 작을수록, ↑ 클수록)을 붙인다."""
    summ = summ if summ is not None else summaries(res)
    info = arm_info(res)
    rows = []
    for arm in res.arms():
        s = summ.get((arm, condition))
        if s is None:
            continue
        a = info[arm]
        rows.append({"arm": arm, "정보 등급": _info_str(a["info_class"]),
                     "교사 호출(실행 때)": _info_str(a["needs_teacher_at_inference"]),
                     "에피소드": s["n"], "지도": s["n_maps"], "학습 시드": s["n_training_seeds"] or "-",
                     "D95 RMST(결정)↓": fmt(s["rmst"], 4), "D95 중앙값(결정)↓": fmt(s["median"], 4),
                     "성공률↑": fmt(s["success"]), "검열 비율↓": fmt(s["censor"]),
                     "90% 시점(결정)↓": f"{fmt(s['t90_mean'], 4)} (도달 {s['t90_n']}/{s['n']})",
                     "99% 시점(결정)↓": f"{fmt(s['t99_mean'], 4)} (도달 {s['t99_n']}/{s['n']})",
                     "겹침 비율↓": fmt(s["overlap"]), "이동 거리(m)↓": fmt(s.get("travel_m"), 4),
                     "충돌/결정↓": fmt(s["collisions"]), "거절 목표↓": fmt(s["invalid"]),
                     "생성 바이트": fmt(s.get("bytes"), 4), "전달률↑": fmt(s.get("delivery")),
                     "지연(초)↓": fmt(s.get("latency")), "재전송↓": fmt(s.get("retry")), "단절 폐기↓": fmt(s.get("link_down")),
                     "경고": ("! 무결성 오류" if flagged and is_flagged(flagged, arm, condition) else "")
                     + (f" {s['error']}" if s.get("error") else "")})
    return rows


def column_guide_rows() -> List[Dict[str, Any]]:
    return [{"열": c, "단위": u, "좋은 방향": d, "정의": t} for c, u, d, t in COLUMN_GUIDE]


# ==================================================================================================== 짝 비교
def _dedupe(rs: Sequence[Mapping[str, Any]]) -> List[Mapping[str, Any]]:
    seen, out = set(), []
    for r in rs:
        k = (r["map_id"], r["seed"], r.get("training_seed"))
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def pair_rows_for(target: Sequence[Mapping[str, Any]], reference: Sequence[Mapping[str, Any]]):
    """``metrics.paired_ratio_bootstrap``에 넘길 (대상, 기준) 행. 짝이 없는 대상 행은 뺀다.

    짝 규칙은 ``metrics._pairs``와 같다: 같은 (지도, 시드)이고, 기준에 학습 시드가 없으면(비학습) 대상의 모든 학습 시드와
    짝이 된다. 기준이 학습된 정책이고 대상이 비학습(학습 시드 없음)이면, 대상 행을 기준의 학습 시드마다 하나씩 복제해
    같은 규칙(비학습 쪽이 모든 학습 시드와 짝)을 반대 방향에 적용한다. 돌려주는 값: (대상, 기준, 뺀 대상 행 수)."""
    t, b = _dedupe(target), _dedupe(reference)
    b_ts = {(r["map_id"], r["seed"]): [] for r in b}
    for r in b:
        b_ts[(r["map_id"], r["seed"])].append(r.get("training_seed"))
    if any(r.get("training_seed") is not None for r in b) and all(r.get("training_seed") is None for r in t):
        exp = []
        for r in t:
            for ts in b_ts.get((r["map_id"], r["seed"]), []):
                rr = dict(r)
                rr["training_seed"] = ts
                exp.append(rr)
        t = exp
    keys = {(r["map_id"], r["seed"], r.get("training_seed")) for r in b}
    ok = [r for r in t if (r["map_id"], r["seed"], r.get("training_seed")) in keys or (r["map_id"], r["seed"], None) in keys]
    return ok, b, len(t) - len(ok)


def ci_verdict(ci: Optional[Sequence[float]], null: float) -> str:
    """구간이 귀무값을 포함하면 '구별되지 않음'. D95(작을수록 좋음) 기준으로 방향을 적는다."""
    if not ci or any(c is None or not math.isfinite(float(c)) for c in ci):
        return "구간 없음"
    lo, hi = float(ci[0]), float(ci[1])
    if lo <= null <= hi:
        return "구별되지 않음"
    return "기준보다 작음(개선 쪽)" if hi < null else "기준보다 큼(악화 쪽)"


def _expanded_target(target: Sequence[Mapping[str, Any]], reference: Sequence[Mapping[str, Any]]):
    """``pair_rows_for``와 같은 확장(학습된 기준 대 비학습 대상)만 하고 아무 행도 버리지 않는다."""
    if any(r.get("training_seed") is not None for r in reference) and all(r.get("training_seed") is None for r in target):
        b_ts: Dict[Tuple[Any, Any], List[Any]] = defaultdict(list)
        for r in reference:
            b_ts[(r["map_id"], r["seed"])].append(r.get("training_seed"))
        exp = []
        for r in target:
            for ts in sorted(set(b_ts.get((r["map_id"], r["seed"]), [])), key=lambda v: (v is None, repr(v))):
                rr = dict(r)
                rr["training_seed"] = ts
                exp.append(rr)
            if not b_ts.get((r["map_id"], r["seed"])):
                exp.append(dict(r))                 # 짝이 없는 대상 행도 남긴다(완전성 검사가 잡는다)
        return exp
    return [dict(r) for r in target]


def check_pair_conditions(target: Sequence[Mapping[str, Any]], reference: Sequence[Mapping[str, Any]], *,
                          ignore: Sequence[str] = (), rules_contrast: bool = True) -> Dict[str, Any]:
    """[F3 X4B-01] 짝마다(같은 지도·배치 시드·학습 시드, 기준이 비학습이면 학습 시드 무관) 조건 필드를 비교한다.

    결과: ``mismatch``(다른 필드가 있는 짝 수), ``fields``(필드별 수), ``example``, ``unverified``(검증되지 않은 짝 수),
    ``pairs``(비교한 짝 수), ``verified``(모든 짝이 검증됨)."""
    bidx: Dict[Tuple[Any, Any, Any], Mapping[str, Any]] = {}
    for r in reference:
        bidx.setdefault((r["map_id"], r["seed"], r.get("training_seed")), r)
    fields: Counter = Counter()
    mismatch = unverified = n = 0
    example = None
    for r in target:
        b = bidx.get((r["map_id"], r["seed"], r.get("training_seed"))) or bidx.get((r["map_id"], r["seed"], None))
        if b is None:
            continue
        n += 1
        diffs, ver = pair_condition_diff(r, b, ignore=ignore, rules_contrast=rules_contrast)
        if diffs:
            mismatch += 1
            for f, _a, _b in diffs:
                fields[f] += 1
            if example is None:
                example = {"map_id": r["map_id"], "seed": r["seed"], "field": diffs[0][0], "target": diffs[0][1],
                           "reference": diffs[0][2]}
        elif not ver:
            unverified += 1
    return {"pairs": n, "mismatch": mismatch, "fields": dict(fields), "example": example, "unverified": unverified,
            "verified": n > 0 and mismatch == 0 and unverified == 0}


def _mismatch_text(cc: Mapping[str, Any]) -> str:
    ex = cc.get("example") or {}
    return (f"조건 불일치로 비교 차단: 짝 {cc['mismatch']}/{cc['pairs']}개에서 {cc['fields']}가 다르다"
            + (f"(예: 지도 {ex.get('map_id')} 시드 {ex.get('seed')} {ex.get('field')} {ex.get('target')} 대 "
               f"{ex.get('reference')})" if ex else ""))


def compare(target_rows: Sequence[Mapping[str, Any]], reference_rows: Sequence[Mapping[str, Any]], *, key: str = "d95",
            n_boot: int = 2000, seed: int = 0, alpha: float = 0.05, ignore_fields: Sequence[str] = (),
            rules_contrast: bool = True) -> Dict[str, Any]:
    """대상 대 기준의 짝 비교(``metrics.paired_ratio_bootstrap``). 짝이 없으면 ``error``.

    [F3] 계산 전에 세 가지를 본다.

    * 조건 일치(X4B-01): 짝 안에서 지도 해시·창·센서·이동량·지평·규칙·규약·링크가 다르면 ``error``(비교 차단,
      ``blocked="condition_mismatch"``). 조건 기록이 없는 옛 형식 행이 있으면 계산은 하되 ``conditions_verified=False``
      (탐색용, 목표 판정 불가).
    * 짝 완전성(X4B-02): 대상·기준의 지도 집합, 배치 시드, 학습 시드, 지도 x 학습 시드 칸별 개수가 맞지 않거나 한쪽에만 있는
      행이 있으면 ``complete=False``이고 점추정만 낸다(구간 없음, 목표 판정 "판정 불가: 짝 불완전(이유)"). 빠진 행을 조용히
      버리고 구간을 내지 않는다.
    * 중복 행은 완전성 이유에 들어간다."""
    from sim2d_gen3.metrics import paired_ratio_bootstrap, pairing_completeness
    t_all = _expanded_target(target_rows, reference_rows)
    t, b, dropped = pair_rows_for(target_rows, reference_rows)
    if not t or not b:
        return {"error": "짝이 없다(같은 지도·시드의 기준 결과가 없음)", "dropped": dropped, "complete": False,
                "incomplete_reasons": ["짝 없음"]}
    cc = check_pair_conditions(t, b, ignore=ignore_fields, rules_contrast=rules_contrast)
    if cc["mismatch"]:
        return {"error": _mismatch_text(cc), "blocked": "condition_mismatch", "condition_check": cc,
                "dropped": dropped, "complete": False, "incomplete_reasons": []}
    comp = pairing_completeness(t_all, list(reference_rows))
    try:
        if comp["complete"]:
            r = paired_ratio_bootstrap(t, b, key=key, n_boot=int(n_boot), seed=int(seed), alpha=float(alpha),
                                       lower_is_better=True)
        else:
            r = paired_ratio_bootstrap(t, b, key=key, n_boot=0, seed=int(seed), alpha=float(alpha),
                                       lower_is_better=True, allow_incomplete=True)
    except ValueError as exc:
        return {"error": f"짝 비교 실패: {exc}", "dropped": dropped, "complete": False,
                "incomplete_reasons": list(comp["reasons"]), "condition_check": cc}
    r.pop("target_link_conditions", None)
    r.pop("baseline_link_conditions", None)
    r["dropped"] = dropped
    r["complete"] = bool(comp["complete"])
    r["incomplete_reasons"] = list(comp["reasons"])
    r["condition_check"] = cc
    r["conditions_verified"] = bool(cc["verified"])
    r["confirmatory_ok"] = bool(comp["complete"] and cc["verified"])
    if comp["complete"]:
        r["ratio_verdict"] = ci_verdict(r["ratio"]["ci"], 1.0)
        r["diff_verdict"] = ci_verdict(r["diff"]["ci"], 0.0)
    else:
        why = "; ".join(comp["reasons"])
        r["ratio_verdict"] = r["diff_verdict"] = f"구간 없음({INCOMPLETE_BLOCK}: {why})"
    return r


@_per_split
def compare_all(res: Results, *, reference: str, conditions: Optional[Sequence[str]] = None,
                n_boot: int = 2000, seed: int = 0, alpha: float = 0.05,
                cache_dir: Optional[Path] = None, rerun: bool = False,
                flagged: Optional[set] = None) -> List[Dict[str, Any]]:
    """모든 (조건, 대상 arm)의 기준 대비 짝 비교. ``cache_dir``이 있으면 결과 지문·설정이 같은 저장본을 읽는다(캐시 우선).

    [F3 X4B-03] ``flagged``(``integrity_check``의 둘째 값)를 주면 무결성 오류가 있는 (arm, 조건)이나 그 조건의 기준은 계산하지
    않고 ``error``에 "무결성 오류로 판정 불가(이유)"를 둔다."""
    conds = list(conditions) if conditions is not None else res.conditions()
    key = _sha({"fp": res.fingerprint(), "ref": reference, "conds": conds, "n": n_boot, "seed": seed, "alpha": alpha,
                "kind": "compare", "flagged": _flag_key(flagged)}, 16)
    path = (Path(cache_dir) / f"compare_{key}.json") if cache_dir else None
    if path is not None and path.is_file() and not rerun:
        data = _read_json(path)
        if data and data.get("format") == COMPARE_FORMAT:
            return data["items"]
    items = []
    for cond in conds:
        ref_rows = res.select(arm=reference, condition=cond)
        for arm in res.arms():
            if arm == reference:
                continue
            tgt = res.select(arm=arm, condition=cond)
            if not tgt:
                continue
            if not ref_rows:
                items.append({"condition": cond, "arm": arm, "reference": reference,
                              "error": f"기준 {reference}의 결과가 이 조건에 없다"})
                continue
            why = blocking_reason(flagged, [(arm, cond), (reference, cond)])
            if why:
                items.append({"condition": cond, "arm": arm, "reference": reference, "integrity_blocked": True,
                              "error": f"{INTEGRITY_BLOCK}({why})", "complete": False})
                continue
            c = compare(tgt, ref_rows, n_boot=n_boot, seed=seed, alpha=alpha)
            c.update(condition=cond, arm=arm, reference=reference)
            items.append(c)
    if path is not None:
        _write_json(path, {"format": COMPARE_FORMAT, "settings": {"reference": reference, "n_boot": n_boot,
                                                                 "seed": seed, "alpha": alpha}, "items": items})
    return items


def comparison_rows(items: Sequence[Mapping[str, Any]], *, condition: Optional[str] = None,
                    info: Optional[Mapping[str, Mapping[str, Any]]] = None,
                    flagged: Optional[set] = None) -> List[Dict[str, Any]]:
    rows = []
    for c in items:
        if condition is not None and c["condition"] != condition:
            continue
        a = (info or {}).get(c["arm"], {})
        if c.get("error"):
            rows.append({"조건": c["condition"], "arm": c["arm"], "정보 등급": _info_str(a.get("info_class", UNKNOWN)),
                         "기준": c["reference"], "D95 비(점)": "-", "비 95% 구간": "-", "비 판정": c["error"],
                         "D95 차이(결정)": "-", "차이 구간": "-", "차이 판정": "-", "개선 확률": "-", "짝": "-",
                         "지도": "-", "학습 시드": "-", "경고": "! 판정 차단", "자료 성격": "-"})
            continue
        if c.get("complete") is False:
            nature = f"{EXPLORATORY_ONLY}: 짝 불완전({'; '.join(c.get('incomplete_reasons') or [])})"
        elif c.get("conditions_verified") is False:
            nature = f"{EXPLORATORY_ONLY}: 조건 검증 불가(옛 형식 행)"
        else:
            nature = "확증 판정 가능(완전 격자, 조건 검증됨)"
        rows.append({"조건": c["condition"], "arm": c["arm"], "정보 등급": _info_str(a.get("info_class", UNKNOWN)),
                     "기준": c["reference"], "D95 비(점)": fmt(c["ratio"]["point"]), "비 95% 구간": fmt_ci(c["ratio"]["ci"]),
                     "비 판정": c["ratio_verdict"], "D95 차이(결정)": fmt(c["diff"]["point"]),
                     "차이 구간": fmt_ci(c["diff"]["ci"]), "차이 판정": c["diff_verdict"],
                     "개선 확률": f"{fmt(c['p_improve']['point'])} {fmt_ci(c['p_improve']['ci'])}",
                     "짝": c["n_pairs"], "지도": c["n_maps"], "학습 시드": c["n_training_seeds"],
                     "경고": ("! 무결성 오류" if flagged and is_flagged(flagged, c["arm"], c["condition"]) else "")
                     + (f" 짝 없는 대상 행 {c['dropped']}개(점추정에서 빠짐)" if c.get("dropped") else ""),
                     "자료 성격": nature})
    return rows


# ==================================================================================================== 그림
_EN = {"ratio": "D95 ratio (model / reference)", "forest": "Paired D95 ratio, 95% stratified bootstrap CI",
       "scatter_x": "reference D95 per map (decisions)", "scatter_y": "model D95 per map (decisions)",
       "ladder_y": "D95 RMST (decisions)", "ladder_x": "link condition", "deg": "degradation D95(c)/D95(nominal) - 1"}
_KO = {"ratio": "D95 비(모델 / 기준), 1보다 작으면 개선", "forest": "짝 D95 비와 층화 부트스트랩 95% 구간",
       "scatter_x": "기준의 지도별 D95(결정)", "scatter_y": "모델의 지도별 D95(결정)",
       "ladder_y": "D95 RMST(결정, 작을수록 좋음)", "ladder_x": "링크 조건", "deg": "열화 비 D95(조건)/D95(명목) - 1"}


def _labels(english: bool) -> Dict[str, str]:
    return _EN if english else _KO


def _color(info: Mapping[str, Mapping[str, Any]], arm: str) -> str:
    v = (info.get(arm) or {}).get("info_class", UNKNOWN)
    return INFO_COLORS.get(v if isinstance(v, str) else UNKNOWN, "#7f7f7f")


def forest_figure(items: Sequence[Mapping[str, Any]], condition: str, *, info: Optional[Mapping[str, Any]] = None,
                  english: bool = False):
    """모델별 D95 비와 구간(세로선 1). 색은 정보 등급. 그림을 돌려준다(호출자가 닫는다)."""
    import matplotlib.pyplot as plt
    L = _labels(english)
    sel = [c for c in items if c["condition"] == condition and not c.get("error")]
    fig, ax = plt.subplots(figsize=(6.0, 0.45 * max(3, len(sel)) + 1.0), layout="constrained")
    for i, c in enumerate(sel):
        lo, hi = c["ratio"]["ci"]
        col = _color(info or {}, c["arm"])
        ax.plot([lo, hi], [i, i], color=col, lw=2)
        ax.plot([c["ratio"]["point"]], [i], "o", color=col)
    ax.axvline(1.0, color="k", lw=0.8, ls="--")
    ax.set_yticks(range(len(sel)))
    ax.set_yticklabels([c["arm"] for c in sel])
    ax.invert_yaxis()
    ax.set_xlabel(L["ratio"])
    ref = sel[0]["reference"] if sel else "-"
    ax.set_title(f"{L['forest']} ({condition}, ref {ref})")
    if not sel:
        ax.text(0.5, 0.5, "no comparisons" if english else "비교할 결과가 없다", ha="center", va="center",
                transform=ax.transAxes)
    return fig


def map_scatter_figure(res: Results, condition: str, reference: str, arms: Optional[Sequence[str]] = None, *,
                       info: Optional[Mapping[str, Any]] = None, english: bool = False, max_panels: int = 6):
    """지도별 평균 D95: 기준(가로) 대 모델(세로), 대각선 아래가 개선. 지도 평균은 지도 안 짝 행의 평균."""
    import matplotlib.pyplot as plt
    L = _labels(english)
    ref_rows = res.select(arm=reference, condition=condition)
    arms = [a for a in (arms or res.arms()) if a != reference and res.select(arm=a, condition=condition)][:max_panels]
    n = max(1, len(arms))
    cols = min(3, n)
    rows_ = int(math.ceil(n / cols))
    fig, axes = plt.subplots(rows_, cols, figsize=(3.4 * cols, 3.2 * rows_), layout="constrained", squeeze=False)
    for ax, arm in zip(axes.flat, arms):
        t, b, _d = pair_rows_for(res.select(arm=arm, condition=condition), ref_rows)
        bmap: Dict[Tuple[Any, Any, Any], float] = {(r["map_id"], r["seed"], r.get("training_seed")): float(r["d95"]) for r in b}
        per: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        for r in t:
            k = (r["map_id"], r["seed"], r.get("training_seed"))
            bv = bmap.get(k, bmap.get((r["map_id"], r["seed"], None)))
            if bv is not None:
                per[r["map_id"]].append((bv, float(r["d95"])))
        xs = [float(np.mean([p[0] for p in v])) for v in per.values()]
        ys = [float(np.mean([p[1] for p in v])) for v in per.values()]
        ax.scatter(xs, ys, s=14, color=_color(info or {}, arm), alpha=0.8)
        if xs:
            lo, hi = min(xs + ys), max(xs + ys)
            ax.plot([lo, hi], [lo, hi], "k--", lw=0.8)
        ax.set_title(arm)
        ax.set_xlabel(L["scatter_x"])
        ax.set_ylabel(L["scatter_y"])
    for ax in list(axes.flat)[len(arms):]:
        ax.axis("off")
    if not arms:
        axes.flat[0].text(0.5, 0.5, "no data" if english else "결과가 없다", ha="center", va="center",
                          transform=axes.flat[0].transAxes)
    return fig


# ==================================================================================================== 열화 사다리
@_per_split
def degradation_all(res: Results, *, nominal: str = "nominal", conditions: Optional[Sequence[str]] = None,
                    n_boot: int = 2000, seed: int = 0, alpha: float = 0.05, cache_dir: Optional[Path] = None,
                    rerun: bool = False, flagged: Optional[set] = None) -> List[Dict[str, Any]]:
    """arm마다 열화 비 ``D95(조건)/D95(명목) - 1``과 구간. 같은 arm의 (조건 행, 명목 행)을 같은 (지도, 시드, 학습 시드)로
    짝지어 ``metrics.paired_ratio_bootstrap``의 비에서 1을 뺀다(구간도 같은 이동).

    [F3] 같은 arm의 두 조건 짝은 링크·규약 필드(``LINK_FIELDS``)만 다를 수 있고 나머지 조건(지도, 창, 센서, 이동량, 지평, 규칙)은
    같아야 한다. 짝이 불완전하면 점추정만, ``flagged``의 무결성 오류 (arm, 조건)과 (arm, 명목)은 계산하지 않는다."""
    conds = [c for c in (conditions if conditions is not None else res.conditions()) if c != nominal]
    key = _sha({"fp": res.fingerprint(), "nominal": nominal, "conds": conds, "n": n_boot, "seed": seed,
                "alpha": alpha, "kind": "degradation", "flagged": _flag_key(flagged)}, 16)
    path = (Path(cache_dir) / f"degradation_{key}.json") if cache_dir else None
    if path is not None and path.is_file() and not rerun:
        data = _read_json(path)
        if data and data.get("format") == COMPARE_FORMAT:
            return data["items"]
    items = []
    for arm in res.arms():
        nom = res.select(arm=arm, condition=nominal)
        for cond in conds:
            rs = res.select(arm=arm, condition=cond)
            if not rs:
                continue
            if not nom:
                items.append({"arm": arm, "condition": cond, "error": f"명목 조건 {nominal} 결과가 없다"})
                continue
            why = blocking_reason(flagged, [(arm, cond), (arm, nominal)])
            if why:
                items.append({"arm": arm, "condition": cond, "integrity_blocked": True,
                              "error": f"{INTEGRITY_BLOCK}({why})"})
                continue
            c = compare(rs, nom, n_boot=n_boot, seed=seed, alpha=alpha, ignore_fields=LINK_FIELDS, rules_contrast=False)
            item = {"arm": arm, "condition": cond}
            if c.get("error"):
                item["error"] = c["error"]
            else:
                ci = [c["ratio"]["ci"][0] - 1.0, c["ratio"]["ci"][1] - 1.0]
                item.update(degradation=c["ratio"]["point"] - 1.0, ci=ci, n_pairs=c["n_pairs"],
                            complete=c["complete"], incomplete_reasons=c["incomplete_reasons"],
                            conditions_verified=c["conditions_verified"],
                            verdict=(ci_verdict(ci, 0.0) if c["complete"]
                                     else f"구간 없음({INCOMPLETE_BLOCK}: {'; '.join(c['incomplete_reasons'])})"))
            items.append(item)
    if path is not None:
        _write_json(path, {"format": COMPARE_FORMAT, "settings": {"nominal": nominal, "n_boot": n_boot, "seed": seed,
                                                                 "alpha": alpha}, "items": items})
    return items


@_per_split
def robust_all(res: Results, *, reference: str, nominal: str = "nominal",
               conditions: Sequence[str] = P_ROBUST_CONDITIONS, n_boot: int = 2000, seed: int = 0, alpha: float = 0.05,
               cache_dir: Optional[Path] = None, rerun: bool = False,
               flagged: Optional[set] = None) -> List[Dict[str, Any]]:
    """[F3 8번] P-robust의 공동 재표집 결과(arm x 열화 조건). ``metrics.degradation_ratio_bootstrap``으로 모델과 기준의 명목·열화
    D95를 **같은 재표집 인덱스**에서 함께 재표집해 열화 비, 열화 비 차이(기준 - 모델), 상대 감소, 명목 비, 명목 성공률 차이의
    구간을 낸다.

    막는 경우: 무결성 오류(``flagged``의 (arm 또는 기준) x (조건 또는 명목)), 짝 조건 불일치(명목끼리·열화끼리는 모든 필드,
    같은 arm의 명목 대 열화는 ``LINK_FIELDS`` 제외), 불완전 격자(``ValueError``를 ``error``로). 조건 기록이 없는 옛 형식 행이
    섞이면 계산은 하되 ``conditions_verified=False``(목표 판정 불가)."""
    from sim2d_gen3.metrics import degradation_ratio_bootstrap
    conds = [c for c in conditions if c != nominal]
    key = _sha({"fp": res.fingerprint(), "ref": reference, "nominal": nominal, "conds": conds, "n": n_boot,
                "seed": seed, "alpha": alpha, "kind": "robust", "flagged": _flag_key(flagged)}, 16)
    path = (Path(cache_dir) / f"robust_{key}.json") if cache_dir else None
    if path is not None and path.is_file() and not rerun:
        data = _read_json(path)
        if data and data.get("format") == COMPARE_FORMAT:
            return data["items"]
    items: List[Dict[str, Any]] = []
    bn = _dedupe(res.select(arm=reference, condition=nominal))
    for arm in res.arms():
        if arm == reference:
            continue
        mn = res.select(arm=arm, condition=nominal)
        for cond in conds:
            md = res.select(arm=arm, condition=cond)
            if not md and not mn:
                continue
            item: Dict[str, Any] = {"arm": arm, "condition": cond, "reference": reference, "nominal": nominal}
            bd = _dedupe(res.select(arm=reference, condition=cond))
            why = blocking_reason(flagged, [(arm, cond), (arm, nominal), (reference, cond), (reference, nominal)])
            if why:
                item.update(error=f"{INTEGRITY_BLOCK}({why})", integrity_blocked=True)
                items.append(item)
                continue
            missing = [n for n, rs in (("모델 명목", mn), ("모델 열화", md), ("기준 명목", bn), ("기준 열화", bd)) if not rs]
            if missing:
                item["error"] = f"결과 없음: {', '.join(missing)}"
                items.append(item)
                continue
            checks = {"명목(모델 대 기준)": check_pair_conditions(mn, bn),
                      "열화(모델 대 기준)": check_pair_conditions(md, bd),
                      "모델(열화 대 명목)": check_pair_conditions(md, mn, ignore=LINK_FIELDS, rules_contrast=False),
                      "기준(열화 대 명목)": check_pair_conditions(bd, bn, ignore=LINK_FIELDS, rules_contrast=False)}
            bad = {k: v for k, v in checks.items() if v["mismatch"]}
            if bad:
                k0, v0 = next(iter(bad.items()))
                item.update(error=f"{k0} " + _mismatch_text(v0), blocked="condition_mismatch")
                items.append(item)
                continue
            try:
                out = degradation_ratio_bootstrap(mn, md, bn, bd, n_boot=int(n_boot), seed=int(seed), alpha=float(alpha))
            except ValueError as exc:
                item.update(error=f"{INCOMPLETE_BLOCK}({exc})", complete=False)
                items.append(item)
                continue
            item.update(out)
            item["conditions_verified"] = all(v["verified"] for v in checks.values())
            items.append(item)
    if path is not None:
        _write_json(path, {"format": COMPARE_FORMAT, "settings": {"reference": reference, "nominal": nominal,
                                                                 "n_boot": n_boot, "seed": seed, "alpha": alpha},
                           "items": items})
    return items


def degradation_rows(res: Results, degs: Sequence[Mapping[str, Any]], comps: Sequence[Mapping[str, Any]], *,
                     reference: str, nominal: str = "nominal",
                     summ: Optional[Mapping[Tuple[str, str], Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """8절 표: arm x 조건의 절대 RMST·성공률과 열화 비(구간). 명목에서 기준보다 나쁜 arm은 열화 비가 작아도 '주의'를 단다."""
    summ = summ if summ is not None else summaries(res)
    nominal_worse = {}
    for c in comps:
        if c["condition"] == nominal and not c.get("error"):
            nominal_worse[c["arm"]] = c["ratio"]["point"] > 1.0
    ref_deg = {d["condition"]: d.get("degradation") for d in degs if d["arm"] == reference and not d.get("error")}
    rows = []
    for d in degs:
        s = summ.get((d["arm"], d["condition"])) or {}
        sn = summ.get((d["arm"], nominal)) or {}
        note = ""
        if d.get("error"):
            rows.append({"arm": d["arm"], "조건": d["condition"], "RMST(명목)": fmt(sn.get("rmst"), 4),
                         "RMST(조건)": fmt(s.get("rmst"), 4), "성공률(조건)": fmt(s.get("success")), "열화 비": "-",
                         "열화 비 구간": "-", "판정": d["error"], "기준 열화 비": fmt(ref_deg.get(d["condition"])), "주의": ""})
            continue
        rd = ref_deg.get(d["condition"])
        if d["arm"] != reference and nominal_worse.get(d["arm"]) and rd is not None and d["degradation"] < rd:
            note = "명목에서 기준보다 나쁨: 열화 비가 작아도 좋은 결과로 읽지 않는다"
        elif d["arm"] != reference and nominal_worse.get(d["arm"]):
            note = "명목에서 기준보다 나쁨"
        rows.append({"arm": d["arm"], "조건": d["condition"], "RMST(명목)": fmt(sn.get("rmst"), 4),
                     "RMST(조건)": fmt(s.get("rmst"), 4), "성공률(명목)": fmt(sn.get("success")),
                     "성공률(조건)": fmt(s.get("success")), "열화 비": fmt(d["degradation"]), "열화 비 구간": fmt_ci(d["ci"]),
                     "판정": d["verdict"].replace("기준보다", "명목보다"), "기준 열화 비": fmt(rd), "주의": note})
    return rows


def ladder_figure(res: Results, ladder: Sequence[str], *, info: Optional[Mapping[str, Any]] = None,
                  summ: Optional[Mapping[Tuple[str, str], Mapping[str, Any]]] = None, english: bool = False):
    """열화 사다리 곡선: 조건(가로) x D95 RMST(세로), arm마다 선. 색은 정보 등급."""
    import matplotlib.pyplot as plt
    L = _labels(english)
    summ = summ if summ is not None else summaries(res)
    ladder = [c for c in ladder if any(k[1] == c for k in summ)]
    fig, ax = plt.subplots(figsize=(7.0, 3.8), layout="constrained")
    styles = ("-", "--", ":", "-.")
    for i, arm in enumerate(res.arms()):
        ys = [(summ.get((arm, c)) or {}).get("rmst") for c in ladder]
        if all(y is None for y in ys):
            continue
        ax.plot(range(len(ladder)), [np.nan if y is None else y for y in ys], styles[i % 4], marker="o", ms=4,
                color=_color(info or {}, arm), label=arm)
    ax.set_xticks(range(len(ladder)))
    ax.set_xticklabels(ladder, rotation=20)
    ax.set_xlabel(L["ladder_x"])
    ax.set_ylabel(L["ladder_y"])
    if ax.get_legend_handles_labels()[0]:
        ax.legend(fontsize=8, ncol=2)
    else:
        ax.text(0.5, 0.5, "no data" if english else "결과가 없다", ha="center", va="center", transform=ax.transAxes)
    return fig


def protocol_rows(res: Results, *, profile: str = "wifi5_office", encoding: str = "json",
                  summ: Optional[Mapping[Tuple[str, str], Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """규약 변형(같은 프로필·인코딩)별 arm의 D95 RMST와 성공률. 조건 이름이 아니라 행의 프로필·규약으로 고른다."""
    summ = summ if summ is not None else summaries(res)
    cond_of = {}
    for r in res.rows:
        if r["link_profile"] == profile and r["encoding"] == encoding and r["information_structure"] == "I0":
            cond_of.setdefault(r["protocol"], r["condition"])
    rows = []
    for arm in res.arms():
        row = {"arm": arm}
        any_ = False
        for p in PROTOCOL_ORDER:
            s = summ.get((arm, cond_of.get(p)))
            row[f"{p} RMST↓"] = fmt(s["rmst"], 4) if s else "-"
            row[f"{p} 성공률↑"] = fmt(s["success"]) if s else "-"
            any_ = any_ or bool(s)
        if any_:
            rows.append(row)
    return rows


# ==================================================================================================== 2x2 일반화
def generalization_rows(comps: Sequence[Mapping[str, Any]], grid_link: Any, *,
                        custom_conditions: Optional[Mapping[str, Mapping]] = None,
                        summ: Optional[Mapping[Tuple[str, str], Mapping[str, Any]]] = None,
                        distribution: Any = None) -> List[Dict[str, Any]]:
    """9절 표: 칸(``levels.classify_condition``) x arm. 칸 안 조건별 비를 합치지 않고(짝 중복) 조건마다 따로 적고, 구간이
    1 아래인 조건 수를 센다. ``grid_link``는 spec 전체(권장: F2의 ``classify_condition``이 모듈 옵션까지 반영한 실제 학습 분포로
    분류) 또는 ``train_profiles``와 ``train_protocols``(와 ``custom_conditions``)를 가진 링크 spec(예전 동작). ``distribution``은
    ``levels.training_distribution_of``의 결과를 직접 줄 때."""
    from sim2d_gen3.experiment.levels import GENERALIZATION_GRID, classify_condition, get_condition
    cell_of = {}
    for c in comps:
        try:
            cond = get_condition(c["condition"], dict(custom_conditions or {}) or None)
            cell_of[c["condition"]] = classify_condition(grid_link, cond, distribution=distribution)
        except (KeyError, ValueError):
            cell_of[c["condition"]] = "분류 불가(등록되지 않은 조건)"
    rows = []
    groups: Dict[Tuple[str, str], List[Mapping[str, Any]]] = defaultdict(list)
    for c in comps:
        groups[(cell_of[c["condition"]], c["arm"])].append(c)
    order = list(GENERALIZATION_GRID) + ["분류 불가(등록되지 않은 조건)"]
    for (cell, arm), cs in sorted(groups.items(), key=lambda kv: (order.index(kv[0][0]) if kv[0][0] in order else 99,
                                                                    kv[0][1])):
        ok = [c for c in cs if not c.get("error") and c.get("complete") is not False]   # [F3] 불완전 짝은 세지 않는다
        below = sum(1 for c in ok if c["ratio"]["ci"][1] < 1.0)
        above = sum(1 for c in ok if c["ratio"]["ci"][0] > 1.0)
        pts = [c["ratio"]["point"] for c in ok]
        rmst = [((summ or {}).get((arm, c["condition"])) or {}).get("rmst") for c in ok]
        rows.append({"칸": cell, "칸 뜻": GENERALIZATION_GRID.get(cell, "-"), "arm": arm,
                     "조건": ", ".join(c["condition"] for c in cs), "조건 수": len(cs),
                     "D95 비 범위(점)": f"{fmt(min(pts))} ~ {fmt(max(pts))}" if pts else "-",
                     "구간이 1 아래(개선)": below, "구간이 1 위(악화)": above, "구별되지 않음": len(ok) - below - above,
                     "RMST 범위": (f"{fmt(min(x for x in rmst if x is not None), 4)} ~ "
                                 f"{fmt(max(x for x in rmst if x is not None), 4)}") if any(x is not None for x in rmst) else "-"})
    return rows


def generalization_figure(comps: Sequence[Mapping[str, Any]], grid_link: Any, *,
                          custom_conditions: Optional[Mapping[str, Mapping]] = None,
                          info: Optional[Mapping[str, Any]] = None, english: bool = False, distribution: Any = None):
    """2x2 칸마다 arm별 조건 비(점과 구간)를 그린다(칸을 합치지 않는다)."""
    import matplotlib.pyplot as plt
    from sim2d_gen3.experiment.levels import (SEEN_SEEN, SEEN_UNSEEN_PROTOCOL, UNSEEN_BOTH,
                                              UNSEEN_PROFILE_SEEN_PROTOCOL, classify_condition, get_condition)
    L = _labels(english)
    layout = [[SEEN_SEEN, SEEN_UNSEEN_PROTOCOL], [UNSEEN_PROFILE_SEEN_PROTOCOL, UNSEEN_BOTH]]
    fig, axes = plt.subplots(2, 2, figsize=(9.0, 6.4), layout="constrained", squeeze=False)
    arms = sorted({c["arm"] for c in comps if not c.get("error")})
    for i in range(2):
        for j in range(2):
            cell = layout[i][j]
            ax = axes[i][j]
            k = 0
            for arm in arms:
                for c in comps:
                    if c["arm"] != arm or c.get("error"):
                        continue
                    try:
                        cc = classify_condition(grid_link, get_condition(c["condition"], dict(custom_conditions or {}) or None),
                                                distribution=distribution)
                    except (KeyError, ValueError):
                        continue
                    if cc != cell:
                        continue
                    col = _color(info or {}, arm)
                    ax.plot(c["ratio"]["ci"], [k, k], color=col, lw=1.6)
                    ax.plot([c["ratio"]["point"]], [k], "o", color=col, ms=4)
                    ax.text(c["ratio"]["ci"][1], k, f" {arm}/{c['condition']}", va="center", fontsize=7)
                    k += 1
            ax.axvline(1.0, color="k", lw=0.8, ls="--")
            ax.set_yticks([])
            ax.set_title(cell)
            ax.set_xlabel(L["ratio"])
            if k == 0:
                ax.text(0.5, 0.5, "empty" if english else "이 칸의 조건이 없다", ha="center", va="center",
                        transform=ax.transAxes)
    return fig


# ==================================================================================================== 용량
def capacity_rows(res: Results, *, learn_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """10절 용량표(F6): 파라미터 수(결과 행), 결정당 추론 시간(결과 행, 평가 때 잰 값), 교사 호출 여부, 학습 기록
    (``logs/<실행>/capacity.json``: B0 대비 파라미터 비, 계획기 호출 비용, 학습 처리량), 평가 에피소드 시간."""
    info = arm_info(res)
    rows = []
    for arm in res.arms():
        rs = res.select(arm=arm)
        a = info[arm]
        inf = _mean([r.get("per_decision_inference_ms") for r in rs])
        caps = []
        if learn_root is not None:
            runs = sorted({Path(str((r.get("policy_meta") or {}).get("path"))).parent.name for r in rs
                           if (r.get("policy_meta") or {}).get("path")})
            for run in runs:
                cap = _read_json(Path(learn_root) / "logs" / run / "capacity.json")
                if cap:
                    caps.append(cap)
        ratio = [c.get("param_ratio_vs_b0") for c in caps if c.get("param_ratio_vs_b0") is not None]
        warn = any(c.get("f6_warning") for c in caps)
        planner_calls = {}
        planner_s = {}
        for c in caps:
            for k, v in (c.get("planner_calls_per_decision") or {}).items():
                planner_calls.setdefault(k, []).append(v)
            for k, v in (c.get("planner_seconds_per_decision") or {}).items():
                planner_s.setdefault(k, []).append(v)
        thr = _mean([c.get("throughput_decisions_per_s") for c in caps])
        rows.append({"arm": arm, "종류": "비학습" if a["kind"] == "baseline" else "학습",
                     "정보 등급": _info_str(a["info_class"]), "교사 호출(실행 때)": _info_str(a["needs_teacher_at_inference"]),
                     "학습 가능 파라미터": _info_str(a["params"]),
                     "B0 대비 비": fmt(_mean(ratio)) if ratio else (UNKNOWN if a["kind"] != "baseline" else "-"),
                     "F6 경고": "예(2배 넘게 차이)" if warn else ("-" if not caps else "아니오"),
                     "결정당 추론(ms, 평가)": fmt(inf, 4) if inf is not None else UNKNOWN,
                     "계획기 호출/결정(학습)": ", ".join(f"{k} {fmt(_mean(v))}" for k, v in planner_calls.items()) or "-",
                     "계획기 초/결정(학습)": ", ".join(f"{k} {fmt(_mean(v), 3)}" for k, v in planner_s.items()) or "-",
                     "학습 처리량(결정/초)": fmt(thr, 4) if thr is not None else "-",
                     "평가 에피소드 초(중앙값)": fmt(float(np.median([r["wall_seconds"] for r in rs
                                                               if r.get("wall_seconds") is not None])), 4)
                     if any(r.get("wall_seconds") is not None for r in rs) else "-"})
    return rows


# ==================================================================================================== 목표 판정
def load_target_spec(ref: Any):
    """목표·2x2 배정을 읽을 spec: 프리셋 이름, spec JSON 경로, 또는 ``ExperimentSpec``."""
    from sim2d_gen3.experiment import ExperimentSpec
    if isinstance(ref, ExperimentSpec):
        return ref
    p = Path(str(ref))
    if p.suffix == ".json" and p.is_file():
        return ExperimentSpec.from_json(p.read_text(encoding="utf-8"))
    return ExperimentSpec.preset(str(ref))


def target_rows(comps: Sequence[Mapping[str, Any]], degs: Sequence[Mapping[str, Any]], *, targets: Mapping[str, Any],
                frozen: Mapping[str, Any], reference: str, nominal: str = "nominal",
                robust_conditions: Sequence[str] = P_ROBUST_CONDITIONS,
                info: Optional[Mapping[str, Any]] = None, flagged: Optional[set] = None,
                robust: Optional[Sequence[Mapping[str, Any]]] = None,
                nominal_margin: Optional[float] = None) -> List[Dict[str, Any]]:
    """11절 판정표. 규칙(spec ``targets``):

    * P-min: 명목 조건에서 기준 대비 D95 RMST 상대 단축 ``1 - 비``가 ``p_min_rel_reduction`` 이상이고 짝 차이 구간이 0 밖
      (``decision_rule``). 이 하네스에서 검열값을 넣은 D95 평균은 RMST와 같으므로 D95 비가 RMST 비다.
      성립 / 미성립(구간이 0 밖이나 악화, 또는 크기 미달) / 구별 안 됨(구간이 0을 포함).
    * P-robust: 열화 조건마다 상대 감소 ``(기준 열화 비 - 모델 열화 비) / 기준 열화 비 >= p_robust_rel_reduction``이고 열화 비
      차이(기준 - 모델)의 구간이 0 밖. ``robust``(:func:`robust_all`, 공동 재표집)가 있어야 구간이 있고, 없으면 예전처럼
      **판정 불가(구간 없음)**다. 그리고 **명목 비열등 조건**: 명목 D95 비 구간 상단 ``<= 1 + 여유``이고 명목 성공률 차이 구간
      하단 ``>= -여유``(여유 ``nominal_margin``, 기본 ``targets.p_robust_nominal_margin`` 또는 0)일 때만 ``성립``이다. 명목에서
      기준보다 나쁜 모델(점추정)은 ``미성립(명목에서 기준보다 나쁨)``, 비열등을 구간으로 확인하지 못하면 ``미성립(명목 비열등
      미확인)``이다.

    [F3 X4B-02, X4B-03] 다음 줄은 성립 여부를 계산하지 않는다: 무결성 오류(``flagged``) "무결성 오류로 판정 불가(이유)", 짝
    불완전 "판정 불가: 짝 불완전(이유)"(점추정만), 조건 기록이 없는 옛 형식 행 "판정 불가: 조건 검증 불가".

    동결 기록이 없거나 ``targets.status``가 ``frozen``이 아니면 모든 줄에 '미동결: 참고용'을 붙인다.

    [F5 X5-03] 항목에 평가 집합(``split``, 여러 집합을 함께 넘긴 ``compare_all`` 등이 붙인다)이 여럿이면 집합마다 따로 판정하고
    ``집합`` 열을 붙인다(무결성 대상도 그 집합 것만, :func:`flagged_for`)."""
    every = list(comps) + list(degs) + list(robust or [])
    splits = sorted({str(x["split"]) for x in every if x.get("split") is not None})
    if len(splits) > 1:
        out_rows: List[Dict[str, Any]] = []
        for s in splits:
            part = target_rows([c for c in comps if str(c.get("split")) == s], [d for d in degs if str(d.get("split")) == s],
                               targets=targets, frozen=frozen, reference=reference, nominal=nominal,
                               robust_conditions=robust_conditions, info=info, flagged=flagged_for(flagged, s),
                               robust=None if robust is None else [d for d in robust if str(d.get("split")) == s],
                               nominal_margin=nominal_margin)
            out_rows.extend({"집합": s, **r} for r in part)
        return out_rows
    flagged = flagged_for(flagged, splits[0] if splits else None)
    p_min = float(targets.get("p_min_rel_reduction", 0.10))
    p_rob = float(targets.get("p_robust_rel_reduction", 0.15))
    margin = float(nominal_margin if nominal_margin is not None
                   else targets.get("p_robust_nominal_margin", P_ROBUST_NOMINAL_MARGIN))
    is_frozen = bool(frozen.get("frozen")) and targets.get("status") == "frozen"
    tag = "동결 규칙 적용" if is_frozen else UNFROZEN
    if frozen.get("frozen") and targets.get("status") != "frozen":
        tag = UNFROZEN + "(동결 기록은 있으나 spec targets.status가 frozen이 아님)"
    rows = []
    for c in comps:
        if c["condition"] != nominal:
            continue
        a = (info or {}).get(c["arm"], {})
        why = blocking_reason(flagged, [(c["arm"], nominal), (reference, nominal)])
        size = None
        if why:
            verdict = f"{INTEGRITY_BLOCK}({why})"
        elif c.get("error"):
            verdict = "판정 불가(" + c["error"] + ")"
        elif c.get("complete") is not True:
            size = 1.0 - c["ratio"]["point"] if c.get("ratio") else None
            verdict = f"{INCOMPLETE_BLOCK}({'; '.join(c.get('incomplete_reasons') or ['완전성 기록 없음'])})"
        elif c.get("conditions_verified") is not True:
            size = 1.0 - c["ratio"]["point"]
            verdict = UNVERIFIED_BLOCK
        else:
            size = 1.0 - c["ratio"]["point"]
            lo, hi = c["diff"]["ci"]
            if not (math.isfinite(lo) and math.isfinite(hi)):
                verdict = "판정 불가(구간 없음)"
            elif lo <= 0.0 <= hi:
                verdict = "구별 안 됨"
            elif hi < 0.0 and size >= p_min:
                verdict = "성립"
            elif hi < 0.0:
                verdict = f"미성립(구간은 0 밖이나 단축 {size:.1%} < {p_min:.0%})"
            else:
                verdict = "미성립(기준보다 나쁨)"
        diff_ci = (c.get("diff") or {}).get("ci")
        rows.append({"목표": "P-min", "arm": c["arm"], "정보 등급": _info_str(a.get("info_class", UNKNOWN)),
                     "기준": reference, "조건": nominal, "기준값": f"단축 {p_min:.0%} 이상, 차이 구간 0 밖",
                     "측정": "-" if size is None else f"단축 {size:.1%}, 차이 구간 {fmt_ci(diff_ci)}",
                     "판정": verdict, "표지": tag, "구간 성격": EXPLORATORY_NOTE})
    std = f"열화 비 상대 감소 {p_rob:.0%} 이상, 차이 구간 0 밖, 명목 비열등(여유 {margin:g})"
    if robust is not None:
        for d in robust:
            if d["condition"] not in robust_conditions or d["arm"] == reference:
                continue
            a = (info or {}).get(d["arm"], {})
            meas, verdict = _robust_verdict(d, flagged=flagged, reference=reference, nominal=nominal, p_rob=p_rob,
                                            margin=margin)
            rows.append({"목표": "P-robust", "arm": d["arm"], "정보 등급": _info_str(a.get("info_class", UNKNOWN)),
                         "기준": reference, "조건": d["condition"], "기준값": std, "측정": meas, "판정": verdict,
                         "표지": tag, "구간 성격": EXPLORATORY_NOTE})
        return rows
    ref_deg = {d["condition"]: d.get("degradation") for d in degs if d["arm"] == reference and not d.get("error")}
    for d in degs:
        if d["condition"] not in robust_conditions or d["arm"] == reference:
            continue
        a = (info or {}).get(d["arm"], {})
        rd = ref_deg.get(d["condition"])
        why = blocking_reason(flagged, [(d["arm"], d["condition"]), (d["arm"], nominal), (reference, d["condition"]),
                                        (reference, nominal)])
        if why:
            meas, verdict = "-", f"{INTEGRITY_BLOCK}({why})"
        elif d.get("error") or rd is None:
            meas, verdict = "-", "판정 불가(" + (d.get("error") or f"기준 {reference}의 열화 비 없음") + ")"
        elif rd <= 0:
            meas, verdict = f"기준 열화 비 {fmt(rd)} <= 0", "판정 불가(기준이 열화되지 않아 상대 감소가 정의되지 않음)"
        else:
            rel = (rd - d["degradation"]) / rd
            meas = f"모델 {fmt(d['degradation'])}, 기준 {fmt(rd)}, 상대 감소 {rel:.1%}(점추정)"
            verdict = "판정 불가(구간 없음: robust_all의 공동 재표집 결과를 넘기지 않았다)"
        rows.append({"목표": "P-robust", "arm": d["arm"], "정보 등급": _info_str(a.get("info_class", UNKNOWN)),
                     "기준": reference, "조건": d["condition"], "기준값": std,
                     "측정": meas, "판정": verdict, "표지": tag, "구간 성격": EXPLORATORY_NOTE})
    return rows


def _robust_verdict(d: Mapping[str, Any], *, flagged: Optional[set], reference: str, nominal: str, p_rob: float,
                    margin: float) -> Tuple[str, str]:
    """P-robust 한 줄의 (측정, 판정). :func:`robust_all` 항목을 받는다."""
    why = blocking_reason(flagged, [(d["arm"], d["condition"]), (d["arm"], nominal), (reference, d["condition"]),
                                    (reference, nominal)])
    if why:
        return "-", f"{INTEGRITY_BLOCK}({why})"
    if d.get("error"):
        return "-", "판정 불가(" + str(d["error"]) + ")"
    dm, db = d["model_degradation"], d["baseline_degradation"]
    dd, rel = d["degradation_diff"], d["rel_reduction"]
    nom, sd = d["nominal_ratio"], d["nominal_success_diff"]
    meas = (f"모델 열화 비 {fmt(dm['point'])} {fmt_ci(dm['ci'])}, 기준 {fmt(db['point'])} {fmt_ci(db['ci'])}, "
            f"차이(기준-모델) {fmt(dd['point'])} {fmt_ci(dd['ci'])}, 상대 감소 "
            + (f"{rel['point']:.1%}" if rel["point"] is not None and math.isfinite(rel["point"]) else "-")
            + f" {fmt_ci(rel['ci'])}; 명목 비 {fmt(nom['point'])} {fmt_ci(nom['ci'])}, 명목 성공률 차이 "
            f"{fmt(sd['point'])} {fmt_ci(sd['ci'])}(공동 재표집 {d.get('n_boot')}회)")
    if d.get("conditions_verified") is not True:
        return meas, UNVERIFIED_BLOCK
    if not (math.isfinite(db["point"]) and db["point"] > 0):
        return meas, "판정 불가(기준이 열화되지 않아 상대 감소가 정의되지 않음)"
    lo, hi = dd["ci"]
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return meas, "판정 불가(구간 없음)"
    if lo <= 0.0 <= hi:
        verdict = "구별 안 됨"
    elif hi < 0.0:
        verdict = "미성립(모델의 열화가 기준보다 크다)"
    elif rel["point"] < p_rob:
        verdict = f"미성립(구간은 0 밖이나 상대 감소 {rel['point']:.1%} < {p_rob:.0%})"
    else:
        verdict = "성립"
    # 명목 비열등(P-robust 조건): 명목에서 나쁜 모델의 열화 비 우위는 성립으로 표시하지 않는다.
    worse_point = nom["point"] > 1.0 or (d.get("success_known") and sd["point"] < 0.0)
    nlo, nhi = nom["ci"]
    slo = sd["ci"][0]
    ni_ok = (math.isfinite(nhi) and nhi <= 1.0 + margin
             and (not d.get("success_known") or (math.isfinite(slo) and slo >= -margin)))
    if verdict == "성립" and worse_point:
        verdict = "미성립(명목에서 기준보다 나쁨: 열화 비 우위를 성립으로 보지 않는다)"
    elif verdict == "성립" and not ni_ok:
        verdict = f"미성립(명목 비열등 미확인: 명목 비 구간 상단 {fmt(nhi)}, 성공률 차이 구간 하단 {fmt(slo)}, 여유 {margin:g})"
    elif worse_point:
        verdict += "; 명목에서 기준보다 나쁨"
    return meas, verdict


# ==================================================================================================== 내보내기
def _csv_text(rows: Sequence[Mapping[str, Any]]) -> str:
    cols: List[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in cols})
    return buf.getvalue()


def paper_rc() -> Dict[str, Any]:
    """논문 그림 설정: 벡터 PDF(글꼴 내장 형식 42), 본문과 비슷한 크기(8~9 pt), Times 계열 세리프."""
    return {"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"], "font.size": 8,
            "axes.titlesize": 9, "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7, "ytick.labelsize": 7,
            "pdf.fonttype": 42, "ps.fonttype": 42, "axes.unicode_minus": False}


def export_tables(tables: Mapping[str, Sequence[Mapping[str, Any]]], out_dir: Path, *, overwrite: bool = False) -> List[Path]:
    """표마다 ``<이름>.csv``(UTF-8 BOM, 엑셀용)와 ``<이름>.md``를 쓴다. 이미 있으면 ``overwrite=False``일 때 건너뛴다."""
    from .common import table
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    written = []
    for name, rows in tables.items():
        base = safe_join(d, slug(name, 60))
        for path, text in ((base.with_suffix(".csv"), "﻿" + _csv_text(rows)),
                           (base.with_suffix(".md"), f"# {name}\n\n{LINK_NOTICE}\n\n" + table(rows) + "\n")):
            if path.exists() and not overwrite:
                continue
            path.write_text(text, encoding="utf-8")
            written.append(path)
    return written


def export_figures(figures: Mapping[str, Callable[[], Any]], out_dir: Path, *, overwrite: bool = False) -> List[Path]:
    """그림을 PDF로 쓴다. ``figures``는 이름 -> 그림을 만드는 함수(영문 라벨 권장). 논문 설정(``paper_rc``) 안에서 만들고
    저장한 뒤 바로 닫는다."""
    import matplotlib
    import matplotlib.pyplot as plt
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    written = []
    for name, make in figures.items():
        path = safe_join(d, slug(name, 60) + ".pdf")
        if path.exists() and not overwrite:
            continue
        with matplotlib.rc_context(paper_rc()):
            fig = make()
            try:
                fig.savefig(path, format="pdf")
            finally:
                plt.close(fig)
        written.append(path)
    return written


__all__ = [n for n in dir() if not n.startswith("_")]
