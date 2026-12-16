"""노트북 12(모델별 시뮬레이션)의 도구: 모델 스캔, 재생 기록(형식·읽기·쓰기), 에피소드 실행기, 장면 진단, 그림·GIF.

계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 7절(노트북 12), 4절(F3 짝, F5 정보 등급, F10 보류).

평가 경로
---------
에피소드는 ``scripts/gen3/eval_suite.py``의 함수를 그대로 쓴다: ``policy_setup``(기준선 이름 또는 ``gen2:<체크포인트>``,
학습된 정책은 ``sim2d_gen3.learn.evaluate.harness_setup``으로 간다), ``env_kwargs``, ``map_salt``, ``Suite``,
``policy_runtime``(학습된 정책은 ``evaluate.PolicyActor``, critic 입력을 만들지 않는다), ``run_episode``. 기록기는
``run_episode``에 넘기는 정책 함수와 환경의 ``step``을 감싸 **읽기만** 한다(행동·난수를 바꾸지 않는다).
규약은 ``sim2d_gen3.experiment.levels.protocol_config``로 만든다(조건이 legacy 프로필이면 ACK 10초 덮어쓰기가 붙는다).

짝 비교의 한계(화면에 함께 적는다)
---------------------------------
같은 (지도, 에피소드 시드, 링크 조건)이면 지도, 로봇 배치(스폰), 링크 그늘 난수까지 정책 사이에서 같다. **패킷 손실 사건은
트래픽에 따라 손실 난수를 쓰는 순서가 달라 정책 사이에서 같지 않다**(``sim2d_gen3/env.py`` 머리말 한계 항목).

메모리
------
그림 함수는 ``Figure``를 돌려주고 호출자가 닫는다. GIF는 pyplot에 등록하지 않는 ``matplotlib.figure.Figure``로 한 장씩
그려 팔레트 이미지로 줄인 뒤 바로 버린다. 재생 기록은 결정별 작은 배열과 일정 간격의 정보 보유 지도(``uint8``)만 담는다.

상호작용 기록(2026-12-16 추가, 읽기만 한다)
------------------------------------------
규칙 사건(``rule_events``, 규칙 A의 양보와 규칙 B의 기다림·밀어내기·비켜남·물러남·간격 유지), 결정 전 로봇 상태(``status``,
0 정상, 1 구동부 고장, 2 셧다운), 결정 뒤 누적 보낸 바이트(``pair_bytes``, 출발 로봇 x 받는 로봇)와 메시지 수, 결정별 도착한
지도 메시지(``deliv_msgs``, 보낸 로봇 x 받는 로봇)와 새로 채운 칸(``deliv_new``, 출발 로봇 x 받는 로봇), 고장 사건(메타
``fault_events``)을 더한다. 쌍 행렬은 :data:`PAIR_RECORD_MAX_N`대 이하에서만 기록한다. 이 추가 전의 기록에는 이 배열이 없다.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import io
import json
import math
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path, PurePath
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .common import NotebookToolError, safe_join

PLAYBACK_FORMAT = "gen2_playback_v1"
JOB_FORMAT = "gen2_playback_job_v1"
HELD_OUT_SETS = ("test_id", "test_family", "test_external", "test_arena")    # [F5] test_arena: Arena 산업 OOD 보조 집합
#: 비학습 기준선 이름 -> (eval_suite 정책 이름, 규칙). R0b의 하네스 이름은 ``r0_cost_utility``다.
BASELINE_MODELS: Dict[str, Tuple[str, str]] = {
    "R0": ("r0_nearest", "off"), "R0b": ("r0_cost_utility", "off"), "R1": ("r1_local_window", "off"),
    "R2": ("r2_distance_advantage", "off"), "R3": ("r3_voronoi", "off"), "R1+AB": ("r1_local_window", "ab")}
#: 하네스 ``RULES``(off, ab)에 없는 규칙 조합. 상황 비교(``nbtools.interactions``)의 "규칙 A만" 보기에만 쓰고 판정에는 쓰지 않는다.
EXTRA_RULES: Dict[str, Dict[str, Any]] = {"a": dict(goal_yield=True, passage_priority=False, yield_radius=5.0)}
#: 규칙 사건 종류(``CoordinatedEnv.event_log``의 ``kind``) -> 기록 배열 ``rule_events`` 셋째 열의 정수 코드. 모르는 종류는 9.
RULE_EVENT_CODES: Dict[str, int] = {"yield": 1, "wait": 2, "pushe": 3, "backoff": 4, "retreat": 5, "spacing": 6}
RULE_EVENT_OTHER = 9
#: 로봇 쌍 행렬(누적 보낸 바이트, 결정별 도착 메시지와 새 칸)을 기록하는 최대 팀 크기(큰 팀은 메모리 때문에 건너뛴다).
PAIR_RECORD_MAX_N = 32
CHECKPOINT_NAMES =("best.pt", "last.pt", "e2_ppo_best.pt", "e2_ppo_last.pt", "e1_bc_last.pt")
PAIRING_NOTE = ("같은 (지도, 에피소드 시드, 링크 조건)에서 지도·로봇 배치·링크 그늘 난수까지는 모델 사이에서 같다. "
                "패킷 손실 사건은 트래픽에 따라 손실 난수 소비 순서가 달라 모델 사이에서 같지 않다.")
SINGLE_EPISODE_NOTE = "단일 에피소드 결과다. 성능 비교가 아니라 동작 확인이며, 성능은 노트북 13에서 본다."
LINK_NOTICE = ("링크는 측정으로 보정되지 않은 표준 모형 기반 합성 링크(실제와 비슷하게 설계한 합성 링크)다. "
               "연결선과 속도는 모형의 값이며 실측이 아니다.")
ROBOT_CMAP = "tab20"

# [F6 X6-03] 재생의 커밋 추정(실측 전, docs/research/proposal/20261119_f6_notes.md 3절). 실측하면 노트북 12의
# PLAYBACK_EXPECTED_COMMIT_GB로 바꾼다.
PLAYBACK_BASE_COMMIT_GB = 3.0        # 파이썬 + torch(CPU) + numba + 환경 객체. 추정
PLAYBACK_BYTES_PER_ROBOT_CELL = 64   # 로봇별 지도 크기 배열(믿음, 관측, 거리장 등)의 보수적 바이트 수. 추정
PLAYBACK_MAX_PARALLEL = 1            # 재생 작업은 한 번에 하나(커널 재생 포함)


class _ParentChecked:
    """독립 재생 작업(``run_job``) 안에서만 쓰는 표시: 부모(``start_job``)가 공용 점검을 통과시켜 작업 파일에 기록했다."""

    def __repr__(self) -> str:
        return "<부모 start_job에서 점검 통과>"


_PARENT_CHECKED = _ParentChecked()


# ==================================================================================================== 하네스
def load_harness(root: Path):
    """``scripts/gen3/eval_suite.py``(노트북 10 도구와 같은 모듈 이름으로 한 번만 불러온다)."""
    from .design import load_eval_suite
    return load_eval_suite(Path(root))


def rules_kwargs(h: Any, name: str) -> Dict[str, Any]:
    """규칙 이름 -> ``CoordinationConfig`` 인자. 하네스 ``RULES``(off, ab)를 먼저 보고, 없으면 :data:`EXTRA_RULES`(a)."""
    if name in h.RULES:
        return dict(h.RULES[name])
    if name in EXTRA_RULES:
        return dict(EXTRA_RULES[name])
    raise NotebookToolError(f"규칙 {name!r}을 모른다. {sorted(h.RULES)} 또는 {sorted(EXTRA_RULES)} 중 하나다.")


def check_split(root: Path, split: str, unlock_record: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """보류 집합은 동결 기록(FROZEN)이 있을 때만 연다. 노트북은 동결 기록을 만들지 않는다."""
    if split in HELD_OUT_SETS and not unlock_record:
        raise NotebookToolError(
            f"{split}은 보류 집합이다. 사용자가 사전등록을 동결한 기록(status FROZEN, protocol_sha256)이 있어야 열 수 있다. "
            f"동결 전에는 PLAYBACK_SET을 train_v2(학습 확인용) 또는 val_v2(선택)로 둔다. 이 노트북은 동결 기록을 만들지 않는다.")
    h = load_harness(root)
    try:
        return h.require_unlock(split, unlock_record)
    except (RuntimeError, OSError) as exc:
        raise NotebookToolError(f"보류 집합 잠금 해제 실패: {exc}. UNLOCK_RECORD가 사용자가 만든 FROZEN 기록인지 확인한다.") from None


def suite_ids(root: Path, split: str, suite_dir: Optional[str] = None, map_profile: int = 16) -> List[str]:
    h = load_harness(root)
    d = Path(suite_dir) if suite_dir else h._default_suite()
    return list(h.Suite(d, split, int(map_profile), None).ids)


def map_shape_hw(root: Path, split: str, map_id: str, suite_dir: Optional[str] = None,
                 map_profile: int = 16) -> Optional[Tuple[int, int]]:
    """[F6] 카탈로그에 적힌 지도 크기(H, W). 지도 파일은 읽지 않는다. 없으면 None."""
    h = load_harness(root)
    d = Path(suite_dir) if suite_dir else h._default_suite()
    rec = h.Suite(d, split, int(map_profile), None).records.get(map_id) or {}
    shp = rec.get("shape_hw")
    try:
        return (int(shp[0]), int(shp[1])) if shp else None
    except (TypeError, ValueError, IndexError):
        return None


def playback_commit_estimate(episode: Mapping[str, Any], map_hw: Optional[Sequence[int]]) -> Tuple[float, str]:
    """[F6 X6-03] 재생 한 프로세스(또는 커널 재생)의 예상 커밋(GiB)과 근거. **추정이며 실측 전**이다.

    = 기본 :data:`PLAYBACK_BASE_COMMIT_GB` + 로봇 수 x H x W x :data:`PLAYBACK_BYTES_PER_ROBOT_CELL` + 기록 배열(프레임
    H x W 바이트 x 프레임 수, 결정별 로봇 쌍 인접·속도 5바이트 x 로봇 수^2 x 지평). 크기를 모르면 Arena의 가장 큰 지도
    (625 x 625)로 본다. 팀 크기, 지평, 지도 크기(Arena 포함)에 따라 커진다."""
    n = int(episode.get("n_robots") or 16)
    horizon = int(episode.get("max_decisions") or 1200)
    fe = max(1, int(episode.get("frame_every") or 1))
    if map_hw:
        hh, ww = int(map_hw[0]), int(map_hw[1])
        src = f"지도 {hh}x{ww}"
    else:
        hh, ww = 625, 625
        src = "지도 크기 모름: 가장 큰 Arena 625x625로 봄"
    per_robot = n * hh * ww * PLAYBACK_BYTES_PER_ROBOT_CELL / 2 ** 30
    frames = (horizon // fe + 2) * hh * ww / 2 ** 30
    per_step = horizon * n * n * 5 / 2 ** 30
    gb = math.ceil((PLAYBACK_BASE_COMMIT_GB + per_robot + frames + per_step) * 10) / 10
    return gb, (f"추정(실측 전): 기본 {PLAYBACK_BASE_COMMIT_GB:g} + 로봇별 배열 {per_robot:.2f} + 프레임 {frames:.2f} + "
                f"결정별 기록 {per_step:.2f} GiB ({src}, {n}대, 지평 {horizon})")


def running_playback_jobs(playback_dir: Path) -> List[Dict[str, Any]]:
    """[F6] 이 재생 폴더(모든 에피소드)에서 살아 있는 독립 재생 작업의 시작 기록."""
    from .train import pid_alive
    out = []
    d = Path(playback_dir)
    if not d.is_dir():
        return out
    for lp in d.glob("*/job_*.launch.json"):
        rec = _read_json(lp) or {}
        if pid_alive(rec.get("pid"), rec.get("create_time")):
            out.append(dict(rec, _path=str(lp)))
    return out


def playback_preflight(root: Path, playback_dir: Path, episode: Mapping[str, Any], *,
                       expected_commit_gb: Optional[float] = None, map_hw: Optional[Sequence[int]] = None,
                       check_cpu_gate: bool = True, gpu_busy_mib: float = 2000.0, force_unchecked: bool = False,
                       **kw: Any):
    """[F6 X6-03] 재생 시작 전 공용 점검(노트북 11·13과 같은 ``nbtools.train.preflight``, 용도 ``playback``, 장치 cpu).

    동시 실행: 이 재생 폴더의 살아 있는 독립 작업 + 이번 시작 1 <= :data:`PLAYBACK_MAX_PARALLEL`. 커밋: 예상 커밋
    (``expected_commit_gb``, None이면 :func:`playback_commit_estimate`) + 예비 3 GiB. GPU: 다른 프로젝트 파이썬 GPU
    프로세스와 소속 미확인 점유를 거부(다른 프로젝트 GPU 학습 중 병렬 실행 금지). ``kw``는 ``preflight``에 그대로 넘긴다
    (시험용 ``gpu``, ``commit``, ``cpu_reasons`` 등)."""
    from .train import preflight
    if expected_commit_gb is None:
        if map_hw is None:
            try:
                map_hw = map_shape_hw(root, episode["split"], episode["map_id"], episode.get("suite_dir"),
                                      int(episode.get("map_profile", 16)))
            except Exception:  # noqa: BLE001 - 크기를 모르면 가장 큰 지도로 추정한다
                map_hw = None
        expected_commit_gb, basis = playback_commit_estimate(episode, map_hw)
    else:
        basis = "사용자 지정(PLAYBACK_EXPECTED_COMMIT_GB)"
    alive = running_playback_jobs(playback_dir)
    pf = preflight(Path(root), n_to_start=1, running=len(alive), max_parallel=PLAYBACK_MAX_PARALLEL,
                   expected_commit_gb=float(expected_commit_gb), own_pids=[int(j["pid"]) for j in alive],
                   check_cpu_gate=check_cpu_gate, gpu_busy_mib=gpu_busy_mib, device="cpu",
                   force_unchecked=force_unchecked, purpose="playback", **kw)
    pf.rows.insert(0, {"점검": "재생 예상 커밋", "값": f"{float(expected_commit_gb):.1f} GB: {basis}", "결과": "참고"})
    return pf


def _check_playback(report: Any, what: str) -> None:
    """[F6 X6-03] 재생 함수 안에서 강제하는 점검 확인(독립 작업 안에서는 부모 점검 표시만 받는다)."""
    if report is _PARENT_CHECKED:
        return
    from .train import require_preflight
    require_preflight(report, n=1, what=what, purpose="playback")


# ==================================================================================================== 모델 스캔
def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def scan_models(out_root: Path) -> List[Dict[str, Any]]:
    """학습기 출력(``<out_root>/model/<이름>/``)에서 체크포인트가 있는 실행을 찾는다(파일만 읽고 torch는 부르지 않는다)."""
    model_root = Path(out_root) / "model"
    rows = []
    if not model_root.is_dir():
        return rows
    for d in sorted(p for p in model_root.iterdir() if p.is_dir()):
        ckpts = [n for n in CHECKPOINT_NAMES if (d / n).is_file()]
        if not ckpts or not (d / "spec.json").is_file():      # gen3 학습기는 spec.json을 함께 쓴다(옛 실행 제외)
            continue
        spec = _read_json(d / "spec.json") or {}
        status = _read_json(Path(out_root) / "logs" / d.name / "status.json") or {}
        method = dict(spec.get("method") or {})
        train = dict(spec.get("train") or {})
        sel = status.get("selected_checkpoint")
        budget = train.get("total_decisions")
        rows.append({"실행": d.name, "방법": method.get("name"), "ID": method.get("plan_id") or "-",
                     "정보 등급": method.get("info_class") or "-",
                     "학습 예산": ("-" if budget is None else f"{int(budget):,}")
                     + (f" x{train.get('budget_factor')}" if train.get("budget_factor") not in (None, 1, 1.0) else ""),
                     "팀(학습)": (spec.get("team") or {}).get("n_robots"), "상태": status.get("state") or "알 수 없음",
                     "선택 체크포인트": Path(sel).name if sel else "-", "체크포인트": ", ".join(ckpts),
                     "_dir": str(d), "_selected": sel})
    return rows


def baseline_rows() -> List[Dict[str, Any]]:
    return [{"이름": k, "하네스 정책": v[0], "규칙": v[1], "정보 등급": "self", "학습": "없음(비학습 기준선)"}
            for k, v in BASELINE_MODELS.items()]


def resolve_model(ref: str, scan: Sequence[Mapping[str, Any]], out_root: Path) -> Dict[str, Any]:
    """모델 이름 -> 실행 설명.

    * ``R0``, ``R0b``, ``R1``, ``R2``, ``R3``, ``R1+AB``: 비학습 기준선.
    * ``run:<실행 이름>``(선택 체크포인트, 없으면 ``last.pt``) 또는 ``run:<실행 이름>:<파일 이름>``.
    * ``ckpt:<경로>``: 학습기 체크포인트 파일.
    """
    ref = str(ref)
    if ref in BASELINE_MODELS:
        pol, rules = BASELINE_MODELS[ref]
        return {"label": ref, "kind": "baseline", "policy": pol, "rules": rules, "info_class": "self",
                "checkpoint": None, "checkpoint_sha256": None}
    if ref.startswith("run:"):
        parts = ref.split(":", 2)
        name = parts[1]
        row = next((r for r in scan if r["실행"] == name), None)
        if row is None:
            raise NotebookToolError(f"실행 {name!r}의 체크포인트가 없다. 3절 모델 스캔 표의 '실행' 열에서 이름을 고른다.")
        if len(parts) == 3:
            path = Path(row["_dir"]) / parts[2]
        elif row.get("_selected") and Path(row["_selected"]).is_file():
            path = Path(row["_selected"])
        else:
            path = Path(row["_dir"]) / row["체크포인트"].split(", ")[0]
        label = f"{row.get('방법') or name}:{path.stem}"
        info = row.get("정보 등급") or "self"
    elif ref.startswith("ckpt:"):
        path = Path(ref.split(":", 1)[1])
        spec = _read_json(path.parent / "spec.json") or {}
        info = (spec.get("method") or {}).get("info_class") or "self"
        label = f"{(spec.get('method') or {}).get('name') or path.parent.name}:{path.stem}"
    else:
        raise NotebookToolError(f"모델 {ref!r}을 모른다. 기준선 {list(BASELINE_MODELS)}, 'run:<실행 이름>', "
                                f"'ckpt:<경로>' 중 하나로 쓴다.")
    if not path.is_file():
        raise NotebookToolError(f"체크포인트 {path}가 없다.")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"label": label, "kind": "gen2", "policy": f"gen2:{path}", "rules": "off", "info_class": info,
            "checkpoint": str(path), "checkpoint_sha256": sha}


# ==================================================================================================== 키와 경로
def _sha(obj: Any, n: int = 12) -> str:
    text = json.dumps(obj, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def _slug(text: str) -> str:
    import re
    return re.sub(r"[^A-Za-z0-9_.=+-]+", "_", str(text))[:60].strip("_") or "model"


def episode_config(*, map_id: str, split: str, seed: int, n_robots: int, condition: str, max_decisions: int,
                   suite_dir: Optional[str] = None, unlock_record: Optional[str] = None,
                   custom_conditions: Optional[Mapping[str, Any]] = None, frame_every: Optional[int] = None,
                   max_frames: int = 60, map_profile: int = 16, target_coverage: float = 0.95,
                   fault_schedule: Optional[Sequence[Sequence[Any]]] = None) -> Dict[str, Any]:
    """에피소드 설정 사전(모든 모델이 같은 값을 쓴다: 짝 비교 F3).

    ``fault_schedule``(선택, ``[(결정 번호, 로봇 번호, 종류), ...]``, 종류는 ``actuator_failed`` 또는 ``shutdown``)이 비어 있지
    않을 때만 키를 더한다. 없으면 사전과 캐시 키(:func:`episode_key`)가 예전과 같다."""
    if frame_every is None:
        frame_every = max(1, int(math.ceil(int(max_decisions) / max(1, int(max_frames)))))
    out = {"map_id": str(map_id), "split": str(split), "seed": int(seed), "n_robots": int(n_robots),
           "condition": str(condition), "max_decisions": int(max_decisions), "suite_dir": suite_dir,
           "unlock_record": unlock_record, "custom_conditions": dict(custom_conditions or {}),
           "frame_every": int(frame_every), "map_profile": int(map_profile), "target_coverage": float(target_coverage)}
    if fault_schedule:
        out["fault_schedule"] = [[int(s), int(a), str(k)] for s, a, k in fault_schedule]
    return out


def episode_key(episode: Mapping[str, Any]) -> str:
    keep = {k: v for k, v in episode.items() if k not in ("unlock_record", "suite_dir")}
    keep["suite"] = Path(episode["suite_dir"]).name if episode.get("suite_dir") else "default"
    return _sha(keep)


def model_key(model: Mapping[str, Any], decoder: Optional[str] = None, temperature: Optional[float] = None) -> str:
    ident = {k: model.get(k) for k in ("policy", "rules", "checkpoint_sha256")}
    if model.get("checkpoint"):
        ident["policy"] = "gen2"
    ident.update(decoder=decoder, temperature=temperature)
    return f"{_slug(model['label'])}_{_sha(ident, 10)}"


def record_base(playback_dir: Path, episode: Mapping[str, Any], model: Mapping[str, Any],
                decoder: Optional[str] = None, temperature: Optional[float] = None) -> Path:
    return Path(playback_dir) / episode_key(episode) / model_key(model, decoder, temperature)


# ==================================================================================================== 기록 형식
def save_record(base: Path, record: Mapping[str, Any]) -> Tuple[Path, Path]:
    """``<base>.json``(메타·요약)과 ``<base>.npz``(배열)를 원자적으로 쓴다."""
    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    meta = dict(record["meta"])
    meta["format"] = PLAYBACK_FORMAT
    npz, js = base.with_suffix(".npz"), base.with_suffix(".json")
    tmp_npz = base.with_name(base.name + ".tmp.npz")
    np.savez_compressed(tmp_npz, **{k: np.asarray(v) for k, v in record["arrays"].items()})
    os.replace(tmp_npz, npz)
    tmp_js = base.with_name(base.name + ".tmp.json")
    tmp_js.write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp_js, js)
    return js, npz


def load_record(base: Path) -> Optional[Dict[str, Any]]:
    """저장된 기록(없거나 형식이 다르면 None)."""
    base = Path(base)
    js, npz = base.with_suffix(".json"), base.with_suffix(".npz")
    if not (js.is_file() and npz.is_file()):
        return None
    meta = _read_json(js)
    if not meta or meta.get("format") != PLAYBACK_FORMAT:
        return None
    with np.load(npz, allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    return {"meta": meta, "arrays": arrays}


def list_records(playback_dir: Path, episode: Mapping[str, Any]) -> List[Dict[str, Any]]:
    d = Path(playback_dir) / episode_key(episode)
    out = []
    if d.is_dir():
        for js in sorted(d.glob("*.json")):
            if js.name.startswith("job_") or js.name.endswith(".tmp.json"):
                continue
            r = load_record(js.with_suffix(""))
            if r is not None:
                out.append(r)
    return out


# ==================================================================================================== 기록기
class Recorder:
    """``run_episode``에 넘길 정책 함수와 ``env.step``을 감싸 결정별 상태를 읽어 둔다(쓰지 않는다)."""

    def __init__(self, env, inner: Callable, *, frame_every: int, hooks: Sequence[Any] = ()) -> None:
        self.env, self.inner, self.frame_every, self.hooks = env, inner, max(1, int(frame_every)), list(hooks)
        n = int(env.num_agents)
        self.n = n
        self.pre: Dict[str, List[Any]] = {k: [] for k in ("positions", "active", "adjacency", "rate_bps",
                                                           "belief_cov")}
        self.post: Dict[str, List[Any]] = {k: [] for k in ("coverage", "invalid_goals", "collisions", "n_components",
                                                            "connected_pairs", "mean_rate_bps", "link_down_drops",
                                                            "distance_cells", "micro_steps")}
        self.actions: List[np.ndarray] = []
        self.goals: List[np.ndarray] = []
        self.frame_idx: List[int] = []
        self.frames: List[np.ndarray] = []
        self.overlays: Dict[str, Any] = {}
        self.hook_errors: List[str] = []
        self.hybrid_modes: List[np.ndarray] = []
        self._micro_pos: List[np.ndarray] = []
        self._micro_dec: List[int] = []
        self._micro_cov: List[float] = []
        self._discover_micro: Optional[np.ndarray] = None
        self._cur_decision: int = 0
        self._orig_step = env.step
        # [상호작용 기록] 고장 상태(결정 전), 누적 보낸 바이트·메시지(결정 뒤), 결정별 도착 메시지와 새 칸, 고장 사건, 규칙 사건.
        self.status: List[np.ndarray] = []
        self.pair_on = n <= PAIR_RECORD_MAX_N
        self.pair_bytes: List[np.ndarray] = []
        self.share_messages: List[int] = []
        self.deliv_msgs: List[np.ndarray] = []
        self.deliv_new: List[np.ndarray] = []
        self._cur_msgs: Optional[np.ndarray] = None
        self._cur_new: Optional[np.ndarray] = None
        self._wired_share: Any = None
        self.fault_events: List[Dict[str, Any]] = []
        self.rule_events = np.zeros((0, 6), np.int32)
        self.rule_kinds_other: List[str] = []

    # ---------------------------------------------------------------- 상태 읽기
    def _wire(self):
        w = getattr(self.env, "_gen3_wire_state", None)
        if w is None:
            return np.zeros((self.n, self.n), bool), np.zeros((self.n, self.n), np.float32)
        return np.asarray(w.adjacency, bool).copy(), np.asarray(w.rate_bps, np.float32).copy()

    def _beliefs(self):
        b = getattr(self.env, "beliefs", None)
        if b is None:
            return None
        return np.asarray(b)

    def _belief_cov(self, b) -> np.ndarray:
        if b is None:
            return np.full(self.n, np.nan, np.float32)
        mask = np.asarray(getattr(self.env, "evaluation_mask"), bool)
        total = float(getattr(self.env, "_free_space_total", max(1, int(mask.sum()))))
        return (((b == 1) & mask[None]).sum(axis=(1, 2)) / total).astype(np.float32)

    def _snapshot(self, info: Mapping[str, Any]) -> None:
        self.pre["positions"].append(np.asarray(self.env.agent_positions, np.int16).copy())
        act = info.get("agent_active") if info is not None else None
        self.pre["active"].append(np.ones(self.n, bool) if act is None else np.asarray(act, bool).copy())
        adj, rate = self._wire()
        self.pre["adjacency"].append(adj)
        self.pre["rate_bps"].append(rate)
        b = self._beliefs()
        self.pre["belief_cov"].append(self._belief_cov(b))
        sh = getattr(self.env, "_gen3_share", None)
        modes = getattr(sh, "mode", None)
        if isinstance(modes, list) and len(modes) == self.n:
            self.hybrid_modes.append(np.asarray([1 if m == "R" else 0 for m in modes], dtype=np.int8))
        st = getattr(self.env, "_status_array", None)
        if callable(st):
            try:
                self.status.append(np.asarray(st(), dtype=np.int8).copy())
            except Exception:  # noqa: BLE001 - 상태는 기록용, 읽지 못하면 건너뛴다
                pass
        return b

    def _wire_share(self) -> None:
        """[상호작용 기록] 이번 에피소드의 공유 정책 인스턴스(``reset``이 새로 만든다)의 ``on_delivered``를 감싸 도착한 지도
        메시지를 센다. 원래 함수를 같은 인자로 그대로 부르므로 믿음과 정책 기록은 바뀌지 않는다. 결정 전(재설정 중)에 도착한
        메시지는 세지 않는다."""
        sh = getattr(self.env, "_gen3_share", None)
        if sh is None or sh is self._wired_share or not self.pair_on:
            return
        orig = getattr(sh, "on_delivered", None)
        if not callable(orig):
            return
        rec = self

        def on_delivered(env, message, added):
            out = orig(env, message, added)
            try:
                if rec._cur_msgs is not None:
                    s, r, o = int(message.sender), int(message.receiver), int(message.origin)
                    rec._cur_msgs[s, r] += 1
                    rec._cur_new[o, r] += len(added)
            except Exception:  # noqa: BLE001 - 세기는 기록용
                pass
            return out

        sh.on_delivered = on_delivered
        self._wired_share = sh

    def _share_totals(self) -> Tuple[Optional[np.ndarray], Optional[int]]:
        sh = getattr(self.env, "_gen3_share", None)
        stats = getattr(sh, "stats", None)
        if stats is None:
            return None, None
        m = np.zeros((self.n, self.n), np.int64)
        for (i, j), v in dict(getattr(stats, "pair_bytes", {}) or {}).items():
            if 0 <= int(i) < self.n and 0 <= int(j) < self.n:
                m[int(i), int(j)] += int(v)
        return m, int(getattr(stats, "messages", 0) or 0)

    def _record_micro(self, decision: int) -> None:
        """마이크로스텝 직후 로봇 위치, 팀 누적 발견 시각(``discover_micro``), 탐색률을 읽기만 해 기록한다."""
        gm = getattr(self.env, "global_map", None)
        if gm is None:
            return
        gm_arr = np.asarray(gm)
        if self._discover_micro is None:
            self._discover_micro = np.full(gm_arr.shape, -1, dtype=np.int32)
        m = len(self._micro_pos)
        newly = (gm_arr != 0) & (self._discover_micro < 0)
        self._discover_micro[newly] = m
        self._micro_pos.append(np.asarray(self.env.agent_positions, np.int16).copy())
        self._micro_dec.append(int(decision))
        mask = getattr(self.env, "evaluation_mask", None)
        total = float(getattr(self.env, "_free_space_total", 0))
        if mask is not None and total > 0:
            cov = float(np.count_nonzero((gm_arr == 1) & np.asarray(mask, bool)) / total)
        else:
            cov = float("nan")
        self._micro_cov.append(cov)

    def on_micro(self, env, micro: int) -> None:
        """``CoordinatedEnv.frame_hook`` 콜백(이동·센싱 직후 매 마이크로스텝 호출, 상태 변경 없음)."""
        self._record_micro(self._cur_decision)

    def _frame(self, t: int, b, obs=None, info=None) -> None:
        if b is None:
            return
        self.frame_idx.append(int(t))
        self.frames.append(np.minimum((b != 0).sum(axis=0), 255).astype(np.uint8))
        for hook in self.hooks:
            try:
                out = hook(self.env, obs, info)
                if out:
                    self.overlays.setdefault(str(t), []).append(out)
            except Exception as exc:  # noqa: BLE001
                self.hook_errors.append(f"{type(exc).__name__}: {exc}")

    # ---------------------------------------------------------------- 감싼 호출
    def policy(self, env, obs, info) -> np.ndarray:
        t = len(self.actions)
        if t == 0 and not self._micro_pos:
            self._record_micro(0)
        self._wire_share()
        b = self._snapshot(info)
        if t % self.frame_every == 0:
            self._frame(t, b, obs, info)
        flat = np.asarray(self.inner(env, obs, info), dtype=np.int64)
        self.actions.append(flat.copy())
        try:
            goal_xy, _mf, decoded = env._decode_actions(flat)
            g = np.asarray(goal_xy, np.int16).copy()
            g[~np.asarray(decoded, bool)] = -1
        except Exception:  # noqa: BLE001 - 목표 칸 복원은 기록용, 실패하면 -1
            g = np.full((self.n, 2), -1, np.int16)
        self.goals.append(g)
        self._cur_decision = t + 1
        return flat

    def step(self, actions):
        if self.pair_on:
            self._cur_msgs = np.zeros((self.n, self.n), np.int32)
            self._cur_new = np.zeros((self.n, self.n), np.int32)
        obs, reward, terminated, truncated, info = self._orig_step(actions)
        t = len(self.post["coverage"])                       # 이 결정의 번호(0부터)
        for e in info.get("fault_events") or ():
            self.fault_events.append(dict(e, decision=t))
        if self.pair_on:
            pb, msgs = self._share_totals()
            if pb is not None:
                self.pair_bytes.append(pb)
                self.share_messages.append(msgs)
            self.deliv_msgs.append(self._cur_msgs)
            self.deliv_new.append(self._cur_new)
            self._cur_msgs = self._cur_new = None
        g = info.get("gen2") or {}
        link = g.get("link") or {}
        travel = g.get("travel") or {}
        self.post["coverage"].append(float(info.get("coverage", np.nan)))
        self.post["invalid_goals"].append(int(info.get("invalid_goals", 0)))
        self.post["collisions"].append(int(info.get("collisions", 0)))
        self.post["n_components"].append(int(link.get("components", 0)))
        self.post["connected_pairs"].append(int(link.get("connected_pairs", 0)))
        self.post["mean_rate_bps"].append(float(link.get("mean_rate_bps", 0.0)))
        self.post["link_down_drops"].append(int(link.get("link_down_drops", 0)))
        d = travel.get("distance_cells")
        self.post["distance_cells"].append(np.asarray(d if d is not None else np.zeros(self.n), np.float32))
        self.post["micro_steps"].append(int(g.get("micro_steps", 0)))
        self._last_obs, self._last_info = obs, info
        return obs, reward, terminated, truncated, info

    def finish(self) -> None:
        info = getattr(self, "_last_info", {}) or {}
        b = self._snapshot(info)
        t = len(self.actions)
        if not self.frame_idx or self.frame_idx[-1] != t:
            self._frame(t, b, getattr(self, "_last_obs", None), info)
        self._collect_rule_events()

    def _collect_rule_events(self) -> None:
        """[상호작용 기록] ``env.event_log``(규칙 A·B 사건)를 정수 배열 ``(k, 6)``로 옮긴다. 열은 결정 번호(0부터, 사건의
        ``step`` - 1), 결정 안 마이크로스텝, 종류 코드(:data:`RULE_EVENT_CODES`), 로봇 a, 로봇 b, 중계 필요(0/1)다."""
        log = getattr(self.env, "event_log", None) or []
        rows = []
        for e in log:
            try:
                kind = str(e.get("kind"))
                code = RULE_EVENT_CODES.get(kind, RULE_EVENT_OTHER)
                if code == RULE_EVENT_OTHER and kind not in self.rule_kinds_other:
                    self.rule_kinds_other.append(kind)
                rows.append((int(e["step"]) - 1, int(e.get("micro", -1)), code, int(e["a"]), int(e["b"]),
                             int(bool(e.get("relay")))))
            except (KeyError, TypeError, ValueError):
                continue
        self.rule_events = np.asarray(rows, np.int32).reshape(-1, 6)

    def arrays(self) -> Dict[str, np.ndarray]:
        n = self.n
        out = {"positions": np.stack(self.pre["positions"]), "active": np.stack(self.pre["active"]),
               "adjacency": np.stack(self.pre["adjacency"]), "rate_bps": np.stack(self.pre["rate_bps"]),
               "belief_cov": np.stack(self.pre["belief_cov"]),
               "actions": np.stack(self.actions).astype(np.int32) if self.actions else np.zeros((0, n), np.int32),
               "goals": np.stack(self.goals) if self.goals else np.zeros((0, n, 2), np.int16),
               "frame_idx": np.asarray(self.frame_idx, np.int32),
               "frames": np.stack(self.frames) if self.frames else np.zeros((0, 1, 1), np.uint8)}
        for k, v in self.post.items():
            if k == "distance_cells":
                out[k] = np.stack(v).astype(np.float32) if v else np.zeros((0, n), np.float32)
            else:
                out[k] = np.asarray(v, np.float32 if k in ("coverage", "mean_rate_bps") else np.int32)
        if self.hybrid_modes:
            out["hybrid_mode"] = np.stack(self.hybrid_modes)
        if len(self._micro_pos) > 1 and self._discover_micro is not None:
            out["micro_positions"] = np.stack(self._micro_pos).astype(np.int16)
            out["micro_decision"] = np.asarray(self._micro_dec, dtype=np.int32)
            out["micro_coverage"] = np.asarray(self._micro_cov, dtype=np.float32)
            out["discover_micro"] = self._discover_micro.astype(np.int32)
        # [상호작용 기록] 규칙 사건은 늘 넣는다(없으면 (0, 6)). 나머지는 읽을 수 있었을 때만.
        out["rule_events"] = np.asarray(self.rule_events, np.int32).reshape(-1, 6)
        if self.status and len(self.status) == len(self.pre["positions"]):
            out["status"] = np.stack(self.status).astype(np.int8)
        if self.pair_on and self.pair_bytes and len(self.pair_bytes) == len(self.actions):
            out["pair_bytes"] = np.stack(self.pair_bytes).astype(np.int64)
            out["share_messages"] = np.asarray(self.share_messages, np.int64)
        if self.pair_on and self.deliv_msgs and len(self.deliv_msgs) == len(self.actions):
            out["deliv_msgs"] = np.stack(self.deliv_msgs).astype(np.int32)
            out["deliv_new"] = np.stack(self.deliv_new).astype(np.int32)
        return out


def visual_hooks(setup: Mapping[str, Any]) -> List[Callable]:
    """학습된 정책의 방법 모듈이 ``describe_visual(env, obs, info)``(선택 훅)를 주면 그 목록. 없으면 빈 목록."""
    bundle = setup.get("bundle")
    if bundle is None:
        return []
    hooks = []
    for _slot, module in bundle.all_modules():
        fn = getattr(module, "describe_visual", None)
        if callable(fn):
            hooks.append(fn)
    return hooks


# ==================================================================================================== 에피소드 실행
def run_playback(root: Path, model: Mapping[str, Any], episode: Mapping[str, Any], *, decoder: Optional[str] = None,
                 temperature: Optional[float] = None, allow_manifest_mismatch: bool = False,
                 preflight_report: Any = None) -> Dict[str, Any]:
    """모델 하나로 에피소드 하나를 돌려 재생 기록(메타 + 배열)을 돌려준다. 파일은 쓰지 않는다.

    [F6 X6-03] ``preflight_report``(:func:`playback_preflight` 결과)가 통과·최신이 아니면 거부한다(커널 재생 포함).

    [F4] ``allow_manifest_mismatch``(기본 False): 학습 체크포인트의 저장 manifest(지도 내용·링크 조건·소스)가 지금과 달라도
    재생한다(``eval_suite.policy_setup(..., allow_manifest_mismatch=True)``, 노트북 11·13과 같은 스위치). 기준선에는 영향이 없다.
    켠 사실과 하네스가 기록한 차이(``policy_meta.run_manifest_mismatch``)는 기록 메타에 남는다."""
    _check_playback(preflight_report, "재생")
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.experiment.levels import get_condition, protocol_config
    root = Path(root)
    h = load_harness(root)
    split = episode["split"]
    unlock = check_split(root, split, episode.get("unlock_record"))
    cond = get_condition(episode["condition"], episode.get("custom_conditions") or None)
    if cond.info_structure != "I0":
        raise NotebookToolError("Gen3Env는 정보 구조 I0만 구현한다. I0 조건을 고른다.")
    suite_dir = Path(episode["suite_dir"]) if episode.get("suite_dir") else h._default_suite()
    suite = h.Suite(suite_dir, split, int(episode.get("map_profile", 16)), None)
    map_id = episode["map_id"]
    if map_id not in suite.ids:
        raise NotebookToolError(f"지도 {map_id}가 {split}에 없다.")
    loaded = suite.load(map_id)
    args = h.make_parser().parse_args(
        ["--split", split, "--policy", "r0_nearest", "--seeds", str(int(episode["seed"])),
         "--agents", str(int(episode["n_robots"])), "--horizon", str(int(episode["max_decisions"])),
         "--target-coverage", str(float(episode.get("target_coverage", 0.95))),
         "--link-profile", cond.profile, "--protocol", cond.protocol, "--encoding", cond.encoding])
    if allow_manifest_mismatch:                          # 켤 때만 키워드를 넘긴다(기본 동작과 가짜 하네스 서명 불변)
        setup = h.policy_setup(model["policy"], allow_manifest_mismatch=True)
    else:
        setup = h.policy_setup(model["policy"])
    kw = h.env_kwargs(args, setup, loaded.metadata)
    if cond.share != "all_pairs":
        from sim2d_gen3.share import requires_raw_obs
        share_opts = dict(cond.share_options)
        kw = dict(kw, share_policy=cond.share, share_options=share_opts)
        if requires_raw_obs(cond.share, share_opts):
            kw["raw_obs"] = True
    t0 = time.time()
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**rules_kwargs(h, model["rules"])),
                  link_profile=cond.profile, protocol=protocol_config(cond), link_seed_salt=h.map_salt(map_id), **kw)
    sched = [tuple(e) for e in (episode.get("fault_schedule") or [])]
    try:
        policy = h.policy_runtime(setup, env)
        used_decoder = setup["meta"].get("read") if model["kind"] == "gen2" else "deterministic"
        if model["kind"] == "gen2" and (decoder is not None or temperature is not None):
            from sim2d_gen3.learn.evaluate import PolicyActor
            cfg = setup["cfg"]
            dec = decoder or cfg.eval["decoder"]
            temp = temperature if temperature is not None else cfg.eval.get("temperature")
            policy = PolicyActor(setup["policy"], setup["bundle"], decoder=dec, temperature=temp)
            used_decoder = dec + ("" if dec == "argmax" else f" T={temp}")
        hooks = visual_hooks(setup)
        rec = Recorder(env, policy, frame_every=int(episode["frame_every"]), hooks=hooks)
        prev_hook = getattr(env, "frame_hook", None)
        env.step = rec.step
        env.frame_hook = rec.on_micro
        try:
            if sched:                                    # 고장 일정이 있을 때만 키워드를 넘긴다(가짜 하네스 서명 불변)
                result = h.run_episode(env, rec.policy, seed=int(episode["seed"]), horizon=int(episode["max_decisions"]),
                                       reset_options={"gen2": {"fault_schedule": sched}})
            else:
                result = h.run_episode(env, rec.policy, seed=int(episode["seed"]),
                                       horizon=int(episode["max_decisions"]))
        finally:
            try:
                del env.step
            except AttributeError:
                pass
            env.frame_hook = prev_hook
        rec.finish()
        gt = np.asarray(env.gt_map, np.int8).copy()
        meta = {"model": dict(model), "episode": {k: v for k, v in episode.items()}, "condition": cond.as_dict(),
                "map": {"id": map_id, "family": loaded.metadata.get("family"), "shape_hw": list(gt.shape),
                        "sha256": loaded.metadata.get("sha256") or loaded.metadata.get("prepared_sha256")},
                "unlock": unlock, "decoder": used_decoder, "policy_meta": h._jsonable(setup["meta"]),
                "info_class": model.get("info_class"), "result": h._jsonable(result),
                "cell_size_m": float(env.link_profile.cell_size_m), "num_agents": int(env.num_agents),
                "visual_hooks": len(hooks), "hook_errors": rec.hook_errors[:20], "overlays": rec.overlays,
                "pairing_note": PAIRING_NOTE, "link_notice": LINK_NOTICE, "wall_seconds": time.time() - t0,
                "allow_manifest_mismatch": bool(allow_manifest_mismatch),
                "fault_schedule": [list(e) for e in sched], "fault_events": rec.fault_events,
                "rule_event_codes": dict(RULE_EVENT_CODES), "rule_kinds_other": list(rec.rule_kinds_other),
                "rules_config": rules_kwargs(h, model["rules"]),
                "created_at": datetime.now().isoformat(timespec="seconds")}
        arrays = rec.arrays()
        arrays["gt_map"] = gt
        return {"meta": meta, "arrays": arrays}
    finally:
        env.close()


def get_or_run(root: Path, playback_dir: Path, model: Mapping[str, Any], episode: Mapping[str, Any], *,
               run: bool, rerun: bool = False, decoder: Optional[str] = None,
               temperature: Optional[float] = None,
               allow_manifest_mismatch: bool = False,
               preflight_report: Any = None) -> Tuple[Optional[Dict[str, Any]], str]:
    """캐시 우선: 같은 설정의 기록이 있으면 읽고, 없으면 ``run=True``일 때만 돌려 저장한다. (기록, '재사용'|'새로 실행'|'없음').

    [F6 X6-03] 실제로 돌릴 때(기록 없음 또는 ``rerun``)는 ``preflight_report``가 통과·최신이어야 한다(아니면 거부)."""
    base = record_base(playback_dir, episode, model, decoder, temperature)
    if not rerun:
        r = load_record(base)
        if r is not None:
            return r, "재사용"
    if not run:
        return None, "없음"
    _check_playback(preflight_report, "재생")
    if allow_manifest_mismatch:
        r = run_playback(root, model, episode, decoder=decoder, temperature=temperature, allow_manifest_mismatch=True,
                         preflight_report=preflight_report)
    else:
        r = run_playback(root, model, episode, decoder=decoder, temperature=temperature,
                         preflight_report=preflight_report)
    save_record(base, r)
    return r, "새로 실행"


# ==================================================================================================== 독립 프로세스 작업
def write_job(playback_dir: Path, root: Path, episode: Mapping[str, Any], models: Sequence[Mapping[str, Any]], *,
              decoder: Optional[str] = None, temperature: Optional[float] = None, rerun: bool = False,
              allow_manifest_mismatch: bool = False) -> Path:
    """[F4] ``allow_manifest_mismatch``는 작업 파일에 남고 독립 프로세스 재생(``run_job``)에 넘어간다(기본 False: 거부)."""
    d = Path(playback_dir) / episode_key(episode)
    d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job = {"format": JOB_FORMAT, "root": str(Path(root).resolve()), "playback_dir": str(Path(playback_dir).resolve()),
           "episode": dict(episode), "models": [dict(m) for m in models], "decoder": decoder,
           "temperature": temperature, "rerun": bool(rerun), "created_at": stamp,
           "allow_manifest_mismatch": bool(allow_manifest_mismatch)}
    path = d / f"job_{stamp}.json"
    path.write_text(json.dumps(job, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return path


def _progress_path(job_path: Path) -> Path:
    return Path(job_path).with_name(Path(job_path).stem + ".progress.json")


def _write_progress(job_path: Path, data: Mapping[str, Any]) -> None:
    p = _progress_path(job_path)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def run_job(job_path: Path) -> Dict[str, Any]:
    """작업 파일의 모델을 차례로 재생해 기록을 저장한다. 모델 하나가 끝날 때마다 진행 파일을 갱신한다(재접속 가능)."""
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    if job.get("format") != JOB_FORMAT:
        raise ValueError("not a playback job file")
    pf = job.get("preflight") or {}
    if pf.get("ok") is not True:                     # [F6 X6-03] start_job이 점검 통과를 기록한 작업만 돈다
        raise NotebookToolError("재생 작업 파일에 통과한 시작 전 점검 기록이 없다. 노트북 12 4절 시작 셀(start_job)로 시작한다.")
    prog = {"state": "RUNNING", "pid": os.getpid(), "started_at": datetime.now().isoformat(timespec="seconds"),
            "done": [], "current": None, "total": len(job["models"])}
    _write_progress(job_path, prog)
    try:
        for m in job["models"]:
            prog["current"] = m["label"]
            _write_progress(job_path, prog)
            t0 = time.time()
            _r, how = get_or_run(Path(job["root"]), Path(job["playback_dir"]), m, job["episode"], run=True,
                                 rerun=bool(job.get("rerun")), decoder=job.get("decoder"),
                                 temperature=job.get("temperature"),
                                 allow_manifest_mismatch=bool(job.get("allow_manifest_mismatch", False)),
                                 preflight_report=_PARENT_CHECKED)
            prog["done"].append({"model": m["label"], "result": how, "seconds": round(time.time() - t0, 1)})
            print(f"[playback] {m['label']}: {how} ({time.time() - t0:.1f}s)", flush=True)
        prog.update(state="COMPLETED", current=None, finished_at=datetime.now().isoformat(timespec="seconds"))
    except BaseException as exc:  # noqa: BLE001
        prog.update(state="FAILED", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-3000:],
                    finished_at=datetime.now().isoformat(timespec="seconds"))
        _write_progress(job_path, prog)
        raise
    _write_progress(job_path, prog)
    return prog


def job_status(playback_dir: Path, episode: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """이 에피소드 설정의 작업들과 진행(최근 순)."""
    from .train import pid_alive
    d = Path(playback_dir) / episode_key(episode)
    rows = []
    if not d.is_dir():
        return rows
    for jp in sorted(d.glob("job_*.json"), reverse=True):
        if jp.name.endswith(".progress.json"):
            continue
        prog = _read_json(_progress_path(jp)) or {}
        launch = _read_json(jp.with_name(jp.stem + ".launch.json")) or {}
        state = prog.get("state") or ("시작 대기" if launch else "기록 없음")
        alive = pid_alive(launch.get("pid"), launch.get("create_time")) if launch else False
        if state == "RUNNING" and not alive:
            state = "중단(비정상 종료)"
        rows.append({"작업": jp.name, "상태": state, "진행": f"{len(prog.get('done', []))}/{prog.get('total', '-')}",
                     "현재 모델": prog.get("current") or "-", "pid": launch.get("pid", "-"),
                     "오류": (prog.get("error") or "-")[:200], "_alive": alive, "_log": launch.get("stdout_log")})
    return rows


def start_job(job_path: Path, *, enabled: bool, root: Path, python: Optional[str] = None,
              preflight_report: Any = None) -> Dict[str, Any]:
    """재생 작업을 독립 프로세스로 시작한다(``python -m sim2d_gen3.nbtools.simulate --job <파일>``).

    [F6 X6-03] ``preflight_report``(:func:`playback_preflight`)가 통과·최신이 아니면 거부한다(셀이 점검을 빠뜨려도 막는다).
    점검 결과(통과, 시각, 필요 커밋, 강제로 넘긴 미확인 점검)는 작업 파일 ``preflight``와 시작 기록에 남고, 독립 작업
    (:func:`run_job`)은 이 기록이 없으면 돌지 않는다. 시작 직전에 같은 폴더의 살아 있는 재생 작업을 다시 세어 한도를
    넘으면 시작하지 않는다."""
    from .train import child_env, launch_detached, require_preflight
    if not enabled:
        return {"결과": "시작 안 함(스위치 꺼짐)"}
    forced = require_preflight(preflight_report, n=1, what="재생 시작", purpose="playback")
    job_path = Path(job_path)
    job = json.loads(job_path.read_text(encoding="utf-8"))
    alive = running_playback_jobs(Path(job.get("playback_dir") or job_path.parent.parent))
    if len(alive) >= PLAYBACK_MAX_PARALLEL:
        return {"결과": f"거부: 재생 작업이 이미 돌고 있다(pid {alive[0].get('pid')}, 한도 {PLAYBACK_MAX_PARALLEL})"}
    job["preflight"] = {"ok": True, "checked_at": getattr(preflight_report, "checked_at", None),
                        "need_commit_gb": getattr(preflight_report, "need_commit_gb", None), "forced_unchecked": forced}
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    log_path = job_path.with_name(job_path.stem + ".out")
    cmd = [python or sys.executable, "-m", "sim2d_gen3.nbtools.simulate", "--job", str(job_path)]
    proc = launch_detached(cmd, cwd=Path(root), log_path=log_path, env=child_env())
    launch = {"pid": proc["pid"], "create_time": proc["create_time"], "cmd": cmd, "stdout_log": str(log_path),
              "started_at": datetime.now().isoformat(timespec="seconds"), "forced_unchecked": forced}
    job_path.with_name(job_path.stem + ".launch.json").write_text(json.dumps(launch, ensure_ascii=False, indent=1),
                                                                   encoding="utf-8")
    out = {"결과": "시작함", "pid": proc["pid"], "작업": job_path.name, "표준 출력": str(log_path)}
    if forced:
        out["강제 시작(확인하지 못한 점검)"] = "; ".join(forced)
    return out


# ==================================================================================================== 요약 표
def _fmt(v: Any, nd: int = 3) -> Any:
    if v is None:
        return "-"
    if isinstance(v, float):
        return round(v, nd) if math.isfinite(v) else "-"
    return v


def summary_rows(records: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """한눈에 비교 표(단일 에피소드, 동작 확인용)."""
    rows = []
    for r in records:
        m, res = r["meta"], r["meta"]["result"]
        g = res.get("gen2") or {}
        tr = g.get("transport") or {}
        H = int(m["episode"]["max_decisions"])
        d95 = f"검열(>{H})" if res.get("censored") else res.get("d95")
        rows.append({"모델": m["model"]["label"], "정보 등급": m.get("info_class"), "디코더": m.get("decoder"),
                     "D95": d95, "성공": "예" if not res.get("censored") else "아니오", "결정 수": res.get("steps"),
                     "마지막 탐색률": _fmt(res.get("coverage")),
                     "이동 거리(m)": _fmt((g.get("travel") or {}).get("distance_m_total"), 1),
                     "겹침 비율": _fmt(g.get("overlap_ratio")), "충돌": res.get("collisions"),
                     "무효 목표": res.get("invalid_goals"),
                     "전달 응용 바이트": tr.get("app_bytes_delivered", "-"),
                     "평균 지연(s)": _fmt(tr.get("latency_mean_s")), "평균 성분 수": _fmt(g.get("mean_components"), 2),
                     "실행 시간(s)": _fmt(m.get("wall_seconds"), 1)})
    return rows


# ==================================================================================================== 장면 진단
def _segments(flag: np.ndarray, min_len: int = 1) -> List[Tuple[int, int]]:
    """참인 구간 [시작, 끝) 목록(길이 ``min_len`` 이상)."""
    out, start = [], None
    for i, v in enumerate(list(np.asarray(flag, bool)) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i))
            start = None
    return out


def diagnose(record: Mapping[str, Any], *, near_radius: int = 2, stuck_window: int = 15, stuck_cells: float = 3.0,
             gap_threshold: float = 0.10, min_len: int = 3) -> Dict[str, Any]:
    """저장된 재생 기록에서만 계산하는 장면 진단(환경을 다시 부르지 않는다).

    * 같은 목표 겹침: 결정마다 다른 활성 로봇과 목표 칸이 같은 로봇 수, 체비쇼프 거리 ``near_radius`` 안인 로봇 수.
    * 막힌 이동: 활성 로봇이 목표가 제자리가 아닌데 그 결정에서 0칸 움직인 경우.
    * 맴돌기(고착): ``stuck_window`` 결정 동안 순 변위가 ``stuck_cells`` 칸 이하인 활성 로봇 구간.
    * 링크 단절: 통신 성분 수가 1보다 큰 결정 구간과 성분 수가 바뀐 횟수.
    * 지도 정보 늦게 도착: 팀 전체 탐색률 - 로봇 믿음 탐색률 평균이 ``gap_threshold`` 이상인 구간(정보가 팀에 퍼지지 않음).
    """
    a = record["arrays"]
    goals = np.asarray(a["goals"], np.int64)
    pos = np.asarray(a["positions"], np.int64)
    active = np.asarray(a["active"], bool)
    T = goals.shape[0]
    n = goals.shape[1] if T else pos.shape[1]
    same = np.zeros(T, np.int32)
    near = np.zeros(T, np.int32)
    for t in range(T):
        act = active[t] & (goals[t, :, 0] >= 0)
        idx = np.flatnonzero(act)
        if idx.size < 2:
            continue
        g = goals[t, idx]
        dx = np.abs(g[:, None, 0] - g[None, :, 0])
        dy = np.abs(g[:, None, 1] - g[None, :, 1])
        np.fill_diagonal(dx, 10 ** 6)
        eq = (dx == 0) & (dy == 0)
        cheb = np.maximum(dx, dy)
        same[t] = int(eq.any(axis=1).sum())
        near[t] = int((cheb <= int(near_radius)).any(axis=1).sum())
    dist = np.asarray(a["distance_cells"], np.float64) if T else np.zeros((0, n))
    at_goal = (goals[:, :, 0] == pos[:T, :, 0]) & (goals[:, :, 1] == pos[:T, :, 1]) if T else np.zeros((0, n), bool)
    blocked = active[:T] & (goals[:, :, 0] >= 0) & ~at_goal & (dist <= 0.0) if T else np.zeros((0, n), bool)
    stuck_segments = []
    W = int(stuck_window)
    if T >= W:
        disp = np.linalg.norm(pos[W:T + 1] - pos[:T + 1 - W], axis=2)          # [T+1-W, n]
        act_w = np.ones_like(disp, bool)
        for k in range(W + 1):
            act_w &= active[k:k + disp.shape[0]]
        stuck = (disp <= float(stuck_cells)) & act_w
        for r in range(n):
            for s, e in _segments(stuck[:, r], 1):
                stuck_segments.append({"로봇": r, "시작": s, "끝": e + W, "길이": e + W - s})
    comps = np.asarray(a["n_components"], np.int64)
    split_flag = comps > 1
    changes = int((np.diff(comps) != 0).sum()) if comps.size > 1 else 0
    cov = np.asarray(a["coverage"], np.float64)
    bel = np.asarray(a["belief_cov"], np.float64)
    bel_mean_post = np.nanmean(bel[1:T + 1], axis=1) if T else np.zeros(0)
    gap = cov - bel_mean_post if T else np.zeros(0)
    late = gap >= float(gap_threshold)
    seg = {"same_goal": _segments(same > 0, min_len), "disconnected": _segments(split_flag, min_len),
           "late_info": _segments(late, min_len), "blocked": _segments(blocked.any(axis=1), min_len)}
    summary = {"결정 수": T, "같은 목표 결정 비율": float((same > 0).mean()) if T else 0.0,
               "같은 목표 로봇-결정": int(same.sum()), f"근접 목표(≤{near_radius}칸) 로봇-결정": int(near.sum()),
               "막힌 이동 로봇-결정": int(blocked.sum()), "충돌 합": int(np.asarray(a["collisions"]).sum()),
               "고착 구간 수": len(stuck_segments), "고착 로봇 수": len({s["로봇"] for s in stuck_segments}),
               "링크 단절 결정 비율": float(split_flag.mean()) if T else 0.0, "최대 성분 수": int(comps.max()) if T else 0,
               "성분 수 변화 횟수": changes, "정보 지연 결정 비율": float(late.mean()) if T else 0.0,
               "최대 정보 격차": float(gap.max()) if T else 0.0}
    return {"series": {"same_goal": same, "near_goal": near, "blocked": blocked.sum(axis=1) if T else np.zeros(0),
                       "components": comps, "info_gap": gap, "coverage": cov, "belief_mean": bel_mean_post},
            "segments": seg, "stuck": stuck_segments, "summary": summary,
            "params": {"near_radius": near_radius, "stuck_window": W, "stuck_cells": stuck_cells,
                       "gap_threshold": gap_threshold, "min_len": min_len}}


def diagnosis_rows(records: Sequence[Mapping[str, Any]], diags: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for r, d in zip(records, diags):
        s = d["summary"]
        row = {"모델": r["meta"]["model"]["label"]}
        for k, v in s.items():
            row[k] = round(v, 3) if isinstance(v, float) else v
        rows.append(row)
    return rows


def segment_rows(record: Mapping[str, Any], diag: Mapping[str, Any], limit: int = 12) -> List[Dict[str, Any]]:
    ko = {"same_goal": "같은 목표 겹침", "disconnected": "링크 단절(성분 > 1)", "late_info": "지도 정보 늦게 도착",
          "blocked": "막힌 이동"}
    rows = []
    for k, segs in diag["segments"].items():
        for s, e in sorted(segs, key=lambda x: x[0] - x[1])[:limit]:
            rows.append({"모델": record["meta"]["model"]["label"], "구간 종류": ko[k], "시작 결정": s, "끝 결정": e,
                         "길이": e - s})
    for s in sorted(diag["stuck"], key=lambda x: -x["길이"])[:limit]:
        rows.append({"모델": record["meta"]["model"]["label"], "구간 종류": f"맴돌기(로봇 {s['로봇']})",
                     "시작 결정": s["시작"], "끝 결정": s["끝"], "길이": s["길이"]})
    return rows


# ==================================================================================================== 그림
def _background(ax, gt: np.ndarray) -> None:
    img = np.where(np.asarray(gt) == -1, 0.2, 0.97)
    ax.imshow(img, cmap="gray", vmin=0, vmax=1, origin="lower", interpolation="nearest")
    ax.set_xticks([])
    ax.set_yticks([])


def _robot_colors(n: int):
    import matplotlib
    cmap = matplotlib.colormaps.get_cmap(ROBOT_CMAP)
    return [cmap(i % 20) for i in range(n)]


def _paths(ax, pos: np.ndarray, colors, upto: Optional[int] = None, tail: Optional[int] = None) -> None:
    T1 = pos.shape[0] if upto is None else upto + 1
    start = 0 if tail is None else max(0, T1 - tail)
    for r in range(pos.shape[1]):
        ax.plot(pos[start:T1, r, 0], pos[start:T1, r, 1], "-", color=colors[r], lw=0.9, alpha=0.85)


def _title(record: Mapping[str, Any]) -> str:
    m, res = record["meta"], record["meta"]["result"]
    H = int(m["episode"]["max_decisions"])
    d95 = f"검열(>{H})" if res.get("censored") else f"D95 {res.get('d95')}"
    return f"{m['model']['label']} [{m.get('info_class')}] {d95}"


def scene_figure(record: Mapping[str, Any], diag: Optional[Mapping[str, Any]] = None):
    """1x3: (a) 지도·경로, (b) 탐색률 곡선(팀·믿음 평균·최소), (c) 링크 그래프 성분 수. 진단을 주면 구간을 칠한다."""
    import matplotlib.pyplot as plt
    a = record["arrays"]
    pos = np.asarray(a["positions"])
    n = pos.shape[1]
    colors = _robot_colors(n)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2), layout="constrained",
                             gridspec_kw={"width_ratios": [1.45, 1, 1]})
    ax = axes[0]
    _background(ax, a["gt_map"])
    if a["frames"].shape[0]:
        known = a["frames"][-1].astype(float) / max(1, n)
        ax.imshow(np.ma.masked_where(known <= 0, known), cmap="Blues", alpha=0.35, vmin=0, vmax=1, origin="lower")
    _paths(ax, pos, colors)
    ax.scatter(pos[0, :, 0], pos[0, :, 1], s=14, c=colors, marker="o", edgecolors="k", linewidths=0.4, label="시작")
    ax.scatter(pos[-1, :, 0], pos[-1, :, 1], s=18, c=colors, marker="s", edgecolors="k", linewidths=0.4, label="끝")
    ax.set_title(_title(record), fontsize=9)
    ax.legend(loc="upper right", fontsize=7)
    T = a["coverage"].shape[0]
    x = np.arange(1, T + 1)
    ax = axes[1]
    ax.plot(x, a["coverage"], color="k", lw=1.4, label="팀 전체(지도 합)")
    bel = np.asarray(a["belief_cov"], float)[1:T + 1]
    if bel.size:
        ax.plot(x, np.nanmean(bel, axis=1), color="#1f77b4", lw=1.1, label="로봇 믿음 평균")
        ax.plot(x, np.nanmin(bel, axis=1), color="#1f77b4", lw=0.8, ls="--", label="로봇 믿음 최소")
    ax.axhline(0.95, color="#c0504d", lw=0.8, ls=":")
    res = record["meta"]["result"]
    if not res.get("censored"):
        ax.axvline(res.get("d95"), color="#c0504d", lw=0.8)
    ax.set_xlabel("결정")
    ax.set_ylabel("탐색률")
    ax.set_title("탐색률(빨간 점선 0.95, 실선 D95)", fontsize=9)
    ax.legend(fontsize=7)
    ax = axes[2]
    ax.step(x, a["n_components"], where="post", color="#9467bd", lw=1.1, label="통신 성분 수")
    ax.set_xlabel("결정")
    ax.set_ylabel("성분 수")
    ax.set_title("링크 그래프 성분 수(1이면 모두 연결)", fontsize=9)
    if diag is not None:
        for s, e in diag["segments"]["late_info"]:
            axes[1].axvspan(s + 1, e + 1, color="#e3b448", alpha=0.25, lw=0)
        for s, e in diag["segments"]["disconnected"]:
            ax.axvspan(s + 1, e + 1, color="#c0504d", alpha=0.12, lw=0)
    return fig


def diagnosis_figure(record: Mapping[str, Any], diag: Mapping[str, Any]):
    """진단 시계열 4칸: 같은 목표, 막힌 이동, 성분 수, 정보 격차(문턱 점선). 구간은 칠한다."""
    import matplotlib.pyplot as plt
    s = diag["series"]
    T = len(s["components"])
    x = np.arange(1, T + 1)
    fig, axes = plt.subplots(4, 1, figsize=(10, 6.4), sharex=True, layout="constrained")
    items = [("same_goal", "같은 목표 로봇 수", "#d62728"), ("blocked", "막힌 이동 로봇 수", "#8c564b"),
             ("components", "통신 성분 수", "#9467bd"), ("info_gap", "팀 - 믿음 평균 탐색률", "#e3b448")]
    segkey = {"same_goal": "same_goal", "blocked": "blocked", "components": "disconnected", "info_gap": "late_info"}
    for ax, (k, title, color) in zip(axes, items):
        ax.plot(x, s[k], color=color, lw=1.0)
        for a0, a1 in diag["segments"][segkey[k]]:
            ax.axvspan(a0 + 1, a1 + 1, color=color, alpha=0.15, lw=0)
        ax.set_ylabel(title, fontsize=8)
    axes[3].axhline(diag["params"]["gap_threshold"], color="k", ls=":", lw=0.8)
    axes[3].set_xlabel("결정")
    axes[0].set_title(f"장면 진단: {record['meta']['model']['label']}", fontsize=9)
    return fig


def comparison_board(records: Sequence[Mapping[str, Any]], max_cols: int = 4):
    """모델들을 나란히: 위는 지도·경로, 아래는 탐색률 곡선(모든 모델 겹침)."""
    import matplotlib.pyplot as plt
    k = len(records)
    if k == 0:
        fig, ax = plt.subplots(figsize=(5, 2))
        ax.text(0.5, 0.5, "비교할 기록이 없다", ha="center", va="center")
        ax.axis("off")
        return fig
    cols = min(max_cols, k)
    rows = int(math.ceil(k / cols))
    fig = plt.figure(figsize=(3.9 * cols, 2.9 * rows + 2.6), layout="constrained")
    gs = fig.add_gridspec(rows + 1, cols, height_ratios=[1] * rows + [0.9])
    for i, r in enumerate(records):
        ax = fig.add_subplot(gs[i // cols, i % cols])
        a = r["arrays"]
        pos = np.asarray(a["positions"])
        _background(ax, a["gt_map"])
        _paths(ax, pos, _robot_colors(pos.shape[1]))
        ax.scatter(pos[-1, :, 0], pos[-1, :, 1], s=10, c=_robot_colors(pos.shape[1]), marker="s", edgecolors="k",
                   linewidths=0.3)
        ax.set_title(_title(r), fontsize=8)
    ax = fig.add_subplot(gs[rows, :])
    for r in records:
        cov = r["arrays"]["coverage"]
        ax.plot(np.arange(1, len(cov) + 1), cov, lw=1.1, label=r["meta"]["model"]["label"])
    ax.axhline(0.95, color="#c0504d", lw=0.8, ls=":")
    ax.set_xlabel("결정")
    ax.set_ylabel("팀 탐색률")
    ax.legend(fontsize=7, ncol=min(4, k))
    m = records[0]["meta"]
    fig.suptitle(f"같은 지도·배치·링크 시드 비교: {m['map']['id'][-18:]}, 시드 {m['episode']['seed']}, "
                 f"{m['num_agents']}대, 조건 {m['condition']['name']} (동작 확인용, 성능 비교 아님)", fontsize=9)
    return fig


def gif_html(data: bytes, *, caption: Optional[str] = None) -> str:
    """GIF 바이트를 노트북 코드 블록 가로 폭 100%에 맞춘 HTML ``<img>`` 태그로 감싼다."""
    encoded = base64.b64encode(data).decode("ascii")
    cap = f'<div style="font-size:12px;color:#555;margin-top:4px;">{html.escape(caption)}</div>' if caption else ""
    return (
        '<div style="width:100%;max-width:100%;margin:4px 0;">'
        f'<img src="data:image/gif;base64,{encoded}" '
        'style="width:100%;max-width:100%;height:auto;display:block;border:1px solid #ddd;border-radius:4px;" />'
        f"{cap}</div>"
    )


def render_gif(record: Mapping[str, Any], path: Optional[Path] = None, *, max_frames: int = 120, fps: float = 2.5,
               dpi: int = 96, tail: int = 25, width_in: float = 10.5, colors: int = 96) -> bytes:
    """GIF(결정별 위치·경로 꼬리·링크 연결선·목표 + 보유 지도 스냅샷). 바이트를 돌려주고 ``path``가 있으면 쓴다.

    pyplot에 등록하지 않는 ``Figure``를 한 장 만들어 결정 시점마다 다시 그리고, 팔레트 이미지로 줄여 모은다."""
    from matplotlib import colormaps, colors as mcolors
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from PIL import Image
    a = record["arrays"]
    pos = np.asarray(a["positions"])
    goals = np.asarray(a["goals"])
    adj = np.asarray(a["adjacency"])
    rate = np.asarray(a["rate_bps"], float)
    idx = list(np.asarray(a["frame_idx"]))
    frames = np.asarray(a["frames"])
    if not idx:
        raise NotebookToolError("이 기록에는 정보 보유 지도 프레임이 없다.")
    fidx = np.asarray(idx, dtype=np.int64)
    total_steps = max(0, pos.shape[0] - 1)
    times = np.unique(np.linspace(0, total_steps, min(max(1, int(max_frames)), total_steps + 1)).round().astype(int))
    n = pos.shape[1]
    robot_cols = _robot_colors(n)
    gt = a["gt_map"]
    H, W = gt.shape
    pos_rate = rate[rate > 0]
    vmin = np.log10(pos_rate.min()) if pos_rate.size else 3.0
    vmax = np.log10(pos_rate.max()) if pos_rate.size else 8.0
    norm = mcolors.Normalize(vmin=vmin, vmax=max(vmax, vmin + 1e-6))
    cmap = colormaps.get_cmap("viridis")
    fig = Figure(figsize=(float(width_in), float(width_in) * H / W + 0.75), dpi=dpi)
    canvas = FigureCanvasAgg(fig)
    images = []
    cov = np.asarray(a["coverage"])
    comps = np.asarray(a["n_components"])
    overlays = record["meta"].get("overlays") or {}
    try:
        for t in times:
            t = int(t)
            fig.clear()
            ax = fig.add_axes([0.01, 0.01, 0.98, 0.89])
            _background(ax, gt)
            fi = max(0, min(len(frames) - 1, int(np.searchsorted(fidx, t, side="right")) - 1))
            known = frames[fi].astype(float) / max(1, n)
            ax.imshow(np.ma.masked_where(known <= 0, known), cmap="Blues", alpha=0.45, vmin=0, vmax=1, origin="lower")
            ti = min(t, pos.shape[0] - 1)
            segs, cols = [], []
            ii, jj = np.nonzero(np.triu(adj[ti], 1))
            for p, q in zip(ii, jj):
                segs.append([pos[ti, p], pos[ti, q]])
                cols.append(cmap(norm(np.log10(max(rate[ti, p, q], 1.0)))))
            if segs:
                ax.add_collection(LineCollection(segs, colors=cols, linewidths=1.1, alpha=0.8))
            _paths(ax, pos, robot_cols, upto=ti, tail=tail)
            ax.scatter(pos[ti, :, 0], pos[ti, :, 1], s=38, c=robot_cols, edgecolors="k", linewidths=0.7, zorder=3)
            if t < goals.shape[0]:
                ok = goals[t, :, 0] >= 0
                ax.scatter(goals[t, ok, 0], goals[t, ok, 1], s=28, c=[robot_cols[r] for r in np.flatnonzero(ok)],
                           marker="x", linewidths=1.3, zorder=3)
            for ov in overlays.get(str(t), []):
                if isinstance(ov, Mapping) and ov.get("kind") == "points" and ov.get("xy"):
                    xy = np.asarray(ov["xy"], float)
                    ax.scatter(xy[:, 0], xy[:, 1], s=14, marker="+", color="#d62728", zorder=2)
            ax.set_xlim(-0.5, W - 0.5)
            ax.set_ylim(-0.5, H - 0.5)
            c = cov[t - 1] if 0 < t <= len(cov) else (cov[0] if len(cov) and t == 0 else float("nan"))
            k = comps[t - 1] if 0 < t <= len(comps) else (comps[0] if len(comps) else 0)
            mode_txt = ""
            if "hybrid_mode" in a:
                hm = np.asarray(a["hybrid_mode"])
                if hm.shape[0] > 0:
                    mi = min(t, hm.shape[0] - 1)
                    n_r = int((hm[mi] == 1).sum())
                    n_d = int((hm[mi] == 0).sum())
                    mode_txt = f"  모드 R:{n_r} D:{n_d}"
            fig.text(0.01, 0.975, f"{record['meta']['model']['label']}  결정 {t}  탐색률 {c:.3f}  성분 {k}{mode_txt}",
                     fontsize=13, va="top")
            fig.text(0.01, 0.93, "선: 연결(색=속도 로그, 밝을수록 빠름)  파랑: 정보 보유 로봇 비율  x: 선택 목표",
                     fontsize=10, va="top", color="#444")
            canvas.draw()
            rgba = np.asarray(canvas.buffer_rgba())
            img = Image.fromarray(rgba[:, :, :3].copy()).convert("P", palette=Image.Palette.ADAPTIVE, colors=int(colors))
            images.append(img)
    finally:
        fig.clear()
        del canvas, fig
    buf = io.BytesIO()
    images[0].save(buf, format="GIF", save_all=True, append_images=images[1:],
                   duration=max(20, int(round(1000.0 / float(fps)))), loop=0, optimize=True)
    data = buf.getvalue()
    if path is not None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)
    return data


def save_outputs(records: Sequence[Mapping[str, Any]], diags: Sequence[Mapping[str, Any]], out_dir: Path, *,
                 enabled: bool, max_frames: int = 120, fps: float = 2.5, overwrite: bool = False) -> List[Path]:
    """``SAVE_OUTPUTS=True``일 때만 GIF와 그림(PNG)을 ``out_dir``에 쓴다. 쓴 파일 목록."""
    import matplotlib.pyplot as plt
    if not enabled:
        return []
    written = []
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)

    def target(name: str) -> Path:
        p = safe_join(d, name)
        if p.exists() and not overwrite:
            raise NotebookToolError(f"{p}가 이미 있다. 덮어쓰려면 OUTPUTS_OVERWRITE=True로 둔다.")
        return p

    for r, dg in zip(records, diags):
        stem = _slug(r["meta"]["model"]["label"])
        p = target(f"{stem}.gif")
        render_gif(r, p, max_frames=max_frames, fps=fps)
        written.append(p)
        for name, make in ((f"{stem}_scene.png", lambda: scene_figure(r, dg)),
                           (f"{stem}_diagnosis.png", lambda: diagnosis_figure(r, dg))):
            p = target(name)
            fig = make()
            fig.savefig(p, dpi=110)
            plt.close(fig)
            written.append(p)
    if records:
        p = target("comparison_board.png")
        fig = comparison_board(records)
        fig.savefig(p, dpi=110)
        plt.close(fig)
        written.append(p)
    return written


# ==================================================================================================== Generation 1 형식 모델별 그림·영상
def _tick_step(max_dim: int) -> int:
    if max_dim <= 40:
        return 5
    if max_dim <= 80:
        return 10
    if max_dim <= 180:
        return 20
    return 40


def _map_rgb(gt: np.ndarray, known_mask: np.ndarray) -> np.ndarray:
    """Generation 1 ``visualize_episode.map_rgb`` 색상(미지 회색 214, 빈 칸 흰색 255, 벽 검은색 20)."""
    H, W = gt.shape
    rgb = np.full((H, W, 3), 214, dtype=np.uint8)
    known = np.asarray(known_mask, dtype=bool)
    wall = np.asarray(gt) == -1
    rgb[known & ~wall] = (255, 255, 255)
    rgb[known & wall] = (20, 20, 20)
    return rgb


def _style_map_ax(ax, H: int, W: int) -> None:
    step_cells = _tick_step(max(H, W))
    ax.set_xlim(-0.5, W - 0.5)
    ax.set_ylim(H - 0.5, -0.5)
    ax.set_xticks(np.arange(0, W, step_cells))
    ax.set_yticks(np.arange(0, H, step_cells))
    ax.set_xticks(np.arange(-0.5, W, 10), minor=True)
    ax.set_yticks(np.arange(-0.5, H, 10), minor=True)
    ax.tick_params(axis="both", which="major", labelsize=8)
    ax.tick_params(which="minor", length=0)
    ax.grid(True, which="minor", linewidth=0.25, alpha=0.25)


def fig_to_png_bytes(fig, *, dpi: int = 120) -> bytes:
    """pyplot에 등록되지 않은 ``Figure``를 PNG 바이트로 변환하고 비운다."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    try:
        FigureCanvasAgg(fig)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=int(dpi))
        return buf.getvalue()
    finally:
        fig.clear()


