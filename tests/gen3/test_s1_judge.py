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


def make_masters():
    s1a_conds = {f"{px}_{a}": _cond(p, a) for p, px in PROFILES.items() for a in CORE}
    s1a_conds["legacy_ideal"] = {"profile": "legacy_equivalent", "protocol": "e2e_message_arq", "encoding": "json"}
    s1a = {"split": "val_v2", "horizon": 1200, "n_robots": 16, "custom_conditions": s1a_conds,
           "s1_maps": dict(_maps("v", ("factory", "office"), 3), split="val_v2"), "s1_queue": []}
    for c in s1a_conds:
        for s in (0, 1):
            for m in MODELS:
                s1a["s1_queue"].append({"shard": f"s1a_{c}_s{s}_{m}", "priority": 1, "required": True, "conditions": [c],
                                        "seeds": [s], "baselines": [m],
                                        "units": {f"{m}__{c}__s{s}": {"condition": c, "model": m, "seed": s}}})
    s1a["s1_analysis"] = {"profiles": PROFILES, "g1n_profiles": list(PROFILES), "core_arms": list(CORE),
                          "secondary_arms": [], "secondary_profiles": [], "ideal_condition": "legacy_ideal",
                          "primary_seeds": [0, 1], "supplementary_seeds": [2],
                          "designation": {p: {k: v for k, v in J.load_ratio(p).items()} for p in PROFILES}}
    e0c = _e0_conds()
    e0 = {"split": "train_v2", "horizon": 1200, "n_robots": 16, "custom_conditions": e0c,
          "s1_maps": dict(_maps("t", ("factory",), 6), split="train_v2"), "s1_queue": [],
          "s1_analysis": {"primary_seeds": [0, 1]}}
    for c in e0c:
        for s in (0, 1):
            e0["s1_queue"].append({"shard": f"{c}_s{s}", "priority": 1, "required": True, "conditions": [c], "seeds": [s],
                                   "baselines": list(MODELS),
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
    return {"split": master["split"], "seed": seed, "map_id": mp, "map_sha256": master["s1_maps"]["sha256"][mp],
            "map_family": master["s1_maps"]["family"][mp], "link_profile": c["profile"], "protocol": c["protocol"],
            "policy": "r1_local_window", "rules": "ab" if model == "R1+AB" else "off", "horizon": 1200, "num_agents": 16,
            "d95": d95, "censored": censored,
            "gen2": {"encoding": c.get("encoding", "json"), "share": {"policy": c.get("share", "all_pairs")},
                     "protocol_config": dict(c.get("protocol_params") or {}), "clock_s": 300.0, "mean_components": 4.0,
                     "transport": {"radio_active_ticks": 480.0, "latency_mean_s": 1.0, "app_bytes_generated": 1000,
                                   "app_bytes_delivered": 900}}}


def write_tree(root: Path, masters, d95_fn=default_d95, reverse=False, finished=True):
    for name, m in masters.items():
        for q in m["s1_queue"]:
            ud = root / q["shard"] / "results" / "units"
            ud.mkdir(parents=True, exist_ok=True)
            for uid, u in q["units"].items():
                c = m["custom_conditions"][u["condition"]]
                meta = {"unit": {"unit_id": uid, "condition": u["condition"], "model": u["model"], "seed": u["seed"],
                                 "policy": "r1_local_window", "rules": "ab" if u["model"] == "R1+AB" else "off",
                                 "profile": c["profile"], "protocol": c["protocol"], "encoding": c.get("encoding", "json"),
                                 **({"share": c["share"]} if c.get("share", "all_pairs") != "all_pairs" else {}),
                                 **({"protocol_params": c["protocol_params"]} if c.get("protocol_params") else {})}}
                (ud / f"{uid}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
                maps = list(m["s1_maps"]["ids"])
                rows = [_row(m, u["condition"], u["model"], u["seed"], mp,
                             d95_fn(u["condition"], u["model"], u["seed"], mp, k)) for k, mp in enumerate(maps)]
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
