"""실행기: ``python -m sim2d_gen3.learn.run --spec <spec.json> [--seed S] [--out-root DIR] [--run-name NAME] [--resume]``.

노트북의 시작 셀이 독립 프로세스로 부르는 진입점이다(에이전트는 학습을 돌리지 않는다). 출력 위치·잠금·재개 규칙은
``trainer.py`` 모듈 설명을 본다. 끝나면 마지막 줄에 ``RESULT <json>``(이름, 상태, 선택 체크포인트)을 찍는다.

단계(I1, ``train.stages``):

* ``["ppo"]``(기본): 코어 학습기 ``train_gen3`` 한 번.
* ``["bc_pretrain"]``(M2c E1, 프리셋 ``m2c_bc_only``): ``modules.bc_runner.run_bc``로 복제 단계만. 결과는 ``e1_bc_last.pt``.
* ``["bc_pretrain", "ppo"]``(M2c E2, 프리셋 ``m2c_bc_warmstart``): (1) 위 E1을 ``<이름>_e1``(이름을 주지 않으면 자동 이름)로
  만들고, (2) 원래 spec에서 ``train.stages=["ppo"]``, ``train.init_checkpoint=<E1 체크포인트 절대 경로>``로 바꾼 **파생 spec**으로
  코어 학습기를 돈다(재개, 잠금, 선택 규칙 모두 코어 그대로). 파생 spec은 E2 실행의 ``model/<이름>/spec.json``에 남고,
  원래 arm의 해시(``arm_spec_sha256``, 설정층 ``ExperimentSpec.spec_sha256``)와 E1 실행 이름·체크포인트는 ``status.json``의
  ``stages``와 체크포인트의 ``stages`` 항목에 남는다. 결과 행의 ``spec_sha256``은 원래 arm 해시다(``evaluate.row_metadata``).
* 재개(``--resume --run-name <E2 이름>``): E1은 다시 하지 않는다. E2 실행의 저장된 파생 spec(``model/<이름>/spec.json``)으로
  코어 재개를 한다. E1 도중 멈춘 경우는 재개가 없다(``bc_runner``는 재개 미지원, 새 이름으로 다시 한다).
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STAGED = (["bc_pretrain"], ["bc_pretrain", "ppo"])


def arm_spec_sha256(spec: Mapping[str, Any]) -> Optional[str]:
    """설정층 ``ExperimentSpec``이 이 사전을 받아들이면 그 ``spec_sha256``(``learn`` 구획 제외), 아니면 None."""
    try:
        from sim2d_gen3.experiment import ExperimentSpec
        return ExperimentSpec.from_dict({k: v for k, v in spec.items() if k != "learn"}).spec_sha256()
    except Exception:  # noqa: BLE001 - 사전 spec(P 밖의 키)일 수 있다
        return None


def _with_defaults(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """학습기 기본값을 채운 구획(예산 계산용). ``spec_adapter.DEFAULTS``와 같은 병합 규칙."""
    from sim2d_gen3.learn.spec_adapter import DEFAULTS, LEARN_DEFAULTS
    out: Dict[str, Any] = {}
    for name in ("team", "train", "method"):
        out[name] = dict(DEFAULTS[name], **dict(spec.get(name) or {}))
    out["learn"] = dict(LEARN_DEFAULTS, **dict(spec.get("learn") or {}))
    return out


def stages_of(spec: Mapping[str, Any]) -> list:
    return list(((spec.get("train") or {}).get("stages")) or ["ppo"])


def run_stages(spec: Mapping[str, Any], *, seed: Optional[int] = None, out_root: Optional[str] = None,
               run_name: Optional[str] = None, resume: bool = False, break_stale_lock: bool = False,
               device: Optional[str] = None, stop_after_updates: Optional[int] = None, console: bool = True,
               registry: Any = None, allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    """``train.stages``에 따라 코어 학습기와 ``bc_runner``를 잇는다. 돌려주는 값은 마지막 단계의 결과 사전
    (``run_name``, ``logs_dir``, ``model_dir``, ``status``)이며, 단계가 있으면 ``e1``(E1 결과)을 더한다."""
    from sim2d_gen3.learn.trainer import default_out_root, train_gen3
    stages = stages_of(spec)
    if stages == ["ppo"]:
        return train_gen3(spec, out_root=out_root, run_name=run_name, seed=seed, resume=resume,
                          break_stale_lock=break_stale_lock, device=device, stop_after_updates=stop_after_updates,
                          registry=registry, console=console, allow_manifest_mismatch=allow_manifest_mismatch)
    if stages not in STAGED:
        raise ValueError(f"train.stages={stages}: 지원하는 단계 조합은 ['ppo'], {STAGED[0]}, {STAGED[1]}이다.")
    root = Path(out_root).expanduser().resolve() if out_root else default_out_root()
    if resume:
        if "ppo" not in stages:
            raise ValueError("복제 단계(bc_pretrain)만 있는 실행은 재개를 지원하지 않는다(bc_runner). 새 이름으로 다시 한다.")
        if not run_name:
            raise ValueError("재개(--resume)에는 E2 실행 이름(--run-name)이 필요하다.")
        saved = root / "model" / run_name / "spec.json"
        if not saved.is_file() or not (root / "model" / run_name / "state.pt").is_file():
            raise ValueError(f"재개할 E2 상태가 없다({saved.parent}). E1(복제 단계, bc_runner) 도중이나 E2 첫 업데이트 전에 "
                             "멈춘 실행은 재개를 지원하지 않는다. 같은 spec을 새 실행 이름으로 다시 시작한다.")
        derived = json.loads(saved.read_text(encoding="utf-8"))
        if not (derived.get("train") or {}).get("init_checkpoint"):
            raise ValueError(f"{saved}는 단계 실행의 E2 파생 spec이 아니다(train.init_checkpoint가 없다). E1 실행 이름"
                             "(<이름>_e1)은 재개할 수 없다(bc_runner 재개 미지원). E2 실행 이름을 준다.")
        return train_gen3(derived, out_root=str(root), run_name=run_name, seed=seed, resume=True,
                          break_stale_lock=break_stale_lock, device=device, stop_after_updates=stop_after_updates,
                          registry=registry, console=console, allow_manifest_mismatch=allow_manifest_mismatch)

    from sim2d_gen3.experiment.budget import effective_decisions
    from sim2d_gen3.learn.modules.bc_runner import run_bc
    # F2(X4a-01): E1을 시작하기 전에 원래 단계로 예산을 계산한다(BC가 총 예산을 다 쓰면 E1 전에 오류).
    effective_decisions(_with_defaults(spec))
    arm_sha = arm_spec_sha256(spec)
    e1_spec = copy.deepcopy(dict(spec))
    e1_spec.setdefault("train", {})
    e1_spec["train"] = dict(e1_spec["train"], stages=["bc_pretrain"])
    e1_name = f"{run_name}_e1" if run_name else None
    e1 = run_bc(e1_spec, seed=seed, out_root=str(root), run_name=e1_name, device=device, registry=registry,
                console=console, stage_info={"arm_stages": stages, "arm_spec_sha256": arm_sha, "stage": "E1"})
    e1_status = e1["status"]
    if "ppo" not in stages:
        return e1
    e1_ckpt = str(Path(e1_status["e1_checkpoint"]).resolve())
    e2_spec = copy.deepcopy(dict(spec))
    e2_spec["train"] = dict(e2_spec.get("train") or {}, stages=["ppo"], init_checkpoint=e1_ckpt)
    # F2(X4a-01): E1이 실제로 쓴 환경 결정 수를 E2에 넘긴다. 기본 예산 방식(total_including_bc)에서 E2의 PPO 몫은
    # 총 예산에서 이 값을 뺀 것이다(experiment.budget.effective_decisions).
    e1_used = int(e1_status["env_decisions_bc"])
    e2_spec["learn"] = dict(e2_spec.get("learn") or {}, prior_stage_decisions=e1_used)
    stage_info = {"arm_stages": stages, "arm_spec_sha256": arm_sha, "stage": "E2", "e1_run_name": e1["run_name"],
                  "e1_checkpoint": e1_ckpt, "e1_logs_dir": str(e1["logs_dir"])}
    out = train_gen3(e2_spec, out_root=str(root), run_name=run_name, seed=seed, resume=False,
                     break_stale_lock=break_stale_lock, device=device, stop_after_updates=stop_after_updates,
                     registry=registry, console=console, stage_info=stage_info,
                     allow_manifest_mismatch=allow_manifest_mismatch)
    out["e1"] = e1
    return out


def make_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="gen3 learner (plan section 6)")
    ap.add_argument("--spec", required=True, help="spec JSON (ExperimentSpec.to_json() or a plain dict)")
    ap.add_argument("--seed", type=int, default=None, help="one of train.seeds (default: the first)")
    ap.add_argument("--out-root", default=None,
                    help="root of logs/ and model/ (default: $MA_SLAM_GEN3_OUT_ROOT or the project root)")
    ap.add_argument("--run-name", default=None, help="existing run name (required with --resume)")
    ap.add_argument("--resume", action="store_true", help="continue from model/<run>/state.pt")
    ap.add_argument("--break-stale-lock", action="store_true", help="replace a lock whose process has ended")
    ap.add_argument("--device", default=None, choices=("cpu", "cuda"), help="override train.device")
    ap.add_argument("--stop-after-updates", type=int, default=None, help="save state and stop after this update")
    ap.add_argument("--quiet", action="store_true", help="no console log (file only)")
    ap.add_argument("--allow-manifest-mismatch", action="store_true",
                    help="resume even if the saved run manifest (map content, resolved link conditions, source hashes) "
                         "differs; the difference is logged (default: refuse)")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = make_parser().parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    out = run_stages(spec, out_root=args.out_root, run_name=args.run_name, seed=args.seed, resume=args.resume,
                     break_stale_lock=args.break_stale_lock, device=args.device,
                     stop_after_updates=args.stop_after_updates, console=not args.quiet,
                     allow_manifest_mismatch=args.allow_manifest_mismatch)
    status = out["status"]
    result = {"run_name": out["run_name"], "state": status.get("state"), "update": status.get("update"),
              "selected_checkpoint": status.get("selected_checkpoint"), "logs_dir": str(out["logs_dir"])}
    if "e1" in out:
        result.update(e1_run_name=out["e1"]["run_name"], e1_checkpoint=out["e1"]["status"].get("e1_checkpoint"))
    elif status.get("e1_checkpoint"):
        result["e1_checkpoint"] = status.get("e1_checkpoint")
    print("RESULT " + json.dumps(result, ensure_ascii=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
