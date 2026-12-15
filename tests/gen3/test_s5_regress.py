"""S5 회귀 도구(``scripts/gen3/regress_gen39.py``, 명세 6.3절)의 합성 입력 시험. 시뮬레이션은 돌리지 않는다. 명세가 이름을 정한 시험 94개에는
들지 않는 추가 시험이다(명세 8절: 이 도구를 직접 겨냥한 시험은 없다)."""
import copy
import importlib.util
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("t_regress_gen39", ROOT / "scripts" / "gen3" / "regress_gen39.py")
R = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = R
spec.loader.exec_module(R)
S4, S3, S5 = R.load_specs()
MAPS = {"val_v2": ["v0", "v1", "v2"], "train_v2": ["t0", "t1", "t2"]}
REF = "abc1234"


def test_regress_gen39_sample_counts_and_p5_paths():
    """표본: 새 코드 300(S4 다섯 묶음 264 + P5 경로 18 + P5 + L 경로 18), 기준 258(shadow 42 없음) 또는 300(--shadow-base)."""
    new = R.cases("new", S4, S3, S5)
    assert len(new) == 300 and Counter(c["bundle"] for c in new) == R.EXPECTED_BUNDLES
    base_cases = R.cases("base", S4, S3, S5)
    assert len(base_cases) == 258 and not any(c["bundle"] == R.SHADOW for c in base_cases)
    assert len(R.cases("base", S4, S3, S5, shadow_base=True)) == 300
    R.check_counts(S4, S3, S5)
    R.check_counts(S4, S3, S5, shadow_base=True)
    keys = [R.g38.case_key(c, MAPS) for c in new]
    assert len(set(keys)) == 300
    p5 = [c for c in new if c["bundle"] == "P5_path"]
    p5l = [c for c in new if c["bundle"] == "P5L_path"]
    for group, loss in ((p5, None), (p5l, "on")):
        assert len(group) == 18 and {c["arm"][1] for c in group} == {"rate1e4", "loss30", "sub_ghz_lowrate"}
        assert {c["rules"] for c in group} == {"off", "ab"} and {c["m"] for c in group} == {0, 1, 2}
        assert {c["arm"][2] for c in group} == {"tcp_like"} and {c["arm"][3] for c in group} == {"hybrid_rah"}
        for c in group:
            o = c["arm"][4]
            assert o["mod_budget"] == "on" and o["budget_beta"] == 1.15 and o["budget_burst_bytes"] == 1000
            assert o.get("mod_loss") == loss and "mod_reach" not in o and "loss_phi_hi" not in o
    # H37 설정에 B만 더한 것이다(그 밖의 옵션은 H37과 같다)
    h37 = R.g38.arm_settings(S4, S3)["H37"]["options"]
    assert {k: v for k, v in p5[0]["arm"][4].items() if k not in ("mod_budget", "budget_beta", "budget_burst_bytes")} == h37
    # 같은 조합의 사례 순서가 기준과 새 코드에서 같아 샤드가 같은 사례를 가리킨다
    assert [c for c in new if c["bundle"] != R.SHADOW] == base_cases
    # 기준 커밋: 인자가 우선이고 없으면 사전등록의 base_commit이 해시일 때만 쓴다
    assert R.resolve_ref_commit("deadbee", S5) == "deadbee"
    with pytest.raises(R.RegressError):
        R.resolve_ref_commit(None, S5)                                   # 동결 전에는 채워지지 않은 문구다
    assert R.resolve_ref_commit(None, dict(S5, base_commit="0123abc")) == "0123abc"


def make_records(shadow_base=False, *, trimmed_new=2, trimmed_base=2, base_budget=True):
    """합성 기록. 두 쪽이 같은 값이다."""
    out = {}
    for side in R.SIDES:
        todo = R.cases(side, S4, S3, S5, shadow_base=shadow_base)
        eps, expected = {}, []
        for c in todo:
            key = R.g38.case_key(c, MAPS)
            expected.append(key)
            i = sum(map(ord, R.g38.reference_key(key)))              # 값은 대조 짝의 키로만 정한다(shadow는 H37_off와 같은 값)
            p5 = c["bundle"] in R.P5_BUNDLES
            shadow_new = c["bundle"] == R.SHADOW and (side == "new" or shadow_base)
            keys = ["a", "gate_deferrals"] + (["modules"] if (p5 or shadow_new) else [])
            gate = ["budget", "map"] if p5 else ["map"]
            budget = None
            if p5 or shadow_new:
                if side == "new" or base_budget:
                    budget = {"trimmed_sends": trimmed_new if side == "new" else trimmed_base, "deferred_map": 3, "deferred_summary": 1}
            eps[key] = {"fingerprint": {"condition": {"options": dict(c["arm"][4]), "arm": c["arm"][0]}, "d95": 100 + i % 7,
                                        "moves": [[1, 2], [3, 4]]},
                        "records": {"extra_summary_keys": keys, "gate_deferral_keys": gate,
                                    "extra_values": {"mode_switches": i % 5}, "budget": budget}}
        meta = {"side": side, "root": "r", "commit": ("abc1234def" if side == "base" else "f" * 40), "commit_source": "argument",
                "dirty": None, "sources": {"sim2d_gen3/share.py": ("1" if side == "base" else "2") * 64}, "python": "3.11", "numpy": "2",
                "platform": "win32", "shard": "", "horizon": 1200, "suite_dir": "s", "shadow_base": shadow_base,
                "expected_keys": expected, "selected_keys": list(eps)}
        out[side] = [{"format": R.FORMAT, "meta": meta, "episodes": eps}]
    return out["base"], out["new"]


