"""결과 형식(summary.json, index.json), 미커밋 점검, 커밋 메시지 검사, 훅 설치 미리보기, 실제 레지스트리 형식 시험."""
import json
import os
import time
from pathlib import Path

import pytest

import check_commit_msg as ccm
import checkpoint_status as cps
import install_hooks as ih
import lib_governance as lg
import lib_results as lr
import results_index as ri


def summary(**kw):
    d = {"schema": "ma_slam_run_summary_v1", "generation": "gen3", "revision": "Gen.3.0", "role": "benchmark",
         "run_name": "20261119_093310_240x160_16agents_b0", "created_at": "2026-11-19T09:33:10+09:00",
         "metrics": {"d95_mean": 812.5, "success_rate": 0.9, "censor_rate": 0.1, "horizon": 1200, "x_custom": None},
         "conditions": {"names": ["nominal"], "reference": "R1"},
         "scale": {"n_robots": 16, "map_set": "val_v2", "n_maps": 8, "n_seeds": 3, "horizon": 1200},
         "sources": [{"path": "sim2d_gen2/env.py", "sha256": "0" * 64}], "source_hash_scheme": "lf-normalized-v1"}
    d.update(kw)
    return d


# ---------------------------------------------------------------------------------------------- 결과 형식
def test_summary_valid():
    assert lr.validate_summary(summary()) == []


@pytest.mark.parametrize("change,needle", [
    ({"generation": "gen2"}, "세대 번호"),
    ({"revision": "Gen.3"}, "Gen.N.R"),
    ({"role": "eval"}, "role"),
    ({"created_at": "2026-11-19T09:33:10"}, "시간대"),
    ({"metrics": {"coverage": 0.9}}, "공통 이름"),
    ({"metrics": {"d95_mean": "812"}}, "수 또는 null"),
    ({"scale": {"n_robots": 16}}, "scale"),
    ({"source_hash_scheme": "legacy-raw"}, "lf-normalized"),
])
def test_summary_invalid(change, needle):
    probs = lr.validate_summary(summary(**change))
    assert any(needle in p for p in probs), probs


def test_summary_missing_field():
    d = summary()
    del d["sources"]
    assert any("sources" in p for p in lr.validate_summary(d))


def test_index_build_show_and_collision_guard(synth, capsys):
    run = synth.root / "outputs" / "gen3" / "benchmark" / summary()["run_name"]
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps(summary()), encoding="utf-8")
    bad = synth.root / "outputs" / "gen3" / "train" / "wrong_name"
    bad.mkdir(parents=True)
    (bad / "summary.json").write_text(json.dumps(summary(role="train")), encoding="utf-8")
    assert ri.main(["--root", str(synth.root), "build", "--gen", "gen3"]) == 1     # 폴더 이름 불일치 1건
    assert not (synth.root / "outputs" / "gen3" / "index.json").exists()           # 미리보기는 쓰지 않는다
    (bad / "summary.json").unlink()
    assert ri.main(["--root", str(synth.root), "build", "--gen", "gen3", "--write"]) == 0
    idx = lr.load_index(synth.root / "outputs" / "gen3" / "index.json")
    assert idx["run_count"] == 1 and idx["runs"][0]["metrics"]["d95_mean"] == 812.5
    rows = lr.index_rows(idx, role="benchmark")
    assert rows[0]["d95_mean"] == 812.5
    capsys.readouterr()
    assert ri.main(["--root", str(synth.root), "show", "--gen", "gen2"]) == 0
    assert "저장된 결과가 없다" in capsys.readouterr().out
    # gen3의 옛 결과 위치(outputs/legacy3)를 다른 세대 결과 루트로 쓰려 하면 거부
    assert ri.main(["--root", str(synth.root), "build", "--gen", "gen2", "--results-root",
                    str(synth.root / "outputs" / "legacy3"), "--write"]) == 1


# ---------------------------------------------------------------------------------------------- 미커밋 점검
def test_checkpoint_status_thresholds(synth):
    rep = cps.status(synth.root, hours=4, files=30)
    assert rep["changed_files"] == 0 and rep["warnings"] == []
    for i in range(3):
        synth.write(f"scripts/gen3/train_n{i}.py", "x = 1\n")
    synth.write("scripts/gen2/train_alpha.py", "y = 2\n")
    rep = cps.status(synth.root, hours=4, files=2)
    assert any("파일" in w for w in rep["warnings"]) and any("여러 소유" in w for w in rep["warnings"])
    old = time.time() - 10 * 3600
    for p in (synth.root / "scripts").rglob("*.py"):
        os.utime(p, (old, old))
    rep = cps.status(synth.root, hours=4, files=100, now=time.time() + 6 * 3600)
    assert any("시간" in w for w in rep["warnings"])


# ---------------------------------------------------------------------------------------------- 커밋 메시지
def test_commit_msg_pass_and_fail():
    assert ccm.check_message("feat(gen3): Add link profile sweep\n\nBody text.\n") == []
    assert ccm.check_message("docs(governance): 세대 규칙 추가\n") == []
    assert any(p.startswith("M1") for p in ccm.check_message("added stuff\n"))
    assert any(p.startswith("M2") for p in ccm.check_message("fix(gen3): Fix x\n\nCo-Authored-By: Claude <a@b>\n"))
    assert any(p.startswith("M2") for p in ccm.check_message("fix(gen3): Fix x\n\n사용자 요청으로 수정\n"))
    assert any(p.startswith("M3") for p in ccm.check_message("fix(gen1): Fix x\n\nGen: 1\n"))
    assert any(p.startswith("M3") for p in ccm.check_message("fix(gen1): Fix x\n\nGen: 2\nRevision: Gen.1.1\n"))


