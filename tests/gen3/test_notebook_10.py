"""노트북 10 구조 점검: JSON 유효, 출력 없음, 모든 코드 셀 컴파일, 스위치 기본 False, 절 순서, 생성기 일치,
읽기 전용 가벼운 셀(1~6절 포함)의 스크래치 실행. 노트북 파일은 읽기만 한다."""
import ast
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NB = ROOT / "notebooks" / "backup" / "10_gen2_experiment_design.ipynb"
BUILDER = ROOT / "scripts" / "gen3" / "build_notebook_10.py"
CHECKER = ROOT / "scripts" / "gen3" / "check_notebook_cells.py"
SWITCH = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
SECTION_TITLES = ["개요와 실행 안내", "실행 환경", "실험 변수 선택", "시험 코스 미리보기", "통신 설계 미리보기",
                  "방법 모듈 목록", "공정성 점검", "기준선 미리보기", "학습·평가 예산 계획표", "저장과 내보내기",
                  "다음 단계 안내"]


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def nb():
    return json.loads(NB.read_text(encoding="utf-8"))


def _src(cell):
    s = cell["source"]
    return "".join(s) if isinstance(s, list) else s


def test_json_valid(nb):
    import nbformat
    nbformat.validate(nbformat.reads(NB.read_text(encoding="utf-8"), as_version=4))
    assert nb["nbformat"] == 4


def test_kernel_metadata(nb):
    ks = nb["metadata"]["kernelspec"]
    assert ks["display_name"] == "MA-SLAM 2D (env_2dsimul)" and ks["name"] == "env_2dsimul"
    assert nb["metadata"]["gen2_notebook"]["executed_by_agent"] is False


def test_outputs_are_empty(nb):
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            assert c["outputs"] == [] and c["execution_count"] is None


def test_every_code_cell_compiles_and_has_header(nb):
    codes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert len(codes) >= 15
    for c in codes:
        src = _src(c)
        compile(src, c.get("id", "?"), "exec")
        head = src.splitlines()[:4]
        assert head[0].startswith("# 이 셀이 하는 일:"), c["id"]
        assert any(l.startswith("# 바꿔도 되는 값:") for l in head), c["id"]
        assert any(l.startswith("# 실행 시간 대략:") for l in head), c["id"]
        assert set(c["metadata"]["tags"]) & {"nbcheck:light", "nbcheck:heavy"}, c["id"]


def test_switch_defaults_false_and_only_in_variables_cell(nb):
    found = {}
    for c in nb["cells"]:
        if c["cell_type"] != "code":
            continue
        for node in ast.parse(_src(c)).body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and SWITCH.match(t.id):
                        assert isinstance(node.value, ast.Constant) and node.value.value is False, t.id
                        found[t.id] = c["id"]
    assert {"SHOW_HELDOUT_PREVIEW", "RUN_BASELINE_PREVIEW", "SAVE_MATRIX"} <= set(found)
    assert set(found.values()) == {"nb10-vars"}


def test_section_numbers_and_titles_in_order(nb):
    heads = []
    for c in nb["cells"]:
        if c["cell_type"] == "markdown":
            for line in _src(c).splitlines():
                m = re.match(r"^## (\d+)\. (.+)$", line)
                if m:
                    heads.append((int(m.group(1)), m.group(2)))
    assert [n for n, _ in heads] == list(range(11))
    for (_n, title), want in zip(heads, SECTION_TITLES):
        assert title.startswith(want), (title, want)


def test_each_section_has_reading_guide(nb):
    text = "\n".join(_src(c) for c in nb["cells"] if c["cell_type"] == "markdown")
    assert text.count("**결과를 읽는 법.**") >= 10
    assert "측정으로 보정되지 않았다" in text and "성능 비교가 아니라" in text and "동결(FROZEN 기록)은 사용자만" in text


def test_heavy_cells_are_only_episode_cells(nb):
    heavy = [c["id"] for c in nb["cells"] if c["cell_type"] == "code" and "nbcheck:heavy" in c["metadata"]["tags"]]
    assert heavy == ["nb10-baseline-preview"]


def test_no_hardcoded_paths_or_learner_import(nb):
    for c in nb["cells"]:
        if c["cell_type"] != "code":
            continue
        src = _src(c)
        assert not re.search(r"[A-Za-z]:[\\/]", src), c["id"]
        assert "sim2d_gen3.learn" not in src.replace("sim2d_gen3/learn", ""), c["id"]


def test_builder_check_matches():
    r = subprocess.run([sys.executable, str(BUILDER), "--check"], capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stdout + r.stderr


def test_builder_is_deterministic(tmp_path):
    a, b = tmp_path / "a.ipynb", tmp_path / "b.ipynb"
    for p in (a, b):
        subprocess.run([sys.executable, str(BUILDER), "--out", str(p)], check=True, capture_output=True, cwd=str(ROOT))
    assert a.read_bytes() == b.read_bytes() == NB.read_bytes()


def test_checker_forces_switches_off():
    checker = _load(CHECKER)
    tree, changed = checker.force_switches_off("SAVE_MATRIX = True\nRUN_X: bool = 1\nOTHER = True\nRUN_Y = False\n")
    ns = {}
    exec(compile(tree, "t", "exec"), ns)
    assert ns["SAVE_MATRIX"] is False and ns["RUN_X"] is False and ns["OTHER"] is True
    assert changed == ["SAVE_MATRIX", "RUN_X"]


def test_checker_runs_light_cells_without_errors_or_writes(tmp_path):
    before = sorted(p.name for p in (ROOT / "notebooks").iterdir())
    nb_bytes = NB.read_bytes()
    r = subprocess.run([sys.executable, str(CHECKER), str(NB), "--json"], capture_output=True, text=True,
                       cwd=str(ROOT), timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    rep = json.loads(r.stdout)
    assert rep["ok"] and rep["valid"] and not rep["cells_with_outputs"]
    ran = {x["index"]: x for x in rep["executed"]}
    assert ran and all(x["status"] == "ok" for x in ran.values())
    nb = json.loads(nb_bytes)
    ids = {i: c.get("id") for i, c in enumerate(nb["cells"])}
    executed_ids = {ids[i] for i in ran}
    must = {"nb10-env", "nb10-vars", "nb10-course-stats", "nb10-course-gallery", "nb10-course-dist",
            "nb10-course-external", "nb10-course-density", "nb10-link-profiles", "nb10-link-curves",
            "nb10-link-graph", "nb10-link-protocols", "nb10-link-encoding", "nb10-link-ladder", "nb10-modules",
            "nb10-fairness", "nb10-matrix"}       # 1~6절
    assert must <= executed_ids
    assert "nb10-baseline-preview" not in executed_ids
    assert NB.read_bytes() == nb_bytes            # 노트북을 바꾸지 않는다
    assert sorted(p.name for p in (ROOT / "notebooks").iterdir()) == before