def initial_final_figure(record: Mapping[str, Any]):
    """그림 1. 시뮬레이션: 왼쪽 초기화(리셋 직후), 오른쪽 종료 상태 1x2 지도 그림."""
    from matplotlib.figure import Figure

    a, m = record["arrays"], record["meta"]
    res = m["result"]
    gt = np.asarray(a["gt_map"], np.int8)
    H, W = gt.shape
    has_micro = "discover_micro" in a and "micro_positions" in a
    pos = np.asarray(a["micro_positions"] if has_micro else a["positions"])
    n = pos.shape[1]
    colors = _robot_colors(n)
    if has_micro:
        disc = np.asarray(a["discover_micro"], np.int32)
        known_init = disc == 0
        known_final = disc >= 0
        mcov = np.asarray(a["micro_coverage"], float)
        init_cov = float(mcov[0]) if mcov.size and np.isfinite(mcov[0]) else 0.0
    else:
        frames = np.asarray(a["frames"])
        known_init = (frames[0] > 0) if frames.shape[0] else np.zeros((H, W), dtype=bool)
        known_final = (frames[-1] > 0) if frames.shape[0] else np.zeros((H, W), dtype=bool)
        init_cov = float(res["coverage_trace"][0]) if res.get("coverage_trace") else 0.0
    final_cov = float(res.get("coverage") or 0.0)
    steps = int(res.get("steps") or max(0, a["positions"].shape[0] - 1))
    H_lim = int(m["episode"]["max_decisions"])
    d95 = f">{H_lim} (censored)" if res.get("censored") else str(res.get("d95"))
    collisions = int(res.get("collisions") or 0)
    stop_reason = "target_coverage" if not res.get("censored") else "max_decisions"

    fig = Figure(figsize=(15.5, 5.4), layout="constrained")
    ax0, ax1 = fig.subplots(1, 2)
    for ax, known, cov_val in ((ax0, known_init, init_cov), (ax1, known_final, final_cov)):
        ax.imshow(_map_rgb(gt, known), origin="upper", interpolation="nearest")
        _style_map_ax(ax, H, W)
        ax.text(0.985, 0.98, f"Explored: {cov_val * 100:.1f}%", transform=ax.transAxes,
                ha="right", va="top", fontsize=10, fontweight="bold", color="black",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="black", alpha=0.85))
    ax0.scatter(pos[0, :, 0], pos[0, :, 1], s=48, c=colors, marker="o", edgecolors="black", linewidths=0.75, zorder=4)
    ax0.set_title(f"initial (after reset) | coverage={init_cov:.3f} | {n} agents", fontsize=10)
    for r in range(n):
        ax1.plot(pos[:, r, 0], pos[:, r, 1], "-", color=colors[r], lw=1.15, alpha=0.78, zorder=3)
    ax1.scatter(pos[-1, :, 0], pos[-1, :, 1], s=48, c=colors, marker="o", edgecolors="black", linewidths=0.75, zorder=4)
    ax1.set_title(f"final | decisions={steps} | coverage={final_cov:.3f} | collisions={collisions}", fontsize=10)
    map_short = str(m["map"]["id"]).split("__")[-1]
    fig.suptitle(f"{m['model']['label']} | {map_short} | seed {m['episode']['seed']} | {n} robots | "
                 f"D95={d95} | stop: {stop_reason}", fontsize=11.5)
    return fig


