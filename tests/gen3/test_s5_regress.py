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
REF = "abc1234" + "0" * 33                                               # 기준 커밋은 40자 전체 해시(구현 감사 m6)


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
    assert R.resolve_ref_commit("deadbee", S5) == "deadbee"              # 기준 보관본을 만들 때는 접두사도 받는다(rev-parse가 푼다)
    with pytest.raises(R.RegressError):
        R.resolve_ref_commit(None, S5)                                   # 동결 전에는 채워지지 않은 문구다
    assert R.resolve_ref_commit(None, dict(S5, base_commit="0123abc")) == "0123abc"
    # 대조 쪽은 40자 전체 해시만 받는다: 접두사, 39자, 41자, 16진이 아닌 값은 거부
    assert R.resolve_ref_commit(REF, S5, require_full=True) == REF
    for bad in ("deadbee", REF[:39], REF + "0", "g" * 40):
        with pytest.raises(R.RegressError, match="full 40-character"):
            R.resolve_ref_commit(bad, S5, require_full=True)
    with pytest.raises(R.RegressError, match="full 40-character"):
        R.resolve_ref_commit(None, dict(S5, base_commit="0123abc"), require_full=True)
    assert R.resolve_ref_commit(None, dict(S5, base_commit=REF), require_full=True) == REF


def make_records(shadow_base=True, *, trimmed_new=2, trimmed_base=2, base_budget=True, base_commit=REF):
    """합성 기록. 두 쪽이 같은 값이다. 기본은 S5 회귀의 600 에피소드(``--shadow-base``)다."""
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
        meta = {"side": side, "root": "r", "commit": (base_commit if side == "base" else "f" * 40), "commit_source": "argument",
                "dirty": None, "sources": {"sim2d_gen3/share.py": ("1" if side == "base" else "2") * 64}, "python": "3.11", "numpy": "2",
                "platform": "win32", "shard": "", "horizon": 1200, "suite_dir": "s", "shadow_base": shadow_base,
                "expected_keys": expected, "selected_keys": list(eps)}
        out[side] = [{"format": R.FORMAT, "meta": meta, "episodes": eps}]
    return out["base"], out["new"]


def test_regress_gen39_compare_pass_and_totals():
    """같은 기록이면 PASS(S5 회귀는 shadow를 기준도 돌린 600 = 기준 300 + 새 코드 300)이고 P5 경로의 trimmed_sends 합이 보고된다."""
    base, new = make_records()
    res = R.compare_records(base, new, ref_commit=REF)
    assert res["state"] == "PASS" and res["problems"] == [] and res["incomplete"] == [] and res["shadow_base"] is True
    assert res["episodes"] == {"reference_code": 300, "new_code": 300, "compared": 300, "total": 600}
    assert {b: v["mismatched"] for b, v in res["bundles"].items()} == {b: 0 for b in R.BUNDLES}
    assert res["bundles"]["P5_path"] == {"expected": 18, "compared": 18, "mismatched": 0}
    assert res["bundles"][R.SHADOW] == {"expected": 42, "compared": 42, "mismatched": 0}
    assert res["p5_trimmed_sends"]["P5_path"] == {"base": {"episodes": 18, "trimmed_sends": 36, "deferred_map": 54, "deferred_summary": 18},
                                                  "new": {"episodes": 18, "trimmed_sends": 36, "deferred_map": 54, "deferred_summary": 18}}
    assert res["p5_trim_branch_reached"] is True and res["differing_sources"] == ["sim2d_gen3/share.py"]
    assert res["reference_commit"] == REF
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
    assert R.compare_records(base, new, ref_commit="9" * 40)["state"] == "FAIL-REGRESS"
    short_h = copy.deepcopy(new)
    short_b = copy.deepcopy(base)
    for rec in (short_h[0], short_b[0]):
        rec["meta"]["horizon"] = 20
    assert R.compare_records(short_b, short_h, ref_commit=REF)["state"] == "FAIL-REGRESS"
    assert R.compare_records(short_b, short_h, ref_commit=REF, allow_partial=True)["state"] == "PARTIAL"
    # 두 쪽의 shadow_base가 다르면 FAIL, 같은 소스끼리의 대조는 불완전
    other = copy.deepcopy(new)
    other[0]["meta"]["shadow_base"] = False
    differs = R.compare_records(base, other, ref_commit=REF)
    assert differs["state"] == "FAIL-REGRESS" and any("shadow_base differs" in p for p in differs["problems"])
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


