"""노트북 13의 평가 실행기: 계획 JSON의 평가 단위(모델 x 링크 조건 x 에피소드 시드, 지도 전부)를 차례로 실행한다.

    python scripts/gen3/run_benchmark.py --plan <계획.json> --dry-run      # 계획 검증과 남은 단위만 출력(실행 없음)
    python scripts/gen3/run_benchmark.py --plan <계획.json>                # 실행(노트북 4절 시작 셀이 독립 프로세스로 부른다)
    python scripts/gen3/run_benchmark.py --plan <계획.json> --max-units 1  # 남은 단위 중 하나만

평가 경로
---------
단위마다 ``scripts/gen3/eval_suite.py``의 ``run``을 그 단위의 인자로 한 번 부른다(정책, 규칙, 링크 프로필, 규약, 인코딩,
시드, 지도 수, 팀 크기, 지평, 배치). 결과 행은 하네스 행 그대로다(F9). 학습된 정책은 ``gen2:<체크포인트>``다.

파일(계획의 출력 폴더 ``<out>/`` 기준, ``sim2d_gen3.nbtools.benchmark.bench_dirs``)
-----------------------------------------------------------------------------------
* ``results/units/<단위>.jsonl``: 끝난 단위의 결과. 쓰는 동안은 ``.jsonl.part``이고 끝나면 이름을 바꾼다. **이미 있으면 건너뛴다**
  (같은 내용의 단위는 계획이 달라도 같은 이름).
* ``results/units/<단위>.meta.json``: 단위 설명과 걸린 시간. 실패하면 ``<단위>.failed.json``(오류 끝부분)을 남기고 다음 단위로 간다.
* ``plans/<계획>.progress.json``: 진행(상태, 지금 단위, 끝낸 수, 실패 목록). 단위가 끝날 때마다 갱신한다(재접속 가능).
* ``results/run.lock``: 한 번에 실행기 하나. 잠금의 프로세스가 끝났으면 치우고 다시 잡는다.
* ``results/STOP``: 있으면 지금 단위를 끝낸 뒤 멈춘다(노트북의 멈춤 요청).

보류 집합
---------
``test_*``는 하네스의 ``require_unlock``(FROZEN 기록, ``protocol_sha256``)을 **읽기만** 해서 확인하고, 없거나 맞지 않으면
아무것도 하지 않고 종료 코드 3으로 끝난다. 이 실행기는 동결 기록을 만들지 않는다. [F5] Arena 산업 OOD 보조 집합
``test_arena``도 같은 규칙이다(하네스의 ``SPLITS``·``HELD_OUT``와 ``Suite``가 ``catalog_arena.json``을 읽는다).

종료 코드: 0 정상(또는 멈춤 요청으로 멈춤), 1 실패 단위가 있음, 2 사용 오류, 3 보류 집합 잠금, 4 다른 실행기가 도는 중.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_harness():
    """``eval_suite.py``를 모듈로 불러온다(노트북 도구와 같은 이름: 한 프로세스에서 한 번)."""
    name = "_nbtools_gen3_eval_suite"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_plan(path: Path) -> Dict[str, Any]:
    from sim2d_gen3.nbtools.benchmark import PLAN_FORMAT
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(plan, dict) or plan.get("format") != PLAN_FORMAT:
        raise ValueError(f"{path} is not a notebook-13 plan ({PLAN_FORMAT})")
    for key in ("plan_id", "split", "maps", "seeds", "units", "n_robots", "horizon"):
        if key not in plan:
            raise ValueError(f"plan is missing {key!r}")
    return plan


def out_dir_of(plan_path: Path) -> Path:
    """계획 파일은 ``<out>/plans/<계획>.json``에 있다."""
    return Path(plan_path).resolve().parent.parent


def unit_args(h, plan: Dict[str, Any], unit: Dict[str, Any], out: Optional[Path]) -> argparse.Namespace:
    """단위 하나의 ``eval_suite`` 인자. 지도는 하네스 규칙(id 정렬 후 앞에서 ``--max-maps``장)이므로 계획의 지도 목록과
    같은지 실행 전에 대조한다(``check_maps``)."""
    argv = ["--split", plan["split"], "--policy", unit["policy"], "--rules", unit["rules"],
            "--link-profile", unit["profile"], "--protocol", unit["protocol"], "--encoding", unit["encoding"],
            "--routing", plan.get("routing", "etx"), "--seeds", str(int(unit["seed"])),
            "--max-maps", str(len(plan["maps"])), "--agents", str(int(plan["n_robots"])),
            "--map-profile", str(int(plan.get("map_profile", 16))), "--horizon", str(int(plan["horizon"])),
            "--target-coverage", str(float(plan.get("target_coverage", 0.95))),
            "--spawn-mode", plan.get("spawn_mode", "random")]
    share = str(unit.get("share", "all_pairs"))
    if share != "all_pairs":                               # [Gen.3.6] 기본 공유 정책이면 인자를 넣지 않는다
        argv += ["--share", share]
    share_options = unit_share_options(plan, unit)
    if share_options:                                      # [Gen.3.7] 정규화한 공유 옵션(없으면 인자를 넣지 않는다)
        argv += ["--share-opts", h.format_share_opts(share_options)]
    if unit.get("protocol_params"):                        # [Gen.3.6] 기본이면 인자를 넣지 않는다
        argv += ["--protocol-params", json.dumps(unit["protocol_params"], sort_keys=True)]
    if plan.get("checkpoints"):                            # [Gen.3.7] C11 시점 기록(계획에 있을 때만, S3 실행기)
        argv += ["--checkpoints", ",".join(str(int(d)) for d in plan["checkpoints"])]
    if plan.get("suite_dir"):
        argv += ["--suite-dir", str(plan["suite_dir"])]
    if plan.get("unlock_record"):
        argv += ["--unlock-record", str(plan["unlock_record"])]
    if plan.get("allow_manifest_mismatch"):            # [F3, F2 연계] 계획에 있을 때만(기본 거부)
        argv += ["--allow-manifest-mismatch"]
    if out is not None:
        argv += ["--out", str(out)]
    else:
        argv += ["--dry-run"]
    args = h.make_parser().parse_args(argv)
    if share_options and h.parse_share_opts(share, args.share_opts) != share_options:     # [Gen.3.7] 되읽기 대조
        raise ValueError(f"unit {unit.get('unit_id')}: --share-opts {args.share_opts!r} does not read back as {share_options}")
    return args


def unit_share_options(plan: Dict[str, Any], unit: Dict[str, Any]) -> Dict[str, Any]:
    """[Gen.3.7] 단위의 공유 옵션(정책 옵션 스키마로 정규화). 단위에 ``share_options``가 있으면 그것, 없으면 계획의 같은 이름
    조건(``conditions``의 ``share_options``)에서 가져온다. 둘 다 있으면 같아야 하고, 조건의 공유 정책도 단위와 같아야 한다."""
    from sim2d_gen3.share import validate_options
    share = str(unit.get("share", "all_pairs"))
    cond = next((c for c in plan.get("conditions") or [] if c.get("name") == unit.get("condition")), None)
    from_unit, from_cond = unit.get("share_options"), (cond or {}).get("share_options")
    if cond is not None and str(cond.get("share", "all_pairs")) != share:
        raise ValueError(f"unit {unit.get('unit_id')}: share {share!r} differs from its condition {cond.get('share')!r}")
    options = validate_options(share, dict(from_unit or from_cond or {}))
    if from_unit is not None and from_cond is not None and validate_options(share, dict(from_cond)) != options:
        raise ValueError(f"unit {unit.get('unit_id')}: share_options differ between the unit and its condition")
    return options


def check_maps(h, plan: Dict[str, Any]) -> None:
    suite_dir = Path(plan["suite_dir"]) if plan.get("suite_dir") else h._default_suite()
    ids = h.Suite(suite_dir, plan["split"], int(plan.get("map_profile", 16)), len(plan["maps"])).ids
    if list(ids) != list(plan["maps"]):
        raise ValueError(f"suite maps {ids[:3]}... differ from the plan maps {plan['maps'][:3]}... "
                         "(the suite changed after the plan was written; make a new plan)")


def pending_units(plan: Dict[str, Any], units_dir: Path) -> List[Dict[str, Any]]:
    from sim2d_gen3.nbtools.benchmark import unit_paths
    return [u for u in plan["units"] if u["supported"] and not unit_paths(units_dir, u["unit_id"])["final"].is_file()]


def acquire_lock(lock: Path, plan_id: str) -> bool:
    from sim2d_gen3.nbtools.train import pid_alive, process_identity
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            with open(lock, "x", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "create_time": process_identity(os.getpid()), "plan_id": plan_id,
                           "since": _now()}, f)
            return True
        except FileExistsError:
            info = {}
            try:
                info = json.loads(lock.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                pass
            if pid_alive(info.get("pid"), info.get("create_time")):
                return False
            try:
                lock.unlink()
            except FileNotFoundError:
                pass
    return False


def run_plan(plan_path: Path, *, dry_run: bool = False, max_units: Optional[int] = None,
             stop_on_error: bool = False) -> int:
    from sim2d_gen3.nbtools.benchmark import UNIT_FORMAT, PROGRESS_FORMAT, bench_dirs, unit_paths
    plan = load_plan(plan_path)
    h = load_harness()
    try:
        unlock = h.require_unlock(plan["split"], plan.get("unlock_record"))
    except (RuntimeError, OSError) as exc:
        print(f"BLOCKED: {exc}", flush=True)
        return 3
    dirs = bench_dirs(out_dir_of(plan_path))
    units_dir = dirs["units"]
    pending = pending_units(plan, units_dir)
    skipped = [u for u in plan["units"] if not u["supported"]]
    if dry_run:
        check_maps(h, plan)
        first = pending[0] if pending else None
        summary = {"plan_id": plan["plan_id"], "split": plan["split"], "unlock": unlock,
                   "units_total": len(plan["units"]), "units_unsupported": len(skipped),
                   "units_done": len(plan["units"]) - len(skipped) - len(pending), "units_pending": len(pending),
                   "episodes_pending": len(pending) * len(plan["maps"]),
                   "max_decisions_pending": len(pending) * len(plan["maps"]) * int(plan["horizon"]),
                   "results_dir": str(units_dir)}
        if first is not None:
            summary["first_pending"] = {k: first[k] for k in ("unit_id", "model", "condition", "seed")}
            # 하네스의 계획 검증(정책·프로필·규약·지도·보류 잠금)을 그대로 돌린다(에피소드는 돌리지 않는다)
            plan_h = h.build_plan(unit_args(h, plan, first, None))
            summary["harness_check"] = {"episodes": plan_h["episodes"], "spawn_mode": plan_h["spawn_mode"],
                                        "warnings": plan_h["warnings"]}
        print(json.dumps(summary, ensure_ascii=True, indent=1, default=str), flush=True)
        return 0
    if not acquire_lock(dirs["lock"], plan["plan_id"]):
        print("BUSY: another notebook-13 evaluation is running on this results folder", flush=True)
        return 4
    progress_path = dirs["plans"] / f"{plan['plan_id']}.progress.json"
    prog: Dict[str, Any] = {"format": PROGRESS_FORMAT, "plan_id": plan["plan_id"], "state": "RUNNING",
                            "pid": os.getpid(), "started_at": _now(), "updated_at": _now(), "current": None,
                            "done_this_run": 0, "pending_at_start": len(pending), "failed": []}
    _write_json(progress_path, prog)
    code = 0
    try:
        check_maps(h, plan)
        todo = pending if max_units is None else pending[:int(max_units)]
        for u in todo:
            if dirs["stop"].is_file():
                prog["state"] = "STOPPED"
                print("STOP file found: stopping before the next unit", flush=True)
                break
            paths = unit_paths(units_dir, u["unit_id"])
            if paths["final"].is_file():
                continue
            for stale in (paths["part"], paths["failed"]):
                if stale.is_file():
                    stale.unlink()
            prog.update(current=u["unit_id"], updated_at=_now())
            _write_json(progress_path, prog)
            t0 = time.time()
            try:
                h.run(unit_args(h, plan, u, paths["part"]))
                os.replace(paths["part"], paths["final"])
                _write_json(paths["meta"], {"format": UNIT_FORMAT, "unit": u, "plan_id": plan["plan_id"],
                                            "maps": plan["maps"], "seconds": round(time.time() - t0, 2),
                                            "finished_at": _now(), "harness_sha256": h.sha256_file(Path(h.__file__))})
                prog["done_this_run"] += 1
                print(f"[unit done] {u['unit_id']} ({time.time() - t0:.1f}s)", flush=True)
            except Exception as exc:  # noqa: BLE001 - 단위 실패를 기록하고 다음으로 간다
                tb = traceback.format_exc()[-3000:]
                _write_json(paths["failed"], {"unit": u, "error": f"{type(exc).__name__}: {exc}", "traceback": tb,
                                              "at": _now()})
                prog["failed"].append({"unit_id": u["unit_id"], "error": f"{type(exc).__name__}: {exc}"[:500]})
                code = 1
                print(f"[unit failed] {u['unit_id']}: {type(exc).__name__}: {exc}", flush=True)
                if stop_on_error:
                    break
            prog["updated_at"] = _now()
            _write_json(progress_path, prog)
        if prog["state"] == "RUNNING":
            prog["state"] = "COMPLETED" if not prog["failed"] else "COMPLETED_WITH_FAILURES"
    except BaseException as exc:  # noqa: BLE001
        prog.update(state="FAILED", error=f"{type(exc).__name__}: {exc}", traceback=traceback.format_exc()[-3000:])
        code = 1
        raise
    finally:
        prog.update(current=None, finished_at=_now(), updated_at=_now())
        _write_json(progress_path, prog)
        try:
            dirs["lock"].unlink()
        except FileNotFoundError:
            pass
        print("RESULT " + json.dumps({"plan_id": plan["plan_id"], "state": prog["state"],
                                      "done_this_run": prog["done_this_run"], "failed": len(prog["failed"])}),
              flush=True)
    return code


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:  # pragma: no cover
        pass
    ap = argparse.ArgumentParser(description="notebook-13 benchmark runner (eval_suite per unit)")
    ap.add_argument("--plan", required=True, help="plan JSON written by the notebook (plans/<id>.json)")
    ap.add_argument("--dry-run", action="store_true", help="validate and list pending units; run nothing")
    ap.add_argument("--max-units", type=int, default=None, help="run at most this many pending units")
    ap.add_argument("--stop-on-error", action="store_true", help="stop at the first failed unit")
    args = ap.parse_args(argv)
    path = Path(args.plan)
    if not path.is_file():
        print(f"no such plan: {path}")
        return 2
    try:
        return run_plan(path, dry_run=args.dry_run, max_units=args.max_units, stop_on_error=args.stop_on_error)
    except ValueError as exc:
        print(f"ERROR: {exc}", flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
