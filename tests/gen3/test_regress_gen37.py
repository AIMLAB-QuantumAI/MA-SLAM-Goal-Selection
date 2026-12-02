"""[Gen.3.7] 회귀 동결 도구 시험(명세 15.3절, 계약 C10, 감사 A-I1 B7). 시뮬레이션 없이 샤드 범위, 키 대조, 코드 정체, 난수
직렬화 실패를 확인한다."""
import copy
import importlib.util
import sys
import types
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("regress_gen37", ROOT / "scripts" / "gen3" / "regress_gen37.py")
rg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rg)

MAPS = ["m0", "m1", "m2"]
EXPECTED = rg.expected_keys(MAPS)


def _ep(key, value=1):
    return {"condition": {"key": key, "map_sha256": "f" * 64}, "d95": 100 + value, "coverage_hex": ["0x1.0p-1"],
            "state_digest": "d" * 64}


def _rec(keys, commit="pre", sources=None, value=1):
    return {"format": rg.FORMAT,
            "meta": {"commit": commit, "sources": sources if sources is not None else {"sim2d_gen3/env.py": commit},
                     "expected_keys": list(EXPECTED), "selected_keys": list(keys)},
            "episodes": {k: _ep(k, value) for k in keys}}


def test_shard_range():
    assert len(rg.cases()) == rg.N_CASES == 102
    assert len(rg.select_cases("")) == 102
    assert len(rg.select_cases("0/102")) == 1 and len(rg.select_cases("101/102")) == 1
    assert sum(len(rg.select_cases(f"{i}/7")) for i in range(7)) == 102
    for bad in ("102/102", "0/0", "1/1", "3/2", "-1/3", "a/2", "0/103", "1", "1/2/3", " /2"):
        with pytest.raises(ValueError):
            rg.select_cases(bad)


def test_cli_rejects_empty_shard_before_running(capsys):
    """감사 반례: ``--shard 102/102``가 0건으로 PASS하던 경우. 실행 전에 실패 코드로 끝난다."""
    assert rg.main(["--compare", "missing.json", "--shard", "102/102"]) == 2
    assert "out of range" in capsys.readouterr().err


def test_expected_keys_unique():
    assert len(EXPECTED) == 102 and len(set(EXPECTED)) == 102
    assert EXPECTED[0] == "all_pairs_json@rate1e4|off|m0|seed0"
    assert sum(k.startswith("neighbor_relay_prio_tcp@rate1e4|") for k in EXPECTED) == 6


def test_rng_state_failure_is_an_error():
    g = np.random.default_rng(3)
    assert rg.rng_state(g)["bit_generator"] == "PCG64"

    class Broken:
        @property
        def bit_generator(self):
            raise RuntimeError("no state")
    with pytest.raises(rg.RegressError, match="random state"):
        rg.rng_state(Broken())


def test_compare_pass_across_shards():
    cur = _rec(EXPECTED[:4], commit="post", sources={"sim2d_gen3/env.py": "post"})
    refs = [_rec(EXPECTED[:50]), _rec(EXPECTED[50:])]
    out = rg.compare_records(cur, refs, ref_commit="pre")
    assert out["state"] == "PASS" and out["problems"] == [] and out["compared"] == 4
    assert out["differing_sources"] == ["sim2d_gen3/env.py"]


@pytest.mark.parametrize("case", ["empty", "duplicate", "unexpected", "missing", "same_source", "ref_commit",
                                  "condition", "fingerprint", "expected_list", "mixed_refs", "ref_selected"])
