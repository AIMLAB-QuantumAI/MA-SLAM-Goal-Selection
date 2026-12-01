"""S1 사전등록 v2 판정기와 실행기의 시험(합성 입력, 시뮬레이션 없음). 저장된 P1 행이 있으면 재현도 확인한다."""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "gen3"))
import benchmark_s1_judge as J  # noqa: E402
import benchmark_s1_queue as Q  # noqa: E402

MODELS = ("R1", "R1+AB")
PROFILES = {"sub_ghz_lowrate": "sg", "cluttered_degraded": "cl", "wifi24_office": "w24", "wifi5_office": "w5"}
CORE = ("relayprio", "bcompact", "tcp", "ddsadj")


def _cond(profile, arm):
    base = {"profile": profile, "encoding": "compact"}
    return {"bcompact": dict(base, protocol="e2e_message_arq"),
            "tcp": dict(base, protocol="tcp_like", protocol_params={"tcp_initial_rto_s": 1.0}),
            "ddsadj": dict(base, protocol="dds_reliable_like", protocol_params={"heartbeat_s": 3.0, "durability": "volatile"}),
            "relayprio": dict(base, protocol="e2e_message_arq", share="neighbor_relay_prio")}[arm]


def _e0_conds():
    l30 = {"profile": "loss30", "encoding": "compact"}
    e2e, tcp = dict(l30, protocol="e2e_message_arq"), dict(l30, protocol="tcp_like")
    c = {"e0_a0": dict(e2e), "e0_a1": dict(e2e, protocol_params={"max_retries": 9}),
         "e0_a2": dict(e2e, protocol_params={"ack_timeout_s": 2.0, "max_retries": 19}),
         "e0_a3": dict(e2e, protocol_params={"ack_timeout_s": 2.0, "max_retries": 49}),
         "e0_a4": dict(tcp, protocol_params={"tcp_initial_rto_s": 1.0}),
         "e0_a5": dict(tcp, protocol_params={"tcp_initial_rto_s": 1.0, "tcp_give_up_s": None}),
         "e0_a6": dict(tcp, protocol_params={"tcp_initial_rto_s": 10.0, "tcp_min_rto_s": 10.0}),
         "e0_a7": dict(tcp, protocol_params={"tcp_initial_rto_s": 1.0, "tcp_mss_bytes": 100000000}),
         "e0_b0": dict(e2e, share="neighbor_relay_prio"),
         "e0_b1": dict(tcp, share="neighbor_relay_prio", protocol_params={"tcp_initial_rto_s": 1.0, "ack_timeout_s": 10.0}),
         "e0_b2": dict(tcp, share="neighbor_relay_prio",
                       protocol_params={"tcp_initial_rto_s": 1.0, "ack_timeout_s": 10.0, "tcp_give_up_s": 10.0}),
         "e0_b3": dict(tcp, share="neighbor_relay_prio",
                       protocol_params={"tcp_initial_rto_s": 1.0, "ack_timeout_s": 10.0, "tcp_give_up_s": 30.0}),
         "e0_b4": dict(e2e, share="neighbor_relay_cap"), "e0_b5": dict(e2e, share="neighbor_relay_dedup"),
         "e0_b6": dict(tcp, share="neighbor_relay_prio", protocol_params={"tcp_initial_rto_s": 1.0})}
    return c


def _maps(prefix, fams, n_per):
    ids = [f"{prefix}_{f}_{k}" for f in fams for k in range(n_per)]
    return {"ids": ids, "sha256": {i: f"h{abs(hash(i)) % 10**12}" for i in ids}, "family": {i: i.split("_")[1] for i in ids}}


HARNESS = "h" * 64


def _expect(conds: dict) -> dict:
    """합성 실효 설정 기대값(실제 마스터의 ``s1_expect``와 같은 구조)."""
    return {"harness_sha256": HARNESS,
            "env": {"lidar_radius": 15, "max_travel_per_decision": 5, "local_window": 33, "aux_obs": True,
                    "target_coverage": 0.95, "suite_kind": "v2", "spawn_mode": "random"},
            "conditions_common": {"schema": "gen2_conditions_v1", "lidar_radius_cells": 15, "spawn_mode": "random",
                                  "target_coverage": 0.95, "horizon": 1200, "num_agents": 16},
            "by_condition": {c: {"conditions": {"protocol_config_sha256": f"pc_{c}"},
                                 "protocol_config": {"name": v["protocol"], "mtu": 1500, **(v.get("protocol_params") or {})}}
                             for c, v in conds.items()},
            "by_model": {"R1": {"policy": "r1_local_window", "rules": "off", "conditions": {"rules_config": {"goal_yield": False}}},
                         "R1+AB": {"policy": "r1_local_window", "rules": "ab",
                                   "conditions": {"rules_config": {"goal_yield": True}}}}}


