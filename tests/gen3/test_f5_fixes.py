"""F5(2026-11-19) 시험: 감사 X5 결함 수정과 Arena 산업 OOD 집합(``test_arena``).

* X5-01: manifest 부재(None), 빈 사전, 소스 항목만 뺀 부분 manifest는 기본 거부. 명시적 호환 옵션일 때만 통과하고
  ``manifest_status``(missing/partial/mismatch_allowed)가 남는다. 감사 재현(``.tmp/x5_audit/boundary.py``, ``extra_boundary.py``,
  ``final_probe.py``)의 입력을 그대로 고정한다(실제 B0 체크포인트 대신 1업데이트 CPU 스모크 체크포인트를 쓴다).
* X5-02: 같은 텍스트를 LF와 CRLF로 쓴 사본은 같은 정규화 해시, 한 글자 바꾸면 다른 해시. 옛 방식(원시 바이트) manifest와 지금
  소스는 줄바꿈만 다르면 같다. 평가 조건 해시 방식이 다른 행은 benchmark가 차단하고, 옛 방식 행끼리는 허용한다(G0 회귀).
* X5-03: ``val_v2``와 ``test_id`` 행이 함께 있어도 집합별로 검사·계산하고, 한 집합의 불일치는 그 집합만 막는다.
* Arena: 카탈로그 3개 레코드와 해시, 집합 이름 검증과 보류 잠금, 지도별 16대 reset, 가장 작은 지도의 R1 20결정 스모크
  (학습 아님, 결과 파일은 프로젝트 ``.tmp/`` 아래에 쓰고 지운다).
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3 import map_suite  # noqa: E402
from sim2d_gen3.experiment import ExperimentSpec, get_preset  # noqa: E402
from sim2d_gen3.experiment import manifest as mf  # noqa: E402
from sim2d_gen3.learn import state_io  # noqa: E402
from sim2d_gen3.learn.env_factory import load_eval_suite  # noqa: E402
from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402

from .test_nbtools_benchmark import make_row, scenario  # noqa: E402

torch.set_num_threads(1)
BUNDLE = ROOT / "assets" / "map" / "scale_suite_v2_20261118"
V1 = ROOT / "assets" / "map" / "scale_suite_v1_20261023"
G0_UNITS = ROOT / "outputs" / "gen3" / "real_scale_20261119" / "benchmark_g0" / "results" / "units"


def _children():
    import psutil
    return [p.pid for p in psutil.Process().children(recursive=True)]


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = set(_children())
    yield
    assert set(_children()) - before == set(), "시험이 자식 프로세스를 남겼다"


# ================================================================================================ X5-01
@pytest.fixture(scope="module")
def current():
    return mf.run_manifest(get_preset("smoke"))


def _partial(cur):
    """감사 boundary.py의 부분 manifest: suite와 link만(소스 구획 없음)."""
    return {"hashed": {"suite": cur["hashed"]["suite"], "link": cur["hashed"]["link"]}}


def test_x5_boundary_inputs_are_refused_by_default(current):
    """boundary.py: None, 빈 사전, 소스만 뺀 manifest. 예전에는 no_saved_manifest·no_saved_manifest·[]로 통과했다."""
    for saved in (None, {}, _partial(current)):
        with pytest.raises(mf.ManifestMismatchError, match="--allow-manifest-mismatch"):
            mf.verify_manifest(saved, current)
    full = copy.deepcopy(current)
    full["hashed"]["source"].pop("files_sha256")
    with pytest.raises(mf.ManifestMismatchError, match="hashed.source.files_sha256"):
        mf.verify_manifest(full, current)
    no_train = copy.deepcopy(current)
    no_train["hashed"]["link"].pop("train")
    with pytest.raises(mf.ManifestMismatchError, match="hashed.link.train"):
        mf.verify_manifest(no_train, current)
    assert mf.verify_manifest(copy.deepcopy(current), current) == []


def test_x5_allowed_compatibility_records_status(current):
    st = mf.verify_manifest_status(None, current, allow_mismatch=True)
    assert st["status"] == "missing" and st["manifest_status"] == "missing"
    assert mf.verify_manifest_status({}, current, allow_mismatch=True)["manifest_status"] == "missing"
    p = mf.verify_manifest_status(_partial(current), current, allow_mismatch=True)
    assert p["manifest_status"] == "partial" and "hashed.format(=None)" in p["missing"]
    assert mf.verify_manifest(None, current, allow_mismatch=True) == ["no_saved_manifest"]
    assert all(x.startswith("partial_manifest:") for x in mf.verify_manifest(_partial(current), current, allow_mismatch=True))
    other = copy.deepcopy(current)
    other["hashed"]["source"]["files_sha256"] = "different_line_endings"
    assert mf.verify_manifest_status(other, current, allow_mismatch=True)["manifest_status"] == "mismatch_allowed"
    assert mf.verify_manifest_status(copy.deepcopy(current), current)["manifest_status"] == "ok"
    assert set(mf.UNVERIFIED_MANIFEST_STATUSES) == {"missing", "partial", "mismatch_allowed"}


def test_x5_final_probe_partial_is_not_an_empty_diff(current):
    """final_probe.py: 소스 차이가 있는 완전 manifest는 불일치, 소스 항목만 뺀 manifest도 이제 거부(예전 [])."""
    cur = copy.deepcopy(current)
    cur["hashed"]["source"]["files_sha256"] = "different_line_endings"
    for partial in (False, True):
        saved = copy.deepcopy(current)
        if partial:
            saved["hashed"].pop("source")
        with pytest.raises(mf.ManifestMismatchError):
            mf.verify_manifest(saved, cur)


@pytest.fixture(scope="module")
def checkpoint(tmp_path_factory):
    """1업데이트 CPU 스모크 학습의 체크포인트(성능 해석 금지)."""
    from sim2d_gen3.learn.smoke import smoke_spec
    from sim2d_gen3.learn.trainer import train_gen3
    out = tmp_path_factory.mktemp("f5ck")
    res = train_gen3(smoke_spec("b0_nominal", n_robots=2, updates=1), out_root=str(out), run_name="b0", console=False)
    return Path(res["status"]["last_checkpoint"]), out


def _variant(ck: Path, kind: str) -> Path:
    """extra_boundary.py와 같은 세 변형(manifest 없음, 빈 사전, 소스 구획 없음)."""
    d = state_io.load(ck)
    if kind == "missing":
        d.pop("run_manifest", None)
    elif kind == "empty":
        d["run_manifest"] = {}
    else:
        rm = state_io.deserialize(d["run_manifest"])
        rm["hashed"].pop("source", None)
        d["run_manifest"] = state_io.serialize(rm)
    dest = ck.parent / f"{kind}.pt"
    state_io.atomic_save(d, dest)
    return dest


def test_x5_checkpoint_eval_paths_refuse_missing_manifest(checkpoint, monkeypatch):
    from sim2d_gen3.learn.evaluate import ALLOW_MISMATCH_ENV, evaluate_policy, harness_setup
    ck, _ = checkpoint
    monkeypatch.delenv(ALLOW_MISMATCH_ENV, raising=False)
    ok = harness_setup(str(ck))
    assert ok["manifest_status"] == "ok" and ok["meta"]["manifest_status"] == "ok"
    h = load_eval_suite()
    want = {"missing": "missing", "empty": "missing", "partial": "partial"}
    for kind, status in want.items():
        path = _variant(ck, kind)
        with pytest.raises(mf.ManifestMismatchError):
            harness_setup(str(path))
        with pytest.raises(mf.ManifestMismatchError):
            h.policy_setup(f"gen2:{path}")                                     # eval_suite 연결점
        with pytest.raises(mf.ManifestMismatchError):
            evaluate_policy(checkpoint=str(path), max_maps=1, horizon=2, seeds=[0])
        setup = h.policy_setup(f"gen2:{path}", allow_manifest_mismatch=True)
        assert setup["manifest_status"] == status and setup["meta"]["manifest_status"] == status
        assert os.environ.get(ALLOW_MISMATCH_ENV) is None                      # 호출 동안만 켠다
    rows = evaluate_policy(checkpoint=str(_variant(ck, "missing")), max_maps=1, horizon=2, seeds=[0],
                           allow_manifest_mismatch=True)
    assert rows and {r["manifest_status"] for r in rows} == {"missing"}
    assert {r["eval_condition_scheme"] for r in rows} == {mf.EVAL_CONDITION_SCHEME}
    slim = nbb.slim_row(rows[0], "x", nbb.condition_key_map())
    assert slim["manifest_status"] == "missing" and slim["cond_status"] == "unverifiable"


def test_x5_resume_refuses_missing_manifest(tmp_path):
    from sim2d_gen3.learn.smoke import smoke_spec
    from sim2d_gen3.learn.trainer import train_gen3
    spec = smoke_spec("b0_nominal", n_robots=2, updates=2)
    part = train_gen3(spec, out_root=str(tmp_path), run_name="r", console=False, stop_after_updates=1)
    st_path = part["model_dir"] / "state.pt"
    st = state_io.load(st_path)
    st.pop("run_manifest")
    state_io.atomic_save(st, st_path)
    with pytest.raises(mf.ManifestMismatchError, match="없다"):
        train_gen3(spec, out_root=str(tmp_path), run_name="r", console=False, resume=True)
    out = train_gen3(spec, out_root=str(tmp_path), run_name="r", console=False, resume=True, allow_manifest_mismatch=True)
    status = json.loads((out["logs_dir"] / "status.json").read_text(encoding="utf-8"))
    assert status["run_manifest_status"] == "missing" and status["run_manifest_mismatch"] == ["no_saved_manifest"]


# ================================================================================================ X5-02
def test_x5_lf_crlf_same_normalized_hash(tmp_path, monkeypatch):
    """boundary.py의 newline_hash_diff 재현: 원시 해시는 다르고 정규화 해시는 같다. 한 글자 바꾸면 다르다."""
    monkeypatch.setattr(mf, "PROJECT_ROOT", tmp_path)
    q = tmp_path / "same_source.py"
    q.write_bytes(b"x=1\ny=2\n")
    raw_lf, norm_lf = mf.source_identity(["same_source.py"])[0], mf.source_identity_normalized(["same_source.py"])[0]
    q.write_bytes(b"x=1\r\ny=2\r\n")
    raw_crlf, norm_crlf = mf.source_identity(["same_source.py"])[0], mf.source_identity_normalized(["same_source.py"])[0]
    assert raw_lf != raw_crlf and norm_lf == norm_crlf
    q.write_bytes(b"x=1\r\ny=33\r\n")                  # different size: see the note in the newline_invariant test below
    assert mf.source_identity_normalized(["same_source.py"])[0] != norm_lf
    raw, lf, crlf = mf.file_hash_variants(q)
    assert raw == crlf and lf != raw


def test_x5_new_manifest_carries_scheme_and_raw_record(current):
    assert current["hashed"]["source"]["source_hash_scheme"] == mf.SOURCE_HASH_SCHEME == "lf-normalized-v1"
    assert set(current["record"]["source_files_raw"]) == set(current["record"]["source_files"]) == set(mf.SOURCE_FILES)
    assert mf.source_scheme(current) == mf.SOURCE_HASH_SCHEME


def test_x5_legacy_manifest_compares_by_text_not_newlines(current):
    """옛 방식(방식 필드 없음, 원시 해시) manifest: 지금 파일의 CRLF 판 원시 해시를 기록했어도 같은 텍스트면 같다."""
    legacy = copy.deepcopy(current)
    legacy["hashed"]["source"].pop("source_hash_scheme")
    legacy["hashed"]["source"]["files_sha256"] = "raw-bytes-from-another-computer"
    legacy["record"].pop("source_files_raw")
    legacy["record"]["source_files"] = {f: mf.file_hash_variants(mf.PROJECT_ROOT / f)[2] for f in mf.SOURCE_FILES}
    assert mf.source_scheme(legacy) == mf.LEGACY_SOURCE_SCHEME
    assert mf.diff_manifests(legacy, current) == [] and mf.changed_source_files(legacy, current) == []
    assert mf.verify_manifest_status(legacy, current)["manifest_status"] == "ok"
    legacy["record"]["source_files"]["env.py"] = "0" * 64
    assert mf.diff_manifests(legacy, current) == ["source"]
    assert mf.changed_source_files(legacy, current) == ["env.py"]
    no_files = copy.deepcopy(legacy)
    no_files["record"].pop("source_files")
    assert mf.check_manifest(no_files, current)["status"] == "partial"


def test_x5_eval_condition_hash_is_newline_invariant(tmp_path, monkeypatch):
    monkeypatch.setattr(mf, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(mf, "EVAL_CONDITION_SOURCE_FILES", ("a.py",))
    kw = dict(split="val_v2", maps={"m": {"prepared_sha256": "s"}}, profile="wifi5_office", protocol="e2e_message_arq",
              encoding="json", info_structure="I0", conditions={"horizon": 10})
    (tmp_path / "a.py").write_bytes(b"a=1\nb=2\n")
    h_lf = mf.eval_condition_sha256(**kw)
    (tmp_path / "a.py").write_bytes(b"a=1\r\nb=2\r\n")
    assert mf.eval_condition_sha256(**kw) == h_lf
    # a different size on purpose: the hash cache is keyed by (path, size, mtime), so a same-size rewrite within one
    # file system time tick would hit the cache and make this test flaky (seen once in 4 full runs)
    (tmp_path / "a.py").write_bytes(b"a=1\r\nb=33\r\n")
    assert mf.eval_condition_sha256(**kw) != h_lf
    assert mf.eval_condition_identity(**kw)["source_hash_scheme"] == mf.EVAL_CONDITION_SCHEME


def test_x5_scheme_and_status_keys_agree_across_modules():
    from sim2d_gen3.learn import evaluate as ev
    h = load_eval_suite()
    assert h.EVAL_CONDITION_SCHEME == mf.EVAL_CONDITION_SCHEME
    for mod in (h, ev, nbb):
        assert mod.EVAL_CONDITION_SCHEME_KEY == mf.EVAL_CONDITION_SCHEME_KEY
        assert mod.MANIFEST_STATUS_KEY == mf.MANIFEST_STATUS_KEY
    assert nbb.LEGACY_SCHEME == mf.LEGACY_SOURCE_SCHEME
    assert tuple(nbb.UNVERIFIED_MANIFEST) == tuple(mf.UNVERIFIED_MANIFEST_STATUSES)
    assert h.policy_setup("r1_local_window")["manifest_status"] == "not_applicable"


def _with_hash(rows, value, scheme=None):
    out = []
    for r in rows:
        r = dict(r)
        r["eval_condition_sha256"] = value
        if scheme:
            r["eval_condition_scheme"] = scheme
        out.append(r)
    return out


def _load(tmp_path, rows, name="u"):
    from .test_nbtools_benchmark import write_units
    return nbb.load_results([write_units(tmp_path / name, rows, name, cond="nominal")])


def _pair_rows(split="val_v2"):
    rows = []
    for m in ("m00", "m01"):
        rows.append(make_row("r1_local_window", "nominal", m, 0, None, 50, method="r1_local_window", split=split))
        rows.append(make_row("r0_nearest", "nominal", m, 0, None, 60, method="r0_nearest", split=split))
    return rows


def test_x5_mixed_hash_schemes_are_blocked_but_legacy_only_is_allowed(tmp_path):
    legacy = _with_hash(_pair_rows(), "legacy-hash")
    res = _load(tmp_path, legacy, "legacy")
    checks, flagged, _ = nbb.integrity_check(res, reference="R1")
    assert not [c for c in checks if c["등급"] == "오류"]
    assert any(c["점검"] == "옛 방식 평가 조건 해시" for c in checks)
    assert not nbb.compare_all(res, reference="R1", flagged=flagged, n_boot=20)[0].get("error")
    rows = _pair_rows()
    mixed = _with_hash([r for r in rows if r["policy"] == "r1_local_window"], "legacy-hash") + \
        _with_hash([r for r in rows if r["policy"] != "r1_local_window"], "new-hash", mf.EVAL_CONDITION_SCHEME)
    res2 = _load(tmp_path, mixed, "mixed")
    checks2, flagged2, _ = nbb.integrity_check(res2, reference="R1")
    assert any(c["등급"] == "오류" and c["점검"] == "평가 조건 해시 방식 혼합" for c in checks2)
    comp = nbb.compare_all(res2, reference="R1", flagged=flagged2, n_boot=20)
    assert comp and all(c.get("integrity_blocked") for c in comp)
    a, b = res2.select(arm="R1")[0], res2.select(arm="R0")[0]
    diffs, _ = nbb.pair_condition_diff(a, b)
    assert ("eval_condition_scheme", "legacy-raw", mf.EVAL_CONDITION_SCHEME) in diffs


@pytest.mark.skipif(not G0_UNITS.is_dir(), reason="G0 기준선 결과(outputs/gen3/real_scale_20261119/benchmark_g0)가 없다")
def test_x5_g0_legacy_rows_still_load_and_pair():
    """회귀: F5 전에 만든 G0 기준선 실제 결과(옛 방식, eval_condition_scheme 없음)를 읽기만 해서 적재·무결성·짝 비교."""
    files = [p for p in sorted(G0_UNITS.glob("R*__nominal__*.jsonl")) if p.name.split("__")[0] in ("R0", "R1")]
    assert len(files) == 2
    res = nbb.load_results(files)
    assert {r["eval_condition_scheme"] for r in res.rows} == {"legacy-raw"}
    assert {r["manifest_status"] for r in res.rows} == {None}
    checks, flagged, _ = nbb.integrity_check(res, reference="R1")
    assert not [c for c in checks if c["등급"] == "오류"], [c for c in checks if c["등급"] == "오류"]
    comp = nbb.compare_all(res, reference="R1", flagged=flagged, n_boot=50)
    assert len(comp) == 1 and not comp[0].get("error") and comp[0]["n_pairs"] == len(res.select(arm="R1"))


def test_x5_unverified_manifest_rows_are_marked(tmp_path):
    rows = _pair_rows()
    rows = [dict(r, manifest_status="mismatch_allowed") if r["policy"] == "r0_nearest" else r for r in rows]
    res = _load(tmp_path, rows, "mm")
    checks, _, _ = nbb.integrity_check(res, reference="R1")
    assert any(c["점검"] == "실행 manifest 검증 불가" for c in checks)
    assert {r["cond_status"] for r in res.select(arm="R0")} == {"unverifiable"}


# ================================================================================================ X5-03
def _two_split_rows(test_hash_r0="t-hash"):
    """more.py의 mixed_splits: 같은 조건의 기준선 둘(R1, R0)이 val_v2와 test_id 각각에 완전한 대응 행."""
    rows = []
    for split, maps, h in (("val_v2", ("m00", "m01"), "v-hash"), ("test_id", ("t00", "t01"), "t-hash")):
        for m in maps:
            for pol, d, meth in (("r1_local_window", 50, "r1_local_window"), ("r0_nearest", 60, "r0_nearest")):
                r = make_row(pol, "nominal", m, 0, None, d, method=meth, split=split)
                r["eval_condition_sha256"] = test_hash_r0 if (split == "test_id" and pol == "r0_nearest") else h
                r["eval_condition_scheme"] = mf.EVAL_CONDITION_SCHEME
                if split == "test_id":
                    r["unlock"] = {"record": "synthetic"}
                rows.append(r)
    return rows


def test_x5_mixed_splits_are_checked_per_split(tmp_path):
    res = _load(tmp_path, _two_split_rows(), "two")
    assert res.splits() == ["test_id", "val_v2"]
    checks, flagged, pairs = nbb.integrity_check(res, reference="R1")
    assert not [c for c in checks if c["등급"] == "오류"], [c for c in checks if c["등급"] == "오류"]
    assert any(c["점검"] == "평가 집합 여럿(집합별 검사)" for c in checks)
    assert {p["집합"] for p in pairs} == {"val_v2", "test_id"}
    comp = nbb.compare_all(res, reference="R1", flagged=flagged, n_boot=20)
    assert sorted(c["split"] for c in comp) == ["test_id", "val_v2"]
    assert all(not c.get("error") and c["n_pairs"] == 2 for c in comp)
    rows = nbb.target_rows(comp, [], targets={"p_min_rel_reduction": 0.1}, frozen={}, reference="R1")
    assert sorted(r["집합"] for r in rows) == ["test_id", "val_v2"]
    with pytest.raises(nbb.NotebookToolError, match="split_results"):
        nbb.summaries(res)
    one = nbb.split_results(res, "val_v2")
    assert one.splits() == ["val_v2"] and nbb.summaries(one)


def test_x5_mismatch_in_one_split_blocks_only_that_split(tmp_path):
    res = _load(tmp_path, _two_split_rows(test_hash_r0="other-hash"), "bad")
    checks, flagged, _ = nbb.integrity_check(res, reference="R1")
    errs = [c for c in checks if c["등급"] == "오류"]
    assert errs and {c["집합"] for c in errs} == {"test_id"}
    assert nbb.flagged_for(flagged, "test_id") and not nbb.flagged_for(flagged, "val_v2")
    comp = {c["split"]: c for c in nbb.compare_all(res, reference="R1", flagged=flagged, n_boot=20)}
    assert comp["test_id"].get("integrity_blocked") and not comp["val_v2"].get("error")
    one = nbb.split_results(res, "val_v2")
    c1 = nbb.compare_all(one, reference="R1", flagged=flagged, n_boot=20)       # 집합별 대상만 쓴다
    assert len(c1) == 1 and not c1[0].get("error")


def test_single_split_behaviour_unchanged(tmp_path):
    res = nbb.load_results([scenario(tmp_path)])
    checks, flagged, pairs = nbb.integrity_check(res, reference="R1")
    assert checks[0]["등급"] == "통과" and "집합" not in checks[0] and "집합" not in pairs[0]
    assert flagged.by_split == {"val_v2": flagged}
    comp = nbb.compare_all(res, reference="R1", flagged=flagged, n_boot=20)
    assert comp and all("split" not in c for c in comp)


# ================================================================================================ Arena
def test_arena_catalog_records_and_hashes():
    cat = json.loads((BUNDLE / "catalog_arena.json").read_text(encoding="utf-8"))
    v1 = {r["id"]: r for r in json.loads((V1 / "catalog.json").read_text(encoding="utf-8"))["records"]}
    bundle = json.loads((BUNDLE / "bundle_manifest.json").read_text(encoding="utf-8"))["files"]
    from sim2d.external_maps import sha256
    assert bundle["catalog_arena.json"] == sha256(BUNDLE / "catalog_arena.json")
    assert len(cat["records"]) == 3 and "do not redistribute" in cat["usage_restriction"]
    assert cat["source_catalog_sha256"] == sha256(V1 / "catalog.json")
    for r in cat["records"]:
        src = v1[r["id"]]
        assert src["split"] == "test_industrial_sim" and r["suite_set"] == r["split"] == "test_arena"
        assert r["prepared_sha256"] == r["sha256"] == src["prepared_sha256"] == src["sha256"]
        assert sha256(BUNDLE / r["prepared_file"]) == r["prepared_sha256"] == bundle[r["prepared_file"]]
        assert r["source_suite_file"] == src["prepared_file"] and r["coarsening_factor"] == 4
        assert r["resolution_m_per_cell"] == 0.4 and abs(r["source_resolution_m_per_cell"] - 0.1) < 1e-12
        assert r["license_status"] == "package.xml license TODO; dataset license unresolved"
        assert "agents_profile" not in r and not any(":\\" in str(v) or str(v).startswith("/") for v in r.values())
    assert sorted(tuple(r["shape_hw"]) for r in cat["records"]) == [(375, 375), (500, 500), (625, 625)]
    import importlib.util
    spec = importlib.util.spec_from_file_location("f5_make_arena_catalog", ROOT / "scripts" / "gen3" / "make_arena_catalog.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--check", "--suite-dir", str(BUNDLE), "--v1-dir", str(V1)]) == 0


def test_arena_set_is_separate_and_held_out():
    default = map_suite.load_suite_catalog(BUNDLE)
    assert "test_arena" not in default.sets
    arena = map_suite.load_suite_catalog(BUNDLE, include_arena=True)
    assert len(arena.ids("test_arena")) == 3 and len(arena.ids("train_v2")) == 300
    mid = sorted(arena.ids("test_arena"))[0]
    with pytest.raises(ValueError, match="allows"):
        map_suite.load_map(mid, catalog=arena)
    loaded = map_suite.load_map(mid, catalog=arena, allowed_sets=("test_arena",))
    assert loaded.gt_map.shape == (375, 375) and loaded.metadata["suite_set"] == "test_arena"
    h = load_eval_suite()
    assert "test_arena" in h.SPLITS and "test_arena" in h.HELD_OUT
    with pytest.raises(RuntimeError, match="BLOCKED"):
        h.require_unlock("test_arena", None)
    assert "test_arena" in nbb.HELD_OUT_SETS and not nbb.lock_check(ROOT, "test_arena", None)["open"]


def test_arena_spec_lock_rules():
    from sim2d_gen3.experiment import validate
    from sim2d_gen3.experiment.spec import KNOWN_SUITE_SETS
    assert "test_arena" in KNOWN_SUITE_SETS
    held = get_preset("b0_nominal").with_(**{"course.eval_sets": ["val_v2", "test_arena"]})
    assert "F10" in validate(held).ids("error")                                 # 동결 기록 없이 평가 목록 거부
    assert "F10" not in validate(held.with_(**{"course.unlock_record": {"status": "FROZEN"}})).ids("error")
    from sim2d_gen3.experiment.spec import SpecError
    with pytest.raises(SpecError, match="test_arena"):                           # 오타는 가까운 이름을 안내
        get_preset("b0_nominal").with_(**{"course.eval_sets": ["test_arenaa"]})
    from sim2d_gen3.learn.spec_adapter import SpecAdapterError, adapt
    for key in ("select_set", "train_set"):
        bad = get_preset("b0_nominal").to_dict()
        bad["course"][key] = "test_arena"
        with pytest.raises(SpecAdapterError):
            adapt(bad, device_probe=False)


def test_arena_summary_per_robot_area():
    s = map_suite.arena_summary(BUNDLE, team_size=16)
    per = {m["id"].split("__")[1]: round(m["free_m2_per_robot"], 1) for m in s["maps"]}
    assert per == {"arena_nus_com1_building": 159.4, "arena_nus_com2_building": 920.8,
                   "arena_nus_com3_building": 482.1}
    assert {m["id"].split("__")[1]: round(m["free_ratio"], 3) for m in s["maps"]} == {
        "arena_nus_com1_building": 0.113, "arena_nus_com2_building": 0.236, "arena_nus_com3_building": 0.193}
    assert s["reference"]["shapes_hw"] == [[160, 240]] and 300 < s["reference"]["free_m2_per_robot_median"] < 350


def test_arena_reset_16_robots_and_r1_smoke():
    """각 Arena 지도에서 16대 reset(스폰이 자유 칸이고 서로 다름), 가장 작은 지도에서 R1 20결정(학습 아님, 성능 해석 금지)."""
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from types import SimpleNamespace
    h = load_eval_suite()
    suite = h.Suite(BUNDLE, "test_arena", 16, None)
    args = SimpleNamespace(agents=16, horizon=20, target_coverage=0.95, encoding="json", routing="etx",
                           spawn_mode="random")
    setup = h.policy_setup("r1_local_window")
    sizes = {}
    for map_id in suite.ids:
        loaded = suite.load(map_id)
        env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES["off"]), link_profile="wifi5_office",
                      protocol=h.make_protocol(args, "e2e_message_arq", "wifi5_office"),
                      link_seed_salt=h.map_salt(map_id), **h.env_kwargs(args, setup, loaded.metadata))
        try:
            obs, info = env.reset(seed=0)
            pos = np.asarray(env.agent_positions)
            assert env.num_agents == 16 and np.all(loaded.gt_map[pos[:, 1], pos[:, 0]] == 0)
            assert len({(int(x), int(y)) for x, y in pos}) == 16
            assert np.asarray(obs).shape == (16, 5, 33, 33) and np.asarray(info["action_mask"]).any(1).all()
        finally:
            env.close()
        sizes[map_id] = loaded.gt_map.size
    smallest = min(sizes, key=sizes.get)
    assert smallest == sorted(suite.ids)[0]
    tmp = ROOT / ".tmp" / "f5_pytest" / uuid.uuid4().hex[:8]
    tmp.mkdir(parents=True)
    try:
        rec = tmp / "unlock.json"
        rec.write_text(json.dumps({"status": "FROZEN", "protocol_sha256": "0" * 64, "allowed_splits": ["test_arena"],
                                   "note": "pytest smoke only, not a freeze"}), encoding="utf-8")
        argv = ["--split", "test_arena", "--policy", "r1_local_window", "--link-profile", "wifi5_office", "--seeds", "0",
                "--max-maps", "1", "--agents", "16", "--horizon", "20", "--unlock-record", str(rec),
                "--out", str(tmp / "r1.jsonl")]
        rows = h.run(h.make_parser().parse_args(argv))
        assert len(rows) == 1 and rows[0]["map_id"] == smallest and rows[0]["steps"] == 20
        assert rows[0]["unlock"]["record"] == str(rec.resolve()) and rows[0]["split"] == "test_arena"
        assert rows[0]["eval_condition_scheme"] == mf.EVAL_CONDITION_SCHEME
        assert rows[0]["manifest_status"] == "not_applicable"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
