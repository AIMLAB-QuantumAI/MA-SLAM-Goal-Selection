"""P1 평가 행렬 실행기: JSON 설정에서 평가 계획을 만들고(지도 전부 x 모델 x 조건 x 시드) 선택적으로 독립 프로세스로 시작한다.

노트북 도구(``sim2d_gen3.nbtools``)의 계획·실행 경로를 그대로 쓰며, 노트북을 거치지 않는다. 출력 위치는 환경변수
``MA_SLAM_GEN3_OUT``(없으면 ``outputs/gen3``) 아래 ``out_subdir``다. 같은 내용의 단위는 이름이 같아 이미 끝났으면 건너뛴다.

사용:
    python scripts/gen3/benchmark_p1_matrix.py --spec <설정.json>            # 계획만 만들고 요약을 출력(실행 없음)
    python scripts/gen3/benchmark_p1_matrix.py --spec <설정.json> --start    # 시작 전 메모리 점검 뒤 독립 프로세스로 시작

설정 JSON 키: out_subdir, split(기본 val_v2), baselines(예: ["R1","R1+AB"]), conditions(이름 목록), custom_conditions(이름 -> {profile,
protocol, encoding, share, ...}), seeds, horizon(기본 1200), n_robots(기본 16), max_maps(없으면 전부), allow_manifest_mismatch.
보류 집합(test_*)은 하네스가 동결 기록을 읽어 막는다. 이 스크립트는 동결 기록을 만들지 않는다.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: 실행기 하나가 쓰는 커밋 메모리(GiB)의 보수적 추정(작업 기억의 '4+3'). 추정이며 실측이 아니다.
COMMIT_GB_PER_EXECUTOR = 7.0


def commit_headroom_gb() -> float:
    """Windows 커밋 한도에서 지금 쓸 수 있는 양(GiB). 알 수 없으면 -1."""
    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
    try:
        ms = MS()
        ms.dwLength = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
        return ms.ullAvailPageFile / 2 ** 30
    except Exception:
        return -1.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--start", action="store_true")
    ap.add_argument("--min-headroom-gb", type=float, default=COMMIT_GB_PER_EXECUTOR + 4.0)
    a = ap.parse_args(argv)
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))

    from sim2d_gen3.nbtools import benchmark as nbb, common as nbc, simulate as nbs, train as nbt

    split = spec.get("split", "val_v2")
    custom = spec.get("custom_conditions") or {}
    models = nbb.baseline_models(list(spec.get("baselines") or ["R1"]))
    conds = nbb.resolve_conditions(list(spec["conditions"]), custom)
    maps = nbs.suite_ids(ROOT, split, spec.get("suite_dir"), int(spec.get("map_profile", 16)))
    if spec.get("max_maps"):
        maps = maps[:int(spec["max_maps"])]
    lock = nbb.lock_check(ROOT, split, spec.get("unlock_record"))
    if not lock["open"]:
        print("거부:", lock["message"])
        return 3
    plan = nbb.make_plan(models=models, conditions=conds, split=split, maps=maps, seeds=list(spec.get("seeds", [0])),
                         n_robots=int(spec.get("n_robots", 16)), horizon=int(spec.get("horizon", 1200)),
                         spawn_mode=spec.get("spawn_mode", "random"), map_profile=int(spec.get("map_profile", 16)),
                         suite_dir=spec.get("suite_dir"), unlock_record=spec.get("unlock_record"),
                         custom_conditions=custom, reference=spec.get("reference"),
                         allow_manifest_mismatch=bool(spec.get("allow_manifest_mismatch", False)))
    out_dir = nbc.output_dir(spec["out_subdir"], root=ROOT)
    dirs = nbb.bench_dirs(out_dir)
    pending = [u for u in plan["units"] if u["supported"] and nbb.unit_state(dirs["units"], u["unit_id"]) != "완료"]
    path = nbb.write_plan(plan, out_dir)
    print(json.dumps({"plan_id": plan["plan_id"], "plan_path": str(path), "out_dir": str(out_dir), "maps": len(maps),
                      "units": len(plan["units"]), "pending": len(pending),
                      "conditions": [c.name for c in conds], "models": [m.label for m in models]}, ensure_ascii=False))
    if not a.start:
        return 0
    if not pending:
        print("남은 단위가 없다.")
        return 0
    owner = nbb.lock_owner(out_dir)
    if owner["alive"]:
        print(f"이미 실행 중(pid {owner['pid']}, 계획 {owner.get('plan_id')}).")
        return 4
    head = commit_headroom_gb()
    if 0 <= head < a.min_headroom_gb:
        print(f"시작 거부: 커밋 여유 {head:.1f} GiB < 필요 {a.min_headroom_gb:.1f} GiB")
        return 5
    dstop = dirs["stop"]
    if dstop.is_file():
        dstop.unlink()
    cmd = nbb.runner_command(path, root=ROOT)
    log = dirs["plans"] / f"{plan['plan_id']}.out"
    proc = nbt.launch_detached(cmd, cwd=ROOT, log_path=log, env=nbt.child_env())
    print(json.dumps({"started": True, "pid": proc["pid"], "log": str(log), "commit_headroom_gb": round(head, 1)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
