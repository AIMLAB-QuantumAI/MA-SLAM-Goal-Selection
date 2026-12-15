"""S4 사전등록 실행기(`docs/research/proposal/20261207_gen38_prereg.md` 5절, 7절, 8절, 12절). 시뮬레이터와 정책을 바꾸지 않는다.

``benchmark_s3_queue.py``의 계획 생성, 실효 설정 기대값, 해시, 대기열 실행기를 그대로 쓴다(별도 모듈 인스턴스로 읽는다).

단계
* ``tune_a``: CUR, H37, H38 후보, 기존 방법 네 종의 첫 설정 x 두 전송(T1, TCP08).
* ``tune_b``: ``tune_a`` 결과에서 도구가 고른 전송(7.2절, ``benchmark_s4_tune.preselect``) 위의 나머지 격자.
* ``eval``: ``phase2_freeze.selected``로 만든 평가 계획(val_v2 새 시드). 선택 상태가 FAIL-FUTILE이고 사양 JSON
  ``g2r.futile_route``(v1.3, 9.7절)가 켜져 있으면 H37과 실행 가능한 기존 방법만 담는다(G2r 단독 경로).

동결: 조정 계획(``plans.tune``)은 ``tune_b``의 **두 전송 모두**를 담아 조정 전에 한 번 동결한다. 실행은 고른 전송만 돈다.

    python scripts/gen3/benchmark_s4_queue.py plan --stage tune_a|tune_b|eval --dry-run
    python scripts/gen3/benchmark_s4_queue.py freeze-values --stage tune|eval [--out F.json] [--write]
    python scripts/gen3/benchmark_s4_queue.py plan --stage tune_a|tune_b|eval [--tune-a <tune_a 출력>]
    python scripts/gen3/benchmark_s4_queue.py run --stage tune_a|tune_b|eval --max-procs 10 --min-avail-gb 2.5 [--max-heavy 4]
    python scripts/gen3/benchmark_s4_queue.py status --stage tune_a|tune_b|eval

출력 위치는 환경변수 ``MA_SLAM_GEN3_OUT``이며 단계마다 다른 폴더를 쓴다.

무거운 조각(사전등록 12절 9, 사양 JSON ``execution.heavy_units``): 목록의 (팔, 조건)을 가진 조각(조정 조각은 설정 하나의 7조건 전체가
한 프로세스라 그 조건을 하나라도 가지면 조각 전체)은 동시에 ``--max-heavy``개(사양 JSON ``execution.max_heavy_default``, v1.1은 4)까지만 돈다. 다른 조각의 동시성(``--max-procs``,
메모리 확인, STOP 파일)은 그대로다. 제한은 대기열 항목의 ``heavy`` 표시와 ``queue_<단계>_limits.json``에 남고, 결과 행과
난수 시드는 바꾸지 않는다(실행 순서와 동시성만 바뀐다).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STAGES = ("tune_a", "tune_b", "eval")
SEALED = ("test_id", "test_family", "test_external", "test_arena")
#: 에피소드 시간 열(S3 11.1절 표, 사전등록 13절). 대기열 순서와 예상 시간에만 쓴다.
SECONDS_OF = {"H38": "H", "H37": "H", "H-L": "H", "H-B": "H",
              "CUR": "CUR", "E2E": "CUR", "TCP": "TCP", "DDS": "DDS", "RP": "RP", "RS": "RS", "MB": "RS", "MO": "RS",
              "DC": "RS", "SH": "RS", "NM": "CUR", "HR": "RS", "HD": "H"}

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s4q_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def tune():
    return _module("s4_tune", "scripts/gen3/benchmark_s4_tune.py")


#: S3 실행기의 별도 인스턴스. 아래에서 S4용 함수로 바꿔 끼우므로 다른 곳이 읽은 S3 모듈에는 영향이 없다.
Q3 = _module("s3_queue", "scripts/gen3/benchmark_s3_queue.py")
QueueError = Q3.QueueError
_T3 = Q3.s3tune()
Q3.s3tune = lambda: SimpleNamespace(
    load_prereg=lambda p: dict(tune().load_prereg(p), optional_deadline_h=1e9),     # S4에는 우선순위 3 마감이 없다
    expected_arm_id=_T3.expected_arm_id, null_paths=_T3.null_paths)

code_hashes = Q3.code_hashes
source_problems = Q3.source_problems


def refuse_sealed(*values: Any) -> None:
    """봉인 분할 이름이 경로, 사양, 행에 나타나면 거부한다(12절 7, FAIL-FREEZE)."""
    for v in values:
        text = str(v)
        hit = [s for s in SEALED if s in text]
        if hit:
            raise QueueError(f"FAIL-FREEZE: sealed split {hit[0]!r} appears in {text[:200]!r}")


# ------------------------------------------------------------------------------------------------ 조각
def _seconds(arm: str, cond: str) -> float:
    return float(Q3.EPISODE_S[SECONDS_OF[arm]][Q3.COND_ORDER.index(cond)])


def tune_layout(prereg: Mapping[str, Any], allow_spec: bool = False) -> Dict[str, Any]:
    """조정 전체(``tune_a``와 두 전송의 ``tune_b``)."""
    T = tune()
    t = prereg["tuning"]
    refuse_sealed(t["split"])
    custom: Dict[str, Dict[str, Any]] = {}
    arm_of: Dict[str, List[str]] = {}
    shards: List[Dict[str, Any]] = []
    for st in T.tuning_settings(prereg, allow_spec):
        names = []
        for cond, ac in T.setting_conditions(prereg, st).items():
            cname = f"s4t_{st['candidate']}_{prereg['conditions'][cond]['prefix']}"
            custom[cname], arm_of[cname] = ac, [st["arm"], cond]
            names.append(cname)
        est = sum(_seconds(st["arm"], c) for c in t["conditions"]) * len(t["maps"]["ids"]) * len(t["seeds"]) / 3600
        shards.append({"shard": f"s4t_{st['candidate']}", "candidate": st["candidate"], "arm": st["arm"],
                       "stage": st["stage"], "transport": st["transport"], "conditions": names, "seeds": list(t["seeds"]),
                       "baselines": list(t["policies"]), "priority": 0 if st["arm"] == "CUR" else 1, "required": True,
                       "est_hours": round(est, 3)})
    return {"split": t["split"], "max_maps": len(t["maps"]["ids"]), "maps": list(t["maps"]["ids"]), "custom": custom,
            "condition_arm": arm_of, "shards": shards}


def eval_values(prereg: Mapping[str, Any], allow_spec: bool = False) -> Dict[str, Any]:
    """평가 팔의 선택값: ``route``(``full`` 또는 v1.3의 ``g2r_h37``), ``H``(H38 값, ``g2r_h37``이면 None),
    ``literature``(방법 -> {options, transport}, 실행 불가 방법은 없음)."""
    T = tune()
    sel = (prereg.get("phase2_freeze") or {}).get("selected")
    if sel is None and allow_spec:                       # 건조 실행: 첫 후보와 T1(수를 세는 자리표시)
        cands, unlatch = T.h38_candidates(prereg, True)
        return {"route": T.ROUTE_FULL, "H": dict(cands[0], loss_unlatch=unlatch),
                "literature": {a: {"options": T.literature_grid(prereg, a)[0], "transport": "T1"} for a in T.LITERATURE}}
    route = T.eval_route(prereg)
    if route is None:
        bad = T.futile_route_problems(prereg)
        raise QueueError(f"phase2_freeze.selected is missing or not SELECTED ({(sel or {}).get('status')}) and the "
                         f"v1.3 G2r route does not apply{' (' + '; '.join(bad) + ')' if bad else ''}; "
                         "no evaluation plan (prereg 7.3, 9.3, 9.7)")
    lit = {a: {"options": e["share_options"], "transport": e["transport"]}
           for a, e in (sel.get("literature") or {}).items() if e["status"] == "SELECTED"}
    if route == T.ROUTE_G2R_H37:
        if not sel.get("literature"):
            raise QueueError("phase2_freeze.selected.literature is missing; the G2r route has no baselines (prereg 9.7)")
        if not lit:                                      # 감사 v1.3 NOTE-1: G2r이 통계 없이 FAIL-INFEAS뿐인 계획은 만들지 않는다
            raise QueueError("no literature baseline is feasible after tuning; the G2r route would only report "
                             "FAIL-INFEAS (prereg 9.5, S2 12.3); ask the research lead before any evaluation")
        return {"route": route, "H": None, "literature": lit}
    return {"route": route, "H": dict(sel["H38"]["values"], loss_unlatch=sel["loss_unlatch"]), "literature": lit}


def eval_layout(prereg: Mapping[str, Any], allow_spec: bool = False) -> Dict[str, Any]:
    T = tune()
    ev = prereg["evaluation"]
    refuse_sealed(ev["split"])
    values = eval_values(prereg, allow_spec)
    literature = [(a, 1, True, list(ev["seeds"]), values["literature"][a]) for a in T.LITERATURE
                  if a in values["literature"]]
    if values["route"] == T.ROUTE_G2R_H37:
        # v1.3(9.7절 경로): H37(모듈 L, B 모두 꺼짐, 선택값을 쓰지 않는다)과 조정에서 실행 가능한 기존 방법만 돈다.
        arms = [(T.FUTILE_ROUTE_ARM, 1, True, list(ev["seeds"]), None)] + literature
    else:
        arms = [(a, 1, True, list(ev["seeds"]), values["H"]) for a in T.FACTORIAL]
        arms += [(a, 1, True, list(ev["seeds"]), None) for a in T.COMPARATORS]
        arms += literature
        arms.append(("NM", 2, False, list(ev["seeds"]), None))
        arms += [(a, 3, False, [int(s) for s in prereg["arms"]["auxiliary"][a]["seeds"]], None) for a in ("HR", "HD")]
    custom: Dict[str, Dict[str, Any]] = {}
    arm_of: Dict[str, List[str]] = {}
    shards: List[Dict[str, Any]] = []
    for arm, prio, req, seeds, value in arms:
        for cond in ev["conditions"]:
            cname = f"s4e_{arm}_{prereg['conditions'][cond]['prefix']}"
            custom[cname], arm_of[cname] = T.arm_condition(prereg, arm, cond, value), [arm, cond]
            for s in seeds:
                shards.append({"shard": f"{cname}_s{s}", "arm": arm, "stage": "eval", "conditions": [cname],
                               "seeds": [int(s)], "baselines": list(ev["policies"]), "priority": prio, "required": req,
                               "est_hours": round(_seconds(arm, cond) * len(ev["maps"]["ids"]) * len(ev["policies"])
                                                  / 3600, 3)})
    return {"split": ev["split"], "max_maps": len(ev["maps"]["ids"]), "maps": list(ev["maps"]["ids"]), "custom": custom,
            "condition_arm": arm_of, "shards": shards}


def stage_layout(prereg: Mapping[str, Any], stage: str, transports: Optional[Mapping[str, str]] = None,
                 allow_spec: bool = False) -> Dict[str, Any]:
    """실행 단계(``tune_a``, ``tune_b``, ``eval``) 또는 동결 단위(``tune``, ``eval``)의 조각."""
    if stage == "eval":
        return eval_layout(prereg, allow_spec)
    layout = tune_layout(prereg, allow_spec)
    if stage == "tune":
        return layout
    keep = [s for s in layout["shards"] if s["stage"] == stage
            and (stage == "tune_a" or transports is None or s["transport"] == transports[s["arm"]])]
    names = {c for s in keep for c in s["conditions"]}
    return dict(layout, shards=keep, custom={k: v for k, v in layout["custom"].items() if k in names},
                condition_arm={k: v for k, v in layout["condition_arm"].items() if k in names})


def counts(layout: Mapping[str, Any]) -> Dict[str, Any]:
    by: Dict[str, Dict[str, Any]] = {}
    for s in layout["shards"]:
        ep = len(s["conditions"]) * len(s["seeds"]) * len(s["baselines"]) * len(layout["maps"])
        d = by.setdefault(f"P{s['priority']}{'(required)' if s['required'] else ''}",
                          {"shards": 0, "episodes": 0, "serial_hours": 0.0})
        d["shards"] += 1
        d["episodes"] += ep
        d["serial_hours"] = round(d["serial_hours"] + s["est_hours"], 3)
    return {"split": layout["split"], "maps": len(layout["maps"]), "custom_conditions": len(layout["custom"]),
            "shards": len(layout["shards"]), "episodes": sum(d["episodes"] for d in by.values()), "by_priority": by}


def plans_for(prereg: Mapping[str, Any], layout: Mapping[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    out = []
    for sh in layout["shards"]:
        plan = Q3.build_plan(Q3.shard_spec(layout, sh, prereg))
        if list(plan["maps"]) != layout["maps"]:
            raise QueueError(f"{sh['shard']}: the suite maps differ from the prereg map list")
        out.append((sh, plan))
    return out


# ------------------------------------------------------------------------------------------------ 시드 대조(8절)
def used_pairs(roots: Iterable[Path], exclude: Iterable[Path] = ()) -> Tuple[Set[Tuple[str, int]], Dict[str, int]]:
    """``roots`` 아래 평가 계획 JSON(``plans/*.json``)과 결과 행(``*.jsonl``, ``*.jsonl.part``)의 (분할, 시드). 강화학습
    ``spec.json``은 읽지 않는다. ``exclude`` 아래(지금 실행의 출력)는 뺀다. 행에서는 분할과 시드 키만 쓴다."""
    skip = [Path(p).resolve() for p in exclude]
    pairs: Set[Tuple[str, int]] = set()
    n = {"plans": 0, "row_files": 0, "rows": 0}

    def excluded(p: Path) -> bool:
        r = p.resolve()
        return any(r == s or s in r.parents for s in skip)
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            raise QueueError(f"seed check root {root} does not exist")
        for dirpath, dirnames, files in os.walk(root):
            d = Path(dirpath)
            if excluded(d):
                dirnames[:] = []
                continue
            for name in files:
                path = d / name
                if d.name == "plans" and name.endswith(".json"):
                    plan = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(plan, dict) and "split" in plan:
                        n["plans"] += 1
                        seeds = list(plan.get("seeds") or []) + [u.get("seed") for u in plan.get("units") or []]
                        pairs.update((str(plan["split"]), int(s)) for s in seeds if isinstance(s, int))
                elif name.endswith((".jsonl", ".jsonl.part")):
                    n["row_files"] += 1
                    with open(path, encoding="utf-8", errors="replace") as f:
                        for line in f:
                            if '"split"' not in line or '"seed"' not in line:
                                continue
                            try:
                                row = json.loads(line)
                            except ValueError:
                                continue
                            if isinstance(row, dict) and "split" in row and isinstance(row.get("seed"), int):
                                n["rows"] += 1
                                pairs.add((str(row["split"]), row["seed"]))
    return pairs, n


def seed_roots(extra: Optional[Sequence[str]] = None) -> List[Path]:
    env = [p for p in os.environ.get("MA_SLAM_SEED_ROOTS", "").split(os.pathsep) if p]
    return [ROOT / "outputs" / "gen3"] + [Path(p).expanduser() for p in list(extra or []) + env]


def check_seeds(prereg: Mapping[str, Any], roots: Sequence[Path], exclude: Sequence[Path] = ()) -> Dict[str, Any]:
    ev = prereg["evaluation"]
    pairs, n = used_pairs(roots, exclude)
    clash = sorted(s for s in ev["seeds"] if (ev["split"], s) in pairs)
    if clash:
        raise QueueError(f"FAIL-FREEZE: evaluation seeds {clash} of {ev['split']} were used before (prereg 8)")
    return dict(n, split=ev["split"], used_seeds=sorted(s for sp, s in pairs if sp == ev["split"]),
                roots=[str(r) for r in roots])


def _exclude_current() -> List[Path]:
    v = os.environ.get("MA_SLAM_GEN3_OUT")
    return [Path(v).expanduser()] if v else []


# ------------------------------------------------------------------------------------------------ 동결 값
def freeze_values(prereg: Mapping[str, Any], stage: str, allow_spec: bool = False) -> Dict[str, Any]:
    """``phase2_freeze``에 적을 값. ``tune``: 해시 셋, ``plans.tune``, ``expect.tune``. ``eval``: ``plans``와 ``expect``에
    ``eval``을 더한 값(하네스, 소스, 팔 소스 해시는 조정 동결과 같아야 한다)."""
    p2 = prereg["phase2_freeze"]
    now = code_hashes()
    if stage == "eval":
        bad = source_problems(prereg)
        if bad:
            raise QueueError("FAIL-FREEZE: " + "; ".join(bad) + " (the code changed after the tuning freeze)")
    layout = stage_layout(prereg, stage, allow_spec=allow_spec)
    plans = plans_for(prereg, layout)
    expect = dict(Q3.expectations(prereg, layout, plans, now["arm_source_sha256"]),
                  harness_sha256=now["harness_sha256"])
    frozen = Q3.frozen_stage(layout, plans)
    if stage == "tune":
        fields = dict(now, plans={"tune": frozen}, expect={"tune": expect})
    else:
        fields = {"plans": dict(p2["plans"], eval=frozen), "expect": dict(p2["expect"], eval=expect)}
    Q3.refuse_nulls(fields if allow_spec else dict(p2, **fields) if stage == "eval" else
                    dict(fields, pilot_replacements=p2["pilot_replacements"]))
    return fields


def cmd_freeze_values(a) -> int:
    path = Path(a.prereg or tune().PREREG_PATH)
    prereg = tune().load_prereg(path)
    p2 = prereg["phase2_freeze"]
    if a.stage not in ("tune", "eval"):
        raise QueueError("freeze-values takes --stage tune or eval")
    if a.write and a.stage == "tune" and (prereg.get("phase") != 1 or p2.get("plans")):
        raise QueueError("writing the tuning freeze needs phase 1 and no frozen plans")
    if a.write and a.stage == "eval" and (prereg.get("phase") != 1 or (p2.get("plans") or {}).get("eval")):
        raise QueueError("writing the evaluation freeze needs phase 1 and no frozen evaluation plan")
    if a.stage == "eval":
        print("seed check:", json.dumps(check_seeds(prereg, seed_roots(a.seed_root), _exclude_current())))
    spec_only = p2.get("pilot_replacements") is None
    if spec_only and (a.write or a.stage == "eval"):
        raise QueueError("phase2_freeze.pilot_replacements must be written first (stage 0 pilot)")
    fields = freeze_values(prereg, a.stage, allow_spec=spec_only)
    if a.out:
        Path(a.out).write_text(json.dumps(fields, ensure_ascii=False, indent=1), encoding="utf-8")
    for k in ("harness_sha256", "source_sha256", "arm_source_sha256"):
        if k in fields:
            print(f"{k}: {fields[k]}")
    frozen = fields["plans"][a.stage]
    print(f"plans.{a.stage}: {len(frozen['shards'])} shards (plan_id, plan_sha256 per shard); "
          f"expect.{a.stage}: {len(fields['expect'][a.stage]['by_condition'])} conditions")
    if spec_only:
        print("note: pilot_replacements is not written yet; these values use the spec grid (not for freezing)")
    if a.write:
        _T3.write_phase2(path, fields, phase=2 if a.stage == "eval" else None)
        print(f"written to {path}; commit it before run")
    return 0


# ------------------------------------------------------------------------------------------------ 대기열
def check_stage(prereg: Mapping[str, Any], stage: str) -> None:
    p2 = prereg.get("phase2_freeze") or {}
    kind = "eval" if stage == "eval" else "tune"
    if stage == "eval" and prereg.get("phase") != 2:
        raise QueueError("FAIL-FREEZE: evaluation needs the phase-2 prereg (freeze-values --stage eval, then commit)")
    if stage != "eval" and prereg.get("phase") not in (1, 2):
        raise QueueError("FAIL-FREEZE: tuning needs prereg phase 1")
    missing = [k for k in ("pilot_replacements", "harness_sha256", "source_sha256", "arm_source_sha256") if not p2.get(k)]
    missing += [f"{k}.{kind}" for k in ("plans", "expect") if not (p2.get(k) or {}).get(kind)]
    if missing:
        raise QueueError(f"FAIL-FREEZE: phase2_freeze is missing {missing}")
    nulls = _T3.null_paths(dict(p2["pilot_replacements"]), "pilot_replacements")
    if nulls:                                          # 판정기 FAIL-FREEZE (1)은 phase2_freeze의 null을 거부한다
        raise QueueError(f"FAIL-FREEZE: null at {nulls[:5]}; write undefined pilot values as the string 'undefined'")
    bad = source_problems(prereg)
    if bad:
        raise QueueError("FAIL-FREEZE: " + "; ".join(bad))


def transports_of(prereg: Mapping[str, Any], out: Path, tune_a: Optional[str] = None) -> Dict[str, str]:
    """``tune_b``의 전송: tune_a 결과에서 도구가 다시 계산한다. ``plan``이 근거를 ``analysis/s4_preselect.json``에 남기고,
    ``run``은 다시 계산한 값이 그 기록과 같은지 확인한다."""
    record = out / "analysis" / "s4_preselect.json"
    old = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else None
    src = tune_a or (old or {}).get("tune_a")
    if not src:
        raise QueueError("tune_b needs --tune-a <tune_a output> (plan) before run")
    try:
        got = tune().preselect_from(prereg, Path(src).expanduser())
    except ValueError as exc:
        raise QueueError(f"preselection refused: {exc}") from None
    if got["status"] != "SELECTED":
        raise QueueError(f"preselection {got['status']}: {got.get('reason') or got['errors'][:5]}")
    new = {a: m["transport"] for a, m in got["methods"].items()}
    if old is not None:
        if {a: m["transport"] for a, m in old["methods"].items()} != new:
            raise QueueError(f"the recorded preselection {record} differs from the recomputed one")
    else:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(got, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    futility_of(prereg, out, Path(src).expanduser())
    return new


def futility_of(prereg: Mapping[str, Any], out: Path, tune_a: Path) -> Dict[str, Any]:
    """15절 6: 무익 검사는 첫 하위 단계(tune_a)가 끝나면 바로 계산한다. tune_b 계획과 실행 전에 계산해
    ``analysis/s4_futility.json``에 남기고, 계산할 수 없으면(INVALID) tune_b를 거부한다. FAIL-FUTILE과 FAIL-INFEAS는
    보고만 한다(평가를 막는 판정은 ``select``가 한다)."""
    rows, failed, _ = tune().read_rows(prereg, tune_a, "tune_a")
    early = tune().early_futility(prereg, rows, prereg["phase2_freeze"]["arm_source_sha256"], failed)
    if early["status"] == "INVALID":
        raise QueueError(f"the futility check (prereg 7.3, section 15 item 6) cannot be computed: "
                         f"{(early.get('errors') or [])[:5]}")
    record = out / "analysis" / "s4_futility.json"
    if record.is_file():
        old = json.loads(record.read_text(encoding="utf-8"))
        if (old.get("status"), old.get("chosen")) != (early["status"], early.get("chosen")):
            raise QueueError(f"the recorded futility check {record} differs from the recomputed one")
    else:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(early, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if early["status"] != "SELECTED":
        print(f"note: early futility check {early['status']}: {early.get('reason', '')} "
              f"(reported only; select decides the evaluation)", file=sys.stderr)
    return early


def heavy_units(prereg: Mapping[str, Any]) -> List[Dict[str, str]]:
    """사양 JSON ``execution.heavy_units``(12절 9). 항목마다 팔과 조건이 사양에 있어야 한다."""
    units = list((prereg.get("execution") or {}).get("heavy_units") or [])
    known = set(prereg["conditions"])
    for u in units:
        if not isinstance(u, Mapping) or not u.get("arm") or u.get("condition") not in known:
            raise QueueError(f"execution.heavy_units entry {u!r} needs an arm and a condition of the prereg")
    return [dict(u) for u in units]


def default_max_heavy(prereg: Mapping[str, Any]) -> int:
    return int((prereg.get("execution") or {}).get("max_heavy_default", 1))


def is_heavy(shard: Mapping[str, Any], condition_arm: Mapping[str, Sequence[str]],
             units: Sequence[Mapping[str, str]]) -> bool:
    """조각의 (팔, 조건) 가운데 하나라도 무거운 단위 목록에 있으면 무거운 조각이다. 조정 조각은 설정 하나의 7조건을
    한 프로세스가 순서대로 돌리므로 그 조건을 하나라도 가지면 조각 전체가 무겁다. 평가 조각은 (팔, 조건, 시드) 하나다."""
    keys = {(u["arm"], u["condition"]) for u in units}
    return any((condition_arm[c][0], condition_arm[c][1]) in keys for c in shard["conditions"])


def expected_queue(prereg: Mapping[str, Any], stage: str, transports: Optional[Mapping[str, str]] = None
                   ) -> List[Dict[str, Any]]:
    """동결 조각에서 만든 대기열. 항목마다 ``heavy``(무거운 조각 여부)를 더한다. 값은 동결 계획과 사양 JSON에서만 정해져
    ``verify_queue``가 대기열 파일과 대조한다."""
    kind = "eval" if stage == "eval" else "tune"
    frozen = prereg["phase2_freeze"]["plans"][kind]
    shards = [q for q in frozen["shards"] if stage == "eval" or (q["stage"] == stage and (
        stage == "tune_a" or q["transport"] == transports[q["arm"]]))]
    view = {"phase2_freeze": {"plans": {stage: dict(frozen, shards=shards)}}}
    units = heavy_units(prereg)
    by = {q["shard"]: q for q in shards}
    return [dict(q, heavy=is_heavy(by[q["shard"]], frozen["condition_arm"], units))
            for q in Q3.expected_queue(view, stage)]


def _out() -> Path:
    out = Q3.out_root()
    refuse_sealed(out)
    return out


def _check_out_stage(out: Path, stage: str) -> None:
    for name in (f"queue_{s}.json" for s in STAGES if s != stage):
        if (out / name).is_file():
            raise QueueError(f"{out} already holds {name}; use a separate MA_SLAM_GEN3_OUT per stage")


def limits_path(out: Path, stage: str) -> Path:
    return out / f"queue_{stage}_limits.json"


def check_max_heavy(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise QueueError(f"--max-heavy must be an integer >= 1, got {value!r}")
    return value


def write_limits(prereg: Mapping[str, Any], stage: str, out: Path, queue: Sequence[Mapping[str, Any]],
                 max_heavy: Optional[int] = None, *, run: bool = False) -> Dict[str, Any]:
    """무거운 조각 제한을 ``queue_<단계>_limits.json``에 적는다(감사자용). ``plan``은 ``max_heavy``(계획 값)를, ``run``은
    실제로 쓴 값(``run_max_heavy``)을 더한다. 대기열 항목의 ``heavy`` 표시는 사양과 동결 계획에서 정해지므로 여기서 다시
    적을 뿐이다."""
    path = limits_path(out, stage)
    rec = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    limit = check_max_heavy(default_max_heavy(prereg) if max_heavy is None else max_heavy)
    rec.update(stage=stage, heavy_units=heavy_units(prereg), heavy_shards=sorted(q["shard"] for q in queue if q.get("heavy")),
               total_shards=len(queue),
               rule="shards with a (arm, condition) in heavy_units run at most max_heavy at a time; other shards keep "
                    "the existing concurrency; result rows and random seeds are not affected")
    rec["run_max_heavy" if run else "max_heavy"] = limit
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


def plan_shards(prereg: Mapping[str, Any], stage: str, out: Path, tune_a: Optional[str] = None,
                seed_root: Optional[Sequence[str]] = None, max_heavy: Optional[int] = None) -> List[Dict[str, Any]]:
    from sim2d_gen3.nbtools import benchmark as nbb, common as nbc
    limit = check_max_heavy(default_max_heavy(prereg) if max_heavy is None else max_heavy)    # 파일을 쓰기 전에 거부한다
    check_stage(prereg, stage)
    _check_out_stage(out, stage)
    transports = transports_of(prereg, out, tune_a) if stage == "tune_b" else None
    if stage == "eval":
        check_seeds(prereg, seed_roots(seed_root), [out])
    layout = stage_layout(prereg, stage, transports)
    queue = expected_queue(prereg, stage, transports)
    frozen = {q["shard"]: q for q in prereg["phase2_freeze"]["plans"]["eval" if stage == "eval" else "tune"]["shards"]}
    if sorted(s["shard"] for s in layout["shards"]) != sorted(q["shard"] for q in queue):
        raise QueueError("FAIL-FREEZE: the shard set differs from the freeze")
    for sh, plan in plans_for(prereg, layout):
        q = frozen[sh["shard"]]
        units = {u["unit_id"]: {"condition": u["condition"], "model": u["model"], "seed": int(u["seed"])}
                 for u in plan["units"]}
        if plan["plan_id"] != q["plan_id"] or Q3._s1("plan_digest")(plan) != q["plan_sha256"] or units != q["units"]:
            raise QueueError(f"FAIL-FREEZE: {sh['shard']}: the new plan differs from the frozen plan (code or maps)")
        path = nbb.write_plan(plan, nbc.output_dir(sh["shard"], root=ROOT))
        errs = Q3.plan_file_problems(q, path)
        if errs:
            raise QueueError("; ".join(errs))
    (out / f"queue_{stage}.json").write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    write_limits(prereg, stage, out, queue, limit)
    return queue


def verify_queue(prereg: Mapping[str, Any], stage: str, out: Path) -> List[Dict[str, Any]]:
    check_stage(prereg, stage)
    refuse_sealed(out)
    _check_out_stage(out, stage)
    transports = transports_of(prereg, out) if stage == "tune_b" else None
    want = expected_queue(prereg, stage, transports)
    try:
        got = json.loads((out / f"queue_{stage}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise QueueError(f"queue_{stage}.json unreadable ({exc}); run plan first")
    if got != want:
        raise QueueError(f"queue_{stage}.json differs from the frozen queue; run plan again")
    refuse_sealed(*[q["plan"] for q in want])
    errs = [e for q in want for e in Q3.plan_file_problems(q, Path(q["plan"]))]
    if errs:
        raise QueueError("FAIL-FREEZE: " + "; ".join(errs[:10]))
    if stage == "eval":
        check_seeds(prereg, seed_roots(), [out])
    return want


#: 실행 중인 대기열의 무거운 조각 동시 실행 상한. ``cmd_run``이 정하고, ``None``이면 제한하지 않는다(S3 실행기 호출 등).
HEAVY: Dict[str, Optional[int]] = {"limit": None}


def heavy_running(running: Mapping[str, Any]) -> int:
    return sum(1 for r in running.values() if r[1].get("heavy"))


def launchable(q: Mapping[str, Any], pending: Sequence[Mapping[str, Any]], running: Mapping[str, Any],
               elapsed_h: float, deadline_h: float) -> Tuple[bool, Optional[str]]:
    """무거운 조각은 이미 도는 무거운 조각이 ``HEAVY["limit"]``개이면 시작하지 않는다(다른 조각은 막지 않으므로 S3 실행기의
    루프가 대기열의 다음 조각을 본다). 우선순위 2, 3은 필수 조각이 모두 끝난 뒤 시작한다. S4에는 마감 건너뛰기가 없다."""
    limit = HEAVY["limit"]
    if q.get("heavy") and limit is not None and heavy_running(running) >= limit:
        return False, None
    if q["priority"] >= 2 and (any(p["required"] for p in pending) or any(r[1]["required"] for r in running.values())):
        return False, None
    return True, None


Q3.verify_queue = verify_queue
Q3.launchable = launchable


def cmd_plan(a) -> int:
    prereg = tune().load_prereg(a.prereg)
    if a.dry_run:
        layout = stage_layout(prereg, a.stage, {m: "T1" for m in tune().LITERATURE} if a.stage == "tune_b" else None,
                              allow_spec=True)
        if not a.no_build:
            plans_for(prereg, layout)
        print(json.dumps(counts(layout), ensure_ascii=False, indent=1))
        if a.stage == "tune_b":
            print("dry run: T1 stands in for the preselected transport")
        if a.stage == "eval" and not (prereg.get("phase2_freeze") or {}).get("selected"):
            print("dry run: first candidates and T1 stand in for the selected settings")
        if a.stage == "eval":
            print("seed check:", json.dumps(check_seeds(prereg, seed_roots(a.seed_root), _exclude_current())))
        return 0
    out = _out()
    out.mkdir(parents=True, exist_ok=True)
    queue = plan_shards(prereg, a.stage, out, a.tune_a, a.seed_root, getattr(a, "max_heavy", None))
    heavy = sum(1 for q in queue if q.get("heavy"))
    Q3._s1("event")(out, "plan", stage=a.stage, shards=len(queue), heavy_shards=heavy)
    print(json.dumps(counts(stage_layout(prereg, a.stage, transports_of(prereg, out) if a.stage == "tune_b" else None)),
                     ensure_ascii=False, indent=1))
    print(f"{len(queue)} {a.stage} shards planned ({heavy} heavy); plan ids, units and contents equal the freeze")
    return 0


def cmd_run(a) -> int:
    out = _out()
    a.prereg = a.prereg or str(tune().PREREG_PATH)
    prereg = tune().load_prereg(a.prereg)
    max_heavy = check_max_heavy(default_max_heavy(prereg) if getattr(a, "max_heavy", None) is None else a.max_heavy)
    queue = verify_queue(prereg, a.stage, out)         # 기록 전에 대기열이 동결과 같은지 확인한다(실행기가 다시 확인한다)
    write_limits(prereg, a.stage, out, queue, max_heavy, run=True)
    Q3._s1("event")(out, "heavy_limit", stage=a.stage, max_heavy=max_heavy,
                    heavy_shards=sum(1 for q in queue if q.get("heavy")))
    HEAVY["limit"] = max_heavy
    try:
        return Q3.cmd_run(a)
    finally:
        HEAVY["limit"] = None


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S4 queue (prereg sections 7, 8 and 12)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("freeze-values", "plan", "run", "status"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True, choices=("tune", "eval") if name == "freeze-values" else STAGES)
        p.add_argument("--prereg", default=None)
        if name in ("freeze-values", "plan"):
            p.add_argument("--seed-root", action="append", help="extra output tree for the seed check (repeatable)")
        if name == "freeze-values":
            p.add_argument("--out", default=None, help="write the computed phase2_freeze fields to this JSON file")
            p.add_argument("--write", action="store_true", help="write them into the prereg JSON")
        if name == "plan":
            p.add_argument("--dry-run", action="store_true", help="count shards and episodes without a freeze")
            p.add_argument("--no-build", action="store_true", help="with --dry-run: do not build the plans")
            p.add_argument("--tune-a", default=None, help="tune_a output folder (tune_b only)")
        if name in ("plan", "run"):
            p.add_argument("--max-heavy", type=int, default=None,
                           help="most shards of execution.heavy_units running at a time (default: the prereg's execution.max_heavy_default)")
        if name == "run":
            p.add_argument("--max-procs", type=int, default=Q3.DEFAULT_MAX_PROCS)
            p.add_argument("--min-avail-gb", type=float, default=Q3.DEFAULT_MIN_AVAIL_GB)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    try:
        return {"freeze-values": cmd_freeze_values, "plan": cmd_plan, "run": cmd_run, "status": Q3.cmd_status}[a.cmd](a)
    except (QueueError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