def test_compare_failures(case):
    cur = _rec(EXPECTED[:4], commit="post", sources={"sim2d_gen3/env.py": "post"})
    refs = [_rec(EXPECTED[:50]), _rec(EXPECTED[50:])]
    kw = {"ref_commit": "pre"}
    if case == "empty":
        cur = _rec([], commit="post", sources={"sim2d_gen3/env.py": "post"})
    elif case == "duplicate":
        refs.append(_rec(EXPECTED[3:4]))
    elif case == "unexpected":
        refs[0]["episodes"]["not|a|key"] = _ep("x")
        refs[0]["meta"]["selected_keys"].append("not|a|key")
    elif case == "missing":
        refs = [_rec(EXPECTED[1:50]), _rec(EXPECTED[50:])]
    elif case == "same_source":
        cur = _rec(EXPECTED[:4])
    elif case == "ref_commit":
        kw["ref_commit"] = "96e920d"
    elif case == "condition":
        cur["episodes"][EXPECTED[2]]["condition"]["map_sha256"] = "0" * 64
    elif case == "fingerprint":
        cur["episodes"][EXPECTED[1]]["coverage_hex"] = ["0x1.0000000000001p-1"]
    elif case == "expected_list":
        refs[1]["meta"]["expected_keys"] = list(EXPECTED[:-1])
    elif case == "mixed_refs":
        refs[1] = _rec(EXPECTED[50:], commit="other")
    elif case == "ref_selected":
        refs[0]["meta"]["selected_keys"] = list(EXPECTED[:10])
    out = rg.compare_records(cur, refs, **kw)
    assert out["state"] == "FAIL" and out["problems"], case
    if case == "fingerprint":
        assert out["mismatches"] == [EXPECTED[1]]


def test_compare_same_source_allowed_only_on_request():
    cur = _rec(EXPECTED[:2])
    out = rg.compare_records(cur, [_rec(EXPECTED)], allow_same_source=True)
    assert out["state"] == "PASS"


def test_loaded_sources_rejects_code_outside_root(tmp_path, monkeypatch):
    fake = types.ModuleType("sim2d.zz_regress_fake")
    f = tmp_path / "zz_regress_fake.py"
    f.write_text("x = 1\n", encoding="utf-8")
    fake.__file__ = str(f)
    monkeypatch.setitem(sys.modules, "sim2d.zz_regress_fake", fake)
    with pytest.raises(rg.RegressError, match="outside the code root"):
        rg.loaded_sources(ROOT)
    monkeypatch.delitem(sys.modules, "sim2d.zz_regress_fake")
    other = types.ModuleType("zz_helper")                     # a non-code module from the work tree of a base run
    other.__file__ = str(ROOT / "scripts" / "gen3" / "eval_suite.py")
    monkeypatch.setitem(sys.modules, "zz_helper", other)
    with pytest.raises(rg.RegressError):
        rg.loaded_sources(tmp_path, forbid=ROOT)
    src = rg.loaded_sources(ROOT)
    assert "scripts/gen3/eval_suite.py" in src and all(len(v) == 64 for v in src.values())


def test_code_commit_needs_hash_for_an_archive(tmp_path):
    with pytest.raises(rg.RegressError, match="--commit"):
        rg.code_commit(tmp_path, None)
    assert rg.code_commit(tmp_path, "96e920d1")["commit_source"] == "argument"
    if (ROOT / ".git").exists():                               # A-I2 N1: a git archive copy has no .git
        here = rg.code_commit(ROOT, None)
        assert here["commit_source"] == "git" and len(here["commit"]) == 40 and isinstance(here["dirty"], list)
    else:
        with pytest.raises(rg.RegressError, match="--commit"):
            rg.code_commit(ROOT, None)


def test_harness_source_is_recorded(monkeypatch):
    """감사 A-I2 N2: 하니스 ``eval_suite.py``를 ``sys.modules``에 등록해 기록의 소스 해시에 들어가게 한다."""
    monkeypatch.delitem(sys.modules, "regress_eval_suite", raising=False)
    h = rg._harness(ROOT)
    assert sys.modules["regress_eval_suite"] is h
    src = rg.loaded_sources(ROOT)
    assert src["scripts/gen3/eval_suite.py"] == rg._norm_sha(ROOT / "scripts" / "gen3" / "eval_suite.py")