def test_commit_msg_revision_trailers_required():
    msg = "fix(gen1): Correct control baseline\n\nGen: 1\nRevision: Gen.1.1\n"
    assert ccm.check_message(msg, ["Gen.1.1"], ["scripts/old_tool.py"]) == []
    assert any(p.startswith("M4") for p in ccm.check_message("fix(gen1): Fix x\n", [], ["scripts/old_tool.py"]))
    assert any(p.startswith("M4") for p in ccm.check_message(msg.replace("Gen.1.1", "Gen.1.2"), ["Gen.1.1"], []))


# ---------------------------------------------------------------------------------------------- 훅 설치(임시 저장소에서만)
def test_install_hooks_dry_run_and_install_uninstall(synth, capsys):
    hooks = synth.root / "scripts" / "governance" / "hooks"
    hooks.mkdir(parents=True)
    for h in ih.HOOKS:
        (hooks / h).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    assert ih.main(["--root", str(synth.root), "--dry-run"]) == 0
    assert ih.current(synth.root) == ""                     # 미리보기는 설정을 바꾸지 않는다
    assert ih.main(["--root", str(synth.root)]) == 0
    assert ih.current(synth.root) == ih.HOOKS_REL
    assert ih.main(["--root", str(synth.root), "--uninstall"]) == 0
    assert ih.current(synth.root) == ""


def test_real_hook_scripts_are_posix_sh():
    for h in ih.HOOKS:
        text = (Path(ih.__file__).parent / "hooks" / h).read_bytes()
        assert text.startswith(b"#!/bin/sh\n") and b"\r\n" not in text


# ---------------------------------------------------------------------------------------------- 실제 레지스트리 형식(읽기만)
def test_real_registry_loads_and_is_consistent():
    root = Path(lg.__file__).resolve().parents[2]
    reg = lg.Registry.load(root)
    gens = {o.oid: o for o in reg.generations()}
    assert set(gens) == {"gen1", "gen2", "gen3"}
    assert gens["gen1"].status == gens["gen2"].status == "frozen" and gens["gen3"].status == "active"
    assert gens["gen3"].data["code_name"] is None and gens["gen3"].data["revision"] == "Gen.3.7"
    assert reg.owner_of("sim2d_gen3/env.py") == "gen3"
    assert reg.owner_of("sim2d_gen2/__init__.py") == "gen3"          # 호환 안내 패키지
    assert reg.owner_of("scripts/gen3/eval_suite.py") == "gen3"
    assert reg.owner_of("sim2d/comm.py") == "shared_sealed"
    assert reg.owner_of("scripts/cpu_gate.py") == "shared_sealed"
    assert reg.owner_of("notebooks/backup/04_benchmark_models.ipynb") == "gen1"
    assert reg.owner_of("notebooks/backup/08_simul_mockup.ipynb") == "gen2"
    assert reg.owner_of("docs/research/proposal/20261119_gov0_notes.md") == "governance"
    assert reg.owner_of("docs/research/proposal/20261119_j1d_notes.md") == "gen3"
    assert reg.owner_of("docs/reference/COMPARISON.md") == "shared_docs"
    assert reg.owner_of("notebooks/02_visualize.ipynb") == "assembly"
    for oid in ("gen1", "gen2", "shared_sealed"):
        man = reg.frozen_manifest(oid)
        assert man and all(len(h) == 64 for h in man.values())
    names = json.loads((root / "generations" / "naming.json").read_text(encoding="utf-8"))
    assert names["roles"]["04"] == "benchmark"


def test_aux_role_lives_in_the_auxiliary_folder(tmp_path):
    """Windows cannot create a folder called aux, so the role aux is stored in outputs/<gen>/auxiliary/ (Gen.2.1)."""
    assert lr.role_dir_name("aux") == "auxiliary" and lr.role_dir_name("train") == "train"
    run_name = summary()["run_name"]
    good = tmp_path / "auxiliary" / run_name
    good.mkdir(parents=True)
    (good / "summary.json").write_text(json.dumps(summary(role="aux")), encoding="utf-8")
    runs, bad = lr.scan_runs(tmp_path)                        # (a folder named aux cannot even be created on Windows)
    assert [r["_path"] for r in runs] == [f"auxiliary/{run_name}"] and bad == []
    # a summary whose role does not match its folder is reported
    wrong = tmp_path / "train" / run_name
    wrong.mkdir(parents=True)
    (wrong / "summary.json").write_text(json.dumps(summary(role="aux")), encoding="utf-8")
    runs, bad = lr.scan_runs(tmp_path)
    assert len(runs) == 1 and len(bad) == 1 and "폴더 역할" in bad[0][1][0]


def test_notebooks_folder_keeps_only_the_six_role_notebooks_and_the_older_ones_live_in_backup():
    """User instruction 2026-11-19: only 00 to 05 stay in notebooks/, the other notebooks are in notebooks/backup/."""
    root = Path(lg.__file__).resolve().parents[2]
    top = sorted(p.name for p in (root / "notebooks").glob("*.ipynb"))
    assert top == ["00_setup.ipynb", "01_train.ipynb", "02_visualize.ipynb", "03_aux.ipynb", "04_benchmark.ipynb", "05_mockup.ipynb"], top
    backup = {p.name for p in (root / "notebooks" / "backup").glob("*.ipynb")}
    assert {"01_train_2d_ippo.ipynb", "05_simul_mockup.ipynb", "06_train_external_maps.ipynb", "09_component_task_environments.ipynb",
            "10_gen2_experiment_design.ipynb", "13_gen2_benchmark.ipynb", "02_analyze_visualize_4ma_large.ipynb"} <= backup
    reg = lg.Registry.load(root)
    for name in backup:
        assert reg.owner_of(f"notebooks/backup/{name}") in ("gen1", "gen2", "gen3"), name
