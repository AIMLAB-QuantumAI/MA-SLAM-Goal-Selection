"""프리셋 결합 스모크(I1): 프리셋 하나를 CPU 작은 규모로 ``run.run_stages``(학습) -> ``eval_suite --policy gen2:``(평가)까지
돌리고 표 한 줄을 만든다. 결과 해석 금지(학습 성능을 재는 것이 아니라 **끝까지 도는지**와 기록 키를 본다).

쓰는 곳: ``scripts/gen3/smoke_all_presets.py``(전 프리셋 표, 문서 기록용), ``tests/gen3/test_i1_*.py``(대표 몇 개).
출력은 ``out_root``(호출자가 지정) 아래 ``logs/``, ``model/``, ``eval/``에만 쓴다.
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

#: 스모크 규모(점 표기, 설정층 ``ExperimentSpec.with_``). 결과 해석 금지 값이다.
SMOKE_OVERRIDES: Dict[str, Any] = {
    "course.train_max_maps": 2, "course.max_maps": 1, "train.seeds": [7], "train.device": "cpu",
    "train.eval_interval": 2, "train.ppo.rollout_steps": 8, "train.ppo.minibatch_size": 16, "train.ppo.ppo_epochs": 1,
    "eval.horizon": 8, "link.eval_conditions": ["nominal"],
}
#: 학습기 전용 구획(``learn``). 업데이트 수는 ``updates`` 인자로 정한다.
SMOKE_LEARN: Dict[str, Any] = {"select_max_maps": 1, "select_horizon": 3, "max_episode_steps": 8, "torch_threads": 2,
                               "env_cache_size": 2}
#: M2c 복제 단계(E1)를 스모크 규모로(``method.module_options.bc_runner``).
SMOKE_BC_RUNNER: Dict[str, Any] = {"dagger_iterations": 1, "decisions_per_iteration": 8, "bc_epochs": 1,
                                   "bc_minibatch": 16, "dataset_capacity": 256, "select_eval": False}


def smoke_spec(preset: str, *, n_robots: int = 3, updates: int = 2, extra: Optional[Mapping[str, Any]] = None
               ) -> Dict[str, Any]:
    """프리셋 -> 스모크 spec 사전(``learn`` 구획 포함)."""
    from sim2d_gen3.experiment import ExperimentSpec
    spec = ExperimentSpec.preset(preset)
    changes = dict(SMOKE_OVERRIDES, **{"team.n_robots": int(n_robots)})
    if "bc_aux" in spec.method.losses:
        changes["method.module_options.bc_runner"] = dict(SMOKE_BC_RUNNER)
    changes.update(dict(extra or {}))
    spec = spec.with_(changes)
    data = spec.to_dict()
    data["learn"] = dict(SMOKE_LEARN, total_updates=int(updates))
    return data


def _metrics(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_smoke(preset: str, out_root, *, n_robots: int = 3, updates: int = 2, eval_decisions: int = 5,
              extra: Optional[Mapping[str, Any]] = None, console: bool = False) -> Dict[str, Any]:
    """한 프리셋의 스모크. 돌려주는 사전: 완주 여부, 파라미터 수, 결정당 시간, 무효 목표 수, 모듈 통계 키, 평가 행 요약."""
    from .env_factory import load_eval_suite
    from .run import run_stages
    out_root = Path(out_root).resolve()
    row: Dict[str, Any] = {"preset": preset, "n_robots": n_robots, "updates": updates, "completed": False,
                           "evaluated": False, "error": None}
    t0 = time.time()
    try:
        spec = smoke_spec(preset, n_robots=n_robots, updates=updates, extra=extra)
        out = run_stages(spec, out_root=str(out_root), console=console)
        status = out["status"]
        row["state"] = status.get("state")
        row["completed"] = status.get("state") == "COMPLETED"
        row["run_name"] = out["run_name"]
        ckpt = status.get("selected_checkpoint") or status.get("e1_checkpoint")
        row["checkpoint"] = ckpt
        logs = Path(out["logs_dir"])
        cap_path = logs / "capacity.json"
        cap = json.loads(cap_path.read_text(encoding="utf-8")) if cap_path.is_file() else {}
        row["params"] = cap.get("trainable_params")
        per = cap.get("per_decision_s") or {}
        row["ms_per_decision"] = round(1000.0 * float(per.get("decision_total", 0.0)), 2) if per else None
        rows = _metrics(logs / "metrics.jsonl") or _metrics(logs / "bc_metrics.jsonl")
        train_rows = [r for r in rows if r.get("mode") == "train"]
        row["invalid_goals"] = int(sum(int(r.get("invalid_goals", 0)) for r in train_rows))
        row["module_stat_keys"] = sorted({k for r in train_rows for k in r if k.startswith("module.")})
        row["init_rows"] = sum(1 for r in rows if r.get("mode") == "init")
        if "e1" in out:
            row["e1_run_name"] = out["e1"]["run_name"]
            row["e1_checkpoint"] = out["e1"]["status"].get("e1_checkpoint")
        if ckpt:
            h = load_eval_suite()
            eval_out = out_root / "eval" / f"{out['run_name']}.jsonl"
            args = ["--split", "val_v2", "--policy", f"gen2:{ckpt}", "--seeds", "0", "--max-maps", "1",
                    "--agents", str(n_robots), "--horizon", str(int(eval_decisions)),
                    "--link-profile", "wifi5_office", "--out", str(eval_out)]
            h.main(args)
            ev = _metrics(eval_out)
            row["evaluated"] = bool(ev)
            if ev:
                r0 = ev[0]
                row["eval_steps"] = r0.get("steps")
                row["eval_invalid_goals"] = r0.get("invalid_goals")
                row["row_meta"] = {k: r0.get(k) for k in h.ROW_META_KEYS}
                row["eval_row_keys"] = sorted(r0)
    except Exception as exc:  # noqa: BLE001 - 표에 실패 원인을 남긴다
        row["error"] = f"{type(exc).__name__}: {exc}"
    row["wall_seconds"] = round(time.time() - t0, 1)
    return row


def learned_presets() -> List[str]:
    """``list-presets`` 중 학습 arm(``method.kind == "learned"``)."""
    from sim2d_gen3.experiment import ExperimentSpec
    from sim2d_gen3.experiment.presets import preset_names
    return [n for n in preset_names() if ExperimentSpec.preset(n).method.kind == "learned"]


__all__ = ["SMOKE_OVERRIDES", "SMOKE_LEARN", "SMOKE_BC_RUNNER", "smoke_spec", "run_smoke", "learned_presets"]