def _build_master_palette(mid_rgb: np.ndarray, colors_list, *, max_colors: int = 64):
    """모든 로봇 색상과 배경 회·백·흑 색상이 빠지지 않도록 대표 프레임과 견본 띠로 고정 팔레트를 만든다."""
    from PIL import Image
    h, w, _ = mid_rgb.shape
    swatches = [(214, 214, 214), (255, 255, 255), (20, 20, 20), (0, 0, 0)]
    for rgba in colors_list:
        swatches.append((int(round(rgba[0] * 255)), int(round(rgba[1] * 255)), int(round(rgba[2] * 255))))
    strip = np.zeros((16, w, 3), dtype=np.uint8)
    bw = max(1, w // len(swatches))
    for k, rgb_val in enumerate(swatches):
        x0 = k * bw
        x1 = w if k == len(swatches) - 1 else min(w, (k + 1) * bw)
        if x0 < w:
            strip[:, x0:x1] = rgb_val
    combined = np.vstack([mid_rgb, strip])
    return Image.fromarray(combined).quantize(colors=int(max_colors), method=getattr(Image, "Quantize", Image).MEDIANCUT)


def render_episode_gif(record: Mapping[str, Any], path: Optional[Path] = None, *, max_frames: int = 240,
                       fps: float = 6.0, dpi: int = 96, width_in: float = 11.0, colors: int = 64) -> bytes:
    """Generation 1 스타일의 부드러운 마이크로스텝 GIF: 로봇 1칸 이동과 LiDAR 탐색 영역 확장을 즉시 반영한다."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from PIL import Image

    a, m = record["arrays"], record["meta"]
    gt = np.asarray(a["gt_map"], np.int8)
    H, W = gt.shape
    goals = np.asarray(a["goals"])
    cov_dec = np.asarray(a["coverage"], float)
    steps = max(1, int(m["result"].get("steps") or len(cov_dec)))

    has_micro = "discover_micro" in a and "micro_positions" in a
    if has_micro:
        pos = np.asarray(a["micro_positions"])
        disc = np.asarray(a["discover_micro"], np.int32)
        mdec = np.asarray(a["micro_decision"], np.int32)
        mcov = np.asarray(a["micro_coverage"], float)
        total_m = max(0, pos.shape[0] - 1)
    else:
        pos = np.asarray(a["positions"])
        fidx = np.asarray(a["frame_idx"], dtype=np.int64)
        frames = np.asarray(a["frames"])
        disc = None
        mdec = np.arange(pos.shape[0], dtype=np.int32)
        mcov = np.concatenate(([float(cov_dec[0]) if cov_dec.size else 0.0], cov_dec))[:pos.shape[0]]
        total_m = max(0, pos.shape[0] - 1)

    n = pos.shape[1]
    robot_cols = _robot_colors(n)
    times = np.unique(np.linspace(0, total_m, min(max(1, int(max_frames)), total_m + 1)).round().astype(int))
    is_wall = gt == -1

    fig = Figure(figsize=(float(width_in), float(width_in) * H / W + 0.55), dpi=dpi)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_axes([0.045, 0.06, 0.94, 0.85])
    rgb = np.full((H, W, 3), 214, dtype=np.uint8)
    im = ax.imshow(rgb, origin="upper", interpolation="nearest")
    _style_map_ax(ax, H, W)
    traj_lines = [ax.plot([], [], "-", color=robot_cols[r], lw=1.25, alpha=0.78, zorder=3)[0] for r in range(n)]
    ray_lines = [ax.plot([], [], ":", color=robot_cols[r], lw=0.85, alpha=0.5, zorder=2)[0] for r in range(n)]
    sc_rob = ax.scatter(pos[0, :, 0], pos[0, :, 1], s=50, c=robot_cols, marker="o",
                        edgecolors="black", linewidths=0.75, zorder=4)
    sc_goal = ax.scatter([], [], s=62, marker="*", edgecolors="black", linewidths=0.55, zorder=5)
    badge = ax.text(0.985, 0.98, "", transform=ax.transAxes, ha="right", va="top", fontsize=10.5,
                    fontweight="bold", color="black",
                    bbox=dict(boxstyle="round,pad=0.3", facecolor="white", edgecolor="black", alpha=0.85))
    title_txt = ax.set_title("", fontsize=11)

    def _draw_state(idx: int, prev_idx: int) -> np.ndarray:
        idx = int(idx)
        if disc is not None:
            newly = (disc > prev_idx) & (disc <= idx) & (disc >= 0)
            if newly.any():
                rgb[newly & ~is_wall] = (255, 255, 255)
                rgb[newly & is_wall] = (20, 20, 20)
                im.set_data(rgb)
        else:
            fi = max(0, min(len(frames) - 1, int(np.searchsorted(fidx, idx, side="right")) - 1))
            im.set_data(_map_rgb(gt, frames[fi] > 0))
        d = int(mdec[idx]) if idx < len(mdec) else steps
        c = float(mcov[idx]) if (idx < len(mcov) and np.isfinite(mcov[idx])) else (float(cov_dec[min(max(0, d - 1), len(cov_dec) - 1)]) if cov_dec.size else 0.0)
        for r in range(n):
            traj_lines[r].set_data(pos[:idx + 1, r, 0], pos[:idx + 1, r, 1])
        sc_rob.set_offsets(pos[idx, :, :].astype(float))
        gi = d - 1 if d > 0 else -1
        if 0 <= gi < goals.shape[0]:
            ok = goals[gi, :, 0] >= 0
            ok_ids = np.flatnonzero(ok)
            if ok_ids.size:
                sc_goal.set_offsets(goals[gi, ok_ids, :].astype(float))
                sc_goal.set_facecolors([robot_cols[r] for r in ok_ids])
            else:
                sc_goal.set_offsets(np.empty((0, 2), dtype=float))
            for r in range(n):
                if ok[r]:
                    ray_lines[r].set_data([pos[idx, r, 0], goals[gi, r, 0]], [pos[idx, r, 1], goals[gi, r, 1]])
                else:
                    ray_lines[r].set_data([], [])
        else:
            sc_goal.set_offsets(np.empty((0, 2), dtype=float))
            for r in range(n):
                ray_lines[r].set_data([], [])
        badge.set_text(f"Explored: {c * 100:.1f}%")
        if has_micro:
            title_txt.set_text(f"{m['model']['label']} | decision={d}/{steps} | micro={idx}/{total_m} | "
                               f"coverage={c:.3f} | {n} agents")
        else:
            title_txt.set_text(f"{m['model']['label']} | decision={d}/{steps} | coverage={c:.3f} | {n} agents")
        canvas.draw()
        return np.asarray(canvas.buffer_rgba())[:, :, :3].copy()

    try:
        mid_idx = int(times[len(times) // 2])
        mid_rgb = _draw_state(mid_idx, -1)
        master_pal = _build_master_palette(mid_rgb, robot_cols, max_colors=colors)
        rgb.fill(214)
        im.set_data(rgb)
        prev_idx = -1
        images = []
        for idx in times:
            frame_rgb = _draw_state(int(idx), prev_idx)
            prev_idx = int(idx)
            images.append(Image.fromarray(frame_rgb).quantize(palette=master_pal, dither=getattr(Image, "Dither", Image).NONE))
    finally:
        fig.clear()
        del canvas, fig

    buf = io.BytesIO()
    images[0].save(buf, format="GIF", save_all=True, append_images=images[1:],
                   duration=max(20, int(round(1000.0 / float(fps)))), loop=0, optimize=True)
    data = buf.getvalue()
    if path is not None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)
    return data


def find_learn_run_for_record(record: Mapping[str, Any], runs: Sequence[Any]) -> Tuple[Optional[Any], Optional[str]]:
    """재생 기록의 체크포인트 경로에서 학습 실행(``LearnRun``)과 체크포인트 파일명을 찾는다."""
    ck = ((record.get("meta") or {}).get("model") or {}).get("checkpoint")
    if not ck:
        return None, None
    p = PurePath(str(ck).replace("\\", "/"))
    run_name, ckpt_name = p.parent.name, p.name
    run = next((r for r in runs if getattr(r, "name", None) == run_name), None)
    return run, ckpt_name


def _selected_update_for(run: Any, ckpt_name: Optional[str]) -> Optional[int]:
    if ckpt_name == "last.pt":
        return getattr(run, "final_update", None)
    if ckpt_name == "best.pt":
        return getattr(run, "best_update", None)
    return getattr(run, "best_update", None)


def _plot_train_metric(ax, tr: Sequence[Mapping[str, Any]], key: str, *, title: str, ylabel: str,
                       run_label: str, color: str = "#1f77b4", mark_update: Optional[int] = None,
                       smooth_k: int = 7) -> None:
    from .catalog import _smooth
    pts = [(int(r["update"]), float(r[key])) for r in tr if r.get("update") is not None and r.get(key) is not None]
    if not pts:
        ax.text(0.5, 0.5, "데이터 없음", ha="center", va="center", transform=ax.transAxes)
        ax.set_title(title)
        return
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ax.plot(xs, ys, color=color, alpha=0.25, lw=0.9)
    ax.plot(xs, _smooth(ys, k=smooth_k), color=color, lw=1.8, label=run_label)
    if mark_update is not None:
        ax.axvline(mark_update, color="#d62728", ls="--", lw=1.0, alpha=0.8, label=f"ckpt upd {mark_update}")
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("update")
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="best")


def _plot_eval_metric(ax, ev: Sequence[Mapping[str, Any]], key: str, *, title: str, ylabel: str,
                      run_label: str, color: str = "#1f77b4", mark_update: Optional[int] = None,
                      hline: Optional[float] = None) -> None:
    pts = [(int(r["update"]), float(r[key])) for r in ev if r.get("update") is not None and r.get(key) is not None]
    if not pts:
        ax.text(0.5, 0.5, "평가 기록 없음", ha="center", va="center", transform=ax.transAxes)
        ax.set_title(title)
        return
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ax.plot(xs, ys, "-o", color=color, lw=1.8, ms=5.5, label=run_label)
    if hline is not None:
        ax.axhline(hline, color="black", ls=":", lw=0.9, label=f"target {hline:g}")
    if mark_update is not None:
        hit = [y for x, y in pts if x == mark_update]
        if hit:
            ax.plot([mark_update], [hit[0]], "*", ms=14, color="#d62728", mec="black", zorder=5,
                    label=f"ckpt upd {mark_update}")
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("update")
    ax.set_ylabel(ylabel)
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, loc="best")


def training_progress_figures(run: Any, *, ckpt_name: Optional[str] = None) -> List[Any]:
    """그림 2. 학습·평가 진행 1x2 두 장: (a) Train/Eval Coverage, (b) Eval Steps & Train Invalid Goals/Collisions."""
    from matplotlib.figure import Figure
    from .catalog import _smooth, load_metrics

    m = load_metrics(run)
    tr, ev = m.get("train") or [], m.get("eval") or []
    mark = _selected_update_for(run, ckpt_name)
    raw_label = getattr(run, "label", None)
    rlabel = str(raw_label() if callable(raw_label) else (raw_label or getattr(run, "name", "run")))

    fig_a = Figure(figsize=(14.5, 4.3), layout="constrained")
    a0, a1 = fig_a.subplots(1, 2)
    _plot_train_metric(a0, tr, "coverage", title="Train Coverage", ylabel="coverage", run_label=rlabel, mark_update=mark)
    _plot_eval_metric(a1, ev, "coverage", title="Eval Coverage", ylabel="eval coverage", run_label=rlabel,
                      mark_update=mark, hline=0.95)
    fig_a.suptitle("Train Coverage  &  Eval Coverage", fontsize=12)

    fig_b = Figure(figsize=(14.5, 4.3), layout="constrained")
    b0, b1 = fig_b.subplots(1, 2)
    ev_step_key = "d95" if (ev and "d95" in ev[0]) else "steps"
    _plot_eval_metric(b0, ev, ev_step_key, title="Eval Steps (D95)", ylabel="eval decisions", run_label=rlabel,
                      mark_update=mark)
    pts_ig = [(int(r["update"]), float(r["invalid_goals"])) for r in tr
              if r.get("update") is not None and r.get("invalid_goals") is not None]
    pts_co = [(int(r["update"]), float(r["collisions"])) for r in tr
              if r.get("update") is not None and r.get("collisions") is not None]
    if pts_ig or pts_co:
        if pts_ig:
            b1.plot([p[0] for p in pts_ig], _smooth([p[1] for p in pts_ig], k=7),
                    color="#1f77b4", lw=1.6, label=f"{rlabel}:invalid_goals")
        if pts_co:
            cx, cy = [p[0] for p in pts_co], [p[1] for p in pts_co]
            b1.plot(cx, cy, color="#ff7f0e", alpha=0.22, lw=0.8)
            b1.plot(cx, _smooth(cy, k=7), color="#ff7f0e", ls="--", lw=1.7, label=f"{rlabel}:collisions")
        if mark is not None:
            b1.axvline(mark, color="#d62728", ls="--", lw=1.0, alpha=0.8)
        b1.set_title("Train Invalid Goals & Collisions", fontsize=11)
        b1.set_xlabel("update")
        b1.set_ylabel("count")
        b1.grid(alpha=0.25)
        b1.legend(fontsize=8, loc="best")
    else:
        b1.text(0.5, 0.5, "데이터 없음", ha="center", va="center", transform=b1.transAxes)
        b1.set_title("Train Invalid Goals & Collisions", fontsize=11)
    fig_b.suptitle("Eval Steps  &  Train Invalid Goals / Collisions", fontsize=12)
    return [fig_a, fig_b]


def ppo_diagnostic_figures(run: Any, *, ckpt_name: Optional[str] = None) -> List[Any]:
    """그림 3. PPO 진단 1x2 세 장: Return/Entropy, Value Loss/Approx KL, Policy Loss/Eval Return."""
    from matplotlib.figure import Figure
    from .catalog import load_metrics

    m = load_metrics(run)
    tr, ev = m.get("train") or [], m.get("eval") or []
    mark = _selected_update_for(run, ckpt_name)
    raw_label = getattr(run, "label", None)
    rlabel = str(raw_label() if callable(raw_label) else (raw_label or getattr(run, "name", "run")))

    specs = [
        ("Train Return  &  Policy Entropy",
         ("train", "reward", "Train Return", "episode return"),
         ("train", "entropy", "Policy Entropy", "entropy")),
        ("Value Loss  &  Approx KL",
         ("train", "value_loss", "Value Loss", "value loss"),
         ("train", "approx_kl", "Approx KL", "approx KL")),
        ("Policy Loss  &  Eval Return",
         ("train", "policy_loss", "Policy Loss", "policy loss"),
         ("eval", "reward", "Eval Return", "eval mean reward")),
    ]
    figs = []
    for sup, left, right in specs:
        fig = Figure(figsize=(14.5, 4.3), layout="constrained")
        ax0, ax1 = fig.subplots(1, 2)
        for ax, (mode, key, title, ylabel) in ((ax0, left), (ax1, right)):
            if mode == "train":
                _plot_train_metric(ax, tr, key, title=title, ylabel=ylabel, run_label=rlabel, mark_update=mark)
            else:
                _plot_eval_metric(ax, ev, key, title=title, ylabel=ylabel, run_label=rlabel, mark_update=mark)
        fig.suptitle(sup, fontsize=12)
        figs.append(fig)
    return figs


# ==================================================================================================== CLI
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="gen3 notebook 12 playback job runner (detached process entry)")
    ap.add_argument("--job", required=True, help="job JSON written by write_job")
    args = ap.parse_args(argv)
    os.environ.setdefault("MPLBACKEND", "Agg")
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    root = Path(job["root"])
    for p in (str(root),):
        if p not in sys.path:
            sys.path.insert(0, p)
    if str(root / "scripts") not in sys.path:
        sys.path.append(str(root / "scripts"))
    prog = run_job(Path(args.job))
    print("RESULT " + json.dumps({"state": prog["state"], "done": len(prog["done"])}, ensure_ascii=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["BASELINE_MODELS", "PAIRING_NOTE", "SINGLE_EPISODE_NOTE", "LINK_NOTICE", "check_split", "suite_ids",
           "scan_models", "baseline_rows", "resolve_model", "episode_config", "episode_key", "model_key",
           "record_base", "save_record", "load_record", "list_records", "Recorder", "run_playback", "get_or_run",
           "write_job", "run_job", "job_status", "start_job", "summary_rows", "diagnose", "diagnosis_rows",
           "segment_rows", "scene_figure", "diagnosis_figure", "comparison_board", "gif_html", "render_gif",
           "save_outputs", "fig_to_png_bytes", "initial_final_figure", "render_episode_gif",
           "find_learn_run_for_record", "training_progress_figures", "ppo_diagnostic_figures",
           "visual_hooks", "map_shape_hw", "playback_commit_estimate", "running_playback_jobs",
           "playback_preflight", "PLAYBACK_BASE_COMMIT_GB", "PLAYBACK_MAX_PARALLEL", "EXTRA_RULES", "RULE_EVENT_CODES",
           "PAIR_RECORD_MAX_N", "rules_kwargs"]
