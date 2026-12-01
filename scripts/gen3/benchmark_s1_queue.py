"""S1 사전등록 v2 실행기(``docs/research/proposal/20261201_s1_prereg.md`` 8절). 시뮬레이터, 공유 정책, 전송 코드를 바꾸지 않는다.

동결된 마스터 사양 두 개(``docs/research/proposal/20261201_s1_prereg_s1a.json``, ``..._e0.json``)의 ``s1_queue``를 조각(조건 x
시드 [x 정책]) 계획으로 만들고, 우선순위 순서로 ``scripts/gen3/run_benchmark.py --plan``을 병렬 상한 안에서 실행한다.
조각마다 만든 계획의 ``plan_id``와 단위 이름이 마스터에 동결된 값과 다르면 실행하지 않는다(분할, 지도, 조건, 정책, 시드가
모두 단위 이름의 해시에 들어간다). 분할은 마스터에 적힌 val_v2(S1a)와 train_v2(E0)만 허용하고 test 계열은 거부한다.

결과 위치는 환경변수 ``MA_SLAM_GEN3_OUT``(예: ``~/maslam_out/s1_20261201``) 아래 조각 이름 폴더다.

    python scripts/gen3/benchmark_s1_queue.py plan       # 조각 계획 생성과 동결 값 대조(실행 없음)
    python scripts/gen3/benchmark_s1_queue.py run        # 대기열 실행(앞쪽 실행, wsl.exe 세션을 유지한다)
    python scripts/gen3/benchmark_s1_queue.py status     # 완료 수, 실행 중 조각, 메모리(결과 수치는 보이지 않는다)
    python scripts/gen3/benchmark_s1_queue.py analyze    # 대기열이 끝난 뒤에만 판정기를 부른다

결과 열람 차단: 실행기는 하네스의 표준 출력(에피소드별 D95가 찍힌다)을 버리고 표준 오류만 ``logs/<조각>.err``에 남긴다.
``analyze``와 판정기는 대기열 종료 기록(``queue_state.json``의 ``ended``)과 필수 조각 완료를 확인한 뒤에만 수치를 계산한다.
모든 시작, 실행, 종료, 재시도, 건너뜀, 멈춤은 ``queue_events.jsonl``에 덧붙여 기록한다(지우지 않는다).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MASTER_DIR = ROOT / "docs" / "research" / "proposal"
MASTERS = {"s1a": "20261201_s1_prereg_s1a.json", "e0": "20261201_s1_prereg_e0.json"}
ALLOWED_SPLIT = {"s1a": "val_v2", "e0": "train_v2"}
SPEC_KEYS = ("split", "horizon", "n_robots", "max_maps")
DEFAULT_MAX_PROCS = 10
DEFAULT_MIN_AVAIL_GB = 2.5
DEFAULT_DEADLINE_H = 6.0          # 필수가 아닌 조각을 새로 시작하지 않는 시각(처음 시작 후 시간)
MAX_ATTEMPTS = 2                  # 실패한 조각은 한 번만 다시 돈다


class QueueError(RuntimeError):
    pass


def out_root() -> Path:
    v = os.environ.get("MA_SLAM_GEN3_OUT")
    if not v:
        raise QueueError("MA_SLAM_GEN3_OUT를 정한다(예: ~/maslam_out/s1_20261201).")
    return Path(v).expanduser().resolve()


def load_masters(master_dir: Path = MASTER_DIR) -> Dict[str, dict]:
    return {k: json.loads((Path(master_dir) / v).read_text(encoding="utf-8")) for k, v in MASTERS.items()}


def check_split(name: str, split: str) -> None:
    if split.startswith("test") or split != ALLOWED_SPLIT[name]:
        raise QueueError(f"{name}: 분할 {split!r}은 허용되지 않는다(허용: {ALLOWED_SPLIT[name]}).")


def shard_spec(master: dict, q: dict) -> dict:
    """조각 하나의 ``benchmark_p1_matrix.py`` 형식 사양. 동결 값 생성과 실행이 같은 함수를 쓴다."""
    spec = {k: master[k] for k in SPEC_KEYS if k in master}
    spec.update(out_subdir=q["shard"], baselines=list(q["baselines"]), seeds=list(q["seeds"]),
                conditions=list(q["conditions"]),
                custom_conditions={c: master["custom_conditions"][c] for c in q["conditions"]})
    return spec


def build_plan(spec: dict) -> dict:
    """``scripts/gen3/benchmark_p1_matrix.py``의 계획 생성(56~73행)과 같은 경로. 보류 집합 잠금도 같은 함수로 확인한다."""
    from sim2d_gen3.nbtools import benchmark as nbb, simulate as nbs
    split = spec["split"]
    custom = spec.get("custom_conditions") or {}
    models = nbb.baseline_models(list(spec.get("baselines") or ["R1"]))
    conds = nbb.resolve_conditions(list(spec["conditions"]), custom)
    lock = nbb.lock_check(ROOT, split, None)
    if not lock["open"]:
        raise QueueError(f"분할 {split!r} 잠김: {lock['message']}")
    maps = nbs.suite_ids(ROOT, split, None, 16)
    if spec.get("max_maps"):
        maps = maps[:int(spec["max_maps"])]
    return nbb.make_plan(models=models, conditions=conds, split=split, maps=maps, seeds=list(spec.get("seeds", [0])),
                         n_robots=int(spec.get("n_robots", 16)), horizon=int(spec.get("horizon", 1200)),
                         spawn_mode="random", map_profile=16, suite_dir=None, unlock_record=None,
                         custom_conditions=custom, reference=None, allow_manifest_mismatch=False)


def plan_matches(master: dict, q: dict, plan: dict) -> List[str]:
    """계획이 마스터의 동결 값과 같은지. 다른 점의 목록(비면 같다)."""
    errs = []
    if plan["plan_id"] != q["plan_id"]:
        errs.append(f"plan_id {plan['plan_id']} != 동결 {q['plan_id']}")
    if list(plan["maps"]) != list(master["s1_maps"]["ids"]):
        errs.append("지도 목록이 동결 값과 다르다")
    got = {u["unit_id"]: (u["condition"], u["model"], int(u["seed"])) for u in plan["units"]}
    want = {k: (v["condition"], v["model"], int(v["seed"])) for k, v in q["units"].items()}
    if got != want:
        errs.append(f"단위 이름이 동결 값과 다르다(계획 {sorted(got)[:2]}..., 동결 {sorted(want)[:2]}...)")
    return errs


#: 에피소드 결과를 좌우하는 소스 묶음. 계획 생성 도구(``sim2d_gen3/nbtools``)는 계획 내용 해시가 따로 지킨다.
SOURCE_GLOBS = ("scripts/gen3/eval_suite.py", "scripts/gen3/run_benchmark.py", "scripts/posttraining_frontier.py", "env.py",
                "sim2d/*.py", "sim2d_gen3/*.py", "sim2d_gen3/experiment/*.py")


def source_digest(root: Path = ROOT) -> Tuple[str, Dict[str, str]]:
    """소스 묶음의 해시(파일마다 줄바꿈을 LF로 맞춘 SHA-256, 경로 순으로 묶은 SHA-256)와 파일별 해시."""
    import hashlib
    files: Dict[str, str] = {}
    for pat in SOURCE_GLOBS:
        for p in sorted(Path(root).glob(pat)):
            if p.is_file():
                rel = p.relative_to(root).as_posix()
                files[rel] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    blob = "".join(f"{k}\t{v}\n" for k, v in sorted(files.items()))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest(), files


def check_source(masters: Dict[str, dict], root: Path = ROOT) -> List[str]:
    """지금 작업 폴더의 소스 묶음이 동결 값과 같은지. 다르면 바뀐 파일 목록(다른 개정이 시뮬레이터나 하네스를 바꾼 경우)."""
    frozen = masters["s1a"]["s1_source"]
    digest, files = source_digest(root)
    if digest == frozen["sha256"]:
        return []
    changed = sorted(k for k in set(files) | set(frozen["files"]) if files.get(k) != frozen["files"].get(k))
    return [f"소스 묶음이 동결 값과 다르다(바뀐 파일 {len(changed)}개: {', '.join(changed[:8])}). "
            f"S1 동결 커밋으로 checkout하거나 동결을 다시 한다"]


def plan_digest(plan: dict) -> str:
    """계획 내용 전체(생성 시각 ``created_at`` 제외)의 정규 JSON SHA-256. 실효 설정(목표 탐색률, 배치, 단위의 정책 규칙,
    규약 상수 등)이 모두 들어간다."""
    import hashlib
    body = {k: v for k, v in plan.items() if k != "created_at"}
    blob = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def plan_file_problems(q: dict, path: Path) -> List[str]:
    """계획 파일이 동결 내용과 같은지(파일을 다시 읽는다). 다른 점의 목록."""
    try:
        plan = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{q['shard']}: 계획 파일을 읽지 못했다({exc})"]
    errs = []
    if plan.get("plan_id") != q["plan_id"]:
        errs.append(f"{q['shard']}: 계획 파일의 plan_id {plan.get('plan_id')!r} != 동결 {q['plan_id']!r}")
    if plan_digest(plan) != q["plan_sha256"]:
        errs.append(f"{q['shard']}: 계획 파일 내용이 동결 내용과 다르다({path}). 같은 이름의 기존 파일이면 지우고 plan을 다시 한다")
    if plan.get("unlock_record") is not None or plan.get("suite_dir") is not None:
        errs.append(f"{q['shard']}: 계획 파일에 해제 기록이나 다른 지도 위치가 있다")
    return errs


def expected_queue(masters: Dict[str, dict]) -> List[dict]:
    """마스터에서 다시 만든 대기열 항목(계획 경로와 출력 폴더 포함). 순서: 우선순위, 예상 시간이 긴 조각 먼저."""
    from sim2d_gen3.nbtools import common as nbc
    queue = []
    for name, m in masters.items():
        check_split(name, m["split"])
        for q in m["s1_queue"]:
            od = nbc.output_dir(q["shard"], root=ROOT)
            queue.append({"shard": q["shard"], "set": name, "priority": int(q["priority"]), "required": bool(q["required"]),
                          "est_hours": float(q["est_hours"]), "plan": str(od / "plans" / f"{q['plan_id']}.json"),
                          "out_dir": str(od), "plan_id": q["plan_id"], "plan_sha256": q["plan_sha256"],
                          "units": sorted(q["units"])})
    queue.sort(key=lambda r: (r["priority"], -r["est_hours"]))
    return queue


def plan_shards(masters: Dict[str, dict], out: Path) -> List[dict]:
    """조각 계획을 동결 마스터에서 만들고, 쓴 파일을 다시 읽어 내용 전체를 대조한다.

    공용 ``write_plan``은 같은 이름의 파일이 이미 있으면 그 파일을 그대로 쓴다. 그래서 새로 만든 계획만이 아니라 디스크의
    파일 내용을 동결 값(``plan_sha256``)과 비교한다(재확인 BLOCKER 1의 반례)."""
    from sim2d_gen3.nbtools import benchmark as nbb, common as nbc
    errs = check_source(masters)
    if errs:
        raise QueueError("; ".join(errs))
    (out / "specs").mkdir(parents=True, exist_ok=True)
    for name, m in masters.items():
        check_split(name, m["split"])
        for q in m["s1_queue"]:
            spec = shard_spec(m, q)
            plan = build_plan(spec)
            errs = plan_matches(m, q, plan)
            if plan_digest(plan) != q["plan_sha256"]:
                errs.append("새로 만든 계획의 내용이 동결 내용과 다르다(코드나 지도 변경)")
            if errs:
                raise QueueError(f"{q['shard']}: " + "; ".join(errs))
            od = nbc.output_dir(q["shard"], root=ROOT)
            path = nbb.write_plan(plan, od)
            errs = plan_file_problems(q, path)
            if errs:
                raise QueueError("; ".join(errs))
            (out / "specs" / f"{q['shard']}.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    queue = expected_queue(masters)
    (out / "queue.json").write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    return queue


def verify_queue(masters: Dict[str, dict], out: Path) -> List[dict]:
    """실행과 재시작 직전: ``queue.json``이 마스터에서 다시 만든 대기열과 같고, 모든 계획 파일 내용이 동결 값과 같은지."""
    errs = check_source(masters)
    if errs:
        raise QueueError("; ".join(errs))
    want = expected_queue(masters)
    try:
        got = json.loads((out / "queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise QueueError(f"queue.json을 읽지 못했다({exc}). plan을 먼저 한다")
    if got != want:
        raise QueueError("queue.json이 동결 마스터에서 만든 대기열과 다르다. plan을 다시 한다")
    errs = [e for q in want for e in plan_file_problems(q, Path(q["plan"]))]
    if errs:
        raise QueueError("; ".join(errs[:10]) + (f" 외 {len(errs) - 10}건" if len(errs) > 10 else ""))
    return want


def cmd_plan(_a) -> int:
    out = out_root()
    queue = plan_shards(load_masters(), out)
    event(out, "plan", shards=len(queue))
    print(f"조각 {len(queue)}개 계획 생성, 계획 id와 단위 이름과 내용 전체가 동결 값과 모두 같다. {out / 'queue.json'}")
    return 0


def event(out: Path, kind: str, **kw: Any) -> None:
    rec = {"t": round(time.time(), 1), "time": time.strftime("%Y-%m-%d %H:%M:%S"), "event": kind, **kw}
    with open(out / "queue_events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def shard_done(q: dict) -> bool:
    units = Path(q["out_dir"]) / "results" / "units"
    return all((units / f"{u}.jsonl").is_file() for u in q["units"])


def mem_available_gb() -> float:
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return -1.0


def rss_mb(pid: int) -> float:
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def child_env() -> dict:
    env = dict(os.environ)
    env.update(NUMBA_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    env.pop("MPLBACKEND", None)
    return env


def write_state(out: Path, **kw: Any) -> None:
    (out / "queue_state.json").write_text(json.dumps(kw, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_run(a) -> int:
    out = out_root()
    queue = verify_queue(load_masters(), out)          # 실행과 재시작 전에 대기열과 계획 내용 전체를 대조한다
    (out / "logs").mkdir(exist_ok=True)
    start_path = out / "queue_start.txt"                 # 마감 시계는 처음 시작한 시각부터 센다
    if start_path.is_file():
        t0 = float(start_path.read_text().split()[0])
        event(out, "restart", max_procs=a.max_procs)
    else:
        t0 = time.time()
        start_path.write_text(f"{t0:.0f} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        event(out, "start", max_procs=a.max_procs, min_avail_gb=a.min_avail_gb, deadline_h=a.deadline_h)
    attempts: Dict[str, int] = {}
    for line in (out / "queue_events.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["event"] == "launch":
            attempts[e["shard"]] = attempts.get(e["shard"], 0) + 1
    pending = [q for q in queue if not shard_done(q) and attempts.get(q["shard"], 0) < MAX_ATTEMPTS]
    failed_final = [q["shard"] for q in queue if not shard_done(q) and attempts.get(q["shard"], 0) >= MAX_ATTEMPTS]
    running: Dict[str, Any] = {}
    skipped: List[str] = []
    stopped = False
    last_mem = 0.0
    while pending or running:
        for name, (proc, q, t_start, errf) in list(running.items()):
            rc = proc.poll()
            if rc is None:
                continue
            del running[name]
            errf.close()
            ok = rc == 0 and shard_done(q)
            event(out, "finish", shard=name, rc=rc, complete=ok, seconds=round(time.time() - t_start))
            print(f"{time.strftime('%H:%M:%S')} 끝: {name} rc={rc} 완료={ok}", flush=True)
            if not ok:
                if attempts.get(name, 0) < MAX_ATTEMPTS:
                    pending.append(q)                     # 한 번 다시(같은 사양)
                    event(out, "retry_queued", shard=name)
                else:
                    failed_final.append(name)
                    event(out, "failed_final", shard=name)
        elapsed_h = (time.time() - t0) / 3600
        stop = (out / "STOP_QUEUE").is_file()
        if stop and not stopped:
            stopped = True
            event(out, "stop_requested")
        while pending and len(running) < a.max_procs and not stop:
            q = pending[0]
            if not q["required"] and elapsed_h >= a.deadline_h:
                pending.pop(0)
                skipped.append(q["shard"])
                event(out, "skip_deadline", shard=q["shard"])
                continue
            avail = mem_available_gb()
            if 0 <= avail < a.min_avail_gb:
                break
            errs = plan_file_problems(q, Path(q["plan"]))       # 시작 직전에 계획 파일을 다시 대조한다
            if errs:
                event(out, "refuse_plan", shard=q["shard"], problems=errs)
                raise QueueError("; ".join(errs))
            pending.pop(0)
            attempts[q["shard"]] = attempts.get(q["shard"], 0) + 1
            errf = open(out / "logs" / f"{q['shard']}.err", "ab")
            proc = subprocess.Popen([sys.executable, str(ROOT / "scripts/gen3/run_benchmark.py"), "--plan", q["plan"]],
                                    cwd=ROOT, env=child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=errf)
            running[q["shard"]] = (proc, q, time.time(), errf)
            event(out, "launch", shard=q["shard"], attempt=attempts[q["shard"]], pid=proc.pid, avail_gb=round(avail, 2))
            print(f"{time.strftime('%H:%M:%S')} 시작: {q['shard']} (우선순위 {q['priority']}, 시도 {attempts[q['shard']]})",
                  flush=True)
        if stop and pending:
            for q in pending:
                event(out, "skip_stop", shard=q["shard"])
            skipped += [q["shard"] for q in pending]
            pending = []
        if time.time() - last_mem >= 10:
            last_mem = time.time()
            with open(out / "mem.tsv", "a") as f:
                f.write("\t".join([f"{time.time():.0f}", f"{mem_available_gb():.2f}"] +
                                  [f"{n}:{rss_mb(p.pid):.0f}" for n, (p, _, _, _) in running.items()]) + "\n")
            write_state(out, ended=False, elapsed_h=round(elapsed_h, 3), running=sorted(running),
                        pending=[q["shard"] for q in pending], skipped=skipped, failed_final=failed_final)
        time.sleep(2)
    required_complete = all(shard_done(q) for q in queue if q["required"])
    write_state(out, ended=True, stopped=stopped, required_complete=required_complete,
                elapsed_h=round((time.time() - t0) / 3600, 3), running=[], pending=[], skipped=skipped,
                failed_final=failed_final, done=[q["shard"] for q in queue if shard_done(q)])
    event(out, "end", required_complete=required_complete, failed_final=failed_final, skipped=len(skipped))
    print(f"대기열 끝: 필수 완료={required_complete}, 실패 {len(failed_final)}, 건너뜀 {len(skipped)}", flush=True)
    return 0 if required_complete else 1


def cmd_status(_a) -> int:
    out = out_root()
    queue = json.loads((out / "queue.json").read_text(encoding="utf-8"))
    st = json.loads((out / "queue_state.json").read_text(encoding="utf-8")) if (out / "queue_state.json").is_file() else {}
    by: Dict[str, List[int]] = {}
    for q in queue:
        key = f"P{q['priority']}{'(필수)' if q['required'] else ''}"
        d = by.setdefault(key, [0, 0])
        d[1] += 1
        d[0] += shard_done(q)
    print("우선순위별 완료/전체:", {k: f"{x}/{n}" for k, (x, n) in sorted(by.items())})
    print("종료:", st.get("ended"), "경과 h:", st.get("elapsed_h"), "실행 중:", st.get("running"),
          "최종 실패:", st.get("failed_final"))
    m = out / "mem.tsv"
    if m.is_file():
        lines = [x for x in m.read_text().splitlines() if x]
        avail = [float(x.split("\t")[1]) for x in lines]
        peak = max((float(t.split(":")[1]) for x in lines for t in x.split("\t")[2:]), default=0)
        print(f"가용 메모리 최소 {min(avail):.1f} GB, 조각 RSS 최대 {peak:.0f} MB, 표본 {len(lines)}")
    return 0


def cmd_analyze(_a) -> int:
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import benchmark_s1_judge as judge                  # 같은 폴더의 판정기(대기열 종료 확인은 판정기가 다시 한다)
    return judge.main(["--out-root", str(out_root())])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    p = sub.add_parser("run")
    p.add_argument("--max-procs", type=int, default=DEFAULT_MAX_PROCS)
    p.add_argument("--min-avail-gb", type=float, default=DEFAULT_MIN_AVAIL_GB)
    p.add_argument("--deadline-h", type=float, default=DEFAULT_DEADLINE_H)
    sub.add_parser("status")
    sub.add_parser("analyze")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        return {"plan": cmd_plan, "run": cmd_run, "status": cmd_status, "analyze": cmd_analyze}[a.cmd](a)
    except QueueError as exc:
        print(f"거부: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