def make_masters(e0_maps: int = 6):
    s1a_conds = {f"{px}_{a}": _cond(p, a) for p, px in PROFILES.items() for a in CORE}
    s1a_conds["legacy_ideal"] = {"profile": "legacy_equivalent", "protocol": "e2e_message_arq", "encoding": "json"}
    s1a = {"split": "val_v2", "horizon": 1200, "n_robots": 16, "custom_conditions": s1a_conds,
           "s1_maps": dict(_maps("v", ("factory", "office"), 3), split="val_v2"), "s1_queue": []}
    for c in s1a_conds:
        for s in (0, 1):
            for m in MODELS:
                s1a["s1_queue"].append({"shard": f"s1a_{c}_s{s}_{m}", "priority": 1, "required": True, "conditions": [c],
                                        "seeds": [s], "baselines": [m], "plan_id": f"P_s1a_{c}_s{s}_{m}",
                                        "units": {f"{m}__{c}__s{s}": {"condition": c, "model": m, "seed": s}}})
    s1a["s1_analysis"] = {"profiles": PROFILES, "g1n_profiles": list(PROFILES), "core_arms": list(CORE),
                          "secondary_arms": [], "secondary_profiles": [], "ideal_condition": "legacy_ideal",
                          "primary_seeds": [0, 1], "supplementary_seeds": [2],
                          "designation": {p: {k: v for k, v in J.load_ratio(p).items()} for p in PROFILES}}
    s1a["s1_expect"] = _expect(s1a_conds)
    e0c = _e0_conds()
    e0 = {"split": "train_v2", "horizon": 1200, "n_robots": 16, "custom_conditions": e0c,
          "s1_maps": dict(_maps("t", ("factory",), e0_maps), split="train_v2"), "s1_queue": [],
          "s1_analysis": {"primary_seeds": [0, 1]}, "s1_expect": _expect(e0c)}
    for c in e0c:
        for s in (0, 1):
            e0["s1_queue"].append({"shard": f"{c}_s{s}", "priority": 1, "required": True, "conditions": [c], "seeds": [s],
                                   "baselines": list(MODELS), "plan_id": f"P_{c}_s{s}",
                                   "units": {f"{m}__{c}__s{s}": {"condition": c, "model": m, "seed": s} for m in MODELS}})
    return {"s1a": s1a, "e0": e0}


E0_LEVEL = {"e0_a0": 100, "e0_a1": 88, "e0_a2": 98, "e0_a3": 86, "e0_a4": 80, "e0_a5": 96, "e0_a6": 82, "e0_a7": 81,
            "e0_b0": 90, "e0_b1": 90, "e0_b2": 78, "e0_b3": 84, "e0_b4": 95, "e0_b5": 91, "e0_b6": 90}


def default_d95(cond, model, seed, mp, k):
    if cond.startswith("e0_"):
        return E0_LEVEL[cond] + (k % 3) + seed + (1 if model == "R1" else 0)
    base = 60 + 5 * k + seed + (2 if model == "R1" else 0)
    if cond == "legacy_ideal":
        return base - 5
    return int(round(base * 0.8)) if cond.endswith("_relayprio") else base


def _row(master, cond, model, seed, mp, d95, censored=False):
    c = master["custom_conditions"][cond]
    ex = J.expected_unit(master, cond, model)
    return {"split": master["split"], "seed": seed, "map_id": mp, "map_sha256": master["s1_maps"]["sha256"][mp],
            "map_family": master["s1_maps"]["family"][mp], "link_profile": c["profile"], "protocol": c["protocol"],
            "policy": ex["policy"], "rules": ex["rules"], "horizon": 1200, "num_agents": 16,
            "d95": d95, "censored": censored,
            "conditions": dict(ex["conditions"], map_sha256=master["s1_maps"]["sha256"][mp], map_content_sha256="c"),
            "env": dict(ex["env"]),
            "gen2": {"encoding": c.get("encoding", "json"), "share": {"policy": c.get("share", "all_pairs")},
                     "protocol_config": dict(ex["protocol_config"]), "clock_s": 300.0, "mean_components": 4.0,
                     "transport": {"radio_active_ticks": 480.0, "latency_mean_s": 1.0, "app_bytes_generated": 1000,
                                   "app_bytes_delivered": 900}}}


