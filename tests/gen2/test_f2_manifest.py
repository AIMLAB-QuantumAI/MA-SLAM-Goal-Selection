"""F2(2026-11-19) X4a-04 회귀 시험: 실행 정체성 manifest(지도 내용, 해석된 링크 조건, 소스 해시).

감사 재현(``x4a_probe.py``의 ``env_hash``, ``level_hash``, ``suite_fairness``): 환경변수로 스위트 경로를 바꾸거나 전역
``register_condition(..., replace=True)``로 조건을 바꿔도 spec 해시는 같았다. manifest는 달라져야 한다.
"""
from __future__ import annotations

import json
import shutil

import pytest

from sim2d_gen2.experiment import get_preset, validate
from sim2d_gen2.experiment.levels import get_condition, register_condition
from sim2d_gen2.experiment.manifest import (ManifestMismatchError, diff_manifests, run_manifest, suite_identity,
                                           verify_manifest)
from sim2d_gen2.experiment.spec import resolve_suite_dir


@pytest.fixture
def nominal_restore():
    old = get_condition("nominal")
    yield old
    register_condition("nominal", old.profile, old.protocol, old.encoding, old.info_structure, old.notes,
                       replace=True, deep=False)


def test_audit_repro_env_var_suite_path_changes_manifest_not_spec_hash(monkeypatch, tmp_path):
    b = get_preset("b0_nominal")
    for var in ("MA_SLAM_GEN2_SUITE_DIR", "MA_SLAM_SUITE_V2_ROOT", "MA_SLAM_LARGE_MAP_ROOT"):
        monkeypatch.delenv(var, raising=False)
    m0 = run_manifest(b)
    h0 = b.spec_sha256()
    monkeypatch.setenv("MA_SLAM_SUITE_V2_ROOT", str(tmp_path / "suite_a"))
    m1 = run_manifest(b)
    assert b.spec_sha256() == h0                                    # 설정 해시는 그대로(위치는 실험 내용이 아님)
    assert m1["manifest_sha256"] != m0["manifest_sha256"]           # 내용이 다르다
    assert "suite.catalog_files_sha256" in diff_manifests(m0, m1)
    assert m1["record"]["suite_dir_source"] == "MA_SLAM_SUITE_V2_ROOT"


def test_same_content_elsewhere_gives_same_manifest(monkeypatch, tmp_path):
    """절대 경로는 해시에 넣지 않는다: 같은 카탈로그를 다른 위치에 두면 manifest가 같다."""
    b = get_preset("b0_nominal")
    for var in ("MA_SLAM_GEN2_SUITE_DIR", "MA_SLAM_SUITE_V2_ROOT", "MA_SLAM_LARGE_MAP_ROOT"):
        monkeypatch.delenv(var, raising=False)
    src, _ = resolve_suite_dir(b)
    if not (src / "catalog.json").is_file():
        pytest.skip("default suite catalog is not present")
    copy = tmp_path / "copy"
    copy.mkdir()
    for name in ("catalog.json", "catalog_external.json", "bundle_manifest.json", "catalog_arena.json"):
        if (src / name).is_file():                         # [F5] catalog_arena.json은 있을 때만 해시에 들어간다
            shutil.copy2(src / name, copy / name)
    m0 = run_manifest(b, include_source=False)
    monkeypatch.setenv("MA_SLAM_GEN2_SUITE_DIR", str(copy))
    m1 = run_manifest(b, include_source=False)
    assert m0["manifest_sha256"] == m1["manifest_sha256"] and m0["record"]["suite_dir"] != m1["record"]["suite_dir"]


def test_audit_repro_register_condition_replace_changes_manifest(nominal_restore):
    b = get_preset("b0_nominal")
    m0, h0 = run_manifest(b), b.spec_sha256()
    register_condition("nominal", "wifi24_office", "unreliable", replace=True, deep=False)
    m1 = run_manifest(b)
    assert b.spec_sha256() == h0
    assert m1["manifest_sha256"] != m0["manifest_sha256"]
    assert diff_manifests(m0, m1) == ["link.conditions.nominal"]
    with pytest.raises(ManifestMismatchError, match="link.conditions.nominal"):
        verify_manifest(m0, m1, what="resume")
    assert verify_manifest(m0, m1, allow_mismatch=True) == ["link.conditions.nominal"]
    # [F5 X5-01] 저장 manifest 부재는 이제 기본 거부, 명시적 허용일 때만 표지와 함께 통과한다.
    with pytest.raises(ManifestMismatchError):
        verify_manifest(None, m1)
    assert verify_manifest(None, m1, allow_mismatch=True) == ["no_saved_manifest"]


def test_unused_condition_registration_does_not_change_manifest(nominal_restore):
    b = get_preset("b0_nominal")
    m0 = run_manifest(b)
    register_condition("f2_test_unused", "wifi24_office", "unreliable", replace=True, deep=False)
    try:
        assert run_manifest(b)["manifest_sha256"] == m0["manifest_sha256"]
    finally:
        from sim2d_gen2.experiment.levels import LEVELS
        LEVELS.pop("f2_test_unused", None)


def test_held_out_ids_are_not_listed_without_unlock():
    b = get_preset("b0_nominal")
    m = run_manifest(b, purpose="eval", sets=["test_id"])
    assert "test_id" not in m["hashed"]["suite"]["sets"] and m["record"]["held_out_sets_not_listed"] == ["test_id"]


def test_audit_repro_different_suite_dirs_are_an_f1_f3_finding(tmp_path):
    """수정 전에는 suite_dir만 다른 두 arm이 F1/F3를 통과했다. 이제 내용 비교를 하고, 내용을 확인할 수 없는데 위치가
    다르면 오류다."""
    b = get_preset("b0_nominal")
    a = b.with_(**{"course.suite_dir": str(tmp_path / "suite_a")})
    c = b.with_(**{"course.suite_dir": str(tmp_path / "suite_b"), "method.name": "B0b"})
    errs = [f for f in validate([("a", a), ("c", c)]).errors if f.check_id in ("F1", "F3")]
    assert errs and any("스위트" in f.message for f in errs)


def test_different_suite_content_is_an_f1_f3_error(tmp_path):
    b = get_preset("b0_nominal")
    src, _ = resolve_suite_dir(b)
    if not (src / "catalog.json").is_file():
        pytest.skip("default suite catalog is not present")
    other = tmp_path / "other"
    other.mkdir()
    for name in ("catalog_external.json", "bundle_manifest.json"):
        shutil.copy2(src / name, other / name)
    data = json.loads((src / "catalog.json").read_text(encoding="utf-8"))
    data["records"] = data["records"][1:]          # 지도 하나 빠진 다른 내용
    (other / "catalog.json").write_text(json.dumps(data), encoding="utf-8")
    c = b.with_(**{"course.suite_dir": str(other), "method.name": "B0b"})
    ids = {f.check_id for f in validate([("a", b), ("c", c)]).errors}
    assert {"F1", "F3"} <= ids
    assert suite_identity(other, ["train_v2"]) != suite_identity(src, ["train_v2"])


def test_same_spec_arms_have_no_suite_finding():
    rep = validate([("a", get_preset("b0_nominal")), ("b", get_preset("m2a_guidance_channels"))])
    assert not [f for f in rep.errors if f.check_id in ("F1", "F3")]
