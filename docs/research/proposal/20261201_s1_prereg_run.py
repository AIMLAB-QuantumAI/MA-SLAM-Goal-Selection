"""S1 사전등록 실행 도구(20261201_s1_prereg.md 8절). 시뮬레이터, 공유 정책, 전송 코드를 바꾸지 않는다.

마스터 사양 두 개(``20261201_s1_prereg_s1a.json``, ``20261201_s1_prereg_e0.json``, 이 파일과 같은 폴더)의 ``s1_queue``를
조각(조건 x 시드 [x 모델]) 사양으로 나누고, 조각마다 ``scripts/gen3/benchmark_p1_matrix.py``로 계획을 만든 뒤
``scripts/gen3/run_benchmark.py --plan``을 우선순위 순서로 병렬 상한 안에서 실행한다(``--start``와 같은 명령과 환경).
결과 위치는 환경변수 ``MA_SLAM_GEN3_OUT``(예: ``~/maslam_out/s1_20261201``) 아래 조각 이름 폴더다.

사용(Ubuntu 복제본 루트, conda 환경 env_2dsimul):
    python docs/research/proposal/20261201_s1_prereg_run.py shards
    nohup python docs/research/proposal/20261201_s1_prereg_run.py run --max-procs 10 --min-avail-gb 2.5 --deadline-h 6 \
        > "$MA_SLAM_GEN3_OUT/queue.log" 2>&1 &
    python docs/research/proposal/20261201_s1_prereg_run.py status
    python docs/research/proposal/20261201_s1_prereg_run.py analyze

멈춤: ``$MA_SLAM_GEN3_OUT/STOP_QUEUE`` 파일을 만들면 새 조각을 시작하지 않는다(도는 조각은 끝까지 돈다).
시운전 전용 옵션 ``--split-override``와 ``--max-maps``는 본 실행에서 쓰지 않는다(쓰면 결과 위치가 달라야 한다).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MASTERS = ("20261201_s1_prereg_s1a.json", "20261201_s1_prereg_e0.json")
JUDGE = HERE / "20261201_s1_prereg_judge.py"
SPEC_KEYS = ("split", "horizon", "n_robots", "max_maps")


def out_root() -> Path:
    v = os.environ.get("MA_SLAM_GEN3_OUT")
    if not v:
        sys.exit("MA_SLAM_GEN3_OUT를 정한다(예: ~/maslam_out/s1_20261201).")
    return Path(v).expanduser().resolve()


def child_env() -> dict:
    env = dict(os.environ)
    env.update(NUMBA_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    env.pop("MPLBACKEND", None)
    return env


def load_masters():
    return [json.loads((HERE / m).read_text(encoding="utf-8")) for m in MASTERS]


def mem_available_gb() -> float:
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 2 ** 20
    except OSError:
        pass
    return -1.0


def rss_mb(pid: int) -> float:
    """프로세스와 자식들의 VmRSS 합(MB). 실행기는 하네스를 같은 프로세스에서 부르므로 보통 자기 값이다."""
    total = 0
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS:"):
                total += int(line.split()[1])
    except OSError:
        return 0.0
    return total / 1024


def cmd_shards(a) -> int:
    out = out_root()
    (out / "specs").mkdir(parents=True, exist_ok=True)
    queue = []
    for m in load_masters():
        for q in m["s1_queue"]:
            spec = {k: m[k] for k in SPEC_KEYS if k in m}
            if a.split_override:
                spec["split"] = a.split_override
            if a.max_maps:
                spec["max_maps"] = int(a.max_maps)
            spec.update(out_subdir=q["shard"], baselines=q["baselines"], seeds=q["seeds"], conditions=q["conditions"],
                        custom_conditions={c: m["custom_conditions"][c] for c in q["conditions"]})
            sp = out / "specs" / f"{q['shard']}.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "scripts/gen3/benchmark_p1_matrix.py"), "--spec", str(sp)],
                               cwd=ROOT, env=child_env(), capture_output=True, text=True)
            if r.returncode != 0:
                print(r.stdout, r.stderr)
                return r.returncode
            info = json.loads(r.stdout.strip().splitlines()[-1])
            queue.append({"shard": q["shard"], "priority": q["priority"], "plan": info["plan_path"],
                          "out_dir": info["out_dir"], "units": info["units"], "maps": info["maps"]})
    if a.only:
        queue = [q for q in queue if q["shard"] in set(a.only)]
    queue.sort(key=lambda q: q["priority"])          # 안정 정렬: 같은 우선순위 안에서는 사양의 순서
    (out / "queue.json").write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"조각 {len(queue)}개, 계획을 {out / 'queue.json'}에 기록")
    return 0


def plan_done(q) -> bool:
    plan = json.loads(Path(q["plan"]).read_text(encoding="utf-8"))
    units = Path(q["out_dir"]) / "results" / "units"
    return all((units / f"{u['unit_id']}.jsonl").is_file() for u in plan["units"] if u["supported"])


def cmd_run(a) -> int:
    out = out_root()
    queue = json.loads((out / "queue.json").read_text(encoding="utf-8"))
    (out / "logs").mkdir(exist_ok=True)
    state_path, mem_path = out / "queue_state.json", out / "mem.tsv"
    start_path = out / "queue_start.txt"            # 마감 시계는 처음 시작한 시각부터 센다(다시 불러도 그대로)
    if start_path.is_file():
        t0 = float(start_path.read_text().split()[0])
    else:
        t0 = time.time()
        start_path.write_text(f"{t0:.0f} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    running, done, failed, skipped = {}, [], [], []
    pending = [q for q in queue if not plan_done(q)]
    done += [q["shard"] for q in queue if q not in pending]
    last_mem = 0.0
    while pending or running:
        for name, (proc, q, t_start) in list(running.items()):
            rc = proc.poll()
            if rc is not None:
                del running[name]
                (done if rc == 0 else failed).append(name)
                print(f"{time.strftime('%H:%M:%S')} 끝: {name} rc={rc} {time.time() - t_start:.0f}s", flush=True)
        elapsed_h = (time.time() - t0) / 3600
        stop = (out / "STOP_QUEUE").is_file()
        while pending and len(running) < a.max_procs and not stop:
            q = pending[0]
            if q["priority"] > 2 and elapsed_h >= a.deadline_h:
                skipped.append(q["shard"])
                pending.pop(0)
                continue
            avail = mem_available_gb()
            if 0 <= avail < a.min_avail_gb:
                break
            pending.pop(0)
            log = open(out / "logs" / f"{q['shard']}.log", "ab")
            proc = subprocess.Popen([sys.executable, str(ROOT / "scripts/gen3/run_benchmark.py"), "--plan", q["plan"]],
                                    cwd=ROOT, env=child_env(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            running[q["shard"]] = (proc, q, time.time())
            print(f"{time.strftime('%H:%M:%S')} 시작: {q['shard']} (우선순위 {q['priority']}, pid {proc.pid}, 가용 {avail:.1f} GB)",
                  flush=True)
        if stop and pending:
            skipped += [q["shard"] for q in pending]
            pending = []
        if time.time() - last_mem >= 10:
            last_mem = time.time()
            with open(mem_path, "a") as f:
                f.write("\t".join([f"{time.time():.0f}", f"{mem_available_gb():.2f}"] +
                                  [f"{n}:{rss_mb(p.pid):.0f}" for n, (p, _, _) in running.items()]) + "\n")
            state_path.write_text(json.dumps({"elapsed_h": round(elapsed_h, 3), "running": sorted(running),
                                              "done": done, "failed": failed, "skipped": skipped,
                                              "pending": [q["shard"] for q in pending]}, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
        time.sleep(2)
    state_path.write_text(json.dumps({"elapsed_h": round((time.time() - t0) / 3600, 3), "running": [], "done": done,
                                      "failed": failed, "skipped": skipped, "pending": []}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    print(f"대기열 끝: 완료 {len(done)}, 실패 {len(failed)}, 건너뜀 {len(skipped)}", flush=True)
    return 1 if failed else 0


def cmd_status(a) -> int:
    out = out_root()
    queue = json.loads((out / "queue.json").read_text(encoding="utf-8"))
    st = json.loads((out / "queue_state.json").read_text(encoding="utf-8")) if (out / "queue_state.json").is_file() else {}
    by_p = {}
    for q in queue:
        d = by_p.setdefault(q["priority"], [0, 0])
        d[1] += 1
        d[0] += plan_done(q)
    print("우선순위별 완료/전체:", {p: f"{x}/{n}" for p, (x, n) in sorted(by_p.items())})
    print("경과 h:", st.get("elapsed_h"), "실행 중:", st.get("running"), "실패:", st.get("failed"))
    m = out / "mem.tsv"
    if m.is_file():
        lines = m.read_text().splitlines()
        avail = [float(x.split("\t")[1]) for x in lines if x]
        peak = max((float(t.split(":")[1]) for x in lines for t in x.split("\t")[2:]), default=0)
        print(f"가용 메모리 최소 {min(avail):.1f} GB, 조각 RSS 최대 {peak:.0f} MB, 표본 {len(lines)}")
    return 0


def done_seeds(out: Path, master: dict, conds, models, seeds):
    """``conds`` x ``models``의 모든 단위가 끝난 시드 목록(조각 폴더의 단위 메타로 확인)."""
    have = set()
    for meta in out.glob("*/results/units/*.meta.json"):
        u = json.loads(meta.read_text(encoding="utf-8"))["unit"]
        if (meta.parent / (meta.name[:-len(".meta.json")] + ".jsonl")).is_file():
            have.add((u["condition"], u["model"], int(u["seed"])))
    return [s for s in seeds if all((c, m, s) in have for c in conds for m in models)]


def run_tool(spec: dict, path: Path) -> None:
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "scripts/gen3/benchmark_p1_analysis.py"), "--spec", str(path)],
                   cwd=path.parent, env=child_env(), check=True, stdout=subprocess.DEVNULL)


def cmd_analyze(a) -> int:
    out = out_root()
    s1a, e0 = load_masters()
    an = out / "analysis"
    an.mkdir(exist_ok=True)
    dirs = sorted(str(p) for p in out.iterdir() if (p / "results" / "units").is_dir())
    cfg = s1a["s1_analysis"]
    models = list(cfg["models"].values())
    report = {}
    # --- S1a 핵심 분석(A, B, 판정): 주 프로필은 핵심 팔과 이상 링크가 모두 끝난 시드로, 대조 프로필은 따로 같은 규칙으로
    def profile_block(profs, seeds, tag):
        arms = lambda p: {**{x: f"{cfg['profiles'][p]}_{x}" for x in cfg["core_arms"]}, "ideal": cfg["ideal_condition"]}  # noqa: E731
        base = dict(dirs=dirs, models=cfg["models"], main={}, n_boot=cfg["n_boot"], seed=cfg["boot_seed"], seeds=seeds)
        d = an / tag
        d.mkdir(exist_ok=True)
        run_tool(dict(base, ref_arm="bcompact", aux={p: arms(p) for p in profs}, out=str(d / "A")), d / "spec_A.json")
        run_tool(dict(base, ref_arm="ref", out=str(d / "B"),
                      aux={f"{p}|vs_{r}": {"ref": f"{cfg['profiles'][p]}_{k}", "relayprio": f"{cfg['profiles'][p]}_relayprio"}
                           for p in profs for r, k in (("tcp", "tcp"), ("dds", "ddsadj"))}), d / "spec_B.json")
        subprocess.run([sys.executable, str(JUDGE), "g1", "--summary-a", str(d / "A/results_summary.json"),
                        "--summary-b", str(d / "B/results_summary.json"), "--dirs", *dirs, "--seeds", *map(str, seeds),
                        "--primary", *[p for p in profs if p in cfg["primary"]], "--out", str(d / "g1_verdict.json")],
                       cwd=ROOT, env=child_env(), check=True)
        return json.loads((d / "g1_verdict.json").read_text(encoding="utf-8"))

    core = [f"{cfg['profiles'][p]}_{arm}" for p in cfg["primary"] for arm in cfg["core_arms"]] + [cfg["ideal_condition"]]
    seeds = done_seeds(out, s1a, core, models, cfg["required_seeds"] + cfg["optional_seeds"])
    report["s1a_seeds"] = seeds
    if not set(cfg["required_seeds"]) <= set(seeds):
        report["g1"] = f"판정 보류: 필수 시드 {cfg['required_seeds']}의 핵심 단위가 끝나지 않았다(끝난 시드 {seeds})"
    else:
        report["g1"] = profile_block(list(cfg["primary"]), seeds, "primary")["verdict"]
    for p in cfg["control"]:
        cc = [f"{cfg['profiles'][p]}_{x}" for x in cfg["core_arms"]] + [cfg["ideal_condition"]]
        cs = done_seeds(out, s1a, cc, models, cfg["required_seeds"] + cfg["optional_seeds"])
        if cs:
            v = profile_block([p], cs, f"control_{cfg['profiles'][p]}")["profiles"][p]
            report[f"control_{p}"] = {"seeds": cs, "category": v["category"], "noninferior": v["noninferior"],
                                      "gain": v["gain"]}
    # --- S1a 보조 팔(기술 통계, 판정에 쓰지 않음): 보조 팔과 기준 팔이 함께 끝난 시드
    sec = [f"{cfg['profiles'][p]}_{x}" for p in cfg["primary"] for x in cfg["secondary_arms"] + ["bcompact"]] + [cfg["ideal_condition"]]
    sseeds = done_seeds(out, s1a, sec, models, [0, 1, 2])
    report["s1a_secondary_seeds"] = sseeds
    if sseeds:
        run_tool(dict(dirs=dirs, models=cfg["models"], main={}, n_boot=cfg["n_boot"], seed=cfg["boot_seed"], seeds=sseeds,
                      ref_arm="bcompact", out=str(an / "A2"),
                      aux={p: {"bcompact": f"{cfg['profiles'][p]}_bcompact",
                               **{x: f"{cfg['profiles'][p]}_{x}" for x in cfg["secondary_arms"]},
                               "ideal": cfg["ideal_condition"]} for p in cfg["primary"]}), an / "spec_A2.json")
    # --- E0
    ecfg = e0["s1_analysis"]
    econds = list(e0["custom_conditions"])
    eseeds = done_seeds(out, e0, econds, list(ecfg["models"].values()), ecfg["required_seeds"])
    report["e0_seeds"] = eseeds
    if not set(ecfg["minimum_seeds"]) <= set(eseeds):
        report["e0"] = f"판정 보류: E0 최소 시드 {ecfg['minimum_seeds']}가 모든 팔에서 끝나지 않았다(끝난 시드 {eseeds})"
    else:
        subprocess.run([sys.executable, str(JUDGE), "e0", "--dirs", *dirs, "--seeds", *map(str, eseeds),
                        "--out", str(an / "e0_verdict.json")], cwd=ROOT, env=child_env(), check=True)
        run_tool(dict(dirs=dirs, models=ecfg["models"], main={c: c for c in econds}, ref_arm="e0_a0", seeds=eseeds,
                      n_boot=5000, seed=20261201, out=str(an / "E0_table")), an / "spec_E0.json")
        report["e0"] = json.loads((an / "e0_verdict.json").read_text(encoding="utf-8"))["hypotheses"]
    (an / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("shards")
    p.add_argument("--only", nargs="*")
    p.add_argument("--split-override")
    p.add_argument("--max-maps", type=int)
    p = sub.add_parser("run")
    p.add_argument("--max-procs", type=int, default=10)
    p.add_argument("--min-avail-gb", type=float, default=2.5)
    p.add_argument("--deadline-h", type=float, default=6.0)   # 우선순위 3 이상의 새 조각을 시작하지 않는 시각(시작 후 시간)
    sub.add_parser("status")
    sub.add_parser("analyze")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    return {"shards": cmd_shards, "run": cmd_run, "status": cmd_status, "analyze": cmd_analyze}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
