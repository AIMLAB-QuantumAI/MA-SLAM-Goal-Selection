"""실행 결과 공통 요약(`summary.json`)과 세대별 결과 인덱스(`index.json`) 형식(표준 라이브러리만).

형식 문서: docs/governance/RESULTS_SCHEMA.md. 세대 코드가 임포트해도 되는 거버넌스 모듈이다
("저장된 결과 보기" 셀이 `load_index`, `index_rows`를 쓴다).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SUMMARY_SCHEMA = "ma_slam_run_summary_v1"
INDEX_SCHEMA = "ma_slam_results_index_v1"
ROLES = ("setup", "train", "visualize", "aux", "benchmark", "mockup")
GEN_TOKENS = ("gen1", "gen2", "gen3")
REVISION_RE = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")
RUN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
#: 공통 지표 이름(값이 클수록 좋은지: +1 큼, -1 작음, 0 중립). 새 지표는 `x_` 접두사로 넣거나 이 표에 추가한다.
STANDARD_METRICS: Dict[str, Tuple[str, int, str]] = {
    "d95_mean": ("결정 수", -1, "팀이 자유 공간의 95 %를 아는 시점(D95)의 평균, 검열 에피소드는 지평 값"),
    "d95_rmst": ("결정 수", -1, "D95의 제한 평균 생존 시간(RMST, 지평까지)"),
    "d95_ratio_vs_ref": ("비", -1, "지도별 D95 비(대상/기준선)의 평균, 기준선 이름은 conditions.reference"),
    "success_rate": ("비율", 1, "지평 안에 목표 탐색률에 도달한 에피소드 비율"),
    "censor_rate": ("비율", -1, "지평까지 목표에 도달하지 못한(검열된) 에피소드 비율"),
    "coverage_final": ("비율", 1, "에피소드 끝의 팀 합집합 탐색률"),
    "coverage_at_horizon": ("비율", 1, "공통 지평 시점의 팀 합집합 탐색률"),
    "t_union": ("결정 수", -1, "팀 합집합 탐색률이 목표(기본 0.95)에 닿은 결정 수"),
    "steps_mean": ("결정 수", -1, "에피소드 길이 평균"),
    "horizon": ("결정 수", 0, "공통 지평(검열 기준)"),
    "collisions_mean": ("회", -1, "에피소드당 충돌 평균"),
    "invalid_goals_mean": ("회", -1, "에피소드당 무효 목표 평균"),
    "train_updates": ("회", 0, "PPO 갱신(update) 수"),
    "team_decisions": ("회", 0, "학습에 쓴 팀 결정 수"),
    "episodes": ("개", 0, "평가 에피소드 수"),
    "seeds": ("개", 0, "학습 시드 수"),
}
REQUIRED = ("schema", "generation", "revision", "role", "run_name", "created_at", "metrics", "conditions", "scale",
            "sources", "source_hash_scheme")
SCALE_KEYS = ("n_robots", "map_set", "n_maps", "n_seeds", "horizon")


def validate_summary(d: dict) -> List[str]:
    """문제 목록(빈 목록이면 유효)."""
    p: List[str] = []
    for k in REQUIRED:
        if k not in d:
            p.append(f"필수 필드 {k} 없음")
    if p:
        return p
    if d["schema"] != SUMMARY_SCHEMA:
        p.append(f"schema가 {SUMMARY_SCHEMA}가 아님")
    if d["generation"] not in GEN_TOKENS:
        p.append(f"generation은 {GEN_TOKENS} 중 하나")
    m = REVISION_RE.match(str(d["revision"]))
    if not m:
        p.append("revision이 Gen.N.R 형식이 아님")
    elif f"gen{m.group(1)}" != d["generation"]:
        p.append("revision의 세대 번호와 generation이 다름")
    if d["role"] not in ROLES:
        p.append(f"role은 {ROLES} 중 하나")
    if not RUN_NAME_RE.match(str(d["run_name"])):
        p.append("run_name에 허용하지 않는 문자")
    try:
        ts = _dt.datetime.fromisoformat(str(d["created_at"]))
        if ts.tzinfo is None:
            p.append("created_at에 시간대(+09:00 등)가 없음")
    except ValueError:
        p.append("created_at이 ISO 8601이 아님")
    if not isinstance(d["metrics"], dict):
        p.append("metrics는 사전")
    else:
        for k, v in d["metrics"].items():
            if k not in STANDARD_METRICS and not k.startswith("x_"):
                p.append(f"지표 {k}는 공통 이름이 아님(공통 이름을 쓰거나 x_ 접두사)")
            if v is not None and not isinstance(v, (int, float)):
                p.append(f"지표 {k} 값은 수 또는 null")
            if isinstance(v, bool):
                p.append(f"지표 {k} 값이 참·거짓")
    if not isinstance(d["conditions"], dict) or "names" not in d["conditions"]:
        p.append("conditions는 names 목록을 가진 사전")
    if not isinstance(d["scale"], dict) or any(k not in d["scale"] for k in SCALE_KEYS):
        p.append(f"scale에 {SCALE_KEYS} 필요(모르면 null)")
    if not isinstance(d["sources"], list) or not all(isinstance(s, dict) and "path" in s and "sha256" in s
                                                     for s in d["sources"]):
        p.append("sources는 {path, sha256} 목록")
    if d["source_hash_scheme"] != "lf-normalized-v1":
        p.append("source_hash_scheme은 lf-normalized-v1")
    return p


def scan_runs(results_root: Path) -> Tuple[List[dict], List[Tuple[str, List[str]]]]:
    """`<results_root>/<역할>/<run>/summary.json`을 모은다. (유효 요약, (경로, 문제) 목록)."""
    good: List[dict] = []
    bad: List[Tuple[str, List[str]]] = []
    root = Path(results_root)
    if not root.is_dir():
        return good, bad
    for role_dir in sorted(x for x in root.iterdir() if x.is_dir() and x.name in ROLES):
        for run_dir in sorted(x for x in role_dir.iterdir() if x.is_dir()):
            fp = run_dir / "summary.json"
            if not fp.is_file():
                continue
            try:
                d = json.loads(fp.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as e:
                bad.append((str(fp), [f"JSON 오류 {e}"]))
                continue
            probs = validate_summary(d)
            if not probs and d["role"] != role_dir.name:
                probs.append(f"폴더 역할({role_dir.name})과 role({d['role']})이 다름")
            if not probs and d["run_name"] != run_dir.name:
                probs.append(f"폴더 이름({run_dir.name})과 run_name({d['run_name']})이 다름")
            if probs:
                bad.append((str(fp), probs))
            else:
                d = dict(d)
                d["_path"] = run_dir.relative_to(root).as_posix()
                good.append(d)
    return good, bad


def build_index(generation: str, summaries: List[dict]) -> dict:
    runs = []
    for d in sorted(summaries, key=lambda x: (x["created_at"], x["run_name"])):
        runs.append({"run_name": d["run_name"], "role": d["role"], "revision": d["revision"],
                     "created_at": d["created_at"], "path": d["_path"] + "/summary.json",
                     "conditions": d["conditions"].get("names", []), "metrics": d["metrics"],
                     "scale": d["scale"]})
    return {"schema": INDEX_SCHEMA, "generation": generation, "run_count": len(runs), "runs": runs}


def load_index(path: Path) -> Optional[dict]:
    """인덱스를 읽는다. 없거나 형식이 다르면 None("저장된 결과 보기" 셀은 None이면 안내문을 보인다)."""
    fp = Path(path)
    if not fp.is_file():
        return None
    try:
        d = json.loads(fp.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return None
    return d if d.get("schema") == INDEX_SCHEMA else None


def index_rows(index: dict, role: Optional[str] = None, metrics: Optional[List[str]] = None) -> List[dict]:
    """표로 보일 행(역할 필터, 보일 지표 선택)."""
    metrics = metrics or ["d95_mean", "success_rate", "censor_rate", "horizon"]
    rows = []
    for r in index.get("runs", []):
        if role and r["role"] != role:
            continue
        row = {"run": r["run_name"], "role": r["role"], "revision": r["revision"], "created": r["created_at"],
               "conditions": ", ".join(r.get("conditions", []))}
        for m in metrics:
            row[m] = r.get("metrics", {}).get(m)
        rows.append(row)
    return rows
