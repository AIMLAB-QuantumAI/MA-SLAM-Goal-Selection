"""S3 사전등록 v2 실행기(`docs/research/proposal/20261202_s3_prereg.md` 1절, 10절, 13절). 시뮬레이터와 정책을 바꾸지 않는다.

조정(``tune``, train_v2)과 평가(``eval``, val_v2) 두 단계를 S1 v3 실행기(``benchmark_s1_queue.py``)와 같은 방식으로 돌린다:
조각(팔 x 조건 [x 시드])마다 ``sim2d_gen3.nbtools.benchmark.make_plan`` 계획을 만들고 ``scripts/gen3/run_benchmark.py --plan``을
병렬 상한 안에서 실행한다. 모든 계획에 25결정 시점 기록(``checkpoints: [25]``, 계약 C11)을 넣는다.

동결(사양 JSON ``phase2_freeze``, 1단계 값은 바꾸지 않는다)
* ``freeze --stage tune``: 조정 계획(조각별 계획 ID, 계획 내용 해시, 단위), 실효 설정 기대값(``s3_expect``: 하네스와 같은 경로로
  환경을 만들어 구한 조건, 실행 기록, 규약 설정 전체, 팔 식별자), 하네스 해시, 소스 묶음 해시, 팔 소스 해시를 쓴다.
* ``benchmark_s3_tune.py select --write``가 ``selected``를 쓴다.
* ``freeze --stage eval``: 선택값으로 평가 계획과 기대값을 만들고(하네스·소스·팔 소스 해시가 조정 동결 값과 같아야 한다)
  ``phase``를 2로 바꾼다. 그 뒤 커밋한다.

실행과 거부: ``plan``과 ``run``은 지금 소스 묶음이 동결 값과 다르거나, 새로 만든 계획이나 디스크의 계획 파일 내용이 동결 내용과
다르면(같은 이름의 기존 파일 포함) 거부한다. 실행과 재시작 직전에 다시 대조한다. 하네스 표준 출력은 버린다(결과 열람 차단).
대기열 규칙(13.2절): 우선순위 순서, 동시 10개, 가용 메모리 하한 2.5 GB, ``NUMBA_NUM_THREADS=1``, ``OMP_NUM_THREADS=1``, 실패 조각
자동 재시도 1회, 사건 기록 ``queue_events.jsonl`` 누적, ``STOP_QUEUE``로 정지. 우선순위 2는 필수(우선순위 1)가 모두 끝난 뒤
시작하고, 우선순위 3은 대기열 시작 18시간 뒤로는 새로 시작하지 않는다.

    python scripts/gen3/benchmark_s3_queue.py freeze --stage tune|eval
    python scripts/gen3/benchmark_s3_queue.py plan --stage tune|eval
    python scripts/gen3/benchmark_s3_queue.py run --stage tune|eval
    python scripts/gen3/benchmark_s3_queue.py status --stage tune|eval
    python scripts/gen3/benchmark_s3_queue.py analyze --stage tune|eval

출력 위치는 환경변수 ``MA_SLAM_GEN3_OUT``(예: ``~/maslam_out/s3_tune_<날짜>``) 아래 조각 이름 폴더다.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STAGES = ("tune", "eval")
ALLOWED_SPLIT = {"tune": "train_v2", "eval": "val_v2"}
CHECKPOINTS = [25]
DEFAULT_MAX_PROCS = 10
DEFAULT_MIN_AVAIL_GB = 2.5
MAX_ATTEMPTS = 2
#: 소스 묶음(S1 v3의 ``SOURCE_GLOBS``에 하이브리드가 쓰는 ``share_baselines``를 더했다, 사전등록 10절 1).
SOURCE_GLOBS = ("scripts/gen3/eval_suite.py", "scripts/gen3/run_benchmark.py", "scripts/posttraining_frontier.py", "env.py",
                "sim2d/*.py", "sim2d_gen3/*.py", "sim2d_gen3/experiment/*.py", "sim2d_gen3/share_baselines/*.py")
#: 에피소드 시간 추정(초, 사전등록 11.1절 표, 대기열 순서에만 쓴다).
EPISODE_S = {"CUR": (35, 25, 22.2, 89.9, 9.5, 29.7, 18.4), "TCP": (35, 25, 19.4, 48.9, 9.5, 30.3, 18.8),
             "DDS": (35, 25, 20.0, 52.1, 9.8, 28.4, 18.5), "RP": (35, 40, 17.8, 55.5, 39.6, 181.5, 128.5),
             "RS": (35, 40, 20.0, 59.0, 38.0, 130.2, 128.5), "H": (38.5, 37.5, 41.6, 64.9, 14.3, 45.5, 28.2)}
SECONDS_OF = {"H": "H", "HB": "H", "HR": "RS", "HD": "H", "CUR": "CUR", "E2E": "CUR", "TCP": "TCP", "TCP_P1": "TCP",
              "DDS": "DDS", "DDS_P1": "DDS", "RP": "RP", "RS": "RS"}
COND_ORDER = ("rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office")


class QueueError(RuntimeError):
    pass


_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s3q_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def s1q():
    return _module("s1_queue", "scripts/gen3/benchmark_s1_queue.py")


def s3tune():
    return _module("s3_tune", "scripts/gen3/benchmark_s3_tune.py")


def harness():
    return _module("eval_suite", "scripts/gen3/eval_suite.py")


def runner():
    return _module("run_benchmark", "scripts/gen3/run_benchmark.py")


def _s1(name: str):
    return getattr(s1q(), name)


def plan_file_problems(q: Mapping[str, Any], path: Path) -> List[str]:
    return _s1("plan_file_problems")(q, path)


# ------------------------------------------------------------------------------------------------ 해시
def source_digest(root: Path = ROOT) -> Tuple[str, Dict[str, str]]:
    files: Dict[str, str] = {}
    for pat in SOURCE_GLOBS:
        for p in sorted(Path(root).glob(pat)):
            if p.is_file():
                files[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    blob = "".join(f"{k}\t{v}\n" for k, v in sorted(files.items()))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest(), files


def code_hashes(root: Path = ROOT) -> Dict[str, Any]:
    from sim2d_gen3.share_baselines.arm import arm_source_sha256
    digest, files = source_digest(root)
    return {"harness_sha256": files["scripts/gen3/eval_suite.py"], "source_sha256": digest,
            "arm_source_sha256": arm_source_sha256()}


def source_problems(prereg: Mapping[str, Any], root: Path = ROOT) -> List[str]:
    """지금 코드의 하네스·소스 묶음·팔 소스 해시가 동결 값과 같은지(다르면 문제 목록)."""
    p2 = prereg.get("phase2_freeze") or {}
    now = code_hashes(root)
    return [f"{k} now {now[k][:12]} differs from the frozen {str(p2.get(k))[:12]} (checkout the freeze commit)"
            for k in ("harness_sha256", "source_sha256", "arm_source_sha256") if p2.get(k) != now[k]]


# ------------------------------------------------------------------------------------------------ 조건과 조각
def stage_layout(prereg: Mapping[str, Any], stage: str) -> Dict[str, Any]:
    """단계의 사용자 정의 조건, 조건 -> [팔, 조건], 조각 정의(조건 목록, 시드, 정책, 우선순위, 필수, 예상 시간)."""
    T = s3tune()
    conds = prereg["conditions"]
    custom: Dict[str, Dict[str, Any]] = {}
    arm_of: Dict[str, List[str]] = {}
    shards: List[Dict[str, Any]] = []

    def add(name: str, arm: str, cond: str, value: Optional[Mapping[str, Any]] = None) -> None:
        custom[name] = T.arm_condition(prereg, arm, cond, value)
        arm_of[name] = [arm, cond]

    def seconds(arm: str, cond: str) -> float:
        return float(EPISODE_S[SECONDS_OF[arm]][COND_ORDER.index(cond)])
    if stage == "tune":
        t = prereg["tuning"]
        entries = [("CUR", "CUR", None)] + [(m, n, c) for m in T.METHODS for n, c in T.candidates(prereg, m)]
        for arm, name, value in entries:
            names = []
            for cond in t["conditions"]:
                cname = f"s3t_{name}_{conds[cond]['prefix']}"
                add(cname, arm, cond, value)
                names.append(cname)
            est = sum(seconds(arm, c) for c in t["conditions"]) * len(t["maps"]["ids"]) * len(t["seeds"]) / 3600
            shards.append({"shard": f"s3t_{name}", "candidate": name, "conditions": names, "seeds": list(t["seeds"]),
                           "baselines": ["R1"], "priority": 0 if arm == "CUR" else 1, "required": True,
                           "est_hours": round(est, 3)})
        return {"split": t["split"], "max_maps": len(t["maps"]["ids"]), "maps": list(t["maps"]["ids"]),
                "custom": custom, "condition_arm": arm_of, "shards": shards}
    ev = prereg["evaluation"]
    sel = (prereg.get("phase2_freeze") or {}).get("selected") or {}
    if sel.get("status") != "SELECTED":
        raise QueueError("phase2_freeze.selected is missing or not SELECTED; run the tuning selection first")
    value = {"H": sel["H"]["share_options"], "TCP": sel["TCP"]["protocol_params"], "DDS": sel["DDS"]["protocol_params"],
             "E2E": sel["E2E"]["protocol_params"], "HR": sel["H"]["share_options"], "HD": sel["H"]["share_options"]}
    arms = [(a, 1, True, list(ev["seeds"])) for a in ("H", "HB", "CUR", "TCP", "DDS", "E2E", "RP", "RS")]
    if sel["TCP"]["candidate"] != "TCP00":                 # P1 설정과 다를 때만 조건부 팔(5.7절)
        arms.append(("TCP_P1", 2, False, list(ev["seeds"])))
    if sel["DDS"]["candidate"] != "DDS00":
        arms.append(("DDS_P1", 2, False, list(ev["seeds"])))
    arms += [(a, 3, False, [0]) for a in ("HR", "HD")]
    for arm, prio, req, seeds in arms:
        for cond in ev["conditions"]:
            cname = f"s3e_{arm}_{conds[cond]['prefix']}"
            add(cname, arm, cond, value.get(arm))
            for s in seeds:
                shards.append({"shard": f"{cname}_s{s}", "arm": arm, "conditions": [cname], "seeds": [int(s)],
                               "baselines": list(ev["policies"]), "priority": prio, "required": req,
                               "est_hours": round(seconds(arm, cond) * len(ev["maps"]["ids"]) * 2 / 3600, 3)})
    return {"split": ev["split"], "max_maps": len(ev["maps"]["ids"]), "maps": list(ev["maps"]["ids"]), "custom": custom,
            "condition_arm": arm_of, "shards": shards}


def shard_spec(layout: Mapping[str, Any], sh: Mapping[str, Any], prereg: Mapping[str, Any]) -> Dict[str, Any]:
    return {"split": layout["split"], "horizon": int(prereg["common"]["horizon"]),
            "n_robots": int(prereg["common"]["n_robots"]), "max_maps": layout["max_maps"],
            "out_subdir": sh["shard"], "baselines": list(sh["baselines"]), "seeds": list(sh["seeds"]),
            "conditions": list(sh["conditions"]), "custom_conditions": {c: layout["custom"][c] for c in sh["conditions"]}}


def build_plan(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """S1 실행기와 같은 계획 생성 경로에 25결정 시점 기록을 더한다(내용 해시에 들어간다)."""
    if spec["split"].startswith("test"):
        raise QueueError(f"split {spec['split']!r} is sealed")
    plan = _s1("build_plan")(dict(spec))
    plan["checkpoints"] = list(CHECKPOINTS)
    return plan


def _plans_for(prereg: Mapping[str, Any], stage: str) -> Tuple[Dict[str, Any], List[Tuple[Dict[str, Any], Dict[str, Any]]]]:
    layout = stage_layout(prereg, stage)
    out = []
    for sh in layout["shards"]:
        plan = build_plan(shard_spec(layout, sh, prereg))
        if list(plan["maps"]) != layout["maps"]:
            raise QueueError(f"{sh['shard']}: the suite maps differ from the prereg map list")
        out.append((sh, plan))
    return layout, out


# ------------------------------------------------------------------------------------------------ 실효 설정 기대값
def expectations(prereg: Mapping[str, Any], layout: Mapping[str, Any],
                 plans: Sequence[Tuple[Dict[str, Any], Dict[str, Any]]], source: str) -> Dict[str, Any]:
    """조건 x 정책마다 하네스와 같은 경로(``run_benchmark.unit_args`` -> ``eval_suite.build_plan``, ``env_kwargs``,
    ``make_protocol``)로 첫 지도의 환경을 만들어(에피소드는 돌리지 않는다) 조건, 실행 기록, 규약 설정 전체, 팔 식별자를 구한다."""
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.link_profiles import profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity
    from sim2d_gen3.transport import protocol_asdict, protocol_record
    h, rb, T = harness(), runner(), s3tune()
    full: Dict[Tuple[str, str], Dict[str, Any]] = {}
    envs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    by_condition: Dict[str, Dict[str, Any]] = {}
    models: Dict[str, Tuple[str, str]] = {}
    for _sh, plan in plans:
        for u in plan["units"]:
            key = (u["condition"], u["model"])
            if key in full:
                continue
            args = rb.unit_args(h, plan, u, None)
            hp = h.build_plan(args)
            suite = hp["_suite"]
            map_id = suite.ids[0]
            share, opts = hp["_share"]
            setup = h.policy_setup(u["policy"])
            loaded = suite.load(map_id)
            kw = h.env_kwargs(args, setup, loaded.metadata)
            if hp["_checkpoints"]:
                kw = dict(kw, checkpoint_decisions=hp["_checkpoints"])
            if h.raw_obs_needed(share, opts):
                kw = dict(kw, raw_obs=True)
            env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES[u["rules"]]),
                          link_profile=u["profile"], protocol=h.make_protocol(args, u["protocol"], u["profile"]),
                          link_seed_salt=h.map_salt(map_id), share_policy=share, share_options=opts, **kw)
            try:
                env.reset(seed=int(u["seed"]))
                cond = {k: v for k, v in h._jsonable(h.episode_conditions(env, int(args.horizon))).items()
                        if k not in ("map_sha256", "map_content_sha256")}
                envs[key] = {"lidar_radius": int(env.lidar_radius),
                             "max_travel_per_decision": int(env.max_travel_per_decision),
                             "local_window": int(env.local_window), "aux_obs": bool(env.aux_obs),
                             "target_coverage": float(env.target_coverage), "suite_kind": suite.kind,
                             "spawn_mode": str(env.spawn_mode)}
                pc = json.loads(json.dumps(protocol_asdict(env.protocol)))
                ident = arm_identity(share=share, share_options=opts, protocol_record=protocol_record(env.protocol),
                                     profile=u["profile"], profile_hash=profile_hash(env.link_profile),
                                     info=str(env.information_structure), source=source)
            finally:
                env.close()
            custom = layout["custom"][u["condition"]]
            if ident["arm_id"] != T.expected_arm_id(custom, source):
                raise QueueError(f"{u['condition']}: the environment's arm differs from the setting's arm")
            full[key] = cond
            models[u["model"]] = (u["policy"], u["rules"])
            bc = {"profile": u["profile"], "protocol": u["protocol"], "share": custom.get("share", "all_pairs"),
                  "share_options": custom.get("share_options"), "protocol_params": custom.get("protocol_params"),
                  "protocol_config": pc, "arm_id": ident["arm_id"]}
            old = by_condition.setdefault(u["condition"], bc)
            if old != bc:
                raise QueueError(f"{u['condition']}: protocol config or arm differs between policies")
    first = next(iter(full.values()))
    common = {k: v for k, v in first.items() if k != "rules_config" and all(d.get(k) == v for d in full.values())}
    env_common = next(iter(envs.values()))
    if any(e != env_common for e in envs.values()):
        raise QueueError("run records (env) differ between conditions")
    by_model = {m: {"policy": pr[0], "rules": pr[1], "conditions": {"rules_config": full[next(k for k in full if k[1] == m)]["rules_config"]}}
                for m, pr in models.items()}
    for c in by_condition:
        some = next(v for k, v in full.items() if k[0] == c)
        by_condition[c]["conditions"] = {k: v for k, v in some.items() if k not in common and k != "rules_config"}
    for (c, m), cond in full.items():
        if {**common, **by_condition[c]["conditions"], **by_model[m]["conditions"]} != cond:
            raise QueueError(f"{c}/{m}: expected conditions cannot be factorized")
    return {"note": "harness path per (condition, policy); episodes were not run", "env": env_common,
            "conditions_common": common, "by_condition": by_condition, "by_model": by_model}


# ------------------------------------------------------------------------------------------------ 동결
FAMILIES = ("factory", "logistics", "office")


def map_family(map_id: str) -> str:
    """지도 id(``synthetic_<계열>__...``)의 계열. 세 계열이 아니면 ``QueueError``."""
    fam = str(map_id).split("__")[0].replace("synthetic_", "")
    if fam not in FAMILIES:
        raise QueueError(f"map {map_id!r} has no known family")
    return fam


def frozen_stage(layout: Mapping[str, Any], plans: Sequence[Tuple[Dict[str, Any], Dict[str, Any]]]) -> Dict[str, Any]:
    fam = {m: map_family(m) for m in layout["maps"]}
    shards = []
    for sh, plan in plans:
        rec = {k: sh[k] for k in sh if k not in ("conditions",)}
        rec.update(conditions=list(sh["conditions"]), plan_id=plan["plan_id"], plan_sha256=_s1("plan_digest")(plan),
                   units={u["unit_id"]: {"condition": u["condition"], "model": u["model"], "seed": int(u["seed"])}
                          for u in plan["units"]})
        shards.append(rec)
    return {"split": layout["split"], "maps": layout["maps"], "map_families": fam, "custom_conditions": layout["custom"],
            "condition_arm": layout["condition_arm"], "shards": shards}


def refuse_nulls(fields: Mapping[str, Any]) -> None:
    """동결 값에 뜻 없는 null이 있으면 쓰지 않는다(판정기의 FAIL-FREEZE (1)과 같은 검사, 감사 A-I3 MINOR-4)."""
    bad = s3tune().null_paths(dict(fields))
    if bad:
        raise QueueError(f"freeze values contain null at {bad[:5]}")


def cmd_freeze(a) -> int:
    T = s3tune()
    path = Path(a.prereg or T.PREREG_PATH)
    prereg = T.load_prereg(path)
    p2 = prereg["phase2_freeze"]
    now = code_hashes()
    if a.stage == "tune":
        if prereg.get("phase") != 1 or (p2.get("plans") or {}).get("tune"):
            raise QueueError("tune plans are already frozen (or the prereg is past phase 1)")
        layout, plans = _plans_for(prereg, "tune")
        fields = dict(now, plans={"tune": frozen_stage(layout, plans)},
                      s3_expect={"tune": dict(expectations(prereg, layout, plans, now["arm_source_sha256"]),
                                              harness_sha256=now["harness_sha256"])})
        refuse_nulls(fields)
        T.write_phase2(path, fields)
        print(f"froze {len(plans)} tuning shards; write and commit {path}")
        return 0
    if (p2.get("selected") or {}).get("status") != "SELECTED":
        raise QueueError("eval freeze needs phase2_freeze.selected with status SELECTED")
    bad = source_problems(prereg)
    if bad:
        raise QueueError("; ".join(bad) + " (the code changed after the tuning freeze)")
    layout, plans = _plans_for(prereg, "eval")
    fields = {"plans": dict(p2["plans"], eval=frozen_stage(layout, plans)),
              "s3_expect": dict(p2["s3_expect"], eval=dict(expectations(prereg, layout, plans, now["arm_source_sha256"]),
                                                           harness_sha256=now["harness_sha256"]))}
    refuse_nulls(dict(p2, **fields))
    T.write_phase2(path, fields, phase=2)
    print(f"froze {len(plans)} evaluation shards and set phase 2; commit {path}")
    return 0


# ------------------------------------------------------------------------------------------------ 계획 파일과 대기열
def out_root() -> Path:
    v = os.environ.get("MA_SLAM_GEN3_OUT")
    if not v:
        raise QueueError("set MA_SLAM_GEN3_OUT (e.g. ~/maslam_out/s3_tune_20261203)")
    return Path(v).expanduser().resolve()


def expected_queue(prereg: Mapping[str, Any], stage: str) -> List[Dict[str, Any]]:
    from sim2d_gen3.nbtools import common as nbc
    frozen = (((prereg.get("phase2_freeze") or {}).get("plans") or {}).get(stage)) or {}
    if not frozen:
        raise QueueError(f"no frozen {stage} plans (benchmark_s3_queue.py freeze --stage {stage})")
    queue = []
    for q in frozen["shards"]:
        od = nbc.output_dir(q["shard"], root=ROOT)
        queue.append({"shard": q["shard"], "priority": int(q["priority"]), "required": bool(q["required"]),
                      "est_hours": float(q["est_hours"]), "plan": str(od / "plans" / f"{q['plan_id']}.json"),
                      "out_dir": str(od), "plan_id": q["plan_id"], "plan_sha256": q["plan_sha256"],
                      "units": sorted(q["units"])})
    queue.sort(key=lambda r: (r["priority"], -r["est_hours"], r["shard"]))
    return queue


def check_stage(prereg: Mapping[str, Any], stage: str) -> None:
    if stage == "eval" and prereg.get("phase") != 2:
        raise QueueError("evaluation needs the phase-2 prereg (freeze --stage eval, then commit)")
    bad = source_problems(prereg)
    if bad:
        raise QueueError("; ".join(bad))


def plan_shards(prereg: Mapping[str, Any], stage: str, out: Path) -> List[Dict[str, Any]]:
    from sim2d_gen3.nbtools import benchmark as nbb
    check_stage(prereg, stage)
    frozen = {q["shard"]: q for q in prereg["phase2_freeze"]["plans"][stage]["shards"]}
    _layout, plans = _plans_for(prereg, stage)
    if sorted(sh["shard"] for sh, _ in plans) != sorted(frozen):
        raise QueueError("the shard set differs from the freeze")
    for sh, plan in plans:
        q = frozen[sh["shard"]]
        if plan["plan_id"] != q["plan_id"] or _s1("plan_digest")(plan) != q["plan_sha256"]:
            raise QueueError(f"{sh['shard']}: the new plan differs from the frozen plan (code or maps changed)")
        units = {u["unit_id"]: {"condition": u["condition"], "model": u["model"], "seed": int(u["seed"])}
                 for u in plan["units"]}
        if units != q["units"]:
            raise QueueError(f"{sh['shard']}: units differ from the freeze")
        from sim2d_gen3.nbtools import common as nbc
        path = nbb.write_plan(plan, nbc.output_dir(sh["shard"], root=ROOT))
        errs = plan_file_problems(q, path)
        if errs:
            raise QueueError("; ".join(errs))
    queue = expected_queue(prereg, stage)
    (out / f"queue_{stage}.json").write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    return queue


def verify_queue(prereg: Mapping[str, Any], stage: str, out: Path) -> List[Dict[str, Any]]:
    check_stage(prereg, stage)
    want = expected_queue(prereg, stage)
    try:
        got = json.loads((out / f"queue_{stage}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise QueueError(f"queue_{stage}.json unreadable ({exc}); run plan first")
    if got != want:
        raise QueueError(f"queue_{stage}.json differs from the frozen queue; run plan again")
    errs = [e for q in want for e in plan_file_problems(q, Path(q["plan"]))]
    if errs:
        raise QueueError("; ".join(errs[:10]))
    return want


def launchable(q: Mapping[str, Any], pending: Sequence[Mapping[str, Any]], running: Mapping[str, Any],
               elapsed_h: float, deadline_h: float) -> Tuple[bool, Optional[str]]:
    """13.2절 규칙: 우선순위 2 이상은 필수 조각이 대기·실행 중이면 시작하지 않고, 우선순위 3은 시작 뒤 ``deadline_h`` 시간이
    지나면 건너뛴다. (시작 가능, 건너뛸 사유)."""
    if q["priority"] >= 3 and elapsed_h >= deadline_h:
        return False, "deadline"
    if q["priority"] >= 2:
        if any(p["required"] for p in pending) or any(r[1]["required"] for r in running.values()):
            return False, None
    return True, None


def cmd_plan(a) -> int:
    out = out_root()
    out.mkdir(parents=True, exist_ok=True)
    queue = plan_shards(s3tune().load_prereg(a.prereg), a.stage, out)
    _s1("event")(out, "plan", stage=a.stage, shards=len(queue))
    print(f"{len(queue)} {a.stage} shards planned; plan ids, units and contents equal the freeze")
    return 0


def cmd_run(a) -> int:
    S = s1q()
    out = out_root()
    prereg = s3tune().load_prereg(a.prereg)
    queue = verify_queue(prereg, a.stage, out)
    (out / "logs").mkdir(exist_ok=True)
    deadline = float(prereg.get("optional_deadline_h", 18))
    start_path = out / "queue_start.txt"
    if start_path.is_file():
        t0 = float(start_path.read_text().split()[0])
        S.event(out, "restart", stage=a.stage, max_procs=a.max_procs)
    else:
        t0 = time.time()
        start_path.write_text(f"{t0:.0f} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        S.event(out, "start", stage=a.stage, max_procs=a.max_procs, min_avail_gb=a.min_avail_gb, deadline_h=deadline)
    attempts: Dict[str, int] = {}
    for line in (out / "queue_events.jsonl").read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        if e["event"] == "launch":
            attempts[e["shard"]] = attempts.get(e["shard"], 0) + 1
    pending = [q for q in queue if not S.shard_done(q) and attempts.get(q["shard"], 0) < MAX_ATTEMPTS]
    failed_final = [q["shard"] for q in queue if not S.shard_done(q) and attempts.get(q["shard"], 0) >= MAX_ATTEMPTS]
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
            ok = rc == 0 and S.shard_done(q)
            S.event(out, "finish", shard=name, rc=rc, complete=ok, seconds=round(time.time() - t_start))
            if not ok:
                if attempts.get(name, 0) < MAX_ATTEMPTS:
                    pending.append(q)
                    pending.sort(key=lambda r: (r["priority"], -r["est_hours"], r["shard"]))
                    S.event(out, "retry_queued", shard=name)
                else:
                    failed_final.append(name)
                    S.event(out, "failed_final", shard=name)
        elapsed_h = (time.time() - t0) / 3600
        stop = (out / "STOP_QUEUE").is_file()
        if stop and not stopped:
            stopped = True
            S.event(out, "stop_requested")
        k = 0
        while k < len(pending) and len(running) < a.max_procs and not stop:
            q = pending[k]
            ok, why = launchable(q, [p for p in pending if p is not q], running, elapsed_h, deadline)
            if why == "deadline":
                pending.pop(k)
                skipped.append(q["shard"])
                S.event(out, "skip_deadline", shard=q["shard"])
                continue
            if not ok:
                k += 1
                continue
            avail = S.mem_available_gb()
            if 0 <= avail < a.min_avail_gb:
                break
            errs = plan_file_problems(q, Path(q["plan"]))
            if errs:
                S.event(out, "refuse_plan", shard=q["shard"], problems=errs)
                raise QueueError("; ".join(errs))
            pending.pop(k)
            attempts[q["shard"]] = attempts.get(q["shard"], 0) + 1
            errf = open(out / "logs" / f"{q['shard']}.err", "ab")
            proc = subprocess.Popen([sys.executable, str(ROOT / "scripts/gen3/run_benchmark.py"), "--plan", q["plan"]],
                                    cwd=ROOT, env=S.child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=errf)
            running[q["shard"]] = (proc, q, time.time(), errf)
            S.event(out, "launch", shard=q["shard"], attempt=attempts[q["shard"]], pid=proc.pid, avail_gb=round(avail, 2))
        if stop and pending:
            for q in pending:
                S.event(out, "skip_stop", shard=q["shard"])
            skipped += [q["shard"] for q in pending]
            pending = []
        if time.time() - last_mem >= 10:
            last_mem = time.time()
            S.write_state(out, ended=False, stage=a.stage, elapsed_h=round(elapsed_h, 3), running=sorted(running),
                          pending=[q["shard"] for q in pending], skipped=skipped, failed_final=failed_final)
        time.sleep(2)
    required_complete = all(S.shard_done(q) for q in queue if q["required"])
    S.write_state(out, ended=True, stage=a.stage, stopped=stopped, required_complete=required_complete,
                  elapsed_h=round((time.time() - t0) / 3600, 3), running=[], pending=[], skipped=skipped,
                  failed_final=failed_final, done=[q["shard"] for q in queue if S.shard_done(q)])
    S.event(out, "end", stage=a.stage, required_complete=required_complete, failed_final=failed_final,
            skipped=len(skipped))
    print(f"queue end: required complete={required_complete}, failed {len(failed_final)}, skipped {len(skipped)}",
          flush=True)
    return 0 if required_complete else 1


def cmd_status(a) -> int:
    S = s1q()
    out = out_root()
    queue = json.loads((out / f"queue_{a.stage}.json").read_text(encoding="utf-8"))
    st = json.loads((out / "queue_state.json").read_text(encoding="utf-8")) if (out / "queue_state.json").is_file() else {}
    by: Dict[str, List[int]] = {}
    for q in queue:
        d = by.setdefault(f"P{q['priority']}{'(required)' if q['required'] else ''}", [0, 0])
        d[1] += 1
        d[0] += S.shard_done(q)
    print("done/total by priority:", {k: f"{x}/{n}" for k, (x, n) in sorted(by.items())})
    print("ended:", st.get("ended"), "elapsed h:", st.get("elapsed_h"), "running:", st.get("running"),
          "failed:", st.get("failed_final"))
    return 0


def cmd_analyze(a) -> int:
    if a.stage == "tune":
        return s3tune().main(["select", "--out-root", str(out_root())] + (["--prereg", a.prereg] if a.prereg else []))
    g3 = _module("g3_decide", "scripts/gen3/analysis/g3_decide.py")
    return g3.main(["judge", "--out-root", str(out_root())] + (["--prereg", a.prereg] if a.prereg else []))


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 queue (prereg sections 10 and 13)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("freeze", "plan", "run", "status", "analyze"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True, choices=STAGES)
        p.add_argument("--prereg", default=None)
        if name == "run":
            p.add_argument("--max-procs", type=int, default=DEFAULT_MAX_PROCS)
            p.add_argument("--min-avail-gb", type=float, default=DEFAULT_MIN_AVAIL_GB)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    try:
        return {"freeze": cmd_freeze, "plan": cmd_plan, "run": cmd_run, "status": cmd_status,
                "analyze": cmd_analyze}[a.cmd](a)
    except QueueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
