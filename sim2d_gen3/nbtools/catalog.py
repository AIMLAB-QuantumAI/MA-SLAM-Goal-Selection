"""모델 카탈로그와 모델별 평가 시각화(노트북 04 Generation 3 절 16소절의 도구).

이미 끝난 학습 실행(``<학습기 출력 뿌리>/logs``와 ``model``)과 저장된 평가 결과(``<평가 폴더>/results/units/*.jsonl``)만 읽는다.
학습, 평가, 환경 계산은 하지 않고 어떤 파일도 바꾸지 않는다(그림 저장은 호출한 쪽이 경로를 정해 ``show_figure``로 한다).
모든 함수는 값을 돌려주고, 그리는 함수는 ``matplotlib.figure.Figure``를 돌려준다.

설계 메모.

* 학습 모델의 키는 ``"<실행 이름>|best.pt"``, ``"<실행 이름>|last.pt"``이고 비학습 기준선의 키는 이름(``R1``, ``R1+AB`` 등)이다.
  평가 행의 ``policy`` 문자열(``gen2:<체크포인트 경로>``)에서 실행 이름과 체크포인트 이름을 읽는다.
* 선택(``best.pt``)과 마지막(``last.pt``)이 같은 업데이트면 같은 가중치이므로 카탈로그에 표시한다.
* 분석 지도는 평가 지도에서 학습 중 체크포인트 선택에 쓴 지도(``logs/<실행>/select/upd_*.jsonl``에 든 지도)를 뺀 것이다.
* 값은 모두 탐색적이다. 지도별 에피소드는 시드 1개이고, 비의 구간은 지도 가족 안에서 지도를 복원 추출하는 층화 부트스트랩이다.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np
from matplotlib.figure import Figure

CHECKPOINT_NAMES: Tuple[str, ...] = ("best.pt", "last.pt")
BASELINE_ORDER: Tuple[str, ...] = ("R1", "R1+AB", "R0", "R0b", "R0b-norm", "R2", "R3")
REFERENCES: Tuple[str, ...] = ("R1", "R1+AB")
FAMILIES: Tuple[str, ...] = ("factory", "logistics", "office")
HORIZON_DEFAULT = 1200
_POLICY_RE = re.compile(r"model[\\/]+([^\\/]+)[\\/]+(best|last)\.pt\s*$")
_SEED_RE = re.compile(r"_s(\d+)$")
TRAIN_CURVE_KEYS: Tuple[Tuple[str, str], ...] = (
    ("reward", "에피소드 보상"), ("coverage", "학습 중 커버리지"), ("entropy", "정책 엔트로피"),
    ("collisions", "충돌(업데이트당)"), ("approx_kl", "근사 KL"), ("value_loss", "가치 손실"))
PALETTE = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#17becf", "#8c564b", "#7f7f7f")


# ------------------------------------------------------------------------------------------------ 파일 읽기
def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return rows


def file_sha12(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:12]


def _num(v: Any, fmt: str = "{:.2f}", dash: str = "-") -> str:
    try:
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return dash
        return fmt.format(v)
    except (TypeError, ValueError):
        return dash


def _duration(start: Optional[str], end: Optional[str]) -> str:
    try:
        sec = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
        return f"{int(sec // 3600)}시간 {int(sec % 3600 // 60)}분"
    except (TypeError, ValueError):
        return "-"


# ------------------------------------------------------------------------------------------------ 폴더 찾기
def find_learn_roots(out_root: Path) -> List[Path]:
    """결과 폴더 아래에서 ``model/``과 ``logs/``를 함께 가진 학습기 출력 뿌리를 찾는다(깊이 3까지)."""
    found: List[Path] = []
    base = Path(out_root)
    if not base.is_dir():
        return found
    for pat in ("model", "*/model", "*/*/model"):
        for p in sorted(base.glob(pat)):
            if p.is_dir() and (p.parent / "logs").is_dir() and p.parent not in found:
                found.append(p.parent)
    return found


def find_eval_folders(out_root: Path) -> List[Path]:
    """결과 폴더 아래에서 ``results/units/``를 가진 평가 폴더를 찾는다(깊이 3까지)."""
    found: List[Path] = []
    base = Path(out_root)
    if not base.is_dir():
        return found
    for pat in ("*/results/units", "*/*/results/units"):
        for p in sorted(base.glob(pat)):
            if p.is_dir() and p.parent.parent not in found:
                found.append(p.parent.parent)
    return found


# ------------------------------------------------------------------------------------------------ 학습 실행
@dataclass
class LearnRun:
    name: str
    root: Path
    model_dir: Path
    logs_dir: Path
    status: Dict[str, Any]
    spec: Dict[str, Any]
    capacity: Dict[str, Any]
    seed: Optional[int]
    checkpoints: Dict[str, Path] = field(default_factory=dict)

    @property
    def final_update(self) -> Optional[int]:
        return self.status.get("update")

    @property
    def best_update(self) -> Optional[int]:
        return (self.status.get("best") or {}).get("update")

    @property
    def best_is_last(self) -> bool:
        """선택과 마지막이 같은 업데이트(같은 가중치)인지."""
        return self.best_update is not None and self.best_update == self.final_update

    @property
    def method(self) -> str:
        return str((self.spec.get("method") or {}).get("name") or "-")

    def label(self) -> str:
        return f"{self.method} 시드 {self.seed}" if self.seed is not None else self.name


def scan_runs(roots: Sequence[Path]) -> List[LearnRun]:
    """학습기 출력 뿌리들(각각 ``logs/``와 ``model/``을 가진 폴더)에서 체크포인트가 있는 실행을 찾는다. 시작 시각 순서."""
    runs: List[LearnRun] = []
    for root in roots:
        model_root = Path(root) / "model"
        if not model_root.is_dir():
            continue
        for d in sorted(p for p in model_root.iterdir() if p.is_dir()):
            ckpts = {n: d / n for n in CHECKPOINT_NAMES if (d / n).is_file()}
            spec = _read_json(d / "spec.json")
            if not ckpts or spec is None:
                continue
            logs = Path(root) / "logs" / d.name
            status = _read_json(logs / "status.json") or {}
            m = _SEED_RE.search(d.name)
            seed = status.get("seed", int(m.group(1)) if m else None)
            runs.append(LearnRun(name=d.name, root=Path(root), model_dir=d, logs_dir=logs, status=status, spec=spec,
                                 capacity=_read_json(logs / "capacity.json") or {}, seed=seed, checkpoints=ckpts))
    runs.sort(key=lambda r: (str(r.status.get("started_at") or ""), r.name))
    return runs


def checkpoint_keys(run: LearnRun) -> List[str]:
    return [f"{run.name}|{n}" for n in CHECKPOINT_NAMES if n in run.checkpoints]


def split_key(key: str) -> Tuple[str, Optional[str]]:
    """``"<실행>|<체크포인트>"`` -> (실행, 체크포인트). 기준선은 (이름, None)."""
    if "|" in key:
        a, b = key.split("|", 1)
        return a, b
    return key, None


def model_label(key: str, runs: Sequence[LearnRun]) -> str:
    name, ck = split_key(key)
    if ck is None:
        return name
    run = next((r for r in runs if r.name == name), None)
    base = f"s{run.seed}" if run and run.seed is not None else name[-12:]
    kind = "last" if ck == "last.pt" else "best"
    upd = None
    if run:
        upd = run.final_update if ck == "last.pt" else run.best_update
    return f"{base} {kind}" + (f"({upd})" if upd is not None else "")


def run_color(run: LearnRun, runs: Sequence[LearnRun]) -> str:
    return PALETTE[runs.index(run) % len(PALETTE)]


def load_metrics(run: LearnRun) -> Dict[str, List[Dict[str, Any]]]:
    rows = _read_jsonl(run.logs_dir / "metrics.jsonl")
    return {"train": [r for r in rows if r.get("mode") == "train"], "eval": [r for r in rows if r.get("mode") == "eval"]}


def selection_scores(run: LearnRun) -> Dict[int, Dict[str, Tuple[float, bool]]]:
    """학습 중 선택 평가(``select/upd_*.jsonl``)의 업데이트별, 지도별 (D95, 검열)."""
    out: Dict[int, Dict[str, Tuple[float, bool]]] = {}
    for f in sorted((run.logs_dir / "select").glob("upd_*.jsonl")):
        try:
            upd = int(f.stem.split("_")[1])
        except (IndexError, ValueError):
            continue
        out[upd] = {r["map_id"]: (float(r["d95"]), bool(r.get("censored"))) for r in _read_jsonl(f) if "map_id" in r}
    return out


def selection_maps(run: LearnRun) -> Set[str]:
    maps: Set[str] = set()
    for v in selection_scores(run).values():
        maps.update(v)
    return maps


# ------------------------------------------------------------------------------------------------ 평가 결과
@dataclass
class EvalSet:
    rows: Dict[str, Dict[str, Dict[str, Any]]]                     # 모델 키 -> 지도 id -> 행
    sources: Dict[str, Set[str]]                                   # 모델 키 -> 읽은 평가 폴더 이름
    units: List[Dict[str, Any]]                                    # 읽은 유닛 목록(조건 포함)
    condition: str
    split: str

    def keys(self) -> List[str]:
        return list(self.rows)

    def maps(self, key: str) -> List[str]:
        return sorted(self.rows.get(key, {}))


def scan_units(folders: Sequence[Path]) -> List[Dict[str, Any]]:
    """평가 폴더들의 모든 유닛(모델, 조건, 지도 수)을 훑는다. 행 안의 에피소드는 읽지 않고 개수만 센다."""
    units: List[Dict[str, Any]] = []
    for folder in folders:
        d = Path(folder) / "results" / "units"
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.jsonl")):
            meta = _read_json(f.with_suffix(".meta.json")) or {}
            unit = meta.get("unit") or {}
            first: Dict[str, Any] = {}
            n = 0
            with open(f, "rb") as fh:                       # 첫 줄만 해석하고 나머지는 줄 수만 센다(에피소드 곡선이 커서)
                for line in fh:
                    if line.strip():
                        if n == 0:
                            try:
                                first = json.loads(line)
                            except json.JSONDecodeError:
                                first = {}
                        n += 1
            key = _row_key(first, unit.get("model")) if first else unit.get("model")
            units.append({"폴더": Path(folder).name, "모델 키": key, "조건": unit.get("condition"), "집합": first.get("split"),
                          "지도 수": n, "소요(초)": meta.get("seconds"), "파일": f.name})
    return units


def _row_key(row: Mapping[str, Any], unit_model: Optional[str]) -> str:
    m = _POLICY_RE.search(str(row.get("policy") or ""))
    if m:
        return f"{m.group(1)}|{m.group(2)}.pt"
    return str(unit_model)


def load_eval(folders: Sequence[Path], *, condition: str = "nominal", split: str = "val_v2") -> EvalSet:
    """평가 폴더들에서 한 조건, 한 집합의 행을 읽는다. 같은 (모델, 지도)가 여러 폴더에 있으면 앞 폴더의 것을 쓴다."""
    rows: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
    sources: Dict[str, Set[str]] = defaultdict(set)
    for folder in folders:
        d = Path(folder) / "results" / "units"
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.jsonl")):
            meta = _read_json(f.with_suffix(".meta.json")) or {}
            unit = meta.get("unit") or {}
            if unit.get("condition") != condition:
                continue
            for r in _read_jsonl(f):
                if r.get("split") != split:
                    continue
                key = _row_key(r, unit.get("model"))
                mp = r["map_id"]
                if mp in rows[key]:
                    continue
                g = r.get("gen2") or {}
                rows[key][mp] = {
                    "map_id": mp, "family": r.get("map_family"), "d95": float(r["d95"]), "censored": bool(r.get("censored")),
                    "coverage": float(r.get("coverage") or 0.0), "trace": list(r.get("coverage_trace") or []),
                    "cpd": float(r.get("collisions_per_decision") or 0.0), "t50": r.get("t50"), "t90": r.get("t90"),
                    "overlap": g.get("overlap_ratio"), "ncomp": g.get("mean_components"), "horizon": int(r.get("horizon") or HORIZON_DEFAULT),
                    "folder": Path(folder).name}
                sources[key].add(Path(folder).name)
    return EvalSet(rows=dict(rows), sources=dict(sources), units=scan_units(folders), condition=condition, split=split)


def analysis_maps(ev: EvalSet, runs: Sequence[LearnRun]) -> List[str]:
    """R1이 평가된 지도에서 어떤 실행이든 체크포인트 선택에 쓴 지도를 뺀 목록."""
    base = set(ev.rows.get("R1", {}))
    for ref in REFERENCES:
        if ref in ev.rows:
            base &= set(ev.rows[ref])
    sel: Set[str] = set()
    for r in runs:
        sel |= selection_maps(r)
    return sorted(base - sel)


def selection_map_ids(ev: EvalSet, runs: Sequence[LearnRun]) -> List[str]:
    sel: Set[str] = set()
    for r in runs:
        sel |= selection_maps(r)
    return sorted(m for m in ev.rows.get("R1", {}) if m in sel)


def _vals(rows: Mapping[str, Mapping[str, Any]], maps: Sequence[str], field_: str = "d95") -> np.ndarray:
    return np.array([rows[m][field_] for m in maps if m in rows], float)


def ratio_ci(num: Mapping[str, Mapping[str, Any]], den: Mapping[str, Mapping[str, Any]], maps: Sequence[str], *,
             n_boot: int = 2000, seed: int = 0) -> Optional[Tuple[int, float, float, float]]:
    """D95 평균의 비(분자/분모)와 95% 구간. 지도 가족 안에서 지도를 복원 추출한다. 지도가 없으면 None."""
    ms = [m for m in maps if m in num and m in den]
    if not ms:
        return None
    fam: Dict[str, List[str]] = defaultdict(list)
    for m in ms:
        fam[str(num[m].get("family"))].append(m)
    a = {m: num[m]["d95"] for m in ms}
    b = {m: den[m]["d95"] for m in ms}
    point = float(np.mean(list(a.values())) / np.mean(list(b.values())))
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(int(n_boot)):
        pick = [m for lst in fam.values() for m in rng.choice(lst, size=len(lst), replace=True)]
        boots.append(np.mean([a[m] for m in pick]) / np.mean([b[m] for m in pick]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return len(ms), point, float(lo), float(hi)


def ordered_keys(ev: EvalSet, runs: Sequence[LearnRun]) -> List[str]:
    """기준선(R1, R1+AB 먼저)과 학습 모델(실행 순서, best, last 순)의 표시 순서."""
    base = [k for k in BASELINE_ORDER if k in ev.rows] + [k for k in ev.keys() if "|" not in k and k not in BASELINE_ORDER]
    trained = [k for r in runs for k in checkpoint_keys(r) if k in ev.rows]
    return base + trained


def summary_rows(ev: EvalSet, runs: Sequence[LearnRun], *, n_boot: int = 2000, seed: int = 0) -> List[Dict[str, Any]]:
    """모델별 요약: 분석 지도의 D95 평균과 중앙값, 검열, R1과 R1+AB 대비 비(구간), 충돌, 겹침, 선택 지도 평균."""
    amaps, smaps = analysis_maps(ev, runs), selection_map_ids(ev, runs)
    out = []
    for key in ordered_keys(ev, runs):
        rows = ev.rows[key]
        d = _vals(rows, amaps)
        row: Dict[str, Any] = {"key": key, "label": model_label(key, runs), "n": int(d.size),
                               "d95_mean": float(d.mean()) if d.size else float("nan"),
                               "d95_median": float(np.median(d)) if d.size else float("nan"),
                               "censored": int(sum(rows[m]["censored"] for m in amaps if m in rows)),
                               "cpd": float(np.mean(_vals(rows, amaps, "cpd"))) if d.size else float("nan"),
                               "sel_mean": float(np.mean(_vals(rows, smaps))) if smaps and any(m in rows for m in smaps) else float("nan")}
        ov = [rows[m]["overlap"] for m in amaps if m in rows and rows[m]["overlap"] is not None]
        row["overlap"] = float(np.mean(ov)) if ov else float("nan")
        for ref in REFERENCES:
            if ref in ev.rows and key != ref:
                ci = ratio_ci(rows, ev.rows[ref], amaps, n_boot=n_boot, seed=seed)
                row[f"ratio_{ref}"] = ci
            else:
                row[f"ratio_{ref}"] = None
        out.append(row)
    return out


# ------------------------------------------------------------------------------------------------ 표(마크다운용 행)
def catalog_rows(runs: Sequence[LearnRun], ev: Optional[EvalSet] = None) -> List[Dict[str, Any]]:
    rows = []
    for i, r in enumerate(runs, 1):
        cap, st, sp = r.capacity, r.status, r.spec
        train = sp.get("train") or {}
        budget = cap.get("budget") or {}
        n_units = sum(1 for u in (ev.units if ev else []) if str(u.get("모델 키") or "").startswith(r.name + "|"))
        rows.append({"#": i, "실행": r.name, "시드": r.seed, "방법": r.method, "정보 등급": (sp.get("method") or {}).get("info_class") or "-",
                     "상태": st.get("state") or "알 수 없음", "업데이트": f"{st.get('update', '-')}/{st.get('total_updates', '-')}",
                     "학습 결정": _num(budget.get("total_env_decisions") or train.get("total_decisions"), "{:,}"),
                     "장치": cap.get("device") or "-", "파라미터": _num(cap.get("trainable_params"), "{:,}"),
                     "선택 규칙": st.get("selection_rule") or train.get("selection_rule") or "-",
                     "선택 업데이트": r.best_update if r.best_update is not None else "-",
                     "시작": str(st.get("started_at") or "-")[:16], "소요": _duration(st.get("started_at"), st.get("finished_at")),
                     "평가 유닛 수": n_units, "학습 폴더": r.root.name})
    return rows


def card_rows(run: LearnRun) -> List[Dict[str, Any]]:
    """한 실행의 모델 카드(항목, 값). 학습 기록 파일만 읽는다."""
    st, cap, sp = run.status, run.capacity, run.spec
    train, method, course = sp.get("train") or {}, sp.get("method") or {}, sp.get("course") or {}
    tr = load_metrics(run)
    first, last = (tr["train"][0] if tr["train"] else {}), (tr["train"][-1] if tr["train"] else {})
    best = (st.get("best") or {}).get("score") or {}
    m = _SEED_RE.search(run.name)
    learner_hash = re.search(r"_([0-9a-f]{8})_s\d+$", run.name)
    return [{"항목": "실행 이름", "값": run.name}, {"항목": "방법 / 정보 등급", "값": f"{run.method} / {method.get('info_class') or '-'}"},
            {"항목": "학습 시드", "값": run.seed if run.seed is not None else (m.group(1) if m else "-")},
            {"항목": "상태 / 업데이트", "값": f"{st.get('state') or '알 수 없음'} / {st.get('update', '-')} of {st.get('total_updates', '-')}"},
            {"항목": "학습 예산(환경 결정)", "값": _num((cap.get("budget") or {}).get("total_env_decisions") or train.get("total_decisions"), "{:,}")},
            {"항목": "학습기 해시 / spec 해시", "값": f"{learner_hash.group(1) if learner_hash else '-'} / {str(sp.get('p_spec_sha256') or '-')[:12]}"},
            {"항목": "run_manifest 해시", "값": str(st.get("run_manifest_sha256") or "-")[:16]},
            {"항목": "학습 가능 파라미터", "값": _num(cap.get("trainable_params"), "{:,}")},
            {"항목": "결정당 정책 추론(초)", "값": _num(cap.get("policy_inference_s_per_decision"), "{:.2e}")},
            {"항목": "처리량(결정/초)", "값": _num(cap.get("throughput_decisions_per_s"), "{:.2f}")},
            {"항목": "장치", "값": cap.get("device") or "-"},
            {"항목": "시작 / 소요", "값": f"{str(st.get('started_at') or '-')[:16]} / {_duration(st.get('started_at'), st.get('finished_at'))}"},
            {"항목": "학습 지도 / 선택 지도 집합", "값": f"{course.get('train_set') or '-'} / {course.get('select_set') or '-'}"},
            {"항목": "선택 규칙 / 선택 업데이트", "값": f"{st.get('selection_rule') or train.get('selection_rule') or '-'} / {run.best_update if run.best_update is not None else '-'}"},
            {"항목": "선택 지도 D95(선택 때)", "값": _num(best.get("rmst_d95"), "{:.1f}")},
            {"항목": "학습 커버리지 처음 -> 마지막", "값": f"{_num(first.get('coverage'), '{:.3f}')} -> {_num(last.get('coverage'), '{:.3f}')}"},
            {"항목": "마지막 업데이트 보상 / 엔트로피", "값": f"{_num(last.get('reward'), '{:.1f}')} / {_num(last.get('entropy'), '{:.2f}')}"},
            {"항목": "체크포인트", "값": ", ".join(f"{n}(업데이트 {run.final_update if n == 'last.pt' else run.best_update})" for n in CHECKPOINT_NAMES if n in run.checkpoints)
                               + (" (두 파일이 같은 업데이트의 가중치)" if run.best_is_last else "")}]


def selection_rows(run: LearnRun) -> List[Dict[str, Any]]:
    """학습 중 선택 평가 표: 업데이트마다 선택용 지도의 D95 평균, 검열 수, 지도별 값."""
    rows = []
    for upd, per_map in sorted(selection_scores(run).items()):
        vals = [v[0] for v in per_map.values()]
        rows.append({"업데이트": upd, "선택용 지도 D95 평균": _num(float(np.mean(vals)), "{:.1f}"), "검열": sum(1 for v in per_map.values() if v[1]),
                     "지도별 D95": ", ".join(f"{m.split('__')[-1]}={d:.0f}{'(검열)' if c else ''}" for m, (d, c) in sorted(per_map.items())),
                     "선택됨": "예" if upd == run.best_update else ""})
    return rows


def figure_name(key: str, runs: Sequence[LearnRun], prefix: str = "card") -> str:
    """모델 키 -> 그림 파일 이름(예: ``card_s29_last.png``)."""
    name, ck = split_key(key)
    run = next((r for r in runs if r.name == name), None)
    seed = f"s{run.seed}" if run and run.seed is not None else name[-8:]
    return f"{prefix}_{seed}_{(ck or 'x').split('.')[0]}.png"


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    """엑셀에서 바로 열리는 UTF-8(BOM) CSV."""
    import csv

    cols = list(rows[0].keys()) if rows else []
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in cols})


def checkpoint_rows(runs: Sequence[LearnRun]) -> List[Dict[str, Any]]:
    rows = []
    for r in runs:
        for n in CHECKPOINT_NAMES:
            p = r.checkpoints.get(n)
            if p is None:
                continue
            upd = r.final_update if n == "last.pt" else r.best_update
            note = "같은 업데이트(같은 가중치)" if r.best_is_last else ""
            sel = (r.status.get("best") or {}).get("score") or {}
            rows.append({"실행": r.name[-34:], "체크포인트": n, "업데이트": upd if upd is not None else "-", "같은 가중치": note or "-",
                         "선택 지도 D95(훈련 중 평가)": _num(sel.get("rmst_d95"), "{:.1f}") if n == "best.pt" else "-",
                         "크기(MB)": _num(p.stat().st_size / 1e6, "{:.2f}"), "해시(앞 12자리)": file_sha12(p)})
    return rows


def completeness_rows(runs: Sequence[LearnRun], ev: EvalSet) -> List[Dict[str, Any]]:
    """카탈로그 누락 검증: 실행마다 상태, 체크포인트, spec, 선택 평가, 평가 결과가 있는지."""
    out = []
    for r in runs:
        keys = checkpoint_keys(r)
        out.append({"실행": r.name[-34:], "상태 파일": "있음" if r.status else "없음", "spec": "있음" if r.spec else "없음",
                    "용량 파일": "있음" if r.capacity else "없음", "run_manifest": "있음" if (r.logs_dir / "run_manifest.json").is_file() else "없음",
                    "학습 지표": f"{len(load_metrics(r)['train'])}행", "선택 평가": f"{len(selection_scores(r))}회",
                    "평가 결과가 있는 체크포인트": ", ".join(k.split('|')[1] for k in keys if k in ev.rows) or "없음",
                    "상태가 완료": "예" if r.status.get("state") == "COMPLETED" else "아니오"})
    return out


def interval_rows(run: LearnRun, bins: int = 5) -> List[Dict[str, Any]]:
    """학습 구간별 평균(커버리지, 보상, 엔트로피, 충돌, KL)."""
    tr = load_metrics(run)["train"]
    if not tr:
        return []
    edges = np.linspace(0, len(tr), bins + 1).astype(int)
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        seg = tr[a:b]
        if not seg:
            continue
        m = lambda k: float(np.mean([r[k] for r in seg if r.get(k) is not None])) if any(r.get(k) is not None for r in seg) else float("nan")
        rows.append({"실행": f"s{run.seed}", "구간(업데이트)": f"{seg[0].get('update', a + 1)}~{seg[-1].get('update', b)}",
                     "보상": _num(m("reward"), "{:.1f}"), "커버리지": _num(m("coverage"), "{:.3f}"), "엔트로피": _num(m("entropy"), "{:.2f}"),
                     "충돌": _num(m("collisions"), "{:.0f}"), "근사 KL": _num(m("approx_kl"), "{:.4f}"),
                     "정책 손실": _num(m("policy_loss"), "{:.4f}"), "가치 손실": _num(m("value_loss"), "{:.3f}")})
    return rows


def summary_table_rows(summ: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for s in summ:
        def cell(ref: str) -> str:
            ci = s.get(f"ratio_{ref}")
            return f"{ci[1]:.3f} [{ci[2]:.3f}, {ci[3]:.3f}]" if ci else "-"
        out.append({"모델": s["label"], "지도 수": s["n"], "D95 평균": _num(s["d95_mean"], "{:.1f}"), "중앙값": _num(s["d95_median"], "{:.1f}"),
                    "검열": s["censored"], "R1 대비 비": cell("R1"), "R1+AB 대비 비": cell("R1+AB"),
                    "결정당 충돌": _num(s["cpd"], "{:.2f}"), "겹침": _num(s["overlap"], "{:.2f}"),
                    "선택 지도 D95 평균": _num(s["sel_mean"], "{:.1f}")})
    return out


def inventory_rows(ev: EvalSet, runs: Sequence[LearnRun]) -> List[Dict[str, Any]]:
    """읽은 평가 유닛을 모델, 조건별로 센다(5소절)."""
    agg: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for u in ev.units:
        k = (str(u["모델 키"]), str(u["조건"]))
        a = agg.setdefault(k, {"모델": model_label(str(u["모델 키"]), runs), "조건": u["조건"], "집합": u["집합"], "지도 수": 0, "폴더": set()})
        a["지도 수"] = max(a["지도 수"], u["지도 수"])
        a["폴더"].add(u["폴더"])
    rows = [dict(v, 폴더=", ".join(sorted(v["폴더"]))) for v in agg.values()]
    rows.sort(key=lambda r: (r["조건"], r["모델"]))
    return rows


def descriptive_notes(summ: Sequence[Mapping[str, Any]]) -> List[str]:
    """8소절용 서술: 계산된 값을 그대로 문장으로 옮긴다(원인을 말하지 않는다)."""
    notes = []
    r1 = next((s for s in summ if s["key"] == "R1"), None)
    for s in summ:
        if "|" not in s["key"]:
            continue
        ci = s.get("ratio_R1")
        if ci is None:
            continue
        flag = "구간이 1을 포함한다" if ci[2] <= 1 <= ci[3] else ("1보다 작다" if ci[3] < 1 else "1보다 크다")
        extra = f", 검열 {s['censored']}건" if s["censored"] else ""
        notes.append(f"{s['label']}: 분석 지도 {s['n']}장에서 D95 평균 {s['d95_mean']:.1f}{extra}, R1 대비 {ci[1]:.3f} [{ci[2]:.3f}, {ci[3]:.3f}]({flag}).")
    if r1:
        notes.append(f"R1(분석 지도 {r1['n']}장)의 D95 평균은 {r1['d95_mean']:.1f}다.")
    return notes


# ------------------------------------------------------------------------------------------------ 그림
def _smooth(y: Sequence[float], k: int = 9) -> np.ndarray:
    y = np.asarray(y, float)
    if len(y) < 3 or k <= 1:
        return y
    k = min(k, len(y))
    pad = np.pad(y, (k // 2, k - 1 - k // 2), mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


def _empty_figure(title: str, message: str, figsize: Tuple[float, float] = (8.0, 3.0)) -> Figure:
    fig = Figure(figsize=figsize, layout="constrained")
    ax = fig.subplots()
    ax.text(0.5, 0.5, message, ha="center", va="center", transform=ax.transAxes, fontsize=10)
    ax.set_axis_off()
    ax.set_title(title)
    return fig


def training_curves_figure(runs: Sequence[LearnRun], keys: Sequence[Tuple[str, str]] = TRAIN_CURVE_KEYS) -> Figure:
    if not runs:
        return _empty_figure("학습 과정 비교", "표시할 학습 실행이 없다.")
    fig = Figure(figsize=(14, 7.2), layout="constrained")
    axes = fig.subplots(2, 3).ravel()
    metrics = {r.name: load_metrics(r)["train"] for r in runs}
    for ax, (key, title) in zip(axes, keys):
        for r in runs:
            tr = [x for x in metrics[r.name] if x.get(key) is not None]
            if not tr:
                continue
            x = [t.get("update", i + 1) for i, t in enumerate(tr)]
            y = [t[key] for t in tr]
            c = run_color(r, runs)
            ax.plot(x, y, color=c, alpha=0.22, lw=0.8)
            ax.plot(x, _smooth(y), color=c, lw=1.8, label=r.label())
            if r.best_update is not None:
                ax.axvline(r.best_update, color=c, ls=":", lw=0.9, alpha=0.7)
        ax.set_title(title)
        ax.set_xlabel("업데이트")
        ax.grid(alpha=0.25)
    if axes[0].get_legend_handles_labels()[0]:
        axes[0].legend(fontsize=8, loc="best")
    fig.suptitle("학습 과정 비교(옅은 선은 원 값, 굵은 선은 이동평균 9, 점선은 선택된 체크포인트의 업데이트)")
    return fig


def selection_curve_figure(runs: Sequence[LearnRun]) -> Figure:
    """학습 중 선택 평가(선택용 지도, 시드 0)의 D95를 업데이트별로 그린다. 검열은 지평에서 멈춘 값이다."""
    if not runs or not any(selection_scores(r) for r in runs):
        return _empty_figure("학습 중 선택 평가", "선택 평가 기록이 없다.")
    fig = Figure(figsize=(8.5, 4.6), layout="constrained")
    ax = fig.subplots()
    for r in runs:
        sc = selection_scores(r)
        if not sc:
            continue
        ups = sorted(sc)
        means = [np.mean([v[0] for v in sc[u].values()]) for u in ups]
        c = run_color(r, runs)
        ax.plot(ups, means, "-o", color=c, label=f"{r.label()}")
        if r.best_update in sc:
            ax.plot([r.best_update], [np.mean([v[0] for v in sc[r.best_update].values()])], "*", ms=15, color=c, mec="k")
        for u, m_ in zip(ups, means):
            if any(sc[u][mm][1] for mm in sc[u]):
                ax.annotate("검열 포함", (u, m_), textcoords="offset points", xytext=(4, 6), fontsize=7, color=c)
    ax.set_yscale("log")
    ax.set_xlabel("업데이트")
    ax.set_ylabel("선택용 지도의 D95 평균(로그 축, 작을수록 좋음)")
    ax.set_title("학습 중 선택 평가(별표는 선택된 체크포인트)")
    ax.grid(alpha=0.3, which="both")
    if ax.get_legend_handles_labels()[0]:
        ax.legend(fontsize=8)
    return fig


def _coverage_matrix(rows: Mapping[str, Mapping[str, Any]], maps: Sequence[str], horizon: int) -> np.ndarray:
    mat = []
    for m in maps:
        if m not in rows:
            continue
        t = rows[m]["trace"]
        if not t:
            continue
        t = (t + [t[-1]] * horizon)[:horizon]
        mat.append(t)
    return np.array(mat, float)


def model_card_figure(key: str, ev: EvalSet, runs: Sequence[LearnRun], *, xmax: int = 400) -> Figure:
    """한 체크포인트의 평가 그림 네 장: 지도별 D95, 커버리지 곡선, 가족별 평균, R1과의 지도별 산점도."""
    amaps = analysis_maps(ev, runs)
    rows = ev.rows.get(key, {})
    refs = {k: ev.rows[k] for k in REFERENCES if k in ev.rows}
    r1 = refs.get("R1", {})
    order = sorted([m for m in amaps if m in rows and m in r1], key=lambda m: r1[m]["d95"])
    if not order:
        return _empty_figure(f"{model_label(key, runs)}: 모델 카드", "비교할 분석 지도 평가 결과가 없다.")
    fig = Figure(figsize=(14, 9), layout="constrained")
    (a, b), (c, d) = fig.subplots(2, 2)
    hor = HORIZON_DEFAULT
    x = np.arange(len(order))
    for name, rr, st, col in (("R1", r1, "-", "#7f7f7f"), ("R1+AB", refs.get("R1+AB", {}), "-", "#2ca02c")):
        if rr:
            a.plot(x, [rr[m]["d95"] for m in order], st, color=col, marker=".", lw=1.1, label=name)
    ys = np.array([rows[m]["d95"] for m in order], float)
    cen = np.array([rows[m]["censored"] for m in order])
    a.plot(x[~cen], ys[~cen], "o", color="#d62728", ms=5, label=model_label(key, runs))
    if cen.any():
        a.plot(x[cen], ys[cen], "X", color="#d62728", ms=9, mec="k", label="검열(지평에서 멈춤)")
    a.set_yscale("log")
    a.set_xlabel(f"분석 지도 {len(order)}장(R1의 D95가 작은 순서)")
    a.set_ylabel("D95(로그 축, 작을수록 좋음)")
    a.set_title("지도별 D95")
    a.grid(alpha=0.25, which="both")
    a.legend(fontsize=8)
    # 커버리지 곡선
    t = np.arange(1, hor + 1)
    for name, rr, col in (("R1", r1, "#7f7f7f"), ("R1+AB", refs.get("R1+AB", {}), "#2ca02c"), (model_label(key, runs), rows, "#d62728")):
        mat = _coverage_matrix(rr, order, hor)
        if mat.size:
            med = np.median(mat, axis=0)
            b.plot(t, med, color=col, lw=1.8, label=f"{name}(중앙값)")
            b.fill_between(t, np.percentile(mat, 25, axis=0), np.percentile(mat, 75, axis=0), color=col, alpha=0.15)
    b.axhline(0.95, color="k", ls=":", lw=0.8)
    b.set_xlim(0, xmax)
    b.set_ylim(0, 1.0)
    b.set_xlabel("결정 수")
    b.set_ylabel("팀 커버리지")
    b.set_title(f"커버리지 곡선(분석 지도, 25~75% 띠, 점선은 95%, 가로 {xmax}결정까지)")
    b.grid(alpha=0.25)
    if b.get_legend_handles_labels()[0]:
        b.legend(fontsize=8, loc="lower right")
    # 가족별 평균
    w = 0.26
    fams = [f for f in FAMILIES if any(rows[m]["family"] == f for m in order)]
    for i, (name, rr, col) in enumerate((("R1", r1, "#7f7f7f"), ("R1+AB", refs.get("R1+AB", {}), "#2ca02c"), (model_label(key, runs), rows, "#d62728"))):
        if not rr or not fams:
            continue
        vals = [np.mean([rr[m]["d95"] for m in order if rows[m]["family"] == f]) for f in fams]
        c.bar(np.arange(len(fams)) + (i - 1) * w, vals, w, color=col, label=name)
        for j, f in enumerate(fams):
            n_c = sum(rr[m]["censored"] for m in order if rows[m]["family"] == f)
            if n_c:
                c.text(j + (i - 1) * w, vals[j], f"검열 {n_c}", ha="center", va="bottom", fontsize=7)
    c.set_xticks(np.arange(len(fams)))
    c.set_xticklabels([f"{f}\n({sum(rows[m]['family'] == f for m in order)}장)" for f in fams])
    c.set_ylabel("D95 평균")
    c.set_title("지도 가족별 D95 평균")
    c.grid(alpha=0.25, axis="y")
    if c.get_legend_handles_labels()[0]:
        c.legend(fontsize=8)
    # 산점도
    fcol = dict(zip(FAMILIES, ("#1f77b4", "#ff7f0e", "#2ca02c")))
    for f in fams:
        mm = [m for m in order if rows[m]["family"] == f]
        d.scatter([r1[m]["d95"] for m in mm], [rows[m]["d95"] for m in mm], s=26, color=fcol[f], label=f,
                  marker="o", edgecolors="none")
        mc = [m for m in mm if rows[m]["censored"]]
        if mc:
            d.scatter([r1[m]["d95"] for m in mc], [rows[m]["d95"] for m in mc], s=70, color=fcol[f], marker="X", edgecolors="k")
    lim = [min(r1[m]["d95"] for m in order) * 0.8, max(max(rows[m]["d95"] for m in order), max(r1[m]["d95"] for m in order)) * 1.2]
    d.plot(lim, lim, "k-", lw=0.8, label="같은 값")
    d.plot(lim, [2 * lim[0], 2 * lim[1]], "k--", lw=0.7, label="2배")
    d.set_xscale("log")
    d.set_yscale("log")
    d.set_xlabel("R1의 D95")
    d.set_ylabel("이 모델의 D95")
    d.set_title("지도별 산점도(대각선 위쪽이 R1보다 느림, X는 검열)")
    d.grid(alpha=0.25, which="both")
    d.legend(fontsize=8, loc="lower right")
    fig.suptitle(f"{model_label(key, runs)}: 모델 카드({ev.condition}, {ev.split}, 시드 1)")
    return fig


def forest_figure(summ: Sequence[Mapping[str, Any]]) -> Figure:
    trained = [s for s in summ if "|" in s["key"] and any(s.get(f"ratio_{ref}") for ref in REFERENCES)]
    if not trained:
        return _empty_figure("기준선 대비 D95 비(분석 지도)", "비교할 학습 모델 평가 결과가 없다.")
    fig = Figure(figsize=(10, 0.55 * max(len(trained), 3) + 2.4), layout="constrained")
    ax = fig.subplots()
    for k, ref in enumerate(REFERENCES):
        labeled = False
        for i, s in enumerate(trained):
            ci = s.get(f"ratio_{ref}")
            if not ci:
                continue
            y = i + (k - 0.5) * 0.3
            ax.errorbar(ci[1], y, xerr=[[ci[1] - ci[2]], [ci[3] - ci[1]]], fmt="o" if k == 0 else "s", color=("#1f77b4", "#2ca02c")[k],
                        capsize=3, label=f"{ref} 대비" if not labeled else None)
            labeled = True
    ax.axvline(1, color="k", lw=0.9)
    ax.set_xscale("log")
    from matplotlib.ticker import FixedFormatter, FixedLocator, NullFormatter
    ticks = [0.8, 1, 1.5, 2, 3, 4, 6, 8]
    ax.xaxis.set_major_locator(FixedLocator(ticks))
    ax.xaxis.set_major_formatter(FixedFormatter([f"{t:g}" for t in ticks]))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks(range(len(trained)))
    ax.set_yticklabels([s["label"] for s in trained])
    ax.invert_yaxis()
    ax.set_xlabel("D95 평균의 비(1이면 같음, 1보다 크면 기준선보다 느림, 로그 축, 95% 구간)")
    ax.set_title("기준선 대비 D95 비(분석 지도)")
    ax.grid(alpha=0.3, which="both", axis="x")
    if ax.get_legend_handles_labels()[0]:
        ax.legend(fontsize=8)
    return fig


def family_heat_figure(ev: EvalSet, runs: Sequence[LearnRun]) -> Figure:
    amaps = analysis_maps(ev, runs)
    r1 = ev.rows.get("R1", {})
    keys = [k for k in ordered_keys(ev, runs) if "|" in k]
    fams = [f for f in FAMILIES if any(r1.get(m, {}).get("family") == f for m in amaps)]
    if not keys or not fams:
        return _empty_figure("지도 가족별 R1 대비 D95 비", "히트맵을 그릴 학습 모델 또는 R1 평가 결과가 없다.")
    mat = np.full((len(keys), len(fams)), np.nan)
    for i, k in enumerate(keys):
        for j, f in enumerate(fams):
            ms = [m for m in amaps if m in ev.rows[k] and m in r1 and r1[m]["family"] == f]
            if ms:
                mat[i, j] = np.mean([ev.rows[k][m]["d95"] for m in ms]) / np.mean([r1[m]["d95"] for m in ms])
    fig = Figure(figsize=(6.4, 0.6 * max(len(keys), 3) + 2), layout="constrained")
    ax = fig.subplots()
    im = ax.imshow(np.log2(mat), cmap="RdYlGn_r", vmin=-1.5, vmax=3)
    ax.set_xticks(range(len(fams)))
    ax.set_xticklabels(fams)
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels([model_label(k, runs) for k in keys])
    for i in range(len(keys)):
        for j in range(len(fams)):
            if np.isfinite(mat[i, j]):
                ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=9)
    fig.colorbar(im, ax=ax, label="log2(R1 대비 비), 초록은 R1보다 빠름")
    ax.set_title("지도 가족별 R1 대비 D95 비")
    return fig


def coverage_overlay_figure(ev: EvalSet, runs: Sequence[LearnRun], *, xmax: int = 300) -> Figure:
    amaps = analysis_maps(ev, runs)
    if not amaps or not ordered_keys(ev, runs):
        return _empty_figure("모델별 커버리지 곡선 겹쳐 보기", "표시할 평가 커버리지 곡선이 없다.")
    fig = Figure(figsize=(9, 5), layout="constrained")
    ax = fig.subplots()
    t = np.arange(1, HORIZON_DEFAULT + 1)
    for i, k in enumerate(ordered_keys(ev, runs)):
        mat = _coverage_matrix(ev.rows[k], amaps, HORIZON_DEFAULT)
        if not mat.size:
            continue
        name, ck = split_key(k)
        run = next((r for r in runs if r.name == name), None)
        col = run_color(run, runs) if run else {"R1": "#7f7f7f", "R1+AB": "#2ca02c"}.get(k, "#bbbbbb")
        ax.plot(t, np.median(mat, axis=0), color=col, lw=2.0 if "|" in k else 1.4, ls="--" if ck == "last.pt" else "-", label=model_label(k, runs))
    ax.axhline(0.95, color="k", ls=":", lw=0.8)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 1.0)
    ax.set_xlabel("결정 수")
    ax.set_ylabel("팀 커버리지(분석 지도 중앙값)")
    ax.set_title("모델별 커버리지 곡선 겹쳐 보기(실선은 선택, 점선은 마지막 체크포인트)")
    ax.grid(alpha=0.25)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(fontsize=7, ncol=2)
    return fig


def selection_vs_heldout_figure(summ: Sequence[Mapping[str, Any]]) -> Figure:
    """선택용 지도 점수가 나머지 지도의 점수를 얼마나 알려 주는지: 한 점이 한 체크포인트."""
    grouped: Dict[Tuple[float, float], List[str]] = defaultdict(list)
    for s in summ:
        if "|" in s["key"] and np.isfinite(s["sel_mean"]) and np.isfinite(s["d95_mean"]):
            grouped[(round(s["sel_mean"], 3), round(s["d95_mean"], 3))].append(s["label"])
    r1 = next((s for s in summ if s["key"] == "R1"), None)
    if not grouped and not (r1 and np.isfinite(r1["sel_mean"]) and np.isfinite(r1["d95_mean"])):
        return _empty_figure("선택용 지도의 점수와 나머지 지도의 점수", "선택 지도와 분석 지도 점수가 함께 있는 모델이 없다.")
    fig = Figure(figsize=(7.2, 5.2), layout="constrained")
    ax = fig.subplots()
    for (x, y), labs in grouped.items():
        ax.scatter([x], [y], s=60)
        ax.annotate(" = ".join(labs), (x, y), textcoords="offset points", xytext=(5, 4), fontsize=8)
    if r1 and np.isfinite(r1["sel_mean"]) and np.isfinite(r1["d95_mean"]):
        ax.scatter([r1["sel_mean"]], [r1["d95_mean"]], marker="s", s=70, color="#7f7f7f")
        ax.annotate("R1", (r1["sel_mean"], r1["d95_mean"]), textcoords="offset points", xytext=(5, 4), fontsize=8)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("선택용 지도 D95 평균(체크포인트 선택에 쓴 지도, 평가 하네스 값)")
    ax.set_ylabel("분석 지도 D95 평균(선택에 쓰지 않은 지도)")
    ax.set_title("선택용 지도의 점수와 나머지 지도의 점수")
    ax.grid(alpha=0.3, which="both")
    return fig


def collision_overlap_figure(summ: Sequence[Mapping[str, Any]]) -> Figure:
    if not summ:
        return _empty_figure("결정당 충돌 및 겹침 비율", "표시할 평가 요약이 없다.")
    fig = Figure(figsize=(11, 4.2), layout="constrained")
    a, b = fig.subplots(1, 2)
    labs = [s["label"] for s in summ]
    cols = ["#7f7f7f" if "|" not in s["key"] else "#d62728" for s in summ]
    a.bar(range(len(summ)), [s["cpd"] if np.isfinite(s["cpd"]) else 0 for s in summ], color=cols)
    b.bar(range(len(summ)), [s["overlap"] if np.isfinite(s["overlap"]) else 0 for s in summ], color=cols)
    for ax, title in ((a, "결정당 충돌 평균(분석 지도)"), (b, "겹침 비율 평균(분석 지도)")):
        ax.set_xticks(range(len(summ)))
        ax.set_xticklabels(labs, rotation=45, ha="right", fontsize=8)
        ax.set_title(title)
        ax.grid(alpha=0.25, axis="y")
    return fig


def pareto_efficiency_figure(summ: Sequence[Mapping[str, Any]]) -> Figure:
    """다목적 파레토 프런티어: 속도(D95) 대 안전성(충돌) 및 속도(D95) 대 탐색 효율(겹침 비율)."""
    valid = [s for s in summ if np.isfinite(s.get("d95_mean", float("nan")))]
    if not valid:
        return _empty_figure("다목적 파레토 프런티어", "표시할 평가 요약이 없다.")
    fig = Figure(figsize=(12, 4.8), layout="constrained")
    a, b = fig.subplots(1, 2)
    for ax, yk, ylabel, title in (
        (a, "cpd", "결정당 충돌 평균(작을수록 안전)", "속도(D95) 대 안전성(충돌)"),
        (b, "overlap", "경로 겹침 비율 평균(작을수록 효율적)", "속도(D95) 대 탐색 효율(겹침)"),
    ):
        pts = [(s["d95_mean"], s[yk], s["label"], "|" in s["key"]) for s in valid if np.isfinite(s.get(yk, float("nan")))]
        if not pts:
            ax.text(0.5, 0.5, "유효한 지표가 없다.", ha="center", va="center", transform=ax.transAxes)
            ax.set_title(title)
            continue
        for x, y, lab, is_tr in pts:
            col = "#d62728" if is_tr else ("#2ca02c" if lab == "R1+AB" else "#1f77b4")
            mk = "o" if is_tr else "s"
            ax.scatter([x], [y], s=65, color=col, marker=mk, zorder=3)
            ax.annotate(lab, (x, y), textcoords="offset points", xytext=(5, 4), fontsize=7.5)
        # 파레토 비지배 점(x, y 모두 작을수록 좋음)
        front = []
        best_y = float("inf")
        for x, y, lab, _ in sorted(pts, key=lambda p: (p[0], p[1])):
            if y < best_y - 1e-12:
                front.append((x, y))
                best_y = y
        if len(front) >= 2:
            ax.plot([p[0] for p in front], [p[1] for p in front], "k--", lw=1.0, alpha=0.7, label="파레토 전선")
            ax.legend(fontsize=8, loc="best")
        ax.set_xscale("log")
        ax.set_xlabel("분석 지도 D95 평균(로그 축, 작을수록 빠름)")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(alpha=0.25, which="both")
    fig.suptitle("다목적 파레토 프런티어(좌하단에 가까울수록 우수)")
    return fig


def ranking_dashboard_figure(summ: Sequence[Mapping[str, Any]]) -> Figure:
    """종합 다중 지표 시각 순위표 대시보드: D95 평균 순위 막대 + 다중 지표 정규화 히트맵."""
    valid = [s for s in summ if np.isfinite(s.get("d95_mean", float("nan")))]
    if not valid:
        return _empty_figure("다중 지표 시각 순위표", "표시할 평가 요약이 없다.")
    ranked = sorted(valid, key=lambda s: (s["d95_mean"], s["censored"]))
    fig = Figure(figsize=(13.5, max(4.2, 0.45 * len(ranked) + 1.8)), layout="constrained")
    a, b = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.15, 1.0]})
    labs = [s["label"] for s in ranked]
    ys = np.arange(len(ranked))
    vals = [s["d95_mean"] for s in ranked]
    cols = ["#d62728" if "|" in s["key"] else ("#2ca02c" if s["key"] == "R1+AB" else "#5b7c99") for s in ranked]
    a.barh(ys, vals, color=cols, alpha=0.88)
    for i, s in enumerate(ranked):
        extra = f" (검열 {s['censored']})" if s["censored"] else ""
        a.text(s["d95_mean"] * 1.02, i, f"{s['d95_mean']:.1f}{extra}", va="center", fontsize=8)
    a.set_yticks(ys)
    a.set_yticklabels(labs, fontsize=8.5)
    a.invert_yaxis()
    a.set_xlim(0, max(vals) * 1.28)
    a.set_xlabel("분석 지도 D95 평균(작을수록 빠름)")
    a.set_title("D95 평균 기준 종합 순위")
    a.grid(alpha=0.25, axis="x")

    metric_specs = [
        ("D95 평균", lambda s: s["d95_mean"]),
        ("D95 중앙값", lambda s: s["d95_median"]),
        ("검열 비율", lambda s: (s["censored"] / s["n"]) if s["n"] else float("nan")),
        ("충돌/결정", lambda s: s["cpd"]),
        ("겹침 비율", lambda s: s["overlap"]),
    ]
    raw = np.array([[fn(s) for _, fn in metric_specs] for s in ranked], float)
    norm = np.full_like(raw, np.nan)
    for j in range(raw.shape[1]):
        col_v = raw[:, j]
        fin = col_v[np.isfinite(col_v)]
        if fin.size:
            lo, hi = float(fin.min()), float(fin.max())
            norm[:, j] = 0.0 if hi <= lo + 1e-12 else (col_v - lo) / (hi - lo)
    im = b.imshow(norm, cmap="RdYlGn_r", aspect="auto", vmin=0.0, vmax=1.0)
    b.set_xticks(range(len(metric_specs)))
    b.set_xticklabels([m[0] for m in metric_specs], fontsize=8.5, rotation=20, ha="right")
    b.set_yticks(ys)
    b.set_yticklabels(labs, fontsize=8.5)
    for i in range(raw.shape[0]):
        for j in range(raw.shape[1]):
            if np.isfinite(raw[i, j]):
                txt = f"{raw[i, j]:.1f}" if j < 2 else f"{raw[i, j]:.2f}"
                b.text(j, i, txt, ha="center", va="center", fontsize=8,
                       color="white" if (np.isfinite(norm[i, j]) and norm[i, j] > 0.78) else "black")
    fig.colorbar(im, ax=b, label="상대 위치(0=최선 초록, 1=최악 빨강)")
    b.set_title("다중 지표 정규화 비교표(낮을수록 우수)")
    fig.suptitle("3세대 모델 종합 시각 순위표(분석 지도 기준)")
    return fig


def load_simulation_records(out_root: Path, episode_key: Optional[str] = None) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """``outputs/gen3/simulate_*/playback/<episode_key>/``에서 저장된 시뮬레이션 재생 기록을 읽는다."""
    from sim2d_gen3.nbtools import simulate as nbs

    base = Path(out_root)
    if not base.is_dir():
        return None, []
    candidates: List[Path] = []
    for pat in ("simulate_*/playback/*", "*/simulate_*/playback/*"):
        for d in sorted(base.glob(pat)):
            if d.is_dir() and any(d.glob("*.json")):
                if episode_key is None or d.name == episode_key:
                    candidates.append(d)
    if not candidates:
        return episode_key, []
    target_dir = candidates[-1]
    recs: List[Dict[str, Any]] = []
    for f in sorted(target_dir.glob("*.json")):
        rec = nbs.load_record(f.with_suffix(""))
        if rec is not None:
            recs.append(rec)
    # 기준선 먼저, 그다음 학습 모델 순서로 정렬
    def _sort_key(rec: Mapping[str, Any]) -> Tuple[int, str]:
        lab = str(((rec.get("meta") or {}).get("model") or {}).get("label") or "")
        if lab in BASELINE_ORDER:
            return (0, f"{BASELINE_ORDER.index(lab):02d}_{lab}")
        return (1, lab)
    recs.sort(key=_sort_key)
    return target_dir.name, recs


def match_record_for_key(key: str, records: Sequence[Mapping[str, Any]], runs: Sequence[LearnRun]) -> Optional[Dict[str, Any]]:
    """카탈로그 모델 키(``<실행>|best.pt`` 등)에 대응하는 시뮬레이션 재생 기록을 찾는다."""
    lab = model_label(key, runs)
    name, ck = split_key(key)
    run = next((r for r in runs if r.name == name), None)
    alt_lab = model_label(f"{name}|best.pt", runs) if (run and run.best_is_last and ck == "last.pt") else None
    for rec in records:
        mlab = str(((rec.get("meta") or {}).get("model") or {}).get("label") or "")
        pol = str(((rec.get("meta") or {}).get("model") or {}).get("policy") or "")
        if mlab == lab or (alt_lab and mlab == alt_lab):
            return dict(rec)
        if ck and name in pol and ck in pol:
            return dict(rec)
    return None


# ------------------------------------------------------------------------------------------------ 그림 보이기와 저장
def show_figure(root: Path, rel: str, make: Callable[[], Figure], *, save: bool, rerun: bool = False,
                display: Callable[[Any], None]) -> str:
    """저장된 PNG가 있으면(``rerun``이 아니면) 읽어서 보이고, 없으면 그리되 ``save``가 참일 때만 ``root/rel``에 저장한 뒤 그 파일을 보인다.
    ``save``가 거짓이고 파일이 없으면 저장하지 않고 화면에만 보인다. 돌려주는 값은 상태 문자열(``read``, ``generated``, ``shown``)이다."""
    from IPython.display import Image
    from scripts.governance.lib_results import access_result

    target = Path(root).joinpath(*rel.split("/"))
    if target.is_file() and target.stat().st_size > 0 and not rerun:
        display(Image(filename=str(target)))
        return "read"
    fig = make()
    if save:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        _, state = access_result(root, rel, produce=lambda p: fig.savefig(p, dpi=130), run=True,
                                 read=lambda p: display(Image(filename=str(p))), label="모델 평가 그림")
        return str(state)
    display(fig)
    return "shown"