def test_regress_gen39_requires_full_reference_commit():
    """구현 감사 m6: 기준 커밋은 40자 전체 해시여야 하고 접두사는 통과하지 못한다(``ref_commit``과 기록의 커밋 모두)."""
    base, new = make_records()
    assert R.compare_records(base, new, ref_commit=REF)["state"] == "PASS"
    prefix = R.compare_records(base, new, ref_commit=REF[:7])                    # 인자가 접두사
    assert prefix["state"] == "FAIL-REGRESS" and any("full 40-character" in p for p in prefix["problems"])
    short_base, short_new = make_records(base_commit=REF[:10])                   # 기록의 커밋이 접두사: 예전에는 startswith로 통과했다
    res = R.compare_records(short_base, short_new, ref_commit=REF)
    assert res["state"] == "FAIL-REGRESS" and any("base record commit" in p and "full 40-character" in p for p in res["problems"])
    assert R.compare_records(short_base, short_new, ref_commit=REF[:10])["state"] == "FAIL-REGRESS"   # 둘 다 접두사여도 거부
    longer, longer_new = make_records(base_commit=REF + "ab")                    # 40자를 넘는 값도 거부
    assert R.compare_records(longer, longer_new, ref_commit=REF)["state"] == "FAIL-REGRESS"
    other, other_new = make_records(base_commit="9" * 40)                         # 전체 해시여도 다르면 거부
    diff = R.compare_records(other, other_new, ref_commit=REF)
    assert diff["state"] == "FAIL-REGRESS" and any(f"is not {REF}" in p for p in diff["problems"])
    upper, upper_new = make_records(base_commit=REF.upper())                      # 대소문자만 다른 같은 해시는 통과
    assert R.compare_records(upper, upper_new, ref_commit=REF)["state"] == "PASS"
    unset, unset_new = make_records()
    for rec in unset:
        rec["meta"]["commit"] = None
    assert R.compare_records(unset, unset_new, ref_commit=REF)["state"] == "FAIL-REGRESS"
    # --allow-partial은 불일치를 PARTIAL로 바꾸지 않는다(커밋 문제는 problems다)
    assert R.compare_records(short_base, short_new, ref_commit=REF, allow_partial=True)["state"] == "FAIL-REGRESS"


def test_regress_gen39_requires_shadow_mode_agreement_and_600():
    """구현 감사 m6: 두 쪽 기록이 ``shadow_base``를 적고 같아야 하며, S5 회귀는 ``--shadow-base``의 600 에피소드다."""
    base, new = make_records()
    for side, recs in (("base", base), ("new", new)):                            # 기록이 shadow 모드를 적지 않으면 거부
        missing = copy.deepcopy(recs)
        missing[0]["meta"].pop("shadow_base")
        args = (missing, new) if side == "base" else (base, missing)
        res = R.compare_records(*args, ref_commit=REF)
        assert res["state"] == "FAIL-REGRESS" and any("do not state the shadow mode" in p for p in res["problems"]), side
    mixed = copy.deepcopy(base)
    mixed[0]["meta"]["shadow_base"] = False                                       # 기준만 shadow 없음으로 적힌 기록
    res = R.compare_records(mixed, new, ref_commit=REF)
    assert res["state"] == "FAIL-REGRESS" and any("shadow_base differs" in p for p in res["problems"])
    # 두 쪽 모두 shadow 없음(558)이면 일치하지만 S5 회귀가 아니다: 기본은 FAIL, 시험용 옵션이면 PASS가 되지 못한다
    b558, n558 = make_records(shadow_base=False)
    plain = R.compare_records(b558, n558, ref_commit=REF)
    assert plain["state"] == "FAIL-REGRESS" and plain["episodes"]["total"] == 558
    assert any("600 episodes with --shadow-base" in p for p in plain["problems"])
    assert R.compare_records(b558, n558, ref_commit=REF, require_shadow_base=False)["state"] == "FAIL-REGRESS"
    smoke = R.compare_records(b558, n558, ref_commit=REF, require_shadow_base=False, allow_partial=True)
    assert smoke["state"] == "PARTIAL" and smoke["problems"] == [] and any("558" in i for i in smoke["incomplete"])
    # 600이어도 기준 쪽 표본이 300이 아니면 거부(shadow 묶음이 빠진 기록)
    short_base = copy.deepcopy(base)
    meta = short_base[0]["meta"]
    meta["expected_keys"] = [k for k in meta["expected_keys"] if not k.startswith(f"{R.SHADOW}|")]
    res = R.compare_records(short_base, new, ref_commit=REF)
    assert res["state"] == "FAIL-REGRESS" and any("base sample has 258 episodes, not 300" in p for p in res["problems"])


def test_regress_gen39_compare_cli_and_trimmed_sends(tmp_path, capsys):
    """대조 CLI: 접두사 기준 커밋은 기록을 읽기 전에 거부(종료 2), 전체 해시와 600 기록이면 통과(종료 0)하고 trimmed_sends 합을 출력한다."""
    import json
    base, new = make_records()
    for side, recs in (("base", base), ("new", new)):
        (tmp_path / f"record_{side}_all.json").write_text(json.dumps(recs[0], sort_keys=True), encoding="utf-8")
    assert R.main(["--compare", "--ref-commit", REF[:7], "--out", str(tmp_path)]) == 2
    assert "full 40-character" in capsys.readouterr().err
    assert R.main(["--compare", "--ref-commit", REF, "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "P5_path trimmed_sends sum: base 36, new 36" in out and out.strip().endswith("PASS")
    summary = json.loads((tmp_path / "regress_summary.json").read_text(encoding="utf-8"))
    assert summary["state"] == "PASS" and summary["shadow_base"] is True and summary["episodes"]["total"] == 600
    assert summary["p5_trimmed_sends"]["P5L_path"]["new"]["trimmed_sends"] == 36
    # 558 기록은 기본으로 거부(종료 1), 시험용 옵션과 --allow-partial이면 PARTIAL(종료 3)
    b558, n558 = make_records(shadow_base=False)
    for side, recs in (("base", b558), ("new", n558)):
        (tmp_path / f"record_{side}_all.json").write_text(json.dumps(recs[0], sort_keys=True), encoding="utf-8")
    assert R.main(["--compare", "--ref-commit", REF, "--out", str(tmp_path)]) == 1
    capsys.readouterr()
    assert R.main(["--compare", "--ref-commit", REF, "--out", str(tmp_path), "--allow-no-shadow-base", "--allow-partial"]) == 3