def write_tree(root: Path, masters, d95_fn=default_d95, reverse=False, finished=True):
    for name, m in masters.items():
        for q in m["s1_queue"]:
            ud = root / q["shard"] / "results" / "units"
            ud.mkdir(parents=True, exist_ok=True)
            for uid, u in q["units"].items():
                c = m["custom_conditions"][u["condition"]]
                ex = J.expected_unit(m, u["condition"], u["model"])
                meta = {"plan_id": q["plan_id"], "harness_sha256": ex["harness_sha256"], "maps": list(m["s1_maps"]["ids"]),
                        "unit": {"unit_id": uid, "condition": u["condition"], "model": u["model"], "seed": u["seed"],
                                 "policy": ex["policy"], "rules": ex["rules"],
                                 "profile": c["profile"], "protocol": c["protocol"], "encoding": c.get("encoding", "json"),
                                 **({"share": c["share"]} if c.get("share", "all_pairs") != "all_pairs" else {}),
                                 **({"protocol_params": c["protocol_params"]} if c.get("protocol_params") else {})}}
                (ud / f"{uid}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
                maps = list(m["s1_maps"]["ids"])
                rows = []
                for k, mp in enumerate(maps):
                    d = d95_fn(u["condition"], u["model"], u["seed"], mp, k)
                    rows.append(_row(m, u["condition"], u["model"], u["seed"], mp, d, censored=(d == 1200)))
                if reverse:
                    rows = rows[::-1]
                (ud / f"{uid}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (root / "queue_state.json").write_text(json.dumps({"ended": finished, "required_complete": finished}), encoding="utf-8")


@pytest.fixture()
def tree(tmp_path):
    masters = make_masters()
    root = tmp_path / "out"
    write_tree(root, masters)
    return root, masters


def _unit_path(root, masters, cond, model, seed):
    for m in masters.values():
        for q in m["s1_queue"]:
            for uid, u in q["units"].items():
                if (u["condition"], u["model"], u["seed"]) == (cond, model, seed):
                    return root / q["shard"] / "results" / "units" / f"{uid}.jsonl"
    raise KeyError(cond)


def test_complete_input_gives_both_gates(tree):
    root, masters = tree
    rep = J.run(root, masters)
    assert rep["status"] == "판정 완료", rep.get("problems")
    s = rep["s1a"]
    assert s["summary"] == "G1-S 통과 / G1-N 통과"
    assert list(s["g1s"]) == ["sub_ghz_lowrate"]                     # 사전 지정 프로필만
    assert set(s["g1n"]) == set(PROFILES) and all(set(v) == set(MODELS) for v in s["g1n"].values())
    assert rep["e0"]["reference_ok"] is True


def test_missing_unit_blocks_verdict(tree):
    root, masters = tree
    _unit_path(root, masters, "sg_tcp", "R1", 1).unlink()
    rep = J.run(root, masters)
    assert rep["status"].startswith("판정 보류")
    assert any("필수 단위 없음" in p for p in rep["problems"])


def test_empty_file_blocks_verdict(tree):
    root, masters = tree
    _unit_path(root, masters, "cl_relayprio", "R1+AB", 0).write_text("", encoding="utf-8")
    rep = J.run(root, masters)
    assert any("행 수" in p for p in rep["problems"])


def _rewrite(path, fn):
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = fn(rows)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


@pytest.mark.parametrize("mutate,needle", [
    (lambda rows: [dict(rows[0], split="test_id")] + rows[1:], "분할"),
    (lambda rows: [dict(rows[0], seed=7)] + rows[1:], "시드"),
    (lambda rows: [dict(rows[0], map_sha256="x")] + rows[1:], "지도 해시"),
    (lambda rows: [rows[0], rows[0]] + rows[2:], "같은 지도 중복"),
    (lambda rows: [dict(rows[0], d95=float("nan"))] + rows[1:], "D95"),
    (lambda rows: [dict(rows[0], d95=0)] + rows[1:], "D95"),
    (lambda rows: [dict(rows[0], censored=True, d95=50)] + rows[1:], "검열"),
    (lambda rows: [dict(rows[0], link_profile="rate1e4")] + rows[1:], "프로필"),
    (lambda rows: [dict(rows[0], rules="off" if rows[0]["rules"] == "ab" else "ab")] + rows[1:], "정책 또는 규칙"),
])
def test_row_level_problems(tree, mutate, needle):
    root, masters = tree
    _rewrite(_unit_path(root, masters, "w24_ddsadj", "R1+AB", 0), mutate)
    rep = J.run(root, masters)
    assert rep["status"].startswith("판정 보류")
    assert any(needle in p for p in rep["problems"]), rep["problems"]


def test_protocol_param_mismatch_is_rejected(tree):
    root, masters = tree

    def mut(rows):
        rows[0]["gen2"]["protocol_config"]["max_retries"] = 3
        return rows
    _rewrite(_unit_path(root, masters, "e0_a1", "R1", 0), mut)
    rep = J.run(root, masters)
    assert any("규약 상수" in p for p in rep["problems"])


def test_unplanned_shard_and_test_path(tree, tmp_path):
    root, masters = tree
    (root / "extra_shard" / "results" / "units").mkdir(parents=True)
    (root / "test_arena").mkdir()
    rep = J.run(root, masters)
    assert any("계획 밖 조각 폴더" in p for p in rep["problems"])
    assert any("시험 분할 이름" in p for p in rep["problems"])


def test_part_file_and_foreign_unit(tree):
    root, masters = tree
    p = _unit_path(root, masters, "sg_relayprio", "R1", 0)
    (p.parent / (p.stem + ".jsonl.part")).write_text("{}", encoding="utf-8")
    (p.parent / "R1__other__s0.jsonl").write_text("{}", encoding="utf-8")
    rep = J.run(root, masters)
    assert any("미완료" in x for x in rep["problems"])
    assert any("계획 밖 단위" in x for x in rep["problems"])


def test_queue_not_finished_refuses(tmp_path):
    masters = make_masters()
    root = tmp_path / "out"
    write_tree(root, masters, finished=False)
    rep = J.run(root, masters)
    assert rep["status"] == "판정 거부"


def test_file_order_does_not_change_verdict(tmp_path):
    masters = make_masters()
    a, b = tmp_path / "a", tmp_path / "b"
    write_tree(a, masters)
    write_tree(b, masters, reverse=True)
    ra, rb = J.run(a, masters), J.run(b, masters)
    for k in ("s1a", "e0"):
        assert json.dumps(ra[k], sort_keys=True, default=float) == json.dumps(rb[k], sort_keys=True, default=float)


def test_e0_additive_is_not_interaction(tmp_path):
    masters = make_masters()
    lv = dict(E0_LEVEL, e0_a0=100, e0_a1=94, e0_a2=94, e0_a3=88, e0_a4=80)

    def fn(cond, model, seed, mp, k):
        if cond.startswith("e0_"):
            return lv[cond] + (k % 3) + seed
        return default_d95(cond, model, seed, mp, k)
    root = tmp_path / "out"
    write_tree(root, masters, d95_fn=fn)
    rep = J.run(root, masters)
    assert rep["e0"]["hypotheses"]["상호작용(a3-a2-a1+a0)"] == "가산"


def test_e0_synergy_is_detected(tmp_path):
    masters = make_masters()
    lv = dict(E0_LEVEL, e0_a0=100, e0_a1=96, e0_a2=96, e0_a3=80, e0_a4=80)

    def fn(cond, model, seed, mp, k):
        if cond.startswith("e0_"):
            return lv[cond] + (k % 3) + seed
        return default_d95(cond, model, seed, mp, k)
    root = tmp_path / "out"
    write_tree(root, masters, d95_fn=fn)
    rep = J.run(root, masters)
    assert rep["e0"]["hypotheses"]["상호작용(a3-a2-a1+a0)"].startswith("상승 작용")


def test_e0_fraction_uses_reference_contrast(tree):
    root, masters = tree
    rep = J.run(root, masters)
    fr = rep["e0"]["fractions"]
    # 기본 수준: a1은 TCP형 이득 20 중 12(0.6), a5는 16 중 16(0.8)을 설명한다
    assert fr["a1"]["mean"] == pytest.approx(88 - 100 - 0.5 * (80 - 100))
    assert rep["e0"]["hypotheses"]["H3 지속성 개입"] in ("강한 지지", "부분 지지")


def test_e0_missing_required_seed_blocks(tree):
    root, masters = tree
    _unit_path(root, masters, "e0_b3", "R1+AB", 1).unlink()
    rep = J.run(root, masters)
    assert rep["status"].startswith("판정 보류")
    assert "e0" not in rep


def test_censoring_excess_fails_g1n(tmp_path):
    masters = make_masters()
    root = tmp_path / "out"
    write_tree(root, masters)
    p = _unit_path(root, masters, "cl_relayprio", "R1", 0)

    def mut(rows):
        for r in rows[:2]:
            r["d95"], r["censored"] = 1200, True
        return rows
    _rewrite(p, mut)
    rep = J.run(root, masters)
    cells = [c for c in rep["s1a"]["g1n_fail_cells"] if c["profile"] == "cluttered_degraded" and c["model"] == "R1"]
    assert cells and all(c["cens_excess"] == 2 for c in cells)
    assert rep["s1a"]["g1n_status"] == "G1-N 미통과"


def test_queue_split_and_plan_checks():
    with pytest.raises(Q.QueueError):
        Q.check_split("s1a", "test_id")
    with pytest.raises(Q.QueueError):
        Q.check_split("e0", "val_v2")
    m = {"s1_maps": {"ids": ["a", "b"]}}
    q = {"plan_id": "p1", "units": {"u1": {"condition": "c", "model": "R1", "seed": 0}}}
    good = {"plan_id": "p1", "maps": ["a", "b"], "units": [{"unit_id": "u1", "condition": "c", "model": "R1", "seed": 0}]}
    assert Q.plan_matches(m, q, good) == []
    bad = copy.deepcopy(good)
    bad["plan_id"], bad["maps"] = "p2", ["a"]
    assert len(Q.plan_matches(m, q, bad)) == 2


def test_frozen_designation_matches_code():
    masters = J.load_masters()
    assert J.verify_designation(masters["s1a"]) == []
    des = {p: v["designated"] for p, v in masters["s1a"]["s1_analysis"]["designation"].items()}
    assert des == {"sub_ghz_lowrate": True, "cluttered_degraded": False, "wifi24_office": False, "wifi5_office": False}
    sg = masters["s1a"]["s1_analysis"]["designation"]["sub_ghz_lowrate"]
    assert (sg["cells_per_s"], sg["msg_bytes"], sg["ack_bytes"]) == (31, 120, 60)       # 센서 반경 15칸(재확인 3절)
    assert round(sg["rho_lo"], 2) == 1.92 and round(sg["rho_hi"], 2) == 3.84


def test_frozen_queue_is_consistent():
    masters = J.load_masters()
    s1a, e0 = masters["s1a"], masters["e0"]
    assert s1a["split"] == "val_v2" and e0["split"] == "train_v2" and e0["max_maps"] == 18
    assert len(s1a["s1_maps"]["ids"]) == 30 and len(e0["s1_maps"]["ids"]) == 18
    used = {c for q in s1a["s1_queue"] for c in q["conditions"]}
    assert used == set(s1a["custom_conditions"])                   # 정의와 실행 조건이 같다
    req = [(u["condition"], u["model"], u["seed"]) for q in s1a["s1_queue"] if q["required"] for u in q["units"].values()]
    assert len(req) == len(set(req)) == 17 * 2 * 2
    req_e0 = [(u["condition"], u["model"], u["seed"]) for q in e0["s1_queue"] for u in q["units"].values()]
    assert len(req_e0) == len(set(req_e0)) == 15 * 2 * 2
    for m in (s1a, e0):
        # 동결한 하네스 해시와 소스 묶음의 하네스 항목이 같다(작업 폴더 상태와 무관한 내부 일치)
        assert m["s1_expect"]["harness_sha256"] == m["s1_source"]["files"]["scripts/gen3/eval_suite.py"]
        assert m["s1_source"] == s1a["s1_source"]
        assert all(len(q["plan_sha256"]) == 64 for q in m["s1_queue"])
        for q in m["s1_queue"]:
            for u in q["units"].values():
                J.expected_unit(m, u["condition"], u["model"])            # 모든 단위에 기대값이 있다


# ------------------------------------------------------------------------------------------ v3 회귀 시험(재확인 반례)
def _small_masters():
    m = J.load_masters()
    out = {}
    for name in ("s1a", "e0"):
        mm = copy.deepcopy(m[name])
        mm["s1_queue"] = [q for q in mm["s1_queue"] if q["required"]][:1]
        out[name] = mm
    return out


def test_reused_plan_file_with_changed_settings_is_refused(tmp_path, monkeypatch):
    """재확인 BLOCKER 1 반례 1: 같은 이름의 기존 계획 파일이 계획 id와 단위 이름은 같고 실효 설정(목표 탐색률 0.10,
    배치 clustered, R1 규칙 ab)만 다르면 plan과 run이 거부하고 실행기를 띄우지 않는다."""
    out = tmp_path / "out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    masters = _small_masters()
    monkeypatch.setattr(Q, "check_source", lambda *a, **k: [])         # 이 시험은 계획 내용만 본다(소스 대조는 아래 시험)
    queue = Q.plan_shards(masters, out)
    assert Q.verify_queue(masters, out) == queue
    q = next(x for x in queue if x["set"] == "e0")
    plan = json.loads(Path(q["plan"]).read_text(encoding="utf-8"))
    plan["target_coverage"], plan["spawn_mode"] = 0.10, "clustered"
    for u in plan["units"]:
        if u["model"] == "R1":
            u["rules"] = "ab"
    Path(q["plan"]).write_text(json.dumps(plan), encoding="utf-8")
    frozen = next(x for x in masters["e0"]["s1_queue"] if x["shard"] == q["shard"])
    assert Q.plan_matches(masters["e0"], frozen, plan) == []           # id와 단위 이름만 보던 v2 검사는 통과했다
    with pytest.raises(Q.QueueError, match="동결 내용과 다르다"):
        Q.plan_shards(masters, out)
    with pytest.raises(Q.QueueError):
        Q.verify_queue(masters, out)
    launched = []

    def no_launch(*a, **k):
        launched.append(a)
        raise AssertionError("실행기를 띄우면 안 된다")
    monkeypatch.setattr(Q, "load_masters", lambda *a, **k: masters)
    monkeypatch.setattr(Q.subprocess, "Popen", no_launch)
    assert Q.main(["run"]) == 3
    assert launched == []


def _git_blob(path: str):
    import subprocess
    try:
        return subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def test_source_drift_refuses_plan_and_run(tmp_path, monkeypatch):
    """결과를 좌우하는 소스 묶음(하네스, 기준선 정책, 시뮬레이터)이 동결 값과 다르면 plan과 run이 거부한다."""
    masters = J.load_masters()
    frozen = masters["s1a"]["s1_source"]
    src = tmp_path / "src"
    for rel in frozen["files"]:
        blob = _git_blob(rel)
        if blob is None:
            pytest.skip("git 저장본을 읽을 수 없다")
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(blob)
    if Q.source_digest(src)[0] != frozen["sha256"]:
        pytest.skip("HEAD의 소스가 동결 이후 바뀌었다(동결을 다시 해야 한다)")
    assert Q.check_source(masters, root=src) == []
    (src / "sim2d_gen3" / "share.py").write_bytes((src / "sim2d_gen3" / "share.py").read_bytes() + b"\n# changed\n")
    errs = Q.check_source(masters, root=src)
    assert errs and "sim2d_gen3/share.py" in errs[0]
    out = tmp_path / "out"
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    monkeypatch.setattr(Q, "check_source", lambda *a, **k: errs)
    with pytest.raises(Q.QueueError, match="소스 묶음"):
        Q.plan_shards(_small_masters(), out)
    launched = []
    monkeypatch.setattr(Q.subprocess, "Popen", lambda *a, **k: launched.append(a))
    assert Q.main(["plan"]) == 3 and Q.main(["run"]) == 3
    assert launched == []


def _mutate_unit(root, masters, meta_fn=None, row_fn=None, cond="sg_relayprio", model="R1+AB", seed=0):
    p = _unit_path(root, masters, cond, model, seed)
    if meta_fn:
        mp = p.with_name(p.name[:-len(".jsonl")] + ".meta.json")
        meta = json.loads(mp.read_text(encoding="utf-8"))
        meta_fn(meta)
        mp.write_text(json.dumps(meta), encoding="utf-8")
    if row_fn:
        def mut(rows):
            for r in rows:
                row_fn(r)
            return rows
        _rewrite(p, mut)


def test_foreign_ids_and_consistent_rule_changes_are_refused(tree):
    """재확인 BLOCKER 1 반례 2: 메타의 계획 ID와 하네스 해시를 외부 값으로, R1+AB 단위의 메타와 행 규칙을 모두 off로,
    행의 배치, 목표 탐색률, MTU를 바꾼 입력은 메타와 행이 서로 일치해도 판정 보류다."""
    root, masters = tree

    def meta_fn(meta):
        meta["plan_id"], meta["harness_sha256"] = "external", "x" * 64
        meta["unit"]["rules"] = "off"

    def row_fn(r):
        r["rules"] = "off"
        r["conditions"]["spawn_mode"], r["conditions"]["target_coverage"] = "clustered", 0.10
        r["env"]["spawn_mode"], r["env"]["target_coverage"] = "clustered", 0.10
        r["gen2"]["protocol_config"]["mtu"] = 576
    _mutate_unit(root, masters, meta_fn, row_fn)
    rep = J.run(root, masters)
    assert rep["status"].startswith("판정 보류")
    assert "s1a" not in rep and "e0" not in rep


@pytest.mark.parametrize("meta_fn,row_fn,needle", [
    (lambda m: m.update(plan_id="external"), None, "계획 ID"),
    (lambda m: m.update(harness_sha256="x" * 64), None, "하네스 해시"),
    (lambda m: m.update(maps=m["maps"][:-1]), None, "지도 목록"),
    (lambda m: m["unit"].update(rules="off"), lambda r: r.update(rules="off"), "메타의 단위 정의"),
    (None, lambda r: r.update(rules="off"), "정책 또는 규칙"),
    (None, lambda r: r["conditions"].update(spawn_mode="clustered"), "실효 설정(conditions)"),
    (None, lambda r: r["conditions"].update(target_coverage=0.10), "실효 설정(conditions)"),
    (None, lambda r: r["env"].update(target_coverage=0.10), "실행 기록(env)"),
    (None, lambda r: r["env"].update(harness_sha256="x" * 64), "실행 기록(env)"),
    (None, lambda r: r["gen2"]["protocol_config"].update(mtu=576), "규약 설정"),
])
def test_identity_and_effective_setting_checks(tree, meta_fn, row_fn, needle):
    root, masters = tree
    _mutate_unit(root, masters, meta_fn, row_fn)
    rep = J.run(root, masters)
    assert rep["status"].startswith("판정 보류")
    assert any(needle in x for x in rep["problems"]), rep["problems"][:5]


def _h4_fn(censor_b3: bool):
    def fn(cond, model, seed, mp, k):
        if cond == "e0_b1":
            return 750
        if cond == "e0_b2":
            return 500
        if cond == "e0_b3":
            return 1200 if (censor_b3 and k < 5) else 520
        if cond.startswith("e0_"):
            return E0_LEVEL[cond] + (k % 3) + seed
        return default_d95(cond, model, seed, mp, k)
    return fn


def test_h4_with_censored_b3_does_not_choose_design_a(tmp_path):
    """재확인 BLOCKER 4 반례: 지도 18장, b1 750, b2 500, b3은 13장 520이고 5장 1,200 검열. 세 팔 공통 비검열 지도가
    13장(< 14)이라 H4는 미결이고 S3의 설계 A 구현 결정을 내리지 않는다."""
    masters = make_masters(e0_maps=18)
    root = tmp_path / "out"
    write_tree(root, masters, d95_fn=_h4_fn(True))
    rep = J.run(root, masters)
    assert rep["status"] == "판정 완료", rep.get("problems")
    e0 = rep["e0"]
    assert e0["h4_detail"]["censored_maps"] == 5
    assert e0["hypotheses"]["H4 포기 시간(중계)"] == "미결(검열로 계산 불가)"
    assert e0["s3_actions"]["H4 포기 시간(중계)"] == J.S3_RULES["H4 포기 시간(중계)"]["*"]
    assert e0["s3_actions"]["H4 포기 시간(중계)"] != J.S3_RULES["H4 포기 시간(중계)"]["지지(짧을수록 빠름)"]


def test_h4_without_censoring_still_supports(tmp_path):
    masters = make_masters(e0_maps=18)
    root = tmp_path / "out"
    write_tree(root, masters, d95_fn=_h4_fn(False))
    rep = J.run(root, masters)
    assert rep["e0"]["hypotheses"]["H4 포기 시간(중계)"] == "지지(짧을수록 빠름)"


def test_h4_censoring_dependence_is_unresolved(tmp_path):
    """공통 비검열 지도가 충분해도(14장 이상) 전체 지도와 판정이 다르면 미결(검열 의존)이다."""
    masters = make_masters(e0_maps=18)

    def fn(cond, model, seed, mp, k):
        if cond == "e0_b3":
            return 1200 if k < 2 else 740                   # 검열 2장 때문에 전체 평균에서는 b3 > b1이 되어 단조가 깨진다
        return _h4_fn(False)(cond, model, seed, mp, k)
    root = tmp_path / "out"
    write_tree(root, masters, d95_fn=fn)
    rep = J.run(root, masters)
    assert rep["e0"]["hypotheses"]["H4 포기 시간(중계)"] == "미결(검열 의존)"


P1 = ROOT / "outputs" / "gen3" / "p1_protocol_20261201" / "eval_out"
DIAG = ROOT / "outputs" / "gen3" / "diag_d1d2_20261124" / "results" / "units"


@pytest.mark.skipif(not (P1.is_dir() and DIAG.is_dir()), reason="저장된 P1 행이 없다(outputs는 git 추적 대상 아님)")
def test_p1_ladder_replication():
    files = {("legacy_rate100_compact", "R1"): DIAG / "R1__legacy_rate100_compact__s0__f5149276ea51.jsonl",
             ("legacy_rate100_compact", "R1+AB"): DIAG / "R1+AB__legacy_rate100_compact__s0__9921804379ee.jsonl",
             ("legacy_ideal", "R1"): DIAG / "R1__legacy_ideal__s0__ea46b98b527b.jsonl",
             ("legacy_ideal", "R1+AB"): DIAG / "R1+AB__legacy_ideal__s0__e37a0d11a09f.jsonl"}
    for cond, d in (("r4_tcp", "p1_main_base"), ("r4_ddsadj", "p1_main_base"), ("r4_relayprio", "p1_main_relay"),
                    ("r5_bcompact", "p1_aux_base"), ("r5_tcp", "p1_aux_base"), ("r5_ddsadj", "p1_aux_base"),
                    ("r5_relayprio", "p1_aux_relay"), ("l30_bcompact", "p1_aux_base"), ("l30_tcp", "p1_aux_base"),
                    ("l30_ddsadj", "p1_aux_base"), ("l30_relayprio", "p1_aux_relay")):
        for model in MODELS:
            hits = sorted((P1 / d / "results" / "units").glob(f"{model}__{cond}__s0__*.jsonl"))
            assert len(hits) == 1
            files[(cond, model)] = hits[0]
    master = J.load_masters()["s1a"]
    maps = master["s1_maps"]["ids"]
    tab, problems = J.load_unit_files(files, 0, maps, master["s1_maps"]["sha256"], "val_v2")
    assert problems == []
    profiles = {"rate1e4": {"bcompact": "legacy_rate100_compact", "tcp": "r4_tcp", "ddsadj": "r4_ddsadj",
                            "relayprio": "r4_relayprio"},
                "rate1e5": {a: f"r5_{a}" for a in CORE}, "loss30": {a: f"l30_{a}" for a in CORE}}
    designated = [p for p in profiles if J.load_ratio(p)["designated"]]
    assert designated == ["rate1e4"]
    res = J.evaluate_s1a(tab, {"profiles": profiles, "designated": designated, "g1n_profiles": list(profiles),
                               "models": list(MODELS), "seeds": [0], "maps": maps,
                               "families": [master["s1_maps"]["family"][m] for m in maps], "ideal": "legacy_ideal"})
    assert res["summary"] == "G1-S 통과 / G1-N 미통과"
    fails = {(c["profile"], c["model"], c["baseline"]) for c in res["g1n_fail_cells"]}
    assert ("loss30", "R1", "tcp") in fails and ("loss30", "R1+AB", "tcp") in fails
    assert not any(p == "rate1e4" for p, _, _ in fails)
    assert math.isclose(res["g1s"]["rate1e4"]["bcompact"]["ratio"], 0.8104, abs_tol=5e-4)