def test_regress_gen39_compare_pass_and_totals():
    """같은 기록이면 PASS(기준 258 + 새 코드 300 = 558, shadow를 기준도 돌렸으면 600)이고 P5 경로의 trimmed_sends 합이 보고된다."""
    base, new = make_records()
    res = R.compare_records(base, new, ref_commit=REF)
    assert res["state"] == "PASS" and res["problems"] == [] and res["incomplete"] == []
    assert res["episodes"] == {"reference_code": 258, "new_code": 300, "compared": 300, "total": 558}
    assert {b: v["mismatched"] for b, v in res["bundles"].items()} == {b: 0 for b in R.BUNDLES}
    assert res["bundles"]["P5_path"] == {"expected": 18, "compared": 18, "mismatched": 0}
    assert res["p5_trimmed_sends"]["P5_path"] == {"base": {"episodes": 18, "trimmed_sends": 36, "deferred_map": 54, "deferred_summary": 18},
                                                  "new": {"episodes": 18, "trimmed_sends": 36, "deferred_map": 54, "deferred_summary": 18}}
    assert res["p5_trim_branch_reached"] is True and res["differing_sources"] == ["sim2d_gen3/share.py"]
    b2, n2 = make_records(shadow_base=True)
    both = R.compare_records(b2, n2, ref_commit=REF)
    assert both["state"] == "PASS" and both["episodes"]["total"] == 600 and both["episodes"]["reference_code"] == 300
    assert both["bundles"][R.SHADOW] == {"expected": 42, "compared": 42, "mismatched": 0}
    # 처음 송신 칸 축소 갈래에 닿지 않은 표본은 합이 0이라 갈래 도달이 거짓이다(회귀 보고에 그대로 적는다)
    zb, zn = make_records(trimmed_new=0, trimmed_base=0)
    zero = R.compare_records(zb, zn, ref_commit=REF)
    assert zero["state"] == "PASS" and zero["p5_trim_branch_reached"] is False
    assert zero["p5_trimmed_sends"]["P5L_path"]["new"]["trimmed_sends"] == 0
    # 기준 코드가 B 기록을 갖지 않으면(키 없음) 그 쪽 합은 None이고 판정은 그대로다
    nb, nn = make_records(base_budget=False)
    none = R.compare_records(nb, nn, ref_commit=REF)
    assert none["state"] == "PASS" and none["p5_trimmed_sends"]["P5_path"]["base"]["trimmed_sends"] is None


def test_regress_gen39_compare_flags_every_difference():
    """지문이 한 사례라도 다르거나, 표본이 모자라거나, 기준 커밋과 플래그가 맞지 않으면 FAIL-REGRESS다."""
    base, new = make_records()
    key = next(k for k in new[0]["episodes"] if k.startswith("P5L_path|"))
    bad = copy.deepcopy(new)
    bad[0]["episodes"][key]["fingerprint"]["d95"] += 1
    res = R.compare_records(base, bad, ref_commit=REF)
    assert res["state"] == "FAIL-REGRESS" and res["mismatches"] == [key] and res["bundles"]["P5L_path"]["mismatched"] == 1
    assert any("differs in ['d95']" in p for p in res["problems"])
    # P5 경로의 기록 키가 달라도 걸린다(extra_summary 키 집합)
    keys = copy.deepcopy(new)
    keys[0]["episodes"][key]["records"]["extra_summary_keys"].append("new_key")
    assert R.compare_records(base, keys, ref_commit=REF)["state"] == "FAIL-REGRESS"
    # 에피소드 하나가 빠지면 불완전이라 FAIL-REGRESS, --allow-partial이면 PARTIAL
    short = copy.deepcopy(new)
    short[0]["meta"]["selected_keys"].remove(key)
    del short[0]["episodes"][key]
    assert R.compare_records(base, short, ref_commit=REF)["state"] == "FAIL-REGRESS"
    assert R.compare_records(base, short, ref_commit=REF, allow_partial=True)["state"] == "PARTIAL"
    # 기준 커밋이 다르면, 지평이 1200이 아니면 PASS가 될 수 없다
    assert R.compare_records(base, new, ref_commit="9999999")["state"] == "FAIL-REGRESS"
    short_h = copy.deepcopy(new)
    short_b = copy.deepcopy(base)
    for rec in (short_h[0], short_b[0]):
        rec["meta"]["horizon"] = 20
    assert R.compare_records(short_b, short_h, ref_commit=REF)["state"] == "FAIL-REGRESS"
    assert R.compare_records(short_b, short_h, ref_commit=REF, allow_partial=True)["state"] == "PARTIAL"
    # 두 쪽의 shadow_base가 다르면 FAIL, 같은 소스끼리의 대조는 불완전
    other = copy.deepcopy(new)
    other[0]["meta"]["shadow_base"] = True
    assert R.compare_records(base, other, ref_commit=REF)["state"] == "FAIL-REGRESS"
    same = copy.deepcopy(new)
    same[0]["meta"]["sources"] = dict(base[0]["meta"]["sources"])
    assert R.compare_records(base, same, ref_commit=REF)["state"] == "FAIL-REGRESS"
    # 기준도 shadow를 돌렸는데 shadow 실행이 예산 연기 기록을 가지면 걸린다
    b2, n2 = make_records(shadow_base=True)
    skey = next(k for k in b2[0]["episodes"] if k.startswith(f"{R.SHADOW}|"))
    b2[0]["episodes"][skey]["records"]["gate_deferral_keys"] = ["budget", "map"]
    n2[0]["episodes"][skey]["records"]["gate_deferral_keys"] = ["budget", "map"]
    res = R.compare_records(b2, n2, ref_commit=REF)
    assert res["state"] == "FAIL-REGRESS" and any("shadow run has gate_deferrals['budget']" in p for p in res["problems"])
