"""S1 사전등록 v2 판정기(``docs/research/proposal/20261201_s1_prereg.md`` 4~6절). 결과 행을 읽기만 한다.

생산 경로는 하나다: ``python scripts/gen3/benchmark_s1_judge.py [--out-root <경로>]``(기본은 환경변수 ``MA_SLAM_GEN3_OUT``).
분할, 시드, 프로필, 문턱은 동결된 마스터 사양과 이 파일의 상수에서만 오며 명령행으로 바꿀 수 없다.

순서
1. 대기열 종료 기록(``queue_state.json``의 ``ended``, ``required_complete``)과 살아 있는 실행기가 없음을 확인한다. 아니면 거부.
2. 입력 완전성 검사(:func:`load_validated`): 계획 밖 조각 폴더와 단위, 시험 분할 경로, 중복 단위, 미완료(``.part``)와
   실패 기록, 빈 파일, 행 수, 지도 집합과 지도 해시, 분할, 시드, 조건(프로필, 규약, 인코딩, 공유 정책, 규약 상수), 정책과
   규칙, 지평, 팀 크기, D95 값 범위와 검열 표식의 일관성을 모두 대조한다. 하나라도 어긋나면 판정하지 않고 목록을 쓴다.
3. 사전 산술 부하 비 ρ(:func:`load_ratio`)를 다시 계산해 마스터에 동결된 값과 같은지 본다(코드 변경 감지).
4. G1-S(사전 지정 용량 제한 프로필에서의 우위), G1-N(모든 프로필, 정책별 비열등과 검열 증가), 기술 통계(H, U 등),
   E0(지도 단위 대비)를 계산해 ``analysis/report.json``과 ``analysis/report.md``에 쓴다.

부트스트랩 난수는 비교 묶음의 이름에서 만든 씨앗을 쓴다(파일이나 절의 순서와 무관하게 같은 결과).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MASTER_DIR = ROOT / "docs" / "research" / "proposal"
MASTERS = {"s1a": "20261201_s1_prereg_s1a.json", "e0": "20261201_s1_prereg_e0.json"}

# ------------------------------------------------------------------------------------------ 동결 문턱(사전등록 4~6절)
GAIN_HI = 0.95            # G1-S: relayprio / 기준선 비의 95% 구간 상한 < 0.95(5% 이상 빠름)
DIR_HI = 1.00             # 방향: 상한 < 1.00
NI_HI = 1.05              # G1-N: 상한 < 1.05(5% 한계 비열등, 최대 5% 열화까지 허용)
CENS_EXCESS_MAX = 1       # G1-N: (프로필, 정책, 기준선)마다 "제안만 검열" 쌍 수 상한
RHO_DESIGNATE = 0.5       # G1-S 사전 지정: 가장 빠른 속도에서의 부하 비 ρ_lo >= 0.5
N_BOOT = 5000
BOOT_SEED = 20261201
SENS_MIN_MAPS = 24        # S1a 검열 제외 민감도에 필요한 최소 지도 수(30장 중)
E0_DELTA = 5.0            # E0 실질 효과와 동등 한계(결정)
E0_REF_MIN = 5.0          # E0 기준 효과 a4 - a0 <= -5
E0_FRAC = 0.5             # 설명 비율 문턱
E0_SENS_MIN_MAPS = 14     # E0 검열 제외 민감도 최소 지도 수(18장 중)
BASELINES = ("bcompact", "tcp", "ddsadj")
MODELS = ("R1", "R1+AB")
TEST_PATH = re.compile(r"test_(id|family|external|arena)")
T975 = {2: 4.302653, 3: 3.182446, 4: 2.776445, 5: 2.570582, 6: 2.446912, 7: 2.364624, 8: 2.306004, 9: 2.262157,
        10: 2.228139, 11: 2.200985, 12: 2.178813, 13: 2.160369, 14: 2.144787, 15: 2.131450, 16: 2.119905,
        17: 2.109816, 18: 2.100922, 19: 2.093024, 20: 2.085963, 21: 2.079614, 22: 2.073873, 23: 2.068658,
        24: 2.063899, 25: 2.059539, 26: 2.055529, 27: 2.051831, 28: 2.048407, 29: 2.045230}

#: 사전 산술 부하 모형(4.4절). 값은 하네스가 실제로 쓰는 설정이며 결과에서 오지 않는다. 센서 반경은 하네스 기본 센서 거리
#: 6 m를 칸 0.4 m로 나눈 15칸(``scripts/gen3/eval_suite.py``의 ``DEFAULT_METRES``와 ``map_environment_kwargs``, 결과 행
#: ``conditions.lidar_radius_cells``와 같다). v2는 환경 기본값 5칸을 잘못 썼다(재확인 3절).
LOAD_MODEL = {"n_robots": 16, "lidar_radius_cells": 15, "cells_per_step": 1, "step_s": 1.0,
              "map_w_m": 96.0, "map_h_m": 64.0}


class InputError(RuntimeError):
    def __init__(self, problems: Sequence[str]):
        super().__init__(f"입력 오류 {len(problems)}건")
        self.problems = list(problems)


# ======================================================================================== 사전 산술 부하 비 ρ
def message_sizes(cells: int) -> Tuple[int, int]:
    """compact MAP_DELTA(세로로 이어진 칸 ``cells``개)와 그 ACK의 인코딩 바이트 수(전송 계층이 실제로 쓰는 인코더)."""
    from sim2d.comm import Message, MessageKind, encode_message
    from sim2d_gen3.transport import encode_compact
    msg = Message(MessageKind.MAP_DELTA, 3, 3, 7, 12345, 123.0, [[100, 50 + k, 1] for k in range(cells)])
    ack = Message(MessageKind.ACK, 7, 7, 3, 12345, 123.0, [3, 7, int(MessageKind.MAP_DELTA), 12345, 1])
    return len(encode_compact(msg)), len(encode_message(ack))


def load_ratio(profile_name: str, model: Optional[dict] = None) -> dict:
    """all_pairs 최악 수요 대 채널 용량의 비. 링크 프로필 매개변수, 센서 반경, 이동 속도, 팀 규모, 인코딩만 쓴다.

    한 로봇이 한 마이크로스텝에 새로 보는 칸의 상한 c = 2R + 1(폭 2R+1의 띠를 한 칸 전진), 받을 이웃 F = N - 1(모두 연결),
    이웃마다 메시지 하나와 ACK 하나. 로봇 하나의 수요 D = 8 F (S_msg(c) + S_ack) / dt bit/s. 반송파 감지 범위가 0이면
    로봇마다 자기 무전기(경쟁 영역 1대), 지도 대각선 이상이면 N대가 한 채널을 나눈다(그 사이면 상한 N대).
    ρ = (경쟁 영역 로봇 수 x D) / (속도 x MAC 효율). ρ_lo는 가장 빠른 속도, ρ_hi는 가장 느린 속도에서의 값이다.
    """
    from sim2d_gen3.link_profiles import get_profile
    m = dict(LOAD_MODEL, **(model or {}))
    p = get_profile(profile_name)
    c = 2 * int(m["lidar_radius_cells"]) + 1
    f = int(m["n_robots"]) - 1
    s_msg, s_ack = message_sizes(c * int(m["cells_per_step"]))
    demand = 8.0 * f * (s_msg + s_ack) / float(m["step_s"])
    diag = math.hypot(float(m["map_w_m"]), float(m["map_h_m"]))
    if p.cs_range_m <= 0:
        n_dom, dom_rule = 1, "반송파 감지 없음(로봇마다 자기 무전기)"
    elif p.cs_range_m >= diag:
        n_dom, dom_rule = int(m["n_robots"]), "감지 범위 >= 지도 대각선(모두 한 채널)"
    else:
        n_dom, dom_rule = int(m["n_robots"]), "감지 범위 < 지도 대각선(상한으로 전원)"
    rates = [float(r) for _, r in p.rate_table]
    eff = float(p.mac_efficiency)
    rho_lo = n_dom * demand / (max(rates) * eff)
    rho_hi = n_dom * demand / (min(rates) * eff)
    return {"profile": profile_name, "cells_per_s": c, "fanout": f, "msg_bytes": s_msg, "ack_bytes": s_ack,
            "demand_bps_per_robot": demand, "n_domain": n_dom, "domain_rule": dom_rule, "rate_min_bps": min(rates),
            "rate_max_bps": max(rates), "mac_efficiency": eff, "cs_range_m": float(p.cs_range_m), "map_diag_m": diag,
            "rho_lo": rho_lo, "rho_hi": rho_hi, "designated": bool(rho_lo >= RHO_DESIGNATE)}


# ======================================================================================== 입력 적재와 검증
def load_masters(master_dir: Path = MASTER_DIR) -> Dict[str, dict]:
    return {k: json.loads((Path(master_dir) / v).read_text(encoding="utf-8")) for k, v in MASTERS.items()}


def _cond_spec(master: dict, cond: str) -> dict:
    c = dict(master["custom_conditions"][cond])
    return {"profile": c["profile"], "protocol": c["protocol"], "encoding": c.get("encoding", "json"),
            "share": c.get("share", "all_pairs"), "protocol_params": dict(c.get("protocol_params") or {})}


def _row_record(r: dict) -> dict:
    g = r.get("gen2") or {}
    t = g.get("transport") or {}
    n = r.get("num_agents") or 16
    clock = g.get("clock_s")

    def num(x):
        return float(x) if isinstance(x, (int, float)) and math.isfinite(float(x)) else float("nan")
    return {"d95": int(r["d95"]), "censored": bool(r["censored"]), "family": r.get("map_family"),
            "util": num(t.get("radio_active_ticks")) / (n * num(clock)) if clock else float("nan"),
            "deliv": num(t.get("app_bytes_delivered")) / max(1.0, num(t.get("app_bytes_generated")))
            if t.get("app_bytes_generated") else float("nan"),
            "lat": num(t.get("latency_mean_s")), "comp": num(g.get("mean_components"))}


def expected_unit(master: dict, cond: str, model: str) -> dict:
    """마스터에 동결한 실효 설정 기대값(정책, 규칙, ``conditions``, ``env``, 규약 설정 전체, 하네스 해시).

    ``s1_expect``는 하네스와 같은 경로로 환경만 만들어 얻은 값이다(에피소드는 돌리지 않았다). 결과 행과 메타를 서로가 아니라
    이 독립 기대값에 대조한다(재확인 BLOCKER 1)."""
    ex = master["s1_expect"]
    bc, bm = ex["by_condition"][cond], ex["by_model"][model]
    return {"policy": bm["policy"], "rules": bm["rules"],
            "conditions": {**ex["conditions_common"], **bc["conditions"], **bm["conditions"]},
            "env": {**ex["env"], "harness_sha256": ex["harness_sha256"]},
            "protocol_config": bc["protocol_config"], "harness_sha256": ex["harness_sha256"]}


def _diff_keys(got: Any, want: dict) -> List[str]:
    if not isinstance(got, dict):
        return ["(없음)"]
    return sorted(k for k in set(got) | set(want) if got.get(k) != want.get(k))


def check_row(r: dict, unit: dict, spec: dict, master: dict, expect: dict) -> List[str]:
    """한 행이 계획과 동결 기대값에 맞는지. 어긋난 항목 목록."""
    errs = []
    mp = master["s1_maps"]

    def bad(msg):
        errs.append(f"{unit['unit_id']} {r.get('map_id')}: {msg}")
    if r.get("split") != master["split"]:
        bad(f"분할 {r.get('split')!r}")
    if int(r.get("seed", -1)) != int(unit["seed"]):
        bad(f"시드 {r.get('seed')}")
    if r.get("map_id") not in mp["sha256"]:
        bad("계획 밖 지도")
    elif r.get("map_sha256") != mp["sha256"][r["map_id"]]:
        bad("지도 해시 불일치")
    if r.get("link_profile") != spec["profile"]:
        bad(f"프로필 {r.get('link_profile')!r}")
    if r.get("protocol") != spec["protocol"]:
        bad(f"규약 {r.get('protocol')!r}")
    g = r.get("gen2") or {}
    if g.get("encoding") != spec["encoding"]:
        bad(f"인코딩 {g.get('encoding')!r}")
    if (g.get("share") or {}).get("policy", "all_pairs") != spec["share"]:
        bad(f"공유 정책 {(g.get('share') or {}).get('policy')!r}")
    pc = g.get("protocol_config") or {}
    for k, v in spec["protocol_params"].items():
        if pc.get(k) != v:
            bad(f"규약 상수 {k}={pc.get(k)!r}, 계획 {v!r}")
    if pc != expect["protocol_config"]:
        bad(f"규약 설정이 동결 기대값과 다르다: {_diff_keys(pc, expect['protocol_config'])}")
    if r.get("policy") != expect["policy"] or r.get("rules") != expect["rules"]:
        bad(f"정책 또는 규칙이 동결 기대값과 다르다: {r.get('policy')}/{r.get('rules')}")
    cond = {k: v for k, v in (r.get("conditions") or {}).items() if k not in ("map_sha256", "map_content_sha256")}
    if cond != expect["conditions"]:
        bad(f"실효 설정(conditions)이 동결 기대값과 다르다: {_diff_keys(cond, expect['conditions'])}")
    elif (r.get("conditions") or {}).get("map_sha256") != mp["sha256"].get(r.get("map_id")):
        bad("conditions의 지도 해시 불일치")
    if r.get("env") != expect["env"]:
        bad(f"실행 기록(env)이 동결 기대값과 다르다: {_diff_keys(r.get('env'), expect['env'])}")
    if int(r.get("horizon", -1)) != int(master["horizon"]) or int(r.get("num_agents", -1)) != int(master["n_robots"]):
        bad("지평 또는 팀 크기")
    d = r.get("d95")
    if not isinstance(d, (int, float)) or isinstance(d, bool) or not math.isfinite(float(d)) or float(d) != int(d) \
            or not 1 <= int(d) <= int(master["horizon"]):
        bad(f"D95 값 {d!r}")
    elif not isinstance(r.get("censored"), bool):
        bad("검열 표식이 참거짓이 아니다")
    elif r["censored"] and int(d) != int(master["horizon"]):
        bad("검열인데 D95가 지평이 아니다")
    return errs


def load_validated(out_root: Path, masters: Dict[str, dict], which: str = "required") -> Tuple[Dict[tuple, dict], List[str]]:
    """``which``: "required"(필수 조각만), "optional"(선택 조각 중 끝난 것), "all".

    반환: (표, 문제 목록). 표의 키는 (조건, 모델, 시드, 지도). 문제 목록이 비어 있을 때만 표를 쓴다.
    필수 단위가 없거나 어긋나면 문제다. 선택 단위는 있을 때만 검사한다(없으면 표에 넣지 않는다).
    """
    out_root = Path(out_root)
    problems: List[str] = []
    if TEST_PATH.search(str(out_root).replace("\\", "/")):
        problems.append(f"시험 분할 이름이 들어간 경로: {out_root}")
    shards = {q["shard"]: (name, q) for name, m in masters.items() for q in m["s1_queue"]}
    unit_owner = {u: s for s, (_, q) in shards.items() for u in q["units"]}
    found: Dict[str, List[Path]] = {}
    if out_root.is_dir():
        for d in sorted(p for p in out_root.iterdir() if p.is_dir()):
            if TEST_PATH.search(d.name):
                problems.append(f"시험 분할 이름의 폴더: {d.name}")
            if not (d / "results" / "units").is_dir():
                continue
            if d.name not in shards:
                problems.append(f"계획 밖 조각 폴더: {d.name}")
                continue
            for f in sorted((d / "results" / "units").iterdir()):
                n = f.name
                for suf in (".jsonl.part", ".failed.json", ".meta.json", ".jsonl"):
                    if n.endswith(suf):
                        uid = n[:-len(suf)]
                        break
                else:
                    problems.append(f"알 수 없는 파일: {d.name}/{n}")
                    continue
                if unit_owner.get(uid) != d.name:
                    problems.append(f"계획 밖 단위 또는 다른 조각의 단위: {d.name}/{n}")
                    continue
                if n.endswith(".jsonl"):
                    found.setdefault(uid, []).append(f)
                elif n.endswith(".jsonl.part") or n.endswith(".failed.json"):
                    if shards[d.name][1]["required"] or which != "required":
                        problems.append(f"미완료 또는 실패 기록: {d.name}/{n}")
    else:
        problems.append(f"출력 폴더 없음: {out_root}")
    table: Dict[tuple, dict] = {}
    for sname, (mname, q) in sorted(shards.items()):
        if which == "required" and not q["required"]:
            continue
        if which == "optional" and q["required"]:
            continue
        master = masters[mname]
        for uid, unit in sorted(q["units"].items()):
            unit = dict(unit, unit_id=uid)
            paths = found.get(uid, [])
            if not paths:
                if q["required"]:
                    problems.append(f"필수 단위 없음: {sname}/{uid}")
                continue
            if len(paths) > 1:
                problems.append(f"중복 단위: {uid} {[str(p) for p in paths]}")
                continue
            path = paths[0]
            meta_path = path.with_name(uid + ".meta.json")
            if not meta_path.is_file():
                problems.append(f"메타 없음: {sname}/{uid}")
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                meta_unit = meta["unit"]
            except (ValueError, KeyError) as exc:
                problems.append(f"메타 읽기 실패: {sname}/{uid}: {exc}")
                continue
            spec = _cond_spec(master, unit["condition"])
            expect = expected_unit(master, unit["condition"], unit["model"])
            mu_params = dict(meta_unit.get("protocol_params") or {})
            if (meta_unit.get("unit_id") != uid or meta_unit.get("condition") != unit["condition"]
                    or meta_unit.get("model") != unit["model"] or int(meta_unit.get("seed", -1)) != int(unit["seed"])
                    or meta_unit.get("profile") != spec["profile"] or meta_unit.get("protocol") != spec["protocol"]
                    or meta_unit.get("encoding") != spec["encoding"]
                    or meta_unit.get("share", "all_pairs") != spec["share"] or mu_params != spec["protocol_params"]
                    or meta_unit.get("policy") != expect["policy"] or meta_unit.get("rules") != expect["rules"]):
                problems.append(f"메타의 단위 정의가 동결 계획과 다르다: {sname}/{uid}")
                continue
            if meta.get("plan_id") != q["plan_id"]:
                problems.append(f"메타의 계획 ID {meta.get('plan_id')!r}가 동결 {q['plan_id']!r}와 다르다: {sname}/{uid}")
                continue
            if meta.get("harness_sha256") != expect["harness_sha256"]:
                problems.append(f"메타의 하네스 해시가 동결 값과 다르다: {sname}/{uid}")
                continue
            if list(meta.get("maps") or []) != list(master["s1_maps"]["ids"]):
                problems.append(f"메타의 지도 목록이 동결 값과 다르다: {sname}/{uid}")
                continue
            lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            maps = list(master["s1_maps"]["ids"])
            if len(lines) != len(maps):
                problems.append(f"행 수 {len(lines)} != 지도 {len(maps)}: {sname}/{uid}")
                continue
            seen = set()
            unit_errs: List[str] = []
            recs = {}
            for ln in lines:
                try:
                    r = json.loads(ln)
                except ValueError:
                    unit_errs.append(f"{uid}: JSON 해석 실패")
                    continue
                e = check_row(r, unit, spec, master, expect)
                if r.get("map_id") in seen:
                    e.append(f"{uid} {r.get('map_id')}: 같은 지도 중복")
                seen.add(r.get("map_id"))
                unit_errs += e
                if not e:
                    recs[r["map_id"]] = _row_record(r)
            if seen != set(maps):
                unit_errs.append(f"{uid}: 지도 집합이 계획과 다르다")
            if unit_errs:
                problems += unit_errs
                continue
            for mp, rec in recs.items():
                table[(unit["condition"], unit["model"], int(unit["seed"]), mp)] = rec
    return table, problems


def load_unit_files(files: Dict[Tuple[str, str], Path], seed: int, maps: Sequence[str], map_sha: Dict[str, str],
                    split: str, horizon: int = 1200) -> Tuple[Dict[tuple, dict], List[str]]:
    """재현용 엄격 적재(생산 명령에서는 쓰지 않는다): (조건, 모델) -> 단위 파일 하나를 지정한다.

    파일마다 지도 집합이 ``maps``와 같고, 지도마다 한 행이며, 분할, 시드, 지도 해시, D95 범위, 검열 표식이 맞아야 한다."""
    table, problems = {}, []
    for (cond, model), path in sorted(files.items()):
        path = Path(path)
        if not path.is_file():
            problems.append(f"없음: {path}")
            continue
        seen = set()
        for ln in path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            mp = r.get("map_id")
            ok = (r.get("split") == split and int(r.get("seed", -1)) == seed and mp in map_sha
                  and r.get("map_sha256") == map_sha[mp] and mp not in seen and isinstance(r.get("censored"), bool)
                  and isinstance(r.get("d95"), int) and 1 <= r["d95"] <= horizon
                  and (not r["censored"] or r["d95"] == horizon))
            if not ok:
                problems.append(f"행 불일치: {path.name} {mp}")
                continue
            seen.add(mp)
            table[(cond, model, seed, mp)] = _row_record(r)
        if seen != set(maps):
            problems.append(f"지도 집합 불일치: {path.name} ({len(seen)}장)")
    return table, problems


# ======================================================================================== 추정
def stable_rng(key: str) -> np.random.Generator:
    return np.random.default_rng(int(hashlib.sha256(f"{BOOT_SEED}|{key}".encode()).hexdigest()[:16], 16))


def map_means(tab: Dict[tuple, dict], cond: str, models: Sequence[str], seeds: Sequence[int], maps: Sequence[str],
              field: str = "d95") -> np.ndarray:
    """지도마다 (모델 x 시드) 평균. 칸이 하나라도 없으면 KeyError(검증을 거친 표에서는 생기지 않는다)."""
    return np.array([np.mean([tab[(cond, m, s, mp)][field] for m in models for s in seeds]) for mp in maps], float)


def boot_index(families: Sequence[str], key: str, n_boot: int = N_BOOT) -> np.ndarray:
    """가족 안에서 지도를 복원 추출한 지표 행렬(n_boot x 지도 수). 이름 ``key``에서 씨앗을 만든다."""
    fam = np.asarray(families)
    groups = [np.flatnonzero(fam == f) for f in sorted(set(fam.tolist()))]
    rng = stable_rng(key)
    return np.concatenate([g[rng.integers(0, len(g), size=(n_boot, len(g)))] for g in groups], axis=1)


def ratio_ci(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> dict:
    point = float(num.mean() / den.mean())
    boots = num[idx].mean(axis=1) / den[idx].mean(axis=1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    d = num - den
    return {"ratio": point, "ci_lo": float(lo), "ci_hi": float(hi), "n_maps": int(len(num)),
            "faster_maps": int((d < 0).sum()), "slower_maps": int((d > 0).sum())}


def censored_maps(tab, conds: Sequence[str], models, seeds, maps) -> set:
    return {mp for mp in maps if any(tab[(c, m, s, mp)]["censored"] for c in conds for m in models for s in seeds)}


def ratio_with_sensitivity(tab, num_c: str, den_c: str, models, seeds, maps, fams, key: str) -> dict:
    num = map_means(tab, num_c, models, seeds, maps)
    den = map_means(tab, den_c, models, seeds, maps)
    res = ratio_ci(num, den, boot_index(fams, key))
    cm = censored_maps(tab, (num_c, den_c), models, seeds, maps)
    res["censored_maps"] = len(cm)
    res["censored_episodes"] = {c: int(sum(tab[(c, m, s, mp)]["censored"] for m in models for s in seeds for mp in maps))
                                for c in (num_c, den_c)}
    if cm:
        keep = [i for i, mp in enumerate(maps) if mp not in cm]
        if len(keep) < SENS_MIN_MAPS:
            res["excl_censored"] = "계산 불가(남은 지도 부족)"
        else:
            sub_f = [fams[i] for i in keep]
            res["excl_censored"] = ratio_ci(num[keep], den[keep], boot_index(sub_f, key + "|excl"))
    return res


def label_gain(r: dict) -> str:
    lo, hi = r["ci_lo"], r["ci_hi"]
    if hi < GAIN_HI:
        return "5% 이상 빠름"
    if hi < DIR_HI and lo >= GAIN_HI:
        return "빠르나 5% 미만"
    if hi < DIR_HI:
        return "빠름(5% 여부 미결)"
    if lo > DIR_HI:
        return "느림"
    if lo >= GAIN_HI:
        return "5% 우위 배제(차이 미결)"
    return "미결"


def label_ni(r: dict) -> str:
    if r["ci_hi"] < NI_HI:
        return "비열등(5% 한계)"
    if r["ci_lo"] > DIR_HI:
        return "열세"
    return "미입증"


def cens_excess(tab, prop: str, base: str, model: str, seeds, maps) -> int:
    return int(sum(1 for s in seeds for mp in maps
                   if tab[(prop, model, s, mp)]["censored"] and not tab[(base, model, s, mp)]["censored"]))


def _changes(primary: dict, sens: Any, labeler) -> Optional[bool]:
    if not isinstance(sens, dict):
        return None
    return labeler(primary) != labeler(sens)


def evaluate_s1a(tab: Dict[tuple, dict], design: dict) -> dict:
    """``design``: profiles {프로필: {팔: 조건}}, designated [프로필], g1n_profiles [프로필], models, seeds, maps, families,
    ideal(조건). 팔 이름은 bcompact, tcp, ddsadj, relayprio(필수)."""
    models, seeds, maps, fams = list(design["models"]), list(design["seeds"]), list(design["maps"]), list(design["families"])
    out: Dict[str, Any] = {"seeds": seeds, "models": models, "n_maps": len(maps), "g1s": {}, "g1n": {}, "descriptive": {}}
    for prof in design["designated"]:
        arms = design["profiles"][prof]
        vs = {b: ratio_with_sensitivity(tab, arms["relayprio"], arms[b], models, seeds, maps, fams, f"G1S|{prof}")
              for b in BASELINES}
        for b, r in vs.items():
            r["label"] = label_gain(r)
            r["censoring_dependent"] = _changes(r, r.get("excl_censored"), label_gain)
        out["g1s"][prof] = vs
    passed = bool(design["designated"]) and all(r["label"] == "5% 이상 빠름" for v in out["g1s"].values() for r in v.values())
    cens_dep = any(r.get("censoring_dependent") for v in out["g1s"].values() for r in v.values())
    out["g1s_status"] = ("G1-S 판정 불가(사전 지정 프로필 없음)" if not design["designated"] else
                         ("G1-S 통과" if passed else "G1-S 미통과") + (" (검열 의존)" if cens_dep else ""))
    cells = []
    for prof in design["g1n_profiles"]:
        arms = design["profiles"][prof]
        out["g1n"][prof] = {}
        for model in models:
            vs = {}
            for b in BASELINES:
                r = ratio_with_sensitivity(tab, arms["relayprio"], arms[b], [model], seeds, maps, fams,
                                           f"G1N|{prof}|{model}")
                r["label"] = label_ni(r)
                r["cens_excess"] = cens_excess(tab, arms["relayprio"], arms[b], model, seeds, maps)
                r["cens_excess_ok"] = r["cens_excess"] <= CENS_EXCESS_MAX
                r["censoring_dependent"] = _changes(r, r.get("excl_censored"), label_ni)
                r["point_degraded"] = r["ratio"] > 1.0
                # 하한 > 1.00이면 열화 방향의 근거다. 상한 < 1.05와 함께 나오면 5% 한계 안의 작은 열화(통과는 유지)
                r["degradation_evidence"] = r["ci_lo"] > DIR_HI
                r["label_final"] = "검열 증가" if not r["cens_excess_ok"] else r["label"]
                vs[b] = r
                cells.append((prof, model, b, r))
            out["g1n"][prof][model] = vs
    fail = [{"profile": p, "model": m, "baseline": b, "label": r["label"], "ratio": r["ratio"], "ci_hi": r["ci_hi"],
             "cens_excess": r["cens_excess"], "label_final": r["label_final"]}
            for p, m, b, r in cells if r["label_final"] != "비열등(5% 한계)"]
    out["g1n_fail_cells"] = fail
    out["g1n_status"] = "G1-N 통과" if (cells and not fail) else "G1-N 미통과"
    out["summary"] = f"{out['g1s_status']} / {out['g1n_status']}"
    for prof, arms in design["profiles"].items():
        desc: Dict[str, Any] = {}
        if design.get("ideal"):
            ideal = map_means(tab, design["ideal"], models, seeds, maps)
            base = map_means(tab, arms["bcompact"], models, seeds, maps)
            r = ratio_ci(base, ideal, boot_index(fams, f"H|{prof}"))
            desc["H"] = {"value": r["ratio"], "ci": [r["ci_lo"], r["ci_hi"]]}
        for arm in ("bcompact",) + tuple(a for a in ("relayprio",) if a in arms):
            desc[arm] = {f: float(np.nanmean([tab[(arms[arm], m, s, mp)][f] for m in models for s in seeds for mp in maps]))
                         for f in ("util", "lat", "deliv", "comp")}
        if design.get("ideal"):
            desc["ideal"] = {f: float(np.nanmean([tab[(design["ideal"], m, s, mp)][f] for m in models for s in seeds
                                                  for mp in maps])) for f in ("util", "lat", "deliv", "comp")}
        desc["pooled_vs_bcompact"] = {}
        for arm in ("tcp", "ddsadj", "relayprio"):
            r = ratio_ci(map_means(tab, arms[arm], models, seeds, maps), map_means(tab, arms["bcompact"], models, seeds, maps),
                         boot_index(fams, f"D|{prof}"))
            desc["pooled_vs_bcompact"][arm] = r
        out["descriptive"][prof] = desc
    return out


def evaluate_secondary(tab, design: dict, arms_extra: Dict[str, Dict[str, str]], seeds: Sequence[int]) -> dict:
    """보조 팔(relaydedup, relaysyncb)의 현행 대비 풀링 비. 기술 통계."""
    models, maps, fams = list(design["models"]), list(design["maps"]), list(design["families"])
    out = {}
    for prof, arms in arms_extra.items():
        base = map_means(tab, design["profiles"][prof]["bcompact"], models, seeds, maps)
        out[prof] = {a: ratio_ci(map_means(tab, c, models, seeds, maps), base, boot_index(fams, f"SEC|{prof}"))
                     for a, c in arms.items()}
    return out


# ---------------------------------------------------------------------------------------- E0
def t_summary(vals: np.ndarray) -> dict:
    n = len(vals)
    mean = float(np.mean(vals))
    sd = float(np.std(vals, ddof=1)) if n > 1 else float("nan")
    se = sd / math.sqrt(n) if n > 1 else float("nan")
    t = T975.get(n - 1, 1.959964 if n - 1 > 29 else float("nan"))
    return {"n_maps": n, "mean": mean, "sd": sd, "se": se, "ci_lo": mean - t * se, "ci_hi": mean + t * se}


def contrast(tab, coefs: Dict[str, float], models, seeds, maps) -> np.ndarray:
    """지도마다 (모델 x 시드) 평균의 선형 대비 sum coef x D95."""
    return sum(c * map_means(tab, cond, models, seeds, maps) for cond, c in coefs.items())


def diff_label(s: dict) -> str:
    if s["ci_hi"] < 0 and s["mean"] <= -E0_DELTA:
        return "앞이 빠름"
    if s["ci_lo"] > 0 and s["mean"] >= E0_DELTA:
        return "앞이 느림"
    if s["ci_lo"] > -E0_DELTA and s["ci_hi"] < E0_DELTA:
        return "동등(5결정 이내)"
    return "미결"


def half_label(s: dict) -> str:
    """대비 값이 음(앞쪽이 절반 이상)인지. 부호는 호출자가 맞춰 둔다."""
    if s["ci_hi"] < 0:
        return "절반 이상"
    if s["ci_lo"] > 0:
        return "절반 미만"
    return "미결"


def _with_sens(tab, coefs, models, seeds, maps, labeler) -> dict:
    s = t_summary(contrast(tab, coefs, models, seeds, maps))
    s["label"] = labeler(s)
    cm = censored_maps(tab, list(coefs), models, seeds, maps)
    s["censored_maps"] = len(cm)
    if cm:
        keep = [mp for mp in maps if mp not in cm]
        if len(keep) < E0_SENS_MIN_MAPS:
            s["excl_censored"] = "계산 불가"
            s["label_final"] = "검열 의존"
        else:
            e = t_summary(contrast(tab, coefs, models, seeds, keep))
            e["label"] = labeler(e)
            s["excl_censored"] = e
            s["label_final"] = s["label"] if e["label"] == s["label"] else "검열 의존"
    else:
        s["label_final"] = s["label"]
    return s


def _h4_from(tab, models, seeds, maps) -> Tuple[str, dict]:
    """주어진 지도에서 H4 표시: b2 - b1이 "앞이 빠름"이고 점추정이 b2 <= b3 <= b1이면 지지."""
    s21 = t_summary(contrast(tab, {"e0_b2": 1.0, "e0_b1": -1.0}, models, seeds, maps))
    s23 = t_summary(contrast(tab, {"e0_b2": 1.0, "e0_b3": -1.0}, models, seeds, maps))
    s31 = t_summary(contrast(tab, {"e0_b3": 1.0, "e0_b1": -1.0}, models, seeds, maps))
    lab = diff_label(s21)
    mono = s23["mean"] <= 0 and s31["mean"] <= 0
    status = ("지지(짧을수록 빠름)" if lab == "앞이 빠름" and mono else
              "동등" if lab == "동등(5결정 이내)" else
              "반대(짧을수록 느림)" if lab == "앞이 느림" else "미결")
    return status, {"b2-b1": dict(s21, label=lab), "b2-b3": s23, "b3-b1": s31, "monotone": mono, "n_maps": len(maps)}


def h4_status(tab, models, seeds, maps) -> Tuple[str, dict]:
    """H4는 b1, b2, b3 세 팔을 함께 쓰므로 검열 처리도 세 팔 공통으로 한다(재확인 BLOCKER 4).

    세 팔 중 어느 에피소드든 검열된 지도가 있으면 그 지도를 뺀 공통 비검열 지도에서 같은 판정을 다시 한다. 남은 지도가
    ``E0_SENS_MIN_MAPS`` 미만이면 "미결(검열로 계산 불가)", 전체 지도와 공통 비검열 지도의 판정(단조 조건 포함)이 다르면
    "미결(검열 의존)"이다. 두 경우 모두 S3의 설계 A 결정을 내리지 않는다."""
    full, d_full = _h4_from(tab, models, seeds, maps)
    cm = censored_maps(tab, ("e0_b1", "e0_b2", "e0_b3"), models, seeds, maps)
    detail = {"all_maps": d_full, "censored_maps": len(cm)}
    if not cm:
        return full, detail
    keep = [mp for mp in maps if mp not in cm]
    if len(keep) < E0_SENS_MIN_MAPS:
        detail["common_uncensored"] = f"계산 불가(남은 지도 {len(keep)}장 < {E0_SENS_MIN_MAPS})"
        return "미결(검열로 계산 불가)", detail
    sub, d_sub = _h4_from(tab, models, seeds, keep)
    detail["common_uncensored"] = d_sub
    if sub != full:
        return "미결(검열 의존)", detail
    return full, detail


def evaluate_e0(tab: Dict[tuple, dict], design: dict) -> dict:
    """``design``: models, seeds, maps(18장). 조건 이름은 e0_a0 ~ e0_b6."""
    M, S, P = list(design["models"]), list(design["seeds"]), list(design["maps"])
    A = lambda i: f"e0_a{i}"  # noqa: E731
    B = lambda i: f"e0_b{i}"  # noqa: E731
    C: Dict[str, dict] = {}

    def diff(name, x, y):
        C[name] = _with_sens(tab, {x: 1.0, y: -1.0}, M, S, P, diff_label)
    diff("a4-a0", A(4), A(0))
    for i in (1, 2, 3):
        diff(f"a{i}-a0", A(i), A(0))
    for i in (5, 6, 7):
        diff(f"a{i}-a4", A(i), A(4))
    for name, x, y in (("b1-b0", 1, 0), ("b1-b6", 1, 6), ("b2-b1", 2, 1), ("b3-b1", 3, 1), ("b2-b3", 2, 3),
                       ("b5-b4", 5, 4), ("b0-b5", 0, 5)):
        diff(name, B(x), B(y))
    C["interaction a3-a2-a1+a0"] = _with_sens(tab, {A(3): 1.0, A(2): -1.0, A(1): -1.0, A(0): 1.0}, M, S, P, diff_label)
    ref = C["a4-a0"]
    ref_ok = ref["ci_hi"] < 0 and ref["mean"] <= -E0_REF_MIN and ref["label_final"] != "검열 의존"
    out: Dict[str, Any] = {"contrasts": C, "reference_ok": ref_ok, "fractions": {}, "hypotheses": {}}
    H = out["hypotheses"]
    if ref_ok:
        # e2e 쪽: (a_i - a0) - 0.5 (a4 - a0) < 0 이면 a_i가 TCP형 이득의 절반 이상을 재현
        for i in (1, 2, 3):
            out["fractions"][f"a{i}"] = _with_sens(tab, {A(i): 1.0, A(0): -1.0 + E0_FRAC, A(4): -E0_FRAC}, M, S, P,
                                                   half_label)
        # TCP형 쪽: 0.5 (a0 - a4) - (a_j - a4) < 0 이면 요인 j를 빼서 TCP형 이득의 절반 이상을 잃는다
        for j in (5, 6, 7):
            out["fractions"][f"a{j}"] = _with_sens(tab, {A(0): E0_FRAC, A(4): -E0_FRAC + 1.0, A(j): -1.0}, M, S, P,
                                                   half_label)
        F = {k: v["label_final"] for k, v in out["fractions"].items()}

        def combine(e2e, tcp):
            a, b = F[e2e], F[tcp]
            if a == "절반 이상" and b == "절반 이상":
                return "강한 지지"
            if "절반 이상" in (a, b) and "절반 미만" in (a, b):
                return "상충"
            if "절반 이상" in (a, b):
                return "부분 지지"
            if a == "절반 미만" and b == "절반 미만":
                return "기각"
            return "미결"
        H["H3 지속성 개입"] = combine("a1", "a5")
        H["H1 재시도 간격과 타이머 개입"] = combine("a2", "a6")
        a7 = C["a7-a4"]["label_final"]
        H["H2 큰 창 개입"] = ("창이 이득의 절반 이상" if F["a7"] == "절반 이상" else
                           "큰 창이 더 빠름" if a7 == "앞이 빠름" else
                           "창 효과 절반 미만" if F["a7"] == "절반 미만" else "미결")
    else:
        H["E0-a"] = "기준 효과 재현 안 됨(a4 - a0의 95% 상한 >= 0 또는 평균 > -5 또는 검열 의존): 설명 비율 판정 안 함"
    inter = C["interaction a3-a2-a1+a0"]["label_final"]
    H["상호작용(a3-a2-a1+a0)"] = {"앞이 빠름": "상승 작용(결합이 합보다 빠름)", "앞이 느림": "상쇄(결합이 합보다 느림)",
                                 "동등(5결정 이내)": "가산", "미결": "미결", "검열 의존": "검열 의존"}[inter]
    h4, out["h4_detail"] = h4_status(tab, M, S, P)
    H["H4 포기 시간(중계)"] = h4
    lab = C["b1-b6"]["label_final"]
    H["H5 억제 대기"] = {"앞이 느림": "지지(대기 10초가 2초보다 느림)", "앞이 빠름": "지지(대기 10초가 2초보다 빠름)",
                     "동등(5결정 이내)": "동등", "미결": "미결", "검열 의존": "검열 의존"}[lab]
    lab = C["b5-b4"]["label_final"]
    H["H5' 묶인 중복 억제 구성"] = {"앞이 느림": "지지(손실 조건에서 느림)", "앞이 빠름": "반대(억제 구성이 빠름)",
                              "동등(5결정 이내)": "동등", "미결": "미결", "검열 의존": "검열 의존"}[lab]
    H["우선순위(b0-b5)"] = C["b0-b5"]["label_final"]
    H["중계에서 전송(b1-b0, 대기 10초)"] = C["b1-b0"]["label_final"]
    out["s3_actions"] = s3_actions(H)
    return out


S3_RULES = {
    "H3 지속성 개입": {"강한 지지": "B의 직접 모드 전송을 TCP형으로 고정하고 영역 요약 기반 구멍 복구(B4)를 넣는다",
                  "부분 지지": "B의 직접 모드 전송을 TCP형으로 고정하고 B4를 넣는다",
                  "기각": "B의 직접 모드는 TCP형으로 두되 B4는 선택 요소로 내리고 S3에서 제거 실험으로 확인한다",
                  "*": "B의 직접 모드는 TCP형(P1 loss30 최선 기준선)으로 두고 B4는 S3에서 제거 실험으로 확인한다"},
    "H1 재시도 간격과 타이머 개입": {"강한 지지": "S3에서 같은 전송의 고정 타이머 대 적응 타이머 대비를 따로 둔 뒤에 적응 타이머를 채택한다",
                          "부분 지지": "S3에서 같은 전송의 고정 타이머 대 적응 타이머 대비를 따로 둔 뒤에 적응 타이머를 채택한다",
                          "*": "타이머 설계는 바꾸지 않는다"},
    "H2 큰 창 개입": {"큰 창이 더 빠름": "직접 모드 창 확대는 S3에서 창 크기 대비와 tcp_held_messages 관측을 따로 동결한 뒤에만 검토한다",
                 "*": "창 설정은 바꾸지 않는다"},
    "H4 포기 시간(중계)": {"지지(짧을수록 빠름)": "설계 A(이웃별 창 W > 1, 정지 상한)를 구현해 B의 중계 모드에 결합한다",
                     "동등": "설계 A를 접고 B만 진행한다",
                     "*": "설계 A 결정을 미루고 E0-c 계측(별도 승인)을 요청한다"},
    "H5 억제 대기": {"지지(대기 10초가 2초보다 느림)": "억제 대기를 ACK 시간에서 분리하고 2초를 기본으로 한다",
                "지지(대기 10초가 2초보다 빠름)": "억제 대기를 ACK 시간에서 분리하고 10초를 기본으로 한다",
                "*": "억제 대기 규칙을 바꾸지 않는다"},
    "H5' 묶인 중복 억제 구성": {"지지(손실 조건에서 느림)": "손실 적응 억제 규칙을 채택하기 전에 S3에서 이미 아는 칸 제외와 삼각 억제를 나눈 대비를 동결한다",
                         "*": "억제 구성을 바꾸지 않는다"},
}


def s3_actions(H: Dict[str, str]) -> Dict[str, str]:
    out = {}
    for k, rules in S3_RULES.items():
        v = H.get(k, "판정 안 함")
        out[k] = rules.get(v, rules["*"])
    return out


# ======================================================================================== 생산 경로
def design_from_master(master: dict, seeds: Sequence[int]) -> dict:
    an = master["s1_analysis"]
    maps = list(master["s1_maps"]["ids"])
    return {"profiles": {p: {a: f"{px}_{a}" for a in an["core_arms"]} for p, px in an["profiles"].items()},
            "designated": [p for p, v in an["designation"].items() if v["designated"]],
            "g1n_profiles": list(an["g1n_profiles"]), "models": list(MODELS), "seeds": list(seeds), "maps": maps,
            "families": [master["s1_maps"]["family"][m] for m in maps], "ideal": an["ideal_condition"]}


def queue_finished(out_root: Path) -> List[str]:
    """대기열이 끝났는지. 문제 목록(비면 끝남)."""
    st_path = out_root / "queue_state.json"
    if not st_path.is_file():
        return ["queue_state.json 없음(대기열을 돌리지 않았거나 다른 위치)"]
    st = json.loads(st_path.read_text(encoding="utf-8"))
    errs = []
    if not st.get("ended"):
        errs.append("대기열이 끝나지 않았다(ended가 참이 아님)")
    if not st.get("required_complete"):
        errs.append("필수 조각이 다 끝나지 않았다")
    try:
        from sim2d_gen3.nbtools import benchmark as nbb
        for d in sorted(p for p in out_root.iterdir() if p.is_dir()):
            if (d / "results" / "run.lock").is_file() and nbb.lock_owner(d)["alive"]:
                errs.append(f"실행 중인 실행기: {d.name}")
    except Exception as exc:  # noqa: BLE001
        errs.append(f"실행기 잠금 확인 실패: {exc}")
    return errs


def verify_designation(master: dict) -> List[str]:
    errs = []
    for prof, v in master["s1_analysis"]["designation"].items():
        now = load_ratio(prof)
        for k in ("rho_lo", "rho_hi", "msg_bytes", "ack_bytes", "n_domain"):
            if abs(float(now[k]) - float(v[k])) > 1e-9:
                errs.append(f"부하 비 재계산 불일치 {prof}.{k}: {now[k]} != 동결 {v[k]}")
        if now["designated"] != v["designated"]:
            errs.append(f"사전 지정 불일치 {prof}")
    return errs


def run(out_root: Path, masters: Optional[Dict[str, dict]] = None) -> dict:
    masters = masters or load_masters()
    out_root = Path(out_root)
    report: Dict[str, Any] = {"out_root": str(out_root)}
    errs = queue_finished(out_root) + verify_designation(masters["s1a"])
    if errs:
        report["status"] = "판정 거부"
        report["problems"] = errs
        return report
    tab, problems = load_validated(out_root, masters, "required")
    if problems:
        report["status"] = f"판정 보류: 입력 오류 {len(problems)}건"
        report["problems"] = problems
        return report
    s1a, e0 = masters["s1a"], masters["e0"]
    prim = s1a["s1_analysis"]["primary_seeds"]
    report["s1a"] = evaluate_s1a(tab, design_from_master(s1a, prim))
    e0d = {"models": list(MODELS), "seeds": e0["s1_analysis"]["primary_seeds"], "maps": list(e0["s1_maps"]["ids"])}
    report["e0"] = evaluate_e0(tab, e0d)
    report["status"] = "판정 완료"
    report["summary"] = report["s1a"]["summary"]
    # 선택 조각(보조): 있으면 검사하고 따로 보고한다. 판정에 쓰지 않는다.
    opt, opt_problems = load_validated(out_root, masters, "optional")
    report["supplementary"] = {"problems": opt_problems}
    if not opt_problems:
        full = {**tab, **opt}
        an = s1a["s1_analysis"]
        sec = {p: {a: f"{px}_{a}" for a in an["secondary_arms"]} for p, px in an["profiles"].items()
               if p in an["secondary_profiles"]}
        try:
            report["supplementary"]["secondary_seed0"] = evaluate_secondary(full, design_from_master(s1a, [0]), sec, [0])
        except KeyError:
            report["supplementary"]["secondary_seed0"] = "보조 팔 시드 0 미완료"
        try:
            report["supplementary"]["seeds012"] = evaluate_s1a(full, design_from_master(s1a, an["primary_seeds"] +
                                                                                       an["supplementary_seeds"]))
        except KeyError:
            report["supplementary"]["seeds012"] = "시드 2 미완료"
    return report


def write_report(out_root: Path, report: dict) -> None:
    an = Path(out_root) / "analysis"
    an.mkdir(exist_ok=True)
    (an / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    lines = [f"# S1 판정 보고 ({report.get('status')})", ""]
    if "problems" in report:
        lines += ["## 문제", ""] + [f"- {p}" for p in report["problems"][:200]]
    if "s1a" in report:
        s = report["s1a"]
        lines += [f"**{s['summary']}** (val_v2 30장, 정책 R1과 R1+AB, 시드 {s['seeds']})", "",
                  "## G1-S (사전 지정 용량 제한 프로필, 정책 풀링)", "",
                  "| 프로필 | 기준선 | 비 | 95% 구간 | 판정 | 검열 의존 |", "|---|---|---|---|---|---|"]
        for p, v in s["g1s"].items():
            for b, r in v.items():
                lines.append(f"| {p} | {b} | {r['ratio']:.3f} | [{r['ci_lo']:.3f}, {r['ci_hi']:.3f}] | {r['label']} | "
                             f"{r.get('censoring_dependent')} |")
        lines += ["", "## G1-N (모든 프로필 x 정책 x 기준선, 5% 한계)", "",
                  "| 프로필 | 정책 | 기준선 | 비 | 95% 구간 | 비 표시 | 제안만 검열 쌍 | 칸 판정(보호 지표 포함) | 열화 방향 근거 |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for p, v in s["g1n"].items():
            for m, vv in v.items():
                for b, r in vv.items():
                    lines.append(f"| {p} | {m} | {b} | {r['ratio']:.3f} | [{r['ci_lo']:.3f}, {r['ci_hi']:.3f}] | "
                                 f"{r['label']} | {r['cens_excess']} | {r['label_final']} | "
                                 f"{'하한 > 1.00' if r['degradation_evidence'] else '-'} |")
    if "e0" in report:
        lines += ["", "## E0 (train_v2 앞 18장, 지도 단위, 탐색적)", "",
                  "| 대비 | 평균(결정) | 95% 구간 | 판정 |", "|---|---|---|---|"]
        for k, v in report["e0"]["contrasts"].items():
            lines.append(f"| {k} | {v['mean']:+.2f} | [{v['ci_lo']:+.2f}, {v['ci_hi']:+.2f}] | {v['label_final']} |")
        lines += ["", "| 가설 | 판정 | S3 행동 |", "|---|---|---|"]
        for k, v in report["e0"]["hypotheses"].items():
            lines.append(f"| {k} | {v} | {report['e0']['s3_actions'].get(k, '-')} |")
    (an / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="S1 사전등록 v2 판정기(생산 경로)")
    ap.add_argument("--out-root", default=os.environ.get("MA_SLAM_GEN3_OUT"))
    a = ap.parse_args(argv)
    if not a.out_root:
        print("거부: --out-root 또는 MA_SLAM_GEN3_OUT가 없다", file=sys.stderr)
        return 2
    out_root = Path(a.out_root).expanduser().resolve()
    report = run(out_root)
    write_report(out_root, report)
    sys.stdout.reconfigure(encoding="utf-8")
    print(report["status"])
    if "summary" in report:
        print(report["summary"])
    for p in report.get("problems", [])[:20]:
        print(" -", p)
    return 0 if report["status"] == "판정 완료" else (4 if report["status"] == "판정 거부" else 5)


if __name__ == "__main__":
    raise SystemExit(main())
